#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Synthetic known-answer tests for tools/evaluate-detection-accuracy.py."""

import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools/evaluate-detection-accuracy.py"
SPEC = importlib.util.spec_from_file_location("accuracy_evaluator", SOURCE)
accuracy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(accuracy)

A = [0.0, 0.0, 0.4, 0.4]
B = [0.5, 0.5, 0.9, 0.9]
INPUT_HASH = "a" * 64


def target(object_id, box, class_id=0, class_name="person"):
    return {
        "id": object_id,
        "category_id": class_id + 1,
        "class": class_id,
        "class_name": class_name,
        "box": box,
    }


def detection(box, score, class_id=0):
    return [*box, class_id, score]


def annotation_document(frames):
    return {
        "frames": len(frames),
        "annotations": [
            {"frame": frame_index, "objects": objects}
            for frame_index, objects in enumerate(frames)
        ],
    }


def manifest_document(frames, key="detect20_detections", input_hashes=None):
    count_key = accuracy.auxiliary_key(key, "_count")
    result = []
    for frame_index, specification in enumerate(frames):
        if isinstance(specification, dict):
            rows = specification["rows"]
            count = specification.get("count", len(rows))
        else:
            rows = specification
            count = len(rows)
        input_hash = (
            INPUT_HASH
            if input_hashes is None
            else input_hashes[frame_index]
        )
        result.append(
            {
                "index": frame_index,
                "input_sha256": input_hash,
                count_key: count,
                key: rows,
            }
        )
    return {
        "schema_version": 1,
        "backend": "synthetic",
        "detections": {
            "dtype": "float32",
            "shape": [20, 6],
            "layout": accuracy.DETECTION_LAYOUT,
        },
        "frames": result,
    }


