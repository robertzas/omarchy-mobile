#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/bench-detection-acceptance.py"
spec = importlib.util.spec_from_file_location("bench_acceptance", TOOL)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def samples(full_ms):
    return {
        "inference": [full_ms - 1.0, full_ms - 0.5],
        "full_pipeline": [full_ms, full_ms + 0.5],
        "end_to_end": [full_ms + 1.0, full_ms + 1.5],
        "backlog_ms": [max(0.0, full_ms + 1.0 - 1000.0 / 30.0),
                       max(0.0, full_ms + 1.5 - 1000.0 / 30.0)],
        "detections": [
            {"index": 0, "inference_ms": full_ms - 1.0, "full_pipeline_ms": full_ms,
             "end_to_end_ms": full_ms + 1.0, "decode_wait_ms": 1.0,
             "decode_and_preprocess_ms": 0.1, "detections": 20, "native_sequence": None},
            {"index": 1, "inference_ms": full_ms - 0.5, "full_pipeline_ms": full_ms + 0.5,
             "end_to_end_ms": full_ms + 1.5, "decode_wait_ms": 1.0,
             "decode_and_preprocess_ms": 0.1, "detections": 20, "native_sequence": None},
        ],
    }


class AcceptanceTests(unittest.TestCase):
    def args(self, model, video, **changes):
        values = dict(model=str(model), video=str(video), threads=1, warmups=1, frames=2,
                      target_fps=30.0, require_target_fps=True, stock_report=None,
                      enforce_stock=False, metadata=None)
        values.update(changes)
        return argparse.Namespace(**values)

    def test_statistics_and_three_run_report(self):
        with tempfile.TemporaryDirectory() as directory:
            model, video = Path(directory) / "model", Path(directory) / "video"
            model.write_bytes(b"model")
            video.write_bytes(b"video")
            original = bench.run_cpu
            bench.run_cpu = lambda *args: samples(10.0)
            try:
                result = bench.make_report(self.args(model, video))
            finally:
                bench.run_cpu = original
            report = result["report"]
            self.assertEqual(len(report["runs"]), 3)
            self.assertEqual(report["aggregate"]["inference"]["frames"], 6)
            self.assertFalse(report["native_execution"])
            self.assertTrue(report["gates"]["pass"])
            self.assertEqual(report["aggregate"]["backlog_frames"], 0)
            self.assertIsNone(report["runs"][0]["frames_detail"][0]["native_sequence"])
            self.assertEqual(bench.percentile([1, 2, 3, 4], 95), 3.85)

    def test_backlog_and_target_fps_fail_closed(self):
        aggregate = {"inference": bench.summarize([40.0]),
                     "full_pipeline": bench.summarize([40.0]),
                     "end_to_end": bench.summarize([41.0]),
                     "backlog_frames": 1, "max_backlog_ms": 6.6666666667}
        gates = bench.evaluate_gates(aggregate, None, 30.0, True, False)
        self.assertFalse(gates["pass"])
        self.assertGreaterEqual(gates["failed_checks"], 2)

    def test_stock_relative_and_missing_stock(self):
        aggregate = {"inference": bench.summarize([10.0]),
                     "full_pipeline": bench.summarize([12.0]),
                     "end_to_end": bench.summarize([13.0]),
                     "backlog_frames": 0, "max_backlog_ms": 0.0}
        stock = {"aggregate": {"inference": {"mean_ms": 20.0, "p95_ms": 20.0},
                               "full_pipeline": {"mean_ms": 24.0, "p95_ms": 24.0}}}
        gates = bench.evaluate_gates(aggregate, stock, 30.0, False, True)
        self.assertTrue(gates["pass"])
        self.assertEqual(len(gates["stock_relative"]["checks"]), 4)
        with self.assertRaises(ValueError):
            bench.evaluate_gates(aggregate, None, 30.0, False, True)

    def test_invalid_arguments_do_not_run_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            model, video = Path(directory) / "model", Path(directory) / "video"
            model.write_bytes(b"model")
            video.write_bytes(b"video")
            original = bench.run_cpu
            bench.run_cpu = lambda *args: self.fail("backend ran for invalid arguments")
            try:
                with self.assertRaises(ValueError):
                    bench.make_report(self.args(model, video, warmups=-1))
            finally:
                bench.run_cpu = original

    def test_exclusive_output_and_file_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            payload = {"report": {"schema_version": 1}}
            first_hash = bench.write_report(output, payload)
            self.assertEqual(first_hash, __import__("hashlib").sha256(output.read_bytes()).hexdigest())
            with self.assertRaises(FileExistsError):
                bench.write_report(output, payload)
            self.assertEqual(first_hash, __import__("hashlib").sha256(output.read_bytes()).hexdigest())

    def test_stock_is_enforced_when_supplied_and_values_validated(self):
        aggregate = {"inference": bench.summarize([20.0]),
                     "full_pipeline": bench.summarize([20.0]),
                     "end_to_end": bench.summarize([20.0]),
                     "backlog_frames": 0, "max_backlog_ms": 0.0}
        stock = {"aggregate": {"inference": {"mean_ms": 10.0, "p95_ms": 10.0},
                               "full_pipeline": {"mean_ms": 10.0, "p95_ms": 10.0}}}
        gates = bench.evaluate_gates(aggregate, stock, 30.0, False, False)
        self.assertTrue(gates["stock_relative"]["required"])
        self.assertFalse(gates["pass"])
        model_hash = hashlib.sha256(b"model").hexdigest()
        video_hash = hashlib.sha256(b"video").hexdigest()
        valid = {"model": {"sha256": model_hash}, "video": {"sha256": video_hash},
                 "timing_definitions": bench.TIMING_DEFINITIONS,
                 "runs": [{"warmups": 1, "inference": {"frames": 2},
                           "full_pipeline": {"frames": 2}}] * 3,
                 "aggregate": {"inference": {"frames": 6, "mean_ms": 1.0, "p95_ms": 1.0},
                               "full_pipeline": {"frames": 6, "mean_ms": 1.0, "p95_ms": 1.0}}}
        bench.validate_stock(valid, model_hash, video_hash, 6, 1, bench.TIMING_DEFINITIONS)
        for path in (("aggregate", "inference", "mean_ms"),
                     ("aggregate", "full_pipeline", "p95_ms")):
            invalid = dict(valid)
            invalid["aggregate"] = dict(valid["aggregate"])
            invalid["aggregate"][path[1]] = dict(valid["aggregate"][path[1]])
            invalid["aggregate"][path[1]][path[2]] = -1.0
            with self.assertRaises(ValueError):
                bench.validate_stock(invalid, model_hash, video_hash, 6, 1, bench.TIMING_DEFINITIONS)
        with self.assertRaises(ValueError):
            bench.validate_stock(valid, model_hash, video_hash, 300, 1, bench.TIMING_DEFINITIONS)
        unequal = json.loads(json.dumps(valid))
        for index, count in enumerate((1, 1, 4)):
            unequal["runs"][index]["inference"]["frames"] = count
            unequal["runs"][index]["full_pipeline"]["frames"] = count
        with self.assertRaises(ValueError):
            bench.validate_stock(unequal, model_hash, video_hash, 6, 1, bench.TIMING_DEFINITIONS)
        missing = json.loads(json.dumps(valid))
        missing["runs"] = [{"warmups": 1}] * 3
        with self.assertRaises(ValueError):
            bench.validate_stock(missing, model_hash, video_hash, 6, 1, bench.TIMING_DEFINITIONS)

    def test_nan_target_and_read_timeout_reject(self):
        with tempfile.TemporaryDirectory() as directory:
            model, video = Path(directory) / "model", Path(directory) / "video"
            model.write_bytes(b"model")
            video.write_bytes(b"video")
            original = bench.run_cpu
            bench.run_cpu = lambda *args: self.fail("backend ran for NaN target")
            try:
                with self.assertRaises(ValueError):
                    bench.make_report(self.args(model, video, target_fps=float("nan")))
            finally:
                bench.run_cpu = original
        reader, writer = os.pipe()
        try:
            with os.fdopen(reader, "rb", buffering=0) as stream:
                with self.assertRaises(RuntimeError):
                    bench.read_exact(stream, 1, timeout=0.01)
        finally:
            os.close(writer)

    def test_cli_negative_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "should-not-exist.json"
            result = subprocess.run([sys.executable, str(TOOL), "--frames", "0", "--output", str(output)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("frames/threads must be positive", result.stderr)
            self.assertFalse(output.exists())
            result = subprocess.run([sys.executable, str(TOOL), "--enforce-stock", "--frames", "1",
                                     "--output", str(output)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("requires a stock report", result.stderr)


if __name__ == "__main__":
    unittest.main()
