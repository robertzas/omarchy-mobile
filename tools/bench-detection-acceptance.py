#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Three-run detector timing/acceptance reports with an explicit CPU baseline."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import select
import statistics
import subprocess
import sys
import time

RUNS = 3
DEFAULT_FPS = 30.0
TIMING_DEFINITIONS = {
    "inference": "set_tensor through invoke and output tensor reads",
    "full_pipeline": "decoded RGB through preprocessing, inference and detection postprocessing",
    "decode_wait_ms": "separate per-frame ffmpeg read wait, including initial process startup",
}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def percentile(values, percent):
    ordered = sorted(values)
    if not ordered:
        raise ValueError("empty percentile input")
    position = (len(ordered) - 1) * percent / 100.0
    lower = math.floor(position)
    upper = math.ceil(position)
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def summarize(values):
    if not values or not all(math.isfinite(value) and value >= 0 for value in values):
        raise ValueError("latency samples must be nonempty, finite and nonnegative")
    mean = statistics.fmean(values)
    return {
        "frames": len(values),
        "mean_ms": mean,
        "p50_ms": percentile(values, 50),
        "p95_ms": percentile(values, 95),
        "p99_ms": percentile(values, 99),
        "fps_from_mean": 1000.0 / mean if mean else None,
        "fps_observed": len(values) / (sum(values) / 1000.0) if sum(values) else None,
    }


def combine_runs(runs, key):
    return summarize([sample for run in runs for sample in run["samples"][key]])


def public_run(run):
    return {key: value for key, value in run.items() if key != "samples"}


def validate_stock(stock, model_hash, video_hash, frames, warmups, timing_definitions):
    if not isinstance(stock, dict):
        raise ValueError("stock report must contain an object")
    if stock.get("model", {}).get("sha256") != model_hash or stock.get("video", {}).get("sha256") != video_hash:
        raise ValueError("stock and candidate model/video hashes must match")
    definitions = stock.get("timing_definitions")
    if not isinstance(definitions, dict):
        raise ValueError("stock timing definitions are missing")
    for key in ("inference", "full_pipeline"):
        if definitions.get(key) != timing_definitions[key]:
            raise ValueError(f"stock timing definition mismatch: {key}")
    runs = stock.get("runs")
    if not isinstance(runs, list) or len(runs) != RUNS:
        raise ValueError("stock report must contain exactly three runs")
    if any(run.get("warmups") != warmups for run in runs):
        raise ValueError("stock and candidate warmup counts must match")
    if frames % RUNS:
        raise ValueError("stock aggregate frame count is not divisible across three runs")
    for run in runs:
        for timing_name in ("inference", "full_pipeline"):
            if run.get(timing_name, {}).get("frames") != frames // RUNS:
                raise ValueError(f"each stock run must contain {frames // RUNS} {timing_name} frames")
    for timing_name in ("inference", "full_pipeline"):
        values = stock.get("aggregate", {}).get(timing_name, {})
        if values.get("frames") != frames:
            raise ValueError(f"stock {timing_name} frame count must be {frames}")
        for metric in ("mean_ms", "p95_ms"):
            value = values.get(metric)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"stock {timing_name} {metric} must be finite and positive")


def evaluate_gates(aggregate, stock, target_fps, require_fps, enforce_stock):
    minimum_frame_ms = 1000.0 / target_fps
    backlog_frames = aggregate["backlog_frames"]
    gates = {
        "target_fps": target_fps,
        "full_pipeline_p95_le_1000_over_target": {
            "required": require_fps,
            "limit_ms": minimum_frame_ms,
            "actual_ms": aggregate["full_pipeline"]["p95_ms"],
            "pass": aggregate["full_pipeline"]["p95_ms"] <= minimum_frame_ms,
        },
        "observed_end_to_end_fps_at_least_target": {
            "required": require_fps,
            "limit_fps": target_fps,
            "actual_fps": aggregate["end_to_end"]["fps_observed"],
            "pass": aggregate["end_to_end"]["fps_observed"] >= target_fps,
        },
        "no_backlog": {
            "required": require_fps,
            "actual_backlog_frames": backlog_frames,
            "pass": backlog_frames == 0,
        },
        "stock_relative": {"required": stock is not None or enforce_stock, "checks": []},
    }
    if enforce_stock and stock is None:
        raise ValueError("stock-relative enforcement requires a stock report")
    if stock is not None:
        for timing_name in ("inference", "full_pipeline"):
            for metric in ("mean_ms", "p95_ms"):
                actual = aggregate[timing_name][metric]
                reference = stock["aggregate"][timing_name][metric]
                ratio = actual / reference
                gates["stock_relative"]["checks"].append({
                    "timing": timing_name, "metric": metric, "ratio": ratio,
                    "limit": 1.05, "pass": ratio <= 1.05,
                })
    checks = [gates["full_pipeline_p95_le_1000_over_target"],
              gates["observed_end_to_end_fps_at_least_target"], gates["no_backlog"]]
    failed = [check for check in checks if check["required"] and not check["pass"]]
    if stock is not None or enforce_stock:
        failed.extend(check for check in gates["stock_relative"]["checks"] if not check["pass"])
    gates["pass"] = not failed
    gates["failed_checks"] = len(failed)
    return gates