class AccuracyTests(unittest.TestCase):
    def setUp(self):
        self.labels = accuracy.parse_labelmap("???\nperson\ncat\n")

    def parse(self, annotations, manifest, key="detect20_detections"):
        parsed_annotations = accuracy.parse_annotations(annotations, self.labels)
        parsed_manifest = accuracy.parse_manifest(
            manifest,
            key,
            self.labels,
            parsed_annotations["frames"],
        )
        return parsed_annotations, parsed_manifest

    def metrics(self, annotations, manifest, key="detect20_detections"):
        parsed_annotations, parsed_manifest = self.parse(annotations, manifest, key)
        return accuracy.evaluate(parsed_annotations, parsed_manifest, self.labels)

    def test_labelmap_preserves_model_ids_and_holes(self):
        labels = accuracy.parse_labelmap("???\nperson\n???\ncat\n")
        self.assertEqual(labels, {0: "person", 2: "cat"})
        annotations = annotation_document([[target(0, A, 2, "cat")]])
        parsed = accuracy.parse_annotations(annotations, labels)
        self.assertEqual(parsed["ground_truth"][0]["class_id"], 2)

    def test_perfect_detection_has_unit_ap_and_recall(self):
        annotations = annotation_document([[target(0, A), target(1, B)]])
        manifest = manifest_document([
            [detection(A, 0.9), detection(B, 0.8)],
        ])
        result = self.metrics(annotations, manifest)
        self.assertEqual(result["summary"]["map50"], 1.0)
        self.assertEqual(result["summary"]["recall50"], 1.0)
        self.assertEqual(result["summary"]["true_positives"], 2)
        self.assertEqual(result["summary"]["false_positives"], 0)

    def test_known_answer_ap_and_duplicate_one_to_one_matching(self):
        annotations = annotation_document([[target(0, A), target(1, B)]])
        manifest = manifest_document([
            [detection(A, 0.9), detection(A, 0.8), detection(B, 0.7)],
        ])
        result = self.metrics(annotations, manifest)
        expected_ap = (51 * 1.0 + 50 * (2.0 / 3.0)) / 101.0
        class_result = result["per_class"][0]
        self.assertAlmostEqual(class_result["ap50"], expected_ap)
        self.assertEqual(class_result["recall50"], 1.0)
        self.assertEqual(class_result["true_positives"], 2)
        self.assertEqual(class_result["false_positives"], 1)
        self.assertAlmostEqual(class_result["precision50"], 2.0 / 3.0)

    def test_iou_half_is_inclusive_and_clipped(self):
        annotations = annotation_document([[target(0, [0.0, 0.0, 1.0, 1.0])]])
        # After clipping, intersection/union is exactly 0.5.
        boundary = [0.0, 1.0 / 3.0, 1.0, 4.0 / 3.0]
        manifest = manifest_document([[detection(boundary, 0.9)]])
        result = self.metrics(annotations, manifest)
        self.assertEqual(result["summary"]["true_positives"], 1)
        self.assertEqual(result["summary"]["recall50"], 1.0)

    def test_outside_and_degenerate_active_boxes_are_false_positives(self):
        annotations = annotation_document([[target(0, A)]])
        manifest = manifest_document([
            [
                detection(A, 0.9),
                detection([2.0, 2.0, 3.0, 3.0], 0.8),
                detection([0.2, 0.2, 0.2, 0.4], 0.7),
            ],
        ])
        result = self.metrics(annotations, manifest)
        self.assertEqual(result["summary"]["true_positives"], 1)
        self.assertEqual(result["summary"]["false_positives"], 2)
        self.assertEqual(result["summary"]["invalid_boxes"], 2)
        self.assertEqual(result["summary"]["map50"], 1.0)

    def test_empty_frames_and_arbitrary_padding_are_ignored(self):
        annotations = annotation_document([[target(0, A)], []])
        manifest = manifest_document([
            {"rows": [detection(A, 0.9), ["not", "a", "detection"]], "count": 1},
            {"rows": [None, {"padding": True}], "count": 0},
        ])
        result = self.metrics(annotations, manifest)
        self.assertEqual(result["summary"]["map50"], 1.0)
        self.assertEqual(result["summary"]["recall50"], 1.0)
        self.assertEqual(result["summary"]["active_detections"], 1)
        self.assertEqual(result["summary"]["padding_rows_ignored"], 3)

    def test_no_active_detections_has_zero_ap_and_recall(self):
        annotations = annotation_document([[target(0, A)]])
        manifest = manifest_document([{"rows": [], "count": 0}])
        result = self.metrics(annotations, manifest)
        self.assertEqual(result["summary"]["map50"], 0.0)
        self.assertEqual(result["summary"]["recall50"], 0.0)
        self.assertEqual(result["summary"]["false_negatives"], 1)
        self.assertEqual(result["summary"]["micro_precision50"], None)

    def test_detection_only_class_does_not_change_annotated_class_map(self):
        annotations = annotation_document([[target(0, A)]])
        manifest = manifest_document([[detection(A, 0.9, class_id=1)]])
        result = self.metrics(annotations, manifest)
        self.assertEqual(result["summary"]["map50"], 0.0)
        self.assertEqual(result["summary"]["recall50"], 0.0)
        self.assertEqual(result["summary"]["detection_only_class_detections"], 1)
        self.assertEqual(result["detection_only_classes"][0]["class_name"], "cat")

    def test_no_ground_truth_is_explicitly_undefined(self):
        annotations = annotation_document([[]])
        manifest = manifest_document([[detection(A, 0.9)]])
        result = self.metrics(annotations, manifest)
        self.assertIsNone(result["summary"]["map50"])
        self.assertIsNone(result["summary"]["recall50"])
        self.assertEqual(result["summary"]["detection_only_class_detections"], 1)

    def test_packed_float32_hash_covers_padding_and_detects_tampering(self):
        rows = [detection(A, 0.9), detection(B, 0.0)]
        packed = b"".join(struct.pack("<6f", *row) for row in rows)
        manifest = manifest_document([rows])
        manifest["frames"][0]["detect20_sha256"] = hashlib.sha256(packed).hexdigest()
        annotations = annotation_document([[target(0, A)]])
        parsed_annotations, parsed_manifest = self.parse(annotations, manifest)
        self.assertEqual(parsed_manifest["packed_hashes_verified"], 1)
        manifest["frames"][0]["detect20_detections"][1][5] = 0.25
        with self.assertRaisesRegex(ValueError, "does not match the detection rows"):
            self.parse(annotations, manifest)

    def test_frame_coverage_and_count_are_validated(self):
        annotations = annotation_document([[target(0, A)], []])
        missing = manifest_document([[detection(A, 0.9)]])
        with self.assertRaisesRegex(ValueError, "do not exactly match"):
            self.metrics(annotations, missing)
        excessive = manifest_document([[detection(A, 0.9)], []])
        excessive["frames"][0]["detect20_count"] = 2
        with self.assertRaisesRegex(ValueError, "exceeds 1 rows"):
            self.metrics(annotations, excessive)

    def test_class_name_and_category_mapping_are_validated(self):
        annotations = annotation_document([[target(0, A)]])
        annotations["annotations"][0]["objects"][0]["category_id"] = 2
        with self.assertRaisesRegex(ValueError, "category_id must be model class"):
            accuracy.parse_annotations(annotations, self.labels)
        annotations = annotation_document([[target(0, A)]])
        annotations["annotations"][0]["objects"][0]["class_name"] = "cat"
        with self.assertRaisesRegex(ValueError, "class_name does not match"):
            accuracy.parse_annotations(annotations, self.labels)

    def test_candidate_deltas_gates_and_input_hash_mismatch(self):
        annotations = annotation_document([[target(0, A), target(1, B)]])
        reference_document = manifest_document([
            [detection(A, 0.9), detection(B, 0.8)],
        ])
        candidate_document = manifest_document(
            [[detection(A, 0.9)]],
            key="raw_post20_detections",
        )
        parsed_annotations, parsed_reference = self.parse(annotations, reference_document)
        _, parsed_candidate = self.parse(
            annotations,
            candidate_document,
            "raw_post20_detections",
        )
        accuracy.check_candidate_inputs(parsed_reference, parsed_candidate)
        reference = accuracy.evaluate(parsed_annotations, parsed_reference, self.labels)
        candidate = accuracy.evaluate(parsed_annotations, parsed_candidate, self.labels)
        comparison = accuracy.compare(reference, candidate)
        self.assertEqual(comparison["recall50_delta"], -0.5)
        self.assertLess(comparison["map50_delta"], 0.0)
        self.assertFalse(comparison["accuracy_gates"]["pass"])

        candidate_document["frames"][0]["input_sha256"] = "b" * 64
        _, mismatched = self.parse(
            annotations,
            candidate_document,
            "raw_post20_detections",
        )
        with self.assertRaisesRegex(ValueError, "input_sha256 mismatch"):
            accuracy.check_candidate_inputs(parsed_reference, mismatched)

    def test_cli_json_report_hashes_and_enforced_gate(self):
        with tempfile.TemporaryDirectory(prefix="accuracy-test-") as temporary:
            root = Path(temporary)
            labels_path = root / "labels.txt"
            annotations_path = root / "annotations.json"
            reference_path = root / "reference.json"
            candidate_path = root / "candidate.json"
            output_path = root / "report.json"
            labels_path.write_text("???\nperson\ncat\n", encoding="utf-8")
            annotations = annotation_document([[target(0, A), target(1, B)]])
            annotations_path.write_text(json.dumps(annotations), encoding="utf-8")
            assets = {
                "annotations": {"sha256": accuracy.file_sha256(annotations_path)},
                "labels": {"sha256": accuracy.file_sha256(labels_path)},
                "video": {"sha256": "c" * 64},
            }
            reference = manifest_document([
                [detection(A, 0.9), detection(B, 0.8)],
            ])
            reference["assets"] = assets
            candidate = manifest_document(
                [[detection(A, 0.9)]],
                key="raw_post20_detections",
            )
            candidate["assets"] = assets
            reference_path.write_text(json.dumps(reference), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
            command = [
                sys.executable,
                str(SOURCE),
                "--annotations",
                str(annotations_path),
                "--labels",
                str(labels_path),
                "--reference",
                str(reference_path),
                "--candidate",
                str(candidate_path),
                "--output",
                str(output_path),
                "--enforce-accuracy-gates",
            ]
            completed = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(completed.returncode, 2, completed.stderr)
            report_bytes = output_path.read_bytes()
            report = json.loads(report_bytes)
            stdout = json.loads(completed.stdout)
            self.assertEqual(stdout["report_sha256"], hashlib.sha256(report_bytes).hexdigest())
            self.assertEqual(
                report["inputs"]["annotations"]["sha256"],
                accuracy.file_sha256(annotations_path),
            )
            self.assertEqual(report["reference"]["frozen_asset_hashes_verified"], ["annotations", "labels"])
            self.assertEqual(report["candidate"]["metrics"]["summary"]["recall50"], 0.5)
            self.assertFalse(report["comparison"]["accuracy_gates"]["pass"])
            self.assertEqual(len(report["comparison"]["per_class"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
