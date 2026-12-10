#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate a raw uint8 SSD backbone plus CPU post20 against full CPU detect20.

A single ffmpeg decode feeds both inference paths. The backbone's uint8 outputs
are passed directly to post20 without dequantization or requantization. Final
detections are packed as float32[20][6] rows containing
[ymin, xmin, ymax, xmax, class_id, score] and compared exactly.

The optional JSON manifest records model/file hashes, decoded RGB input hashes,
raw tensor hashes, and both packed outputs for later native-input comparison.
This tool runs CPU LiteRT only.

Usage (from the repository root):
  out/bench/venv/bin/python tools/validate-raw-post20.py \
      --max-frames 3 --manifest out/bench/raw-post20-smoke.json

Use --max-frames 0 to process the whole video.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from ai_edge_litert.interpreter import Interpreter

DETECTION_COUNT = 20
DETECTION_LAYOUT = ["ymin", "xmin", "ymax", "xmax", "class_id", "score"]


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def array_sha256(array):
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def detection_sha256(array):
    little_endian = np.ascontiguousarray(array, dtype="<f4")
    return hashlib.sha256(little_endian.tobytes()).hexdigest()


def tensor_signature(detail):
    return (
        tuple(int(v) for v in detail["shape"]),
        np.dtype(detail["dtype"]).str,
        tuple(detail["quantization"]),
    )


def tensor_metadata(detail):
    scale, zero_point = detail["quantization"]
    return {
        "name": detail["name"],
        "shape": [int(v) for v in detail["shape"]],
        "dtype": np.dtype(detail["dtype"]).str,
        "quantization": {"scale": float(scale), "zero_point": int(zero_point)},
    }


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prepare_models(raw_path, post_path, reference_path, threads):
    raw = Interpreter(model_path=str(raw_path), num_threads=threads)
    post = Interpreter(model_path=str(post_path), num_threads=threads)
    reference = Interpreter(model_path=str(reference_path), num_threads=threads)
    for interpreter in (raw, post, reference):
        interpreter.allocate_tensors()

    raw_inputs = raw.get_input_details()
    reference_inputs = reference.get_input_details()
    require(len(raw_inputs) == 1, "raw backbone must have one input")
    require(len(reference_inputs) == 1, "full detector must have one input")
    raw_input = raw_inputs[0]
    reference_input = reference_inputs[0]
    require(raw_input["dtype"] == np.uint8, "raw backbone input must be uint8")
    require(
        tensor_signature(raw_input) == tensor_signature(reference_input),
        "raw backbone and full detector input tensors differ",
    )
    shape = tensor_signature(raw_input)[0]
    require(
        len(shape) == 4 and shape[0] == 1 and shape[3] == 3,
        f"expected NHWC RGB input, got {shape}",
    )

    raw_outputs = raw.get_output_details()
    post_inputs = post.get_input_details()
    require(len(raw_outputs) == 2, "raw backbone must expose boxes and scores")
    require(len(post_inputs) == 2, "post20 must accept boxes and scores")
    post_inputs_by_name = {detail["name"]: detail for detail in post_inputs}
    for output in raw_outputs:
        require(
            output["dtype"] == np.uint8,
            f"raw output {output['name']} must be uint8",
        )
        post_input = post_inputs_by_name.get(output["name"])
        require(post_input is not None, f"post20 has no input named {output['name']}")
        require(
            tensor_signature(output) == tensor_signature(post_input),
            f"raw/post20 tensor mismatch for {output['name']}",
        )
    require(raw_outputs[0]["shape"][-1] == 4, "first raw output must be boxes")
    require(raw_outputs[1]["shape"][-1] > 1, "second raw output must be scores")

    post_outputs = post.get_output_details()
    reference_outputs = reference.get_output_details()
    require(len(post_outputs) == 4, "post20 must have four detection outputs")
    require(
        len(reference_outputs) == 4, "full detector must have four detection outputs"
    )
    for post_output, reference_output in zip(post_outputs, reference_outputs):
        require(
            tensor_signature(post_output) == tensor_signature(reference_output),
            "post20 and full detector output tensors differ",
        )

    metadata = {
        "raw": {
            "input": tensor_metadata(raw_input),
            "outputs": [tensor_metadata(item) for item in raw_outputs],
        },
        "post20": {
            "inputs": [tensor_metadata(item) for item in post_inputs],
            "outputs": [tensor_metadata(item) for item in post_outputs],
        },
        "detect20": {
            "input": tensor_metadata(reference_input),
            "outputs": [tensor_metadata(item) for item in reference_outputs],
        },
    }
    return raw, post, reference, metadata


def pack_detections(outputs, source):
    boxes, classes, scores, count = outputs
    require(
        boxes.shape == (1, DETECTION_COUNT, 4),
        f"{source} boxes have shape {boxes.shape}, expected (1, 20, 4)",
    )
    require(
        classes.shape == (1, DETECTION_COUNT)
        and scores.shape == (1, DETECTION_COUNT),
        f"{source} classes/scores must have shape (1, 20)",
    )
    require(count.shape == (1,), f"{source} count must have shape (1,)")
    for name, value in (("boxes", boxes), ("classes", classes), ("scores", scores)):
        require(
            value.dtype == np.float32,
            f"{source} {name} must be float32, got {value.dtype}",
        )
    detections = np.concatenate(
        (boxes[0], classes[0, :, None], scores[0, :, None]), axis=1
    ).astype(np.float32, copy=False)
    require(
        detections.shape == (DETECTION_COUNT, 6),
        f"{source} packed detections have shape {detections.shape}",
    )
    detections = np.ascontiguousarray(detections, dtype=np.float32)
    return detections, int(count.reshape(-1)[0])


