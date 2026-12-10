#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Evaluate detector manifests against the frozen coco20 annotations.

The default reference is detect20_detections in raw-post20-full300.json. A
candidate uses raw_post20_detections unless --candidate-key selects another
field. Candidate and reference must cover the same frames with identical
input_sha256 values.

Metrics are mAP50 (per-class COCO-style 101-point interpolated AP at IoU 0.5,
averaged over classes present in ground truth) and recall50 (one-to-one matched
TP/GT over all active detections, without an extra score threshold).

Usage from the repository root:
  python3 tools/evaluate-detection-accuracy.py \
      --output out/bench/accuracy-host-cpu-full300.json

  python3 tools/evaluate-detection-accuracy.py \
      --candidate out/bench/candidate.json \
      --output out/bench/accuracy-candidate.json

Add --enforce-accuracy-gates to return status 2 when mAP drops by more than
0.005 or recall drops by more than 0.01 relative to the reference. This tool
only reads JSON/label files and writes the requested JSON report; it runs no
inference and needs no third-party packages.
"""

import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path
import struct
import sys


IOU_THRESHOLD = 0.5
RECALL_POINTS = tuple(index / 100.0 for index in range(101))
DETECTION_LAYOUT = ["ymin", "xmin", "ymax", "xmax", "class_id", "score"]
MAP_GATE = 0.005
RECALL_GATE = 0.01


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path):
    def reject_constant(value):
        raise ValueError(f"{path}: non-finite JSON number {value}")

    with path.open("r", encoding="utf-8") as source:
        return json.load(source, parse_constant=reject_constant)


def file_descriptor(path):
    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": file_sha256(path),
    }


def parse_labelmap(text):
    """Return model class IDs, preserving holes in the one-based label file."""
    labels = {}
    names = set()
    for line_index, raw_name in enumerate(text.splitlines()):
        name = raw_name.strip()
        if line_index == 0:
            require(
                name in ("", "???"),
                "labelmap line 1 must be empty or ??? (the model's background slot)",
            )
            continue
        if name in ("", "???"):
            continue
        class_id = line_index - 1
        require(class_id not in labels, f"duplicate model class ID {class_id}")
        require(name not in names, f"duplicate label name {name!r}")
        labels[class_id] = name
        names.add(name)
    require(labels, "labelmap contains no classes")
    return labels


def integer(value, context, minimum=None):
    require(type(value) is int, f"{context} must be an integer")
    if minimum is not None:
        require(value >= minimum, f"{context} must be at least {minimum}")
    return value


def number(value, context):
    require(
        type(value) in (int, float) and math.isfinite(value),
        f"{context} must be a finite number",
    )
    return float(value)


def model_class(value, labels, context):
    numeric = number(value, context)
    require(numeric.is_integer(), f"{context} must be an integer")
    class_id = int(numeric)
    require(class_id in labels, f"{context} names unknown model class {class_id}")
    return class_id


def raw_box(value, context):
    require(isinstance(value, list) and len(value) == 4, f"{context} must have four coordinates")
    return tuple(number(item, f"{context}[{index}]") for index, item in enumerate(value))


def clipped_box(box):
    return tuple(max(0.0, min(1.0, coordinate)) for coordinate in box)


def positive_box(box):
    ymin, xmin, ymax, xmax = box
    return ymin < ymax and xmin < xmax


def iou(first, second):
    """IoU of two normalized, clipped, positive-area xyxy boxes."""
    ymin = max(first[0], second[0])
    xmin = max(first[1], second[1])
    ymax = min(first[2], second[2])
    xmax = min(first[3], second[3])
    intersection = max(0.0, ymax - ymin) * max(0.0, xmax - xmin)
    if not intersection:
        return 0.0
    first_area = (first[2] - first[0]) * (first[3] - first[1])
    second_area = (second[2] - second[0]) * (second[3] - second[1])
    union = first_area + second_area - intersection
    require(union > 0.0, "IoU union must be positive")
    return intersection / union


def parse_annotations(document, labels):
    require(isinstance(document, dict), "annotations must be a JSON object")
    frames = document.get("annotations")
    require(isinstance(frames, list) and frames, "annotations.annotations must be a nonempty list")
    if "frames" in document:
        require(
            integer(document["frames"], "annotations.frames", 0) == len(frames),
            "annotations.frames does not match the annotation list",
        )

    ground_truth = []
    frame_indices = []
    seen_frames = set()
    for frame_position, frame in enumerate(frames):
        require(isinstance(frame, dict), f"annotation frame {frame_position} must be an object")
        frame_index = integer(frame.get("frame"), f"annotation frame {frame_position}.frame", 0)
        require(frame_index not in seen_frames, f"duplicate annotation frame {frame_index}")
        seen_frames.add(frame_index)
        frame_indices.append(frame_index)
        objects = frame.get("objects")
        require(isinstance(objects, list), f"annotation frame {frame_index}.objects must be a list")
        seen_objects = set()
        for object_position, item in enumerate(objects):
            context = f"annotation frame {frame_index} object {object_position}"
            require(isinstance(item, dict), f"{context} must be an object")
            object_id = integer(item.get("id"), f"{context}.id", 0)
            require(object_id not in seen_objects, f"duplicate object ID {object_id} in frame {frame_index}")
            seen_objects.add(object_id)
            class_id = model_class(item.get("class"), labels, f"{context}.class")
            require(
                item.get("class_name") == labels[class_id],
                f"{context}.class_name does not match labelmap class {class_id}",
            )
            require(
                integer(item.get("category_id"), f"{context}.category_id", 0) == class_id + 1,
                f"{context}.category_id must be model class + 1 in this fixture",
            )
            box = raw_box(item.get("box"), f"{context}.box")
            require(
                all(0.0 <= coordinate <= 1.0 for coordinate in box) and positive_box(box),
                f"{context}.box must be normalized and have positive area",
            )
            ground_truth.append(
                {
                    "frame": frame_index,
                    "id": object_id,
                    "class_id": class_id,
                    "box": box,
                }
            )

    class_ids = sorted({item["class_id"] for item in ground_truth})
    if "class_count" in document:
        require(
            integer(document["class_count"], "annotations.class_count", 0) == len(class_ids),
            "annotations.class_count does not match the objects",
        )
    return {
        "frames": sorted(frame_indices),
        "ground_truth": ground_truth,
        "class_ids": class_ids,
    }


def auxiliary_key(detection_key, suffix):
    if detection_key.endswith("_detections"):
        return detection_key[: -len("_detections")] + suffix
    return detection_key + suffix


def valid_sha256(value):
    return isinstance(value, str) and len(value) == 64 and all(
        character in "0123456789abcdef" for character in value
    )


def verify_packed_hash(rows, expected, context):
    require(valid_sha256(expected), f"{context} must be a lowercase sha256")
    packed = bytearray()
    for row_index, row in enumerate(rows):
        require(
            isinstance(row, list) and len(row) == 6,
            f"{context}: packed row {row_index} must have six values",
        )
        values = [number(value, f"{context}: packed row {row_index}") for value in row]
        try:
            packed.extend(struct.pack("<6f", *values))
        except (OverflowError, struct.error) as error:
            raise ValueError(f"{context}: packed row {row_index} is not float32: {error}") from error
    actual = hashlib.sha256(packed).hexdigest()
    require(actual == expected, f"{context} does not match the detection rows (got {actual})")


def parse_manifest(document, detection_key, labels, expected_frames):
    require(isinstance(document, dict), "manifest must be a JSON object")
    require(document.get("schema_version") == 1, "manifest schema_version must be 1")
    metadata = document.get("detections", {})
    require(isinstance(metadata, dict), "manifest.detections must be an object when present")
    if "layout" in metadata:
        require(metadata["layout"] == DETECTION_LAYOUT, f"manifest detection layout must be {DETECTION_LAYOUT}")
    if "dtype" in metadata:
        require(metadata["dtype"] == "float32", "manifest detection dtype must be float32")
    if "shape" in metadata:
        shape = metadata["shape"]
        require(
            isinstance(shape, list) and len(shape) == 2 and shape[1] == 6,
            "manifest detection shape must be [rows, 6]",
        )

    frames = document.get("frames")
    require(isinstance(frames, list), "manifest.frames must be a list")
    by_index = {}
    for frame_position, frame in enumerate(frames):
        require(isinstance(frame, dict), f"manifest frame {frame_position} must be an object")
        frame_index = integer(frame.get("index"), f"manifest frame {frame_position}.index", 0)
        require(frame_index not in by_index, f"duplicate manifest frame {frame_index}")
        by_index[frame_index] = frame
    require(
        sorted(by_index) == expected_frames,
        "manifest frame indices do not exactly match annotation frames",
    )

    detections = []
    input_hashes = {}
    active_detections = 0
    padding_rows = 0
    invalid_boxes = 0
    packed_hashes_verified = 0
    count_key = auxiliary_key(detection_key, "_count")
    hash_key = auxiliary_key(detection_key, "_sha256")
    for frame_index in expected_frames:
        frame = by_index[frame_index]
        rows = frame.get(detection_key)
        require(
            isinstance(rows, list),
            f"manifest frame {frame_index} is missing list {detection_key}",
        )
        if count_key in frame:
            count = integer(frame[count_key], f"manifest frame {frame_index}.{count_key}", 0)
        elif detection_key == "detections" and "count" in frame:
            count = integer(frame["count"], f"manifest frame {frame_index}.count", 0)
        else:
            count = len(rows)
        require(
            count <= len(rows),
            f"manifest frame {frame_index} count {count} exceeds {len(rows)} rows",
        )
        active_detections += count
        padding_rows += len(rows) - count

        if hash_key in frame:
            verify_packed_hash(
                rows,
                frame[hash_key],
                f"manifest frame {frame_index}.{hash_key}",
            )
            packed_hashes_verified += 1

        input_hash = frame.get("input_sha256")
        if input_hash is not None:
            require(
                valid_sha256(input_hash),
                f"manifest frame {frame_index}.input_sha256 must be a lowercase sha256",
            )
        input_hashes[frame_index] = input_hash

        # Rows after count are padding: their values are not metric inputs.
        for row_index, row in enumerate(rows[:count]):
            context = f"manifest frame {frame_index} detection {row_index}"
            require(isinstance(row, list) and len(row) == 6, f"{context} must have six values")
            coordinates = raw_box(row[:4], f"{context}.box")
            class_id = model_class(row[4], labels, f"{context}.class_id")
            score = number(row[5], f"{context}.score")
            require(0.0 <= score <= 1.0, f"{context}.score must be in [0, 1]")
            box = clipped_box(coordinates)
            valid = positive_box(box)
            if not valid:
                invalid_boxes += 1
            detections.append(
                {
                    "frame": frame_index,
                    "row": row_index,
                    "class_id": class_id,
                    "score": score,
                    "raw_box": coordinates,
                    "box": box if valid else None,
                }
            )

    return {
        "detections": detections,
        "input_hashes": input_hashes,
        "assets": document.get("assets", {}),
        "backend": document.get("backend"),
        "threads": document.get("threads"),
        "active_detections": active_detections,
        "padding_rows": padding_rows,
        "invalid_boxes": invalid_boxes,
        "packed_hashes_verified": packed_hashes_verified,
    }


def validate_declared_assets(manifest, annotation_hash, label_hash):
    assets = manifest["assets"]
    require(isinstance(assets, dict), "manifest.assets must be an object")
    verified = []
    for name, actual in (("annotations", annotation_hash), ("labels", label_hash)):
        if name not in assets:
            continue
        declared = assets[name]
        require(isinstance(declared, dict), f"manifest.assets.{name} must be an object")
        require(valid_sha256(declared.get("sha256")), f"manifest.assets.{name}.sha256 is invalid")
        require(
            declared["sha256"] == actual,
            f"manifest.assets.{name}.sha256 does not match the supplied frozen file",
        )
        verified.append(name)
    return verified


def interpolated_ap(tp_flags, fp_flags, ground_truth_count):
    if not ground_truth_count:
        return None
    if not tp_flags:
        return 0.0
    recalls = []
    precisions = []
    true_positives = 0
    false_positives = 0
    for true_positive, false_positive in zip(tp_flags, fp_flags):
        true_positives += true_positive
        false_positives += false_positive
        recalls.append(true_positives / ground_truth_count)
        precisions.append(true_positives / (true_positives + false_positives))

    envelope = precisions[:]
    for index in range(len(envelope) - 2, -1, -1):
        envelope[index] = max(envelope[index], envelope[index + 1])
    total = 0.0
    for recall_point in RECALL_POINTS:
        index = bisect.bisect_left(recalls, recall_point)
        if index < len(envelope):
            total += envelope[index]
    return total / len(RECALL_POINTS)


def evaluate(annotations, manifest, labels):
    class_ids = annotations["class_ids"]
    ground_truth = annotations["ground_truth"]
    detections = manifest["detections"]
    per_class = []

    for class_id in class_ids:
        class_ground_truth = [item for item in ground_truth if item["class_id"] == class_id]
        class_detections = [item for item in detections if item["class_id"] == class_id]
        gt_by_frame = {}
        for item in class_ground_truth:
            gt_by_frame.setdefault(item["frame"], []).append(item)
        matched = set()
        tp_flags = []
        fp_flags = []
        class_invalid_boxes = 0

        # Canonical content tie-breaks make quantized equal scores reproducible
        # even if a producer permutes otherwise identical manifest rows.
        ordered = sorted(
            class_detections,
            key=lambda item: (
                -item["score"],
                item["frame"],
                item["raw_box"],
                item["row"],
            ),
        )
        for detection in ordered:
            best = None
            if detection["box"] is not None:
                for target in gt_by_frame.get(detection["frame"], []):
                    target_key = (target["frame"], target["id"])
                    if target_key in matched:
                        continue
                    overlap = iou(detection["box"], target["box"])
                    if overlap < IOU_THRESHOLD:
                        continue
                    candidate = (-overlap, target["id"], target_key)
                    if best is None or candidate < best:
                        best = candidate
            if best is None:
                tp_flags.append(0)
                fp_flags.append(1)
                if detection["box"] is None:
                    class_invalid_boxes += 1
            else:
                matched.add(best[2])
                tp_flags.append(1)
                fp_flags.append(0)

        true_positives = sum(tp_flags)
        false_positives = sum(fp_flags)
        target_count = len(class_ground_truth)
        per_class.append(
            {
                "class_id": class_id,
                "category_id": class_id + 1,
                "class_name": labels[class_id],
                "ground_truth": target_count,
                "detections": len(class_detections),
                "true_positives": true_positives,
                "false_positives": false_positives,
                "false_negatives": target_count - true_positives,
                "invalid_boxes": class_invalid_boxes,
                "precision50": (
                    true_positives / (true_positives + false_positives)
                    if true_positives + false_positives
                    else None
                ),
                "recall50": true_positives / target_count,
                "ap50": interpolated_ap(tp_flags, fp_flags, target_count),
            }
        )

    target_count = sum(item["ground_truth"] for item in per_class)
    true_positives = sum(item["true_positives"] for item in per_class)
    false_positives = sum(item["false_positives"] for item in per_class)
    evaluated_detections = sum(item["detections"] for item in per_class)
    evaluated_class_ids = set(class_ids)
    detection_only = []
    for class_id in sorted(set(labels) - evaluated_class_ids):
        count = sum(item["class_id"] == class_id for item in detections)
        if count:
            detection_only.append(
                {
                    "class_id": class_id,
                    "category_id": class_id + 1,
                    "class_name": labels[class_id],
                    "detections": count,
                }
            )

    return {
        "summary": {
            "frames": len(annotations["frames"]),
            "classes_with_ground_truth": len(class_ids),
            "classes_recalled": sum(item["recall50"] > 0.0 for item in per_class),
            "ground_truth": target_count,
            "active_detections": manifest["active_detections"],
            "evaluated_class_detections": evaluated_detections,
            "detection_only_class_detections": manifest["active_detections"] - evaluated_detections,
            "padding_rows_ignored": manifest["padding_rows"],
            "invalid_boxes": manifest["invalid_boxes"],
            "packed_hashes_verified": manifest["packed_hashes_verified"],
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": target_count - true_positives,
            "micro_precision50": (
                true_positives / (true_positives + false_positives)
                if true_positives + false_positives
                else None
            ),
            "map50": (
                sum(item["ap50"] for item in per_class) / len(per_class)
                if per_class
                else None
            ),
            "recall50": true_positives / target_count if target_count else None,
        },
        "per_class": per_class,
        "detection_only_classes": detection_only,
    }


def check_candidate_inputs(reference, candidate):
    require(
        reference["assets"].get("video", {}).get("sha256")
        == candidate["assets"].get("video", {}).get("sha256")
        or not reference["assets"].get("video", {}).get("sha256")
        or not candidate["assets"].get("video", {}).get("sha256"),
        "candidate and reference declare different video hashes",
    )
    for frame_index in sorted(reference["input_hashes"]):
        reference_hash = reference["input_hashes"][frame_index]
        candidate_hash = candidate["input_hashes"][frame_index]
        require(
            reference_hash is not None and candidate_hash is not None,
            f"candidate comparison requires input_sha256 on frame {frame_index}",
        )
        require(
            reference_hash == candidate_hash,
            f"candidate/reference input_sha256 mismatch on frame {frame_index}",
        )


def compare(reference, candidate):
    reference_summary = reference["summary"]
    candidate_summary = candidate["summary"]
    map_delta = None
    recall_delta = None
    map_pass = None
    recall_pass = None
    if reference_summary["map50"] is not None and candidate_summary["map50"] is not None:
        map_delta = candidate_summary["map50"] - reference_summary["map50"]
        map_pass = map_delta >= -MAP_GATE
    if reference_summary["recall50"] is not None and candidate_summary["recall50"] is not None:
        recall_delta = candidate_summary["recall50"] - reference_summary["recall50"]
        recall_pass = recall_delta >= -RECALL_GATE

    candidate_classes = {item["class_id"]: item for item in candidate["per_class"]}
    per_class = []
    for reference_class in reference["per_class"]:
        class_id = reference_class["class_id"]
        candidate_class = candidate_classes[class_id]
        per_class.append(
            {
                "class_id": class_id,
                "class_name": reference_class["class_name"],
                "ap50_delta": candidate_class["ap50"] - reference_class["ap50"],
                "recall50_delta": candidate_class["recall50"] - reference_class["recall50"],
                "true_positive_delta": (
                    candidate_class["true_positives"] - reference_class["true_positives"]
                ),
                "false_positive_delta": (
                    candidate_class["false_positives"] - reference_class["false_positives"]
                ),
            }
        )
    return {
        "map50_delta": map_delta,
        "recall50_delta": recall_delta,
        "true_positive_delta": (
            candidate_summary["true_positives"] - reference_summary["true_positives"]
        ),
        "false_positive_delta": (
            candidate_summary["false_positives"] - reference_summary["false_positives"]
        ),
        "accuracy_gates": {
            "map50_max_absolute_drop": MAP_GATE,
            "recall50_max_absolute_drop": RECALL_GATE,
            "map50_pass": map_pass,
            "recall50_pass": recall_pass,
            "pass": (
                map_pass and recall_pass
                if map_pass is not None and recall_pass is not None
                else None
            ),
        },
        "per_class": per_class,
    }


def manifest_report(descriptor, detection_key, parsed, metrics, asset_checks):
    return {
        "manifest": descriptor,
        "backend": parsed["backend"],
        "threads": parsed["threads"],
        "detections_key": detection_key,
        "declared_assets": parsed["assets"],
        "frozen_asset_hashes_verified": asset_checks,
        "metrics": metrics,
    }


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", default="out/bench/coco20.json")
    parser.add_argument("--labels", default="out/bench/labelmap.txt")
    parser.add_argument("--reference", default="out/bench/raw-post20-full300.json")
    parser.add_argument("--reference-key", default="detect20_detections")
    parser.add_argument("--candidate", help="optional candidate schema-v1 manifest")
    parser.add_argument("--candidate-key", default="raw_post20_detections")
    parser.add_argument("--output", help="write the full JSON report here")
    parser.add_argument("--enforce-accuracy-gates", action="store_true")
    args = parser.parse_args()
    if args.enforce_accuracy_gates and not args.candidate:
        parser.error("--enforce-accuracy-gates requires --candidate")
    return args


def main():
    args = parse_args()
    annotation_path = Path(args.annotations)
    label_path = Path(args.labels)
    reference_path = Path(args.reference)
    annotation_descriptor = file_descriptor(annotation_path)
    label_descriptor = file_descriptor(label_path)
    reference_descriptor = file_descriptor(reference_path)
    labels = parse_labelmap(label_path.read_text(encoding="utf-8"))
    annotations = parse_annotations(load_json(annotation_path), labels)

    reference_document = load_json(reference_path)
    reference = parse_manifest(
        reference_document,
        args.reference_key,
        labels,
        annotations["frames"],
    )
    reference_asset_checks = validate_declared_assets(
        reference,
        annotation_descriptor["sha256"],
        label_descriptor["sha256"],
    )
    reference_metrics = evaluate(annotations, reference, labels)
    report = {
        "schema_version": 1,
        "report_type": "offline-detection-accuracy",
        "evaluator": file_descriptor(Path(__file__).resolve()),
        "inputs": {
            "annotations": annotation_descriptor,
            "labels": label_descriptor,
        },
        "metric": {
            "name": "mAP50/recall50",
            "iou_threshold": IOU_THRESHOLD,
            "ap": "per-class COCO-style 101-point interpolated AP; macro mean over annotated classes",
            "recall": "one-to-one matched true positives / ground-truth objects over all active detections",
            "recall_points": list(RECALL_POINTS),
            "score_threshold": None,
            "box_layout": DETECTION_LAYOUT[:4],
            "detection_layout": DETECTION_LAYOUT,
            "boxes": "normalized xyxy; predictions clipped to [0,1]; degenerate predictions are false positives",
            "matching": "per frame and class, descending score, highest-IoU unmatched ground truth, one ground truth per detection",
            "scope": "single-IoU fixture metric, not COCO mAP@[0.50:0.95] and not an inference result",
        },
        "reference": manifest_report(
            reference_descriptor,
            args.reference_key,
            reference,
            reference_metrics,
            reference_asset_checks,
        ),
    }

    candidate_metrics = None
    if args.candidate:
        candidate_path = Path(args.candidate)
        candidate_descriptor = file_descriptor(candidate_path)
        candidate_document = load_json(candidate_path)
        candidate = parse_manifest(
            candidate_document,
            args.candidate_key,
            labels,
            annotations["frames"],
        )
        candidate_asset_checks = validate_declared_assets(
            candidate,
            annotation_descriptor["sha256"],
            label_descriptor["sha256"],
        )
        check_candidate_inputs(reference, candidate)
        candidate_metrics = evaluate(annotations, candidate, labels)
        report["candidate"] = manifest_report(
            candidate_descriptor,
            args.candidate_key,
            candidate,
            candidate_metrics,
            candidate_asset_checks,
        )
        report["comparison"] = compare(reference_metrics, candidate_metrics)

    encoded = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode("utf-8")
    report_hash = hashlib.sha256(encoded).hexdigest()
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(encoded)

    stdout = {
        "reference": reference_metrics["summary"],
        "output": args.output,
        "report_sha256": report_hash,
    }
    if candidate_metrics is not None:
        stdout["candidate"] = candidate_metrics["summary"]
        stdout["comparison"] = report["comparison"]["accuracy_gates"]
    print(json.dumps(stdout, sort_keys=True))
    if (
        args.enforce_accuracy_gates
        and report["comparison"]["accuracy_gates"]["pass"] is not True
    ):
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
