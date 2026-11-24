#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Known-answer tests for offline scene and application acceptance."""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools/lib"))

from kebab_npu.acceptance import (
    AcceptanceError,
    SceneCorpus,
    _approval,
    canonical_document_sha256,
    _energy,
    _integration_evidence,
    _match_class,
    _prediction_digest,
    _timing,
    adoption_decision,
    average_precision,
    class_aware_nms,
    dequantize,
    evaluate_application,
    evaluate_scene_set,
    letterbox_to_original,
    native_set_sha256,
    original_to_letterbox,
    validate_predictions,
    validate_scene_dataset,
)
from kebab_npu.manifest import make_record, write_json


PREPROCESS = "a" * 64
DECODE = "b" * 64
MODEL = "c" * 64
CONTEXT = "d" * 64
BACKEND = "e" * 64


def write(path: pathlib.Path, data=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    path.write_bytes(data)
    return path


def approve(path: pathlib.Path, field: str):
    target = canonical_document_sha256(path, field)
    root = path.parent
    approval = root / f"{path.stem}-{field}.json"
    write_json(approval, {
        "schema": 1, "kind": "owner-approval", "approved": True, "reviewer": "owner",
        "target_sha256": target, "reviewed_at": "2026-11-23T00:00:00Z",
        "attestation": "Synthetic test approval for canonical schema validation only.",
    })
    data = json.loads(path.read_text())
    data[field] = make_record(root, approval)
    write_json(path, data)
    return target


def make_corpus(root: pathlib.Path, count=300):
    scenes = []
    for index in range(count):
        scene_id = f"scene-{index:03d}"
        directory = root / scene_id
        source = write(directory / "source.bin", index.to_bytes(4, "little"))
        native = write(directory / "input.raw", bytes([index % 256]))
        annotation = directory / "annotation.json"
        write_json(annotation, {"schema": 1, "scene_id": scene_id,
                                "boxes": [{"xyxy": [0, 0, 50, 50], "class_id": 0}]})
        scenes.append({
            "scene_id": scene_id,
            "augmentation": "original",
            "source": make_record(root, source),
            "annotation": make_record(root, annotation),
            "original_shape": [100, 100],
            "conditions": {"lighting": "indoor" if index % 2 else "outdoor",
                           "motion": "static" if index % 3 else "moving"},
            "native_input": make_record(root, native),
            "native": {"dtype": "uint8", "layout": "NHWC", "shape": [1, 1, 1, 1],
                       "quantization": {"scale": 1.0, "offset": 0}},
            "preprocessing_sha256": PREPROCESS,
        })
    manifest = {
        "schema": 1,
        "kind": "application-scenes",
        "device": "kebab",
        "synthetic": True,
        "curator_reviewed": True,
        "representativeness_note": "synthetic schema fixture only; not real representative scenes",
        "classes": ["person", "cat", "dog"],
        "preprocessing_sha256": PREPROCESS,
        "decode_sha256": DECODE,
        "calibration_scene_ids": [],
        "calibration_source_sha256": [],
        "scenes": scenes,
    }
    path = root / "scenes.json"
    write_json(path, manifest)
    return path


def make_results(corpus: SceneCorpus, dataset_path: pathlib.Path):
    backends = {}
    for name in ("hta", "production_cpu"):
        backends[name] = {
            "role": name, "model_sha256": MODEL, "context_sha256": CONTEXT,
            "backend_sha256": BACKEND, "native_input_sha256": native_set_sha256(corpus.manifest),
        }
        if name == "hta":
            backends[name]["allow_cpu_fallback"] = False
    predictions = []
    for scene_id in sorted(corpus.scene_ids):
        for backend in backends:
            predictions.append({"scene_id": scene_id, "backend": backend,
                                "detections": [{"xyxy": [0, 0, 50, 50],
                                                "class_id": 0, "score": 0.9}]})
    timing = {}
    energy = {}
    for backend, duration, energy_value in (("hta", 1.0, 1.0), ("production_cpu", 2.5, 2.0)):
        timing[backend] = {
            "kind": "application_end_to_end",
            "samples": [{"scene_id": scene_id, "duration_ms": duration,
                         "initialization": "test-init"} for scene_id in sorted(corpus.scene_ids)],
        }
        energy[backend] = {"energy_per_frame_mj": energy_value,
                           "source": "external_power_meter", "limitations": ""}
    return {
        "schema": 1,
        "kind": "application-results",
        "device": "kebab",
        "synthetic": True,
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "preprocessing_sha256": PREPROCESS,
        "decode_sha256": DECODE,
        "backends": backends,
        "predictions": predictions,
        "timing": timing,
        "energy": energy,
        "integration": {"real_camera_application": True, "thermal_verified": True,
                        "recovery_verified": True},
    }


def make_production_result(corpus: SceneCorpus):
    """Construct the schema only; never evaluate this synthetic evidence to adoption."""
    result = make_results(corpus, corpus.path)
    result.update(synthetic=False, case="full_yolo", stack_sha256="0" * 64,
                  firmware_sha256="1" * 64)
    grouped = {(record["scene_id"], record["backend"]): record["detections"]
               for record in result["predictions"]}
    raw = write(corpus.root / "raw-output.bin", "raw output")
    timing_log = write(corpus.root / "timing.log", "timing")
    energy_log = write(corpus.root / "energy.json", "energy")
    camera = write(corpus.root / "camera.log", "camera")
    thermal = corpus.root / "thermal.json"
    write_json(thermal, {
        "soak_seconds": 1800, "stable": True, "battery_thermal_current_reported": True,
        "rail_currents_recorded": True, "kernel_health_clean": True,
        "temperature_samples": [{"seconds": 0, "temperature_c": 30},
                                {"seconds": 1800, "temperature_c": 31}],
    })
    recovery = corpus.root / "recovery.json"
    write_json(recovery, {"recovery": "reboot-only-verified", "cold_starts": 2,
                          "kernel_health_clean": True})
    evidence_records = {}
    for backend in ("hta", "production_cpu"):
        identity = result["backends"][backend]
        timing = result["timing"][backend]
        energy = result["energy"][backend]
        evidence = {
            "schema": 1, "kind": "application-evidence", "device": "kebab",
            "synthetic": False, "backend_role": backend,
            "collection": {
                "command": ["test-collection", backend],
                "stack_sha256": result["stack_sha256"],
                "firmware_sha256": result["firmware_sha256"],
                "model_sha256": identity["model_sha256"],
                "context_sha256": identity["context_sha256"],
                "backend_sha256": identity["backend_sha256"],
                "native_input_sha256": identity["native_input_sha256"],
            },
            "predictions_sha256": _prediction_digest(grouped, corpus.scene_ids, backend),
            "raw_predictions": {scene_id: [make_record(corpus.root, raw)]
                                for scene_id in corpus.scene_ids},
            "timing": {**timing, "raw_log": make_record(corpus.root, timing_log)},
            "energy": {
                **energy, "raw_report": make_record(corpus.root, energy_log),
                "samples": [{"scene_id": scene_id,
                             "energy_mj": energy["energy_per_frame_mj"]}
                            for scene_id in sorted(corpus.scene_ids)],
            },
            "integration": {
                "real_camera_application": True, "thermal_verified": True,
                "recovery_verified": True, "camera_log": make_record(corpus.root, camera),
                "camera": {"application": "camera-realview", "kernel_health_clean": True},
                "thermal_report": make_record(corpus.root, thermal),
                "recovery_report": make_record(corpus.root, recovery),
            },
        }
        path = corpus.root / f"{backend}-evidence.json"
        write_json(path, evidence)
        approve(path, "owner_approval")
        evidence_records[backend] = make_record(corpus.root, path)
    result["evidence"] = evidence_records
    for key in ("timing", "energy", "integration"):
        del result[key]
    write_json(corpus.root / "production-results.json", result)
    return result


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="kebab-acceptance-test.")
        self.root = pathlib.Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def corpus(self, count=300):
        path = make_corpus(self.root, count)
        return path, validate_scene_dataset(path, allow_synthetic=True)

    def internal_evaluation(self, corpus, result):
        write_json(self.root / "results.json", result)
        predictions = validate_predictions(corpus, self.root / "results.json", allow_synthetic=True)
        accuracy = {backend: evaluate_scene_set(corpus, predictions["predictions"], backend)
                    for backend in result["backends"]}
        timing = {backend: _timing(result, corpus, backend)
                  for backend in ("hta", "production_cpu")}
        energy = {backend: _energy(result, backend) for backend in ("hta", "production_cpu")}
        decision = adoption_decision(accuracy, timing, result["integration"], energy, {})
        return accuracy, timing, decision

    def test_299_scenes_rejected_and_300_structurally_accepted(self):
        path, corpus = self.corpus()
        self.assertEqual(len(corpus.scene_ids), 300)
        path = make_corpus(self.root / "short", 299)
        with self.assertRaisesRegex(AcceptanceError, "at least 300 scenes"):
            validate_scene_dataset(path, allow_synthetic=True)

    def test_duplicate_scene_source_and_calibration_overlap_are_rejected(self):
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["scenes"][1]["scene_id"] = data["scenes"][0]["scene_id"]
        write_json(path, data)
        with self.assertRaisesRegex(AcceptanceError, "duplicate or invalid scene_id"):
            validate_scene_dataset(path, allow_synthetic=True)
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["scenes"][1]["source"] = data["scenes"][0]["source"]
        write_json(path, data)
        with self.assertRaisesRegex(AcceptanceError, "repeats a source image"):
            validate_scene_dataset(path, allow_synthetic=True)
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["calibration_scene_ids"] = ["scene-000"]
        write_json(path, data)
        with self.assertRaisesRegex(AcceptanceError, "calibration source scenes overlap"):
            validate_scene_dataset(path, allow_synthetic=True)

    def test_missing_native_quantization_and_shared_preprocessing_are_rejected(self):
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        del data["scenes"][0]["native"]["quantization"]
        write_json(path, data)
        with self.assertRaisesRegex(AcceptanceError, "lacks quantization metadata"):
            validate_scene_dataset(path, allow_synthetic=True)
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["scenes"][0]["preprocessing_sha256"] = "f" * 64
        write_json(path, data)
        with self.assertRaisesRegex(AcceptanceError, "different preprocessing"):
            validate_scene_dataset(path, allow_synthetic=True)

    def test_duplicate_predictions_and_decode_mismatch_are_rejected(self):
        _, corpus = self.corpus()
        result = make_results(corpus, corpus.path)
        write_json(self.root / "results.json", result)
        result["predictions"].append(dict(result["predictions"][0]))
        write_json(self.root / "results.json", result)
        with self.assertRaisesRegex(AcceptanceError, "duplicate or unexpected prediction"):
            validate_predictions(corpus, self.root / "results.json", allow_synthetic=True)
        result = make_results(corpus, corpus.path)
        result["decode_sha256"] = "f" * 64
        write_json(self.root / "results.json", result)
        with self.assertRaisesRegex(AcceptanceError, "does not share decode_sha256"):
            validate_predictions(corpus, self.root / "results.json", allow_synthetic=True)

    def test_tp_fp_fn_wrong_class_duplicate_and_empty_class(self):
        ground_truth = [
            {"xyxy": [0, 0, 50, 50], "class_id": 0},
            {"xyxy": [50, 50, 100, 100], "class_id": 1},
        ]
        predictions = [
            {"xyxy": [0, 0, 50, 50], "class_id": 0, "score": 0.95},
            {"xyxy": [0, 0, 50, 50], "class_id": 0, "score": 0.90},
            {"xyxy": [0, 0, 10, 10], "class_id": 0, "score": 0.80},
            {"xyxy": [0, 0, 50, 50], "class_id": 2, "score": 0.70},
        ]
        person = _match_class([ground_truth[0]], [item for item in predictions if item["class_id"] == 0], 0.5)
        self.assertEqual(person[:3], (1, 2, 0))
        cat = _match_class([ground_truth[1]], [], 0.5)
        self.assertEqual(cat[:3], (0, 0, 1))
        dog = _match_class([], [predictions[-1]], 0.5)
        self.assertEqual(dog[:3], (0, 1, 0))
        self.assertIsNone(average_precision([], 0))
        self.assertEqual(average_precision([(0.9, False), (0.8, True)], 1), 0.5)
        self.assertEqual(average_precision([(0.9, True), (0.8, True)], 2), 1.0)

    def test_iou_thresholds_nms_letterbox_and_dequantization(self):
        first = [0, 0, 100, 100]
        second = [10, 10, 110, 110]
        gt = [{"xyxy": first, "class_id": 0}]
        pred = [{"xyxy": second, "class_id": 0, "score": 1.0}]
        self.assertEqual(_match_class(gt, pred, 0.5)[:3], (1, 0, 0))
        self.assertEqual(_match_class(gt, pred, 0.7)[:3], (0, 1, 1))
        exact95 = [{"xyxy": [0, 0, 100, 95], "class_id": 0, "score": 1.0}]
        self.assertEqual(_match_class(gt, exact95, 0.95)[:3], (1, 0, 0))
        detections = [
            {"xyxy": [0, 0, 100, 100], "class_id": 0, "score": 0.9},
            {"xyxy": [0, 0, 100, 100], "class_id": 0, "score": 0.8},
            {"xyxy": [0, 0, 100, 100], "class_id": 1, "score": 0.7},
        ]
        kept = class_aware_nms(detections, 0.5)
        self.assertEqual([(item["class_id"], item["score"]) for item in kept], [(0, 0.9), (1, 0.7)])
        converted = original_to_letterbox(first, 0.5, 10, 20)
        self.assertEqual(letterbox_to_original(converted, 0.5, 10, 20), first)
        self.assertEqual(dequantize([0, 255], {"scale": 0.1, "offset": -20}), [-2.0, 23.5])

    def test_cross_scene_matches_are_impossible(self):
        truth = {"a": [{"xyxy": [0, 0, 50, 50], "class_id": 0}],
                 "b": [{"xyxy": [0, 0, 50, 50], "class_id": 0}]}
        corpus = SceneCorpus(self.root / "unused", self.root,
                             {"classes": ["person"], "scenes": [{"scene_id": "a"}, {"scene_id": "b"}]},
                             truth)
        predictions = {
            ("a", "hta"): [{"xyxy": [0, 0, 50, 50], "class_id": 0, "score": 0.9}],
            ("b", "hta"): [],
        }
        metrics = evaluate_scene_set(corpus, predictions, "hta")
        self.assertEqual(metrics["per_class"]["person"]["support"], 2)
        self.assertEqual(metrics["per_class"]["person"]["true_positives50"], 1)
        self.assertEqual(metrics["per_class"]["person"]["false_negatives50"], 1)
        self.assertEqual(metrics["per_class"]["person"]["recall50"], 0.5)

    def test_equal_score_matching_is_permutation_invariant(self):
        ground_truth = [
            {"xyxy": [0, 0, 60, 100], "class_id": 0},
            {"xyxy": [30, 0, 90, 100], "class_id": 0},
        ]
        first = {"xyxy": [0, 0, 45, 100], "class_id": 0, "score": 0.9}
        second = {"xyxy": [10, 0, 70, 100], "class_id": 0, "score": 0.9}
        for predictions in ([first, second], [second, first]):
            for truth in (ground_truth, list(reversed(ground_truth))):
                matched = _match_class(truth, predictions, 0.5)
                self.assertEqual(matched[:3], (2, 0, 0))
                self.assertEqual(average_precision(matched[3], 2), 1.0)

    def test_candidate_budget_is_rejected_and_external_budget_stays_strict(self):
        _, corpus = self.corpus()
        result = make_results(corpus, corpus.path)
        result["accuracy_budget"] = {"max_map50_drop": 1.0}
        write_json(self.root / "results.json", result)
        with self.assertRaisesRegex(AcceptanceError, "must be external"):
            validate_predictions(corpus, self.root / "results.json", allow_synthetic=True)
        result = make_results(corpus, corpus.path)
        accuracy, timing, _ = self.internal_evaluation(corpus, result)
        energy = {"hta": {}, "production_cpu": {}}
        with self.assertRaisesRegex(AcceptanceError, "zero accuracy-regression"):
            adoption_decision(accuracy, timing, result["integration"], energy,
                              {"max_map50_drop": 1.0})

    def test_renaming_synthetic_does_not_supply_owner_provenance(self):
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["synthetic"] = False
        write_json(path, data)
        with self.assertRaisesRegex(AcceptanceError, "hash-bound owner review"):
            validate_scene_dataset(path)

    def test_production_result_without_stack_and_raw_evidence_is_rejected(self):
        _, corpus = self.corpus()
        result = make_results(corpus, corpus.path)
        result["synthetic"] = False
        write_json(self.root / "results.json", result)
        with self.assertRaisesRegex(AcceptanceError, "safe model case"):
            validate_predictions(corpus, self.root / "results.json", allow_synthetic=True)

    def test_canonical_owner_approval_is_constructible(self):
        document = self.root / "evidence.json"
        write_json(document, {"schema": 1, "kind": "application-evidence", "data": "fixture"})
        target = approve(document, "owner_approval")
        data = json.loads(document.read_text())
        self.assertEqual(canonical_document_sha256(document, "owner_approval"), target)
        _approval(self.root, data["owner_approval"], target, "test evidence")
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/kebab-npu"), "acceptance", "hash",
             "--dataset", str(document), "--approval-field", "owner_approval"],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["canonical_sha256"], target)
        self.assertIn("no owner approval", report["note"])

    def test_duplicate_calibration_entries_cannot_pad_production_count(self):
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["synthetic"] = False
        data["calibration_scene_ids"] = ["calibration"] * 16
        data["calibration_source_sha256"] = ["f" * 64] * 16
        write_json(path, data)
        approve(path, "curator_approval")
        with self.assertRaisesRegex(AcceptanceError, "16 unique paired calibration scenes"):
            validate_scene_dataset(path)

    def test_nonfinite_thermal_duration_is_rejected(self):
        camera = write(self.root / "camera.log", "camera")
        thermal = self.root / "thermal.json"
        thermal.write_text(json.dumps({
            "soak_seconds": float("nan"), "stable": True,
            "battery_thermal_current_reported": True, "rail_currents_recorded": True,
            "kernel_health_clean": True,
            "temperature_samples": [{"seconds": 0, "temperature_c": 30},
                                    {"seconds": 1800, "temperature_c": 31}],
        }))
        recovery = self.root / "recovery.json"
        write_json(recovery, {"recovery": "reboot-only-verified", "cold_starts": 2,
                              "kernel_health_clean": True})
        evidence = {"integration": {
            "real_camera_application": True, "thermal_verified": True, "recovery_verified": True,
            "camera_log": make_record(self.root, camera),
            "camera": {"application": "camera-realview", "kernel_health_clean": True},
            "thermal_report": make_record(self.root, thermal),
            "recovery_report": make_record(self.root, recovery),
        }}
        with self.assertRaisesRegex(AcceptanceError, "not finite"):
            _integration_evidence(self.root, evidence)

    def test_complete_production_schema_is_constructible_without_acceptance(self):
        path = make_corpus(self.root)
        data = json.loads(path.read_text())
        data["synthetic"] = False
        data["calibration_scene_ids"] = [f"calibration-{index:03d}" for index in range(16)]
        data["calibration_source_sha256"] = [f"{index:064x}" for index in range(16)]
        write_json(path, data)
        approve(path, "curator_approval")
        corpus = validate_scene_dataset(path)
        result = make_production_result(corpus)
        result_path = self.root / "production-results.json"
        validated = validate_predictions(corpus, result_path)
        self.assertEqual(set(validated["manifest"]["_evidence"]), {"hta", "production_cpu"})
        with self.assertRaisesRegex(AcceptanceError, "requires --stack and --firmware"):
            evaluate_application(path, result_path)

    def test_complete_arithmetic_is_eligible_but_synthetic_production_is_rejected(self):
        _, corpus = self.corpus()
        result = make_results(corpus, corpus.path)
        write_json(self.root / "results.json", result)
        accuracy, timing, decision = self.internal_evaluation(corpus, result)
        self.assertEqual(accuracy["hta"]["map50"], 1.0)
        self.assertEqual(accuracy["hta"]["map50_95"], 1.0)
        self.assertEqual(decision["application_speedup"], 2.5)
        self.assertEqual(decision["status"], "complete")
        self.assertTrue(decision["passed"])
        with self.assertRaisesRegex(AcceptanceError, "non-synthetic curated corpus"):
            evaluate_application(corpus.path, self.root / "results.json")

    def test_microbenchmark_and_missing_evidence_are_incomplete(self):
        _, corpus = self.corpus()
        result = make_results(corpus, corpus.path)
        result["timing"]["hta"]["kind"] = "accelerator_execute"
        result["integration"]["thermal_verified"] = False
        del result["energy"]["production_cpu"]
        _, timing, decision = self.internal_evaluation(corpus, result)
        self.assertIsNone(timing["hta"])
        self.assertEqual(decision["status"], "incomplete")
        self.assertTrue(decision["cpu_default"])
        self.assertIn("hta end-to-end application timing", decision["missing"])
        self.assertIn("production_cpu energy evidence", decision["missing"])
        self.assertIn("thermal_verified", decision["missing"])

    def test_speed_or_accuracy_regression_keeps_cpu(self):
        _, corpus = self.corpus()
        result = make_results(corpus, corpus.path)
        for sample in result["timing"]["hta"]["samples"]:
            sample["duration_ms"] = 1.5
        _, _, decision = self.internal_evaluation(corpus, result)
        self.assertEqual(decision["status"], "complete")
        self.assertFalse(decision["passed"])
        self.assertTrue(decision["cpu_default"])
        result = make_results(corpus, corpus.path)
        result["predictions"] = [dict(record, detections=[]) if record["backend"] == "hta"
                                 else record for record in result["predictions"]]
        _, _, decision = self.internal_evaluation(corpus, result)
        self.assertIn("map50", decision["accuracy_regressions"])
        self.assertIn("map50_95", decision["accuracy_regressions"])
        self.assertIn("person recall50", decision["accuracy_regressions"])
        self.assertFalse(decision["passed"])
        self.assertTrue(decision["cpu_default"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