def decode_command(ffmpeg, video, width, height, max_frames):
    command = [ffmpeg, "-v", "error", "-i", str(video)]
    if max_frames:
        command += ["-frames:v", str(max_frames)]
    command += [
        "-vf",
        f"scale={width}:{height}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]
    return command


def decoded_frames(command, width, height):
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    frame_bytes = width * height * 3
    index = 0
    try:
        while True:
            data = process.stdout.read(frame_bytes)
            if not data:
                break
            if len(data) != frame_bytes:
                raise RuntimeError(
                    f"ffmpeg returned a truncated frame: {len(data)}/{frame_bytes} bytes"
                )
            yield index, np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
            index += 1
    finally:
        process.stdout.close()
        error = process.stderr.read().decode("utf-8", errors="replace").strip()
        returncode = process.wait()
        if returncode:
            raise RuntimeError(
                f"ffmpeg exited with status {returncode}"
                + (f": {error}" if error else "")
            )


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-model", default="out/bench/detect_raw.tflite")
    parser.add_argument("--post-model", default="out/bench/post20.tflite")
    parser.add_argument("--reference-model", default="out/bench/detect20.tflite")
    parser.add_argument("--video", default="out/bench/coco20.mp4")
    parser.add_argument("--annotations", default="out/bench/coco20.json")
    parser.add_argument("--labels", default="out/bench/labelmap.txt")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument(
        "--max-frames",
        type=int,
        default=1,
        help="maximum frames to decode; 0 processes the whole video (default: 1)",
    )
    parser.add_argument("--manifest", help="write the per-frame JSON manifest here")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be at least 1")
    if args.max_frames < 0:
        parser.error("--max-frames must be non-negative")
    return args


def main():
    args = parse_args()
    asset_paths = {
        "raw_model": Path(args.raw_model),
        "post20_model": Path(args.post_model),
        "detect20_model": Path(args.reference_model),
        "video": Path(args.video),
        "annotations": Path(args.annotations),
        "labels": Path(args.labels),
    }
    assets = {
        name: {"path": str(path), "sha256": file_sha256(path)}
        for name, path in asset_paths.items()
    }
    raw, post, reference, model_metadata = prepare_models(
        asset_paths["raw_model"],
        asset_paths["post20_model"],
        asset_paths["detect20_model"],
        args.threads,
    )
    raw_input = raw.get_input_details()[0]
    reference_input = reference.get_input_details()[0]
    height, width = (int(v) for v in raw_input["shape"][1:3])
    command = decode_command(
        args.ffmpeg, args.video, width, height, args.max_frames
    )
    raw_output_details = raw.get_output_details()
    post_input_by_name = {
        detail["name"]: detail for detail in post.get_input_details()
    }
    post_output_details = post.get_output_details()
    reference_output_details = reference.get_output_details()
    frames = []

    for index, frame in decoded_frames(command, width, height):
        batched = frame.reshape(1, height, width, 3)
        raw.set_tensor(raw_input["index"], batched)
        raw.invoke()
        raw_outputs = {
            detail["name"]: raw.get_tensor(detail["index"])
            for detail in raw_output_details
        }
        for name, value in raw_outputs.items():
            post.set_tensor(post_input_by_name[name]["index"], value)
        post.invoke()

        reference.set_tensor(reference_input["index"], batched)
        reference.invoke()

        post_detections, post_count = pack_detections(
            [post.get_tensor(item["index"]) for item in post_output_details],
            "raw+post20",
        )
        reference_detections, reference_count = pack_detections(
            [reference.get_tensor(item["index"]) for item in reference_output_details],
            "detect20",
        )
        difference = np.abs(
            post_detections.astype(np.float64)
            - reference_detections.astype(np.float64)
        )
        exact = bool(np.array_equal(post_detections, reference_detections))
        frames.append(
            {
                "index": index,
                "input_sha256": array_sha256(frame),
                "raw_outputs_sha256": {
                    name: array_sha256(value) for name, value in raw_outputs.items()
                },
                "raw_post20_sha256": detection_sha256(post_detections),
                "detect20_sha256": detection_sha256(reference_detections),
                "raw_post20_count": post_count,
                "detect20_count": reference_count,
                "exact": exact,
                "max_abs_diff": float(difference.max()),
                "raw_post20_detections": post_detections.tolist(),
                "detect20_detections": reference_detections.tolist(),
            }
        )

    if not frames:
        raise RuntimeError("no frames decoded")
    mismatches = [frame["index"] for frame in frames if not frame["exact"]]
    manifest = {
        "schema_version": 1,
        "backend": "cpu-litert",
        "threads": args.threads,
        "assets": assets,
        "models": model_metadata,
        "decode": {
            "command": command,
            "pixel_format": "rgb24",
            "layout": "HWC",
            "dtype": "uint8",
            "width": width,
            "height": height,
            "input_sha256_encoding": "C-order RGB bytes",
        },
        "detections": {
            "dtype": "float32",
            "shape": [DETECTION_COUNT, 6],
            "layout": DETECTION_LAYOUT,
            "sha256_encoding": "C-order little-endian float32 bytes",
        },
        "frames": frames,
        "summary": {
            "frames": len(frames),
            "exact_frames": len(frames) - len(mismatches),
            "mismatched_frames": mismatches,
            "max_abs_diff": max(frame["max_abs_diff"] for frame in frames),
        },
    }
    if args.manifest:
        manifest_path = Path(args.manifest)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(manifest["summary"], sort_keys=True))
    return 1 if mismatches else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