def read_exact(stream, size, timeout=30.0):
    chunks = []
    remaining = size
    deadline = time.monotonic() + timeout
    while remaining:
        wait = deadline - time.monotonic()
        if wait <= 0 or not select.select([stream], [], [], wait)[0]:
            raise RuntimeError("timed out reading decoded frame")
        chunk = os.read(stream.fileno(), remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    data = b"".join(chunks)
    if len(data) != size:
        raise RuntimeError(f"decoded frame ended at {len(data)} of {size} bytes")
    return data


def decode_ssd(outputs):
    boxes, classes, scores, count = outputs
    detections = []
    for index in range(min(int(count.reshape(-1)[0]), boxes.shape[1])):
        detections.append((
            float(boxes[0, index, 0]), float(boxes[0, index, 1]),
            float(boxes[0, index, 2]), float(boxes[0, index, 3]),
            int(classes[0, index]), float(scores[0, index]),
        ))
    return detections


def run_cpu(model, video, threads, warmups, frames, target_fps):
    import numpy as np
    from ai_edge_litert.interpreter import Interpreter

    interpreter = Interpreter(model_path=str(model), num_threads=threads)
    interpreter.allocate_tensors()
    input_detail = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()
    height, width = int(input_detail["shape"][1]), int(input_detail["shape"][2])
    frame_size = height * width * 3
    samples = {"inference": [], "full_pipeline": [], "end_to_end": [], "backlog_ms": [], "detections": []}

    def decode(warmup_count, measured_count):
        count = warmup_count + measured_count
        if warmup_count:
            graph = (f"[0:v]split=2[warm][main];"
                     f"[warm]trim=end_frame={warmup_count}[w];"
                     f"[main]trim=end_frame={measured_count}[m];"
                     f"[w][m]concat=n=2:v=1:a=0,scale={width}:{height}[out]")
            command = ["ffmpeg", "-v", "error", "-i", str(video),
                       "-filter_complex", graph, "-map", "[out]",
                       "-frames:v", str(count), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        else:
            command = ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                       f"scale={width}:{height}", "-frames:v", str(count),
                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, bufsize=0)
        failed = True
        try:
            for index in range(count):
                read_start = time.perf_counter()
                raw = read_exact(process.stdout, frame_size)
                if len(raw) != frame_size:
                    raise RuntimeError(f"video ended before {count} requested frames")
                decoded = time.perf_counter()
                pipeline_start = decoded
                tensor = np.frombuffer(raw, dtype=np.uint8).reshape(1, height, width, 3)
                if input_detail["dtype"] != np.uint8:
                    tensor = (tensor.astype(np.float32) / 255.0 - 0.5)
                tensor = tensor.astype(input_detail["dtype"])
                inference_start = time.perf_counter()
                interpreter.set_tensor(input_detail["index"], tensor)
                interpreter.invoke()
                outputs = [interpreter.get_tensor(detail["index"]) for detail in output_details]
                inference_end = time.perf_counter()
                detections = decode_ssd(outputs)
                pipeline_end = time.perf_counter()
                if index < warmup_count:
                    continue
                inference_ms = (inference_end - inference_start) * 1000.0
                pipeline_ms = (pipeline_end - pipeline_start) * 1000.0
                decode_wait_ms = (decoded - read_start) * 1000.0
                end_to_end_ms = decode_wait_ms + pipeline_ms
                samples["inference"].append(inference_ms)
                samples["full_pipeline"].append(pipeline_ms)
                samples["end_to_end"].append(end_to_end_ms)
                samples["backlog_ms"].append(max(0.0, end_to_end_ms - 1000.0 / target_fps))
                samples["detections"].append({
                    "index": index - warmup_count,
                    "inference_ms": inference_ms,
                    "full_pipeline_ms": pipeline_ms,
                    "end_to_end_ms": end_to_end_ms,
                    "decode_wait_ms": decode_wait_ms,
                    "decode_and_preprocess_ms": (inference_start - decoded) * 1000.0,
                    "detections": len(detections),
                    "native_sequence": None,
                })
            failed = False
        finally:
            if failed and process.poll() is None:
                process.kill()
            process.stdout.close()
            try:
                returncode = process.wait(timeout=30.0)
            except subprocess.TimeoutExpired as error:
                process.kill()
                try:
                    process.wait(timeout=30.0)
                except subprocess.TimeoutExpired:
                    raise RuntimeError("ffmpeg did not die after SIGKILL") from error
                raise RuntimeError("timed out waiting for ffmpeg") from error
        if returncode != 0:
            raise RuntimeError(f"ffmpeg returned {returncode}")

    decode(warmups, frames)
    return samples


def make_report(args):
    model = Path(args.model)
    video = Path(args.video)
    if args.warmups < 0 or args.frames <= 0 or args.threads <= 0:
        raise ValueError("warmups must be nonnegative; frames/threads must be positive")
    if not math.isfinite(args.target_fps) or args.target_fps <= 0:
        raise ValueError("target-fps must be finite and positive")
    if args.enforce_stock and not args.stock_report:
        raise ValueError("stock-relative enforcement requires a stock report")
    model_hash = sha256_file(model)
    video_hash = sha256_file(video)
    stock = None
    if args.stock_report:
        with open(args.stock_report, encoding="utf-8") as stream:
            stock = json.load(stream)
        stock = stock.get("report", stock)
        validate_stock(stock, model_hash, video_hash, RUNS * args.frames,
                       args.warmups, TIMING_DEFINITIONS)
    metadata = {}
    if args.metadata:
        with open(args.metadata, encoding="utf-8") as stream:
            metadata = json.load(stream)
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be a JSON object")
    runs = []
    for run_index in range(RUNS):
        samples = run_cpu(model, video, args.threads, args.warmups, args.frames, args.target_fps)
        runs.append({
            "run": run_index,
            "warmups": args.warmups,
            "inference": summarize(samples["inference"]),
            "full_pipeline": summarize(samples["full_pipeline"]),
            "end_to_end": summarize(samples["end_to_end"]),
            "backlog_frames": sum(value > 0 for value in samples["backlog_ms"]),
            "max_backlog_ms": max(samples["backlog_ms"]),
            "frames_detail": samples["detections"],
            "samples": samples,
        })
    aggregate = {
        "inference": combine_runs(runs, "inference"),
        "full_pipeline": combine_runs(runs, "full_pipeline"),
        "end_to_end": combine_runs(runs, "end_to_end"),
        "backlog_frames": sum(run["backlog_frames"] for run in runs),
        "max_backlog_ms": max(run["max_backlog_ms"] for run in runs),
    }
    report = {
        "schema_version": 1,
        "timing_definitions": TIMING_DEFINITIONS,
        "backend": "cpu-litert-detect20",
        "native_execution": False,
        "offload": {"native": False, "cpu_fallback": None,
                    "note": "host CPU baseline only; no TPU/offload claim"},
        "model": {"path": str(model), "sha256": model_hash},
        "video": {"path": str(video), "sha256": video_hash},
        "threads": args.threads,
        "runs": [public_run(run) for run in runs],
        "aggregate": aggregate,
        "metadata": metadata,
    }
    report["gates"] = evaluate_gates(aggregate, stock, args.target_fps,
                                     args.require_target_fps, args.enforce_stock)
    return {"report": report}


def write_report(path, report):
    encoded = (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(encoded)
    return hashlib.sha256(encoded).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="out/bench/detect20.tflite")
    parser.add_argument("--video", default="out/bench/coco20.mp4")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--warmups", type=int, default=20)
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--target-fps", type=float, default=DEFAULT_FPS)
    parser.add_argument("--require-target-fps", action="store_true")
    parser.add_argument("--stock-report")
    parser.add_argument("--enforce-stock", action="store_true")
    parser.add_argument("--metadata")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        report = make_report(args)
        report_hash = write_report(args.output, report)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, json.JSONDecodeError) as error:
        parser.exit(1, f"bench-detection-acceptance.py: error: {error}\n")
    print(json.dumps({"output": args.output,
                      "gates_pass": report["report"]["gates"]["pass"],
                      "report_sha256": report_hash}, sort_keys=True))
    return 0 if report["report"]["gates"]["pass"] else 2


if __name__ == "__main__":
    sys.exit(main())
