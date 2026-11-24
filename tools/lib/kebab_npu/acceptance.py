# SPDX-License-Identifier: MIT
"""Offline scene accuracy and fail-closed application acceptance evaluation."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from .firmware import inspect_firmware, validate_manifest as validate_firmware_manifest
from .manifest import ManifestError, load_json, validate_stack, verify_record


class AcceptanceError(ValueError):
    """Scene, prediction, or application evidence is missing or inconsistent."""


@dataclass
class SceneCorpus:
    path: Path
    root: Path
    manifest: dict
    ground_truth: dict[str, list[dict]]

    @property
    def scene_ids(self) -> set[str]:
        return set(self.ground_truth)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hex64(value, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise AcceptanceError(f"{label} is not a SHA-256")
    return value


def _number(value, label: str, *, positive=False) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise AcceptanceError(f"{label} is not finite")
    if positive and value <= 0:
        raise AcceptanceError(f"{label} must be positive")
    return float(value)


def _record(root: Path, value, label: str) -> Path:
    try:
        return verify_record(root, value)
    except ManifestError as error:
        raise AcceptanceError(f"{label}: {error}") from error


def canonical_document_sha256(path: Path, excluded_field: str) -> str:
    """Hash a document without its approval artifact record, avoiding a hash cycle."""
    document = load_json(path)
    if not isinstance(document, dict):
        raise AcceptanceError("approval target must be a JSON object")
    document = dict(document)
    document.pop(excluded_field, None)
    encoded = json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def _approval(root: Path, record, target_sha256: str, label: str) -> None:
    if record is None:
        raise AcceptanceError(f"{label} lacks a hash-bound owner review")
    path = _record(root, record, f"{label} owner approval")
    approval = load_json(path)
    if (not isinstance(approval, dict) or approval.get("schema") != 1
            or approval.get("kind") != "owner-approval"
            or approval.get("approved") is not True or approval.get("reviewer") != "owner"
            or approval.get("target_sha256") != target_sha256
            or not isinstance(approval.get("reviewed_at"), str) or not approval["reviewed_at"]
            or not isinstance(approval.get("attestation"), str)
            or len(approval["attestation"].strip()) < 20):
        raise AcceptanceError(f"{label} lacks a hash-bound owner review")


def _box(value, shape: list[int], classes: list[str], label: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 4:
        raise AcceptanceError(f"{label} is not xyxy")
    box = [_number(item, label) for item in value]
    height, width = shape
    if not 0 <= box[0] < box[2] <= width or not 0 <= box[1] < box[3] <= height:
        raise AcceptanceError(f"{label} is outside the original image or empty")
    return box


def _class_id(value, classes: list[str]) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < len(classes):
        raise AcceptanceError("detection has an invalid class_id")
    return value


def _detections(values, shape: list[int], classes: list[str], *, ground_truth=False) -> list[dict]:
    if not isinstance(values, list) or len(values) > 512:
        raise AcceptanceError("detections/ground-truth boxes must be a list of at most 512 entries")
    result = []
    for item in values:
        if not isinstance(item, dict):
            raise AcceptanceError("detection is not an object")
        detection = {
            "xyxy": _box(item.get("xyxy"), shape, classes, "detection box"),
            "class_id": _class_id(item.get("class_id"), classes),
        }
        if not ground_truth:
            detection["score"] = _number(item.get("score"), "detection score")
            if not 0 <= detection["score"] <= 1:
                raise AcceptanceError("detection score is outside [0, 1]")
        result.append(detection)
    return result


def _native_metadata(scene: dict, input_path: Path, classes: list[str]) -> None:
    native = scene.get("native")
    if not isinstance(native, dict) or native.get("layout") != "NHWC":
        raise AcceptanceError("scene native input must declare NHWC")
    if native.get("dtype") not in {"float32", "uint8"}:
        raise AcceptanceError("scene native input dtype is unsupported")
    shape = native.get("shape")
    if (not isinstance(shape, list) or not shape
            or any(not isinstance(value, int) or isinstance(value, bool) or value <= 0
                   for value in shape)):
        raise AcceptanceError("scene native input shape is invalid")
    if native["dtype"] == "uint8":
        quantization = native.get("quantization")
        if not isinstance(quantization, dict):
            raise AcceptanceError("quantized scene input lacks quantization metadata")
        _number(quantization.get("scale"), "input quantization scale", positive=True)
        offset = quantization.get("offset")
        if not isinstance(offset, int) or isinstance(offset, bool) or not -255 <= offset <= 255:
            raise AcceptanceError("input quantization offset is invalid")
    expected = math.prod(shape) * (4 if native["dtype"] == "float32" else 1)
    record = scene["native_input"]
    if record["bytes"] != expected:
        raise AcceptanceError("native input size does not match its dtype and shape")


def validate_scene_dataset(path: Path, *, allow_synthetic=False) -> SceneCorpus:
    """Validate a curated scene corpus, not a repeated-tensor regression set."""
    manifest = load_json(path)
    if (not isinstance(manifest, dict) or manifest.get("schema") != 1
            or manifest.get("kind") != "application-scenes"
            or manifest.get("device") != "kebab"):
        raise AcceptanceError("not a schema-1 kebab application-scene corpus")
    synthetic = manifest.get("synthetic")
    if not isinstance(synthetic, bool) or (synthetic and not allow_synthetic):
        raise AcceptanceError("production acceptance requires a non-synthetic curated corpus")
    if manifest.get("curator_reviewed") is not True or not manifest.get("representativeness_note"):
        raise AcceptanceError("scene uniqueness/representativeness lacks curator review")
    classes = manifest.get("classes")
    if (not isinstance(classes, list) or not classes
            or any(not isinstance(name, str) or not name for name in classes)
            or len(set(classes)) != len(classes)):
        raise AcceptanceError("application classes are missing or duplicated")
    _hex64(manifest.get("preprocessing_sha256"), "preprocessing hash")
    _hex64(manifest.get("decode_sha256"), "decode/NMS configuration hash")
    scenes = manifest.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < 300:
        count = len(scenes) if isinstance(scenes, list) else 0
        raise AcceptanceError(f"application acceptance needs at least 300 scenes, got {count}")
    root = path.resolve().parent
    if not synthetic:
        _approval(root, manifest.get("curator_approval"),
                  canonical_document_sha256(path, "curator_approval"), "scene corpus")
    ground_truth = {}
    source_hashes = set()
    for scene in scenes:
        if not isinstance(scene, dict) or not isinstance(scene.get("scene_id"), str):
            raise AcceptanceError("scene has no stable scene_id")
        scene_id = scene["scene_id"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", scene_id) or scene_id in ground_truth:
            raise AcceptanceError(f"duplicate or invalid scene_id {scene_id!r}")
        if scene.get("augmentation") != "original":
            raise AcceptanceError(f"{scene_id} is not an original captured scene")
        source = _record(root, scene.get("source"), f"{scene_id} source")
        source_hash = scene["source"]["sha256"]
        if source_hash in source_hashes:
            raise AcceptanceError(f"{scene_id} repeats a source image")
        source_hashes.add(source_hash)
        shape = scene.get("original_shape")
        if (not isinstance(shape, list) or len(shape) != 2
                or any(not isinstance(value, int) or isinstance(value, bool) or value <= 0
                       for value in shape)):
            raise AcceptanceError(f"{scene_id} has invalid original dimensions")
        conditions = scene.get("conditions")
        if (not isinstance(conditions, dict)
                or not isinstance(conditions.get("lighting"), str) or not conditions["lighting"]
                or not isinstance(conditions.get("motion"), str) or not conditions["motion"]):
            raise AcceptanceError(f"{scene_id} lacks lighting/motion condition labels")
        if scene.get("preprocessing_sha256") != manifest["preprocessing_sha256"]:
            raise AcceptanceError(f"{scene_id} uses a different preprocessing configuration")
        input_path = _record(root, scene.get("native_input"), f"{scene_id} native input")
        _native_metadata(scene, input_path, classes)
        annotation_path = _record(root, scene.get("annotation"), f"{scene_id} annotation")
        annotation = load_json(annotation_path)
        if annotation.get("schema") != 1 or annotation.get("scene_id") != scene_id:
            raise AcceptanceError(f"{scene_id} annotation is not bound to its scene")
        ground_truth[scene_id] = _detections(
            annotation.get("boxes"), shape, classes, ground_truth=True)
    calibration_ids = manifest.get("calibration_scene_ids")
    calibration_hashes = manifest.get("calibration_source_sha256")
    if (not isinstance(calibration_ids, list) or not isinstance(calibration_hashes, list)
            or any(not isinstance(value, str) for value in calibration_ids)
            or any(not isinstance(value, str) for value in calibration_hashes)):
        raise AcceptanceError("calibration scene/source separation is undeclared")
    if not synthetic and (len(calibration_ids) < 16 or len(calibration_hashes) < 16
                          or len(calibration_ids) != len(calibration_hashes)
                          or len(set(calibration_ids)) != len(calibration_ids)
                          or len(set(calibration_hashes)) != len(calibration_hashes)):
        raise AcceptanceError("production acceptance requires at least 16 unique paired calibration scenes")
    for value in calibration_hashes:
        _hex64(value, "calibration source hash")
    if ground_truth.keys() & set(calibration_ids) or source_hashes & set(calibration_hashes):
        raise AcceptanceError("application and calibration source scenes overlap")
    return SceneCorpus(path=path.resolve(), root=root, manifest=manifest, ground_truth=ground_truth)


def native_set_sha256(manifest: dict) -> str:
    records = [[scene["scene_id"], scene["native_input"]["sha256"]]
               for scene in sorted(manifest["scenes"], key=lambda scene: scene["scene_id"])]
    encoded = json.dumps(records, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _integration_evidence(root: Path, evidence: dict) -> dict:
    integration = evidence.get("integration")
    if not isinstance(integration, dict):
        raise AcceptanceError("backend evidence lacks integration records")
    for key in ("real_camera_application", "thermal_verified", "recovery_verified"):
        if integration.get(key) is not True:
            raise AcceptanceError(f"backend integration evidence lacks {key}")
    _record(root, integration.get("camera_log"), "real camera application log")
    camera = integration.get("camera")
    if (not isinstance(camera, dict) or camera.get("application") != "camera-realview"
            or camera.get("kernel_health_clean") is not True):
        raise AcceptanceError("camera evidence does not record real integration and kernel health")
    thermal_path = _record(root, integration.get("thermal_report"), "thermal report")
    thermal = load_json(thermal_path)
    if not isinstance(thermal, dict):
        raise AcceptanceError("thermal report is not an object")
    soak_seconds = _number(thermal.get("soak_seconds"), "thermal soak duration", positive=True)
    samples = thermal.get("temperature_samples")
    if (soak_seconds < 1800
            or thermal.get("stable") is not True
            or thermal.get("battery_thermal_current_reported") is not True
            or thermal.get("rail_currents_recorded") is not True
            or thermal.get("kernel_health_clean") is not True
            or not isinstance(samples, list) or len(samples) < 2):
        raise AcceptanceError("thermal evidence lacks a stable 30-minute instrumented soak")
    previous = -1
    for sample in samples:
        if not isinstance(sample, dict):
            raise AcceptanceError("invalid thermal sample")
        seconds = _number(sample.get("seconds"), "thermal sample time")
        _number(sample.get("temperature_c"), "thermal sample temperature")
        if seconds <= previous:
            raise AcceptanceError("thermal sample times are not strictly increasing")
        previous = seconds
    if previous < soak_seconds:
        raise AcceptanceError("thermal samples do not cover the declared soak")
    recovery_path = _record(root, integration.get("recovery_report"), "recovery report")
    recovery = load_json(recovery_path)
    if (not isinstance(recovery, dict)
            or recovery.get("recovery") not in {"reboot-only-verified", "ordered-reload-verified"}
            or not isinstance(recovery.get("cold_starts"), int)
            or isinstance(recovery["cold_starts"], bool) or recovery["cold_starts"] < 2
            or recovery.get("kernel_health_clean") is not True):
        raise AcceptanceError("recovery evidence lacks repeated cold starts and clean health")
    return integration


def _prediction_digest(predictions: dict, scene_ids: set[str], backend: str) -> str:
    records = []
    for scene_id in sorted(scene_ids):
        detections = [{
            "xyxy": [float(value) for value in detection["xyxy"]],
            "class_id": detection["class_id"],
            "score": float(detection["score"]),
        } for detection in predictions[(scene_id, backend)]]
        records.append({"scene_id": scene_id, "detections": detections})
    return hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _backend_evidence(corpus: SceneCorpus, result: dict, result_path: Path,
                      backend: str, predictions: dict) -> dict:
    records = result.get("evidence")
    if not isinstance(records, dict) or backend not in records:
        raise AcceptanceError(f"production result lacks {backend} evidence manifest")
    path = _record(result_path.parent, records[backend], f"{backend} evidence")
    evidence = load_json(path)
    if (not isinstance(evidence, dict) or evidence.get("schema") != 1
            or evidence.get("kind") != "application-evidence"
            or evidence.get("device") != "kebab" or evidence.get("synthetic") is not False
            or evidence.get("backend_role") != backend):
        raise AcceptanceError(f"{backend} evidence has the wrong schema or role")
    _approval(path.parent, evidence.get("owner_approval"),
              canonical_document_sha256(path, "owner_approval"), f"{backend} evidence")
    collection = evidence.get("collection")
    backend_identity = result["backends"][backend]
    if (not isinstance(collection, dict)
            or not isinstance(collection.get("command"), list) or not collection["command"]
            or not all(isinstance(value, str) and value for value in collection["command"])):
        raise AcceptanceError(f"{backend} evidence lacks its exact collection command")
    expected = {
        "stack_sha256": result["stack_sha256"],
        "firmware_sha256": result["firmware_sha256"],
        "model_sha256": backend_identity["model_sha256"],
        "context_sha256": backend_identity["context_sha256"],
        "backend_sha256": backend_identity["backend_sha256"],
        "native_input_sha256": backend_identity["native_input_sha256"],
    }
    for key, value in expected.items():
        if collection.get(key) != value:
            raise AcceptanceError(f"{backend} evidence collection has the wrong {key}")
    if evidence.get("predictions_sha256") != _prediction_digest(
            predictions, corpus.scene_ids, backend):
        raise AcceptanceError(f"{backend} evidence does not bind the evaluated normalized predictions")
    raw_predictions = evidence.get("raw_predictions")
    if not isinstance(raw_predictions, dict) or set(raw_predictions) != corpus.scene_ids:
        raise AcceptanceError(f"{backend} evidence must bind raw outputs for every scene")
    for scene_id, artifacts in raw_predictions.items():
        if not isinstance(artifacts, list) or not artifacts:
            raise AcceptanceError(f"{backend}/{scene_id} has no raw output artifacts")
        for artifact in artifacts:
            _record(path.parent, artifact, f"{backend}/{scene_id} raw output")
    timing = evidence.get("timing")
    if not isinstance(timing, dict) or timing.get("kind") != "application_end_to_end":
        raise AcceptanceError(f"{backend} evidence lacks end-to-end timing")
    _record(path.parent, timing.get("raw_log"), f"{backend} timing raw log")
    energy = evidence.get("energy")
    if not isinstance(energy, dict):
        raise AcceptanceError(f"{backend} evidence lacks energy records")
    _record(path.parent, energy.get("raw_report"), f"{backend} energy raw report")
    evidence["integration"] = _integration_evidence(path.parent, evidence)
    return evidence


def validate_predictions(corpus: SceneCorpus, path: Path, *, allow_synthetic=False) -> dict:
    result = load_json(path)
    if (not isinstance(result, dict) or result.get("schema") != 1
            or result.get("kind") != "application-results"
            or result.get("device") != "kebab"):
        raise AcceptanceError("not a schema-1 kebab application result")
    synthetic = result.get("synthetic")
    if not isinstance(synthetic, bool) or (synthetic and not allow_synthetic):
        raise AcceptanceError("production acceptance rejects synthetic predictions")
    if "accuracy_budget" in result:
        raise AcceptanceError("accuracy budget must be external to candidate results")
    if not synthetic:
        if not isinstance(result.get("case"), str) or not re.fullmatch(
                r"[A-Za-z0-9_.-]+", result["case"]):
            raise AcceptanceError("production result lacks a safe model case")
        _hex64(result.get("stack_sha256"), "result stack hash")
        _hex64(result.get("firmware_sha256"), "result firmware hash")
        if any(key in result for key in ("timing", "energy", "integration")):
            raise AcceptanceError("production timing/energy/integration must use evidence manifests")
    if result.get("dataset_sha256") != _sha256(corpus.path):
        raise AcceptanceError("result is not bound to the selected scene corpus")
    for key in ("preprocessing_sha256", "decode_sha256"):
        if result.get(key) != corpus.manifest[key]:
            raise AcceptanceError(f"CPU/HTA comparison does not share {key}")
    backends = result.get("backends")
    allowed_backends = {"hta", "production_cpu", "same_model_cpu"}
    if (not isinstance(backends, dict) or not {"hta", "production_cpu"} <= set(backends)
            or not set(backends) <= allowed_backends):
        raise AcceptanceError("results require only HTA, production-CPU, and optional same-model-CPU roles")
    for name, backend in backends.items():
        if not isinstance(backend, dict):
            raise AcceptanceError(f"backend {name} is not an object")
        expected_role = name if name in {"hta", "production_cpu"} else "same_model_cpu"
        if name == "same_model_cpu":
            expected_role = name
        if backend.get("role") != expected_role:
            raise AcceptanceError(f"backend {name} has the wrong comparison role")
        for key in ("model_sha256", "context_sha256", "backend_sha256"):
            _hex64(backend.get(key), f"{name} {key}")
        if not synthetic:
            _hex64(backend.get("native_input_sha256"), f"{name} native input set")
        if name == "hta" and backend.get("allow_cpu_fallback") is not False:
            raise AcceptanceError("HTA results must explicitly prohibit CPU fallback")
        if name in {"hta", "same_model_cpu"}:
            if backend.get("native_input_sha256") != native_set_sha256(corpus.manifest):
                raise AcceptanceError(f"{name} did not use the corpus's exact native inputs")
    if "same_model_cpu" in backends:
        for key in ("model_sha256",):
            if backends["same_model_cpu"][key] != backends["hta"][key]:
                raise AcceptanceError("same-model CPU and HTA model hashes differ")
    records = result.get("predictions")
    if not isinstance(records, list):
        raise AcceptanceError("predictions must be a list")
    scene_by_id = {scene["scene_id"]: scene for scene in corpus.manifest["scenes"]}
    grouped = {}
    for record in records:
        if not isinstance(record, dict):
            raise AcceptanceError("prediction record is not an object")
        scene_id = record.get("scene_id")
        backend = record.get("backend")
        key = (scene_id, backend)
        if scene_id not in scene_by_id or backend not in backends or key in grouped:
            raise AcceptanceError(f"duplicate or unexpected prediction {key}")
        grouped[key] = _detections(record.get("detections"),
                                   scene_by_id[scene_id]["original_shape"],
                                   corpus.manifest["classes"])
    expected = {(scene_id, backend) for scene_id in corpus.scene_ids for backend in backends}
    if set(grouped) != expected:
        raise AcceptanceError("each scene must have exactly one result per compared backend")
    if not synthetic:
        result["_evidence"] = {
            backend: _backend_evidence(corpus, result, path, backend, grouped)
            for backend in backends
        }
    return {"manifest": result, "predictions": grouped, "path": path}


def iou(first: list[float], second: list[float]) -> float:
    width = max(0.0, min(first[2], second[2]) - max(first[0], second[0]))
    height = max(0.0, min(first[3], second[3]) - max(first[1], second[1]))
    intersection = width * height
    first_area = (first[2] - first[0]) * (first[3] - first[1])
    second_area = (second[2] - second[0]) * (second[3] - second[1])
    union = first_area + second_area - intersection
    return intersection / union if union > 0 else 0.0


def dequantize(values, quantization: dict) -> list[float]:
    scale = _number(quantization.get("scale"), "quantization scale", positive=True)
    offset = quantization.get("offset")
    if not isinstance(offset, int) or isinstance(offset, bool):
        raise AcceptanceError("quantization offset must be an integer")
    return [(value + offset) * scale for value in values]


def original_to_letterbox(box: list[float], scale: float, pad_x: float, pad_y: float) -> list[float]:
    _number(scale, "letterbox scale", positive=True)
    return [box[0] * scale + pad_x, box[1] * scale + pad_y,
            box[2] * scale + pad_x, box[3] * scale + pad_y]


def letterbox_to_original(box: list[float], scale: float, pad_x: float, pad_y: float) -> list[float]:
    _number(scale, "letterbox scale", positive=True)
    return [(box[0] - pad_x) / scale, (box[1] - pad_y) / scale,
            (box[2] - pad_x) / scale, (box[3] - pad_y) / scale]


def class_aware_nms(detections: list[dict], threshold=0.45) -> list[dict]:
    _number(threshold, "NMS threshold")
    if not 0 < threshold <= 1:
        raise AcceptanceError("NMS threshold must be in (0, 1]")
    output = []
    for class_id in sorted({item["class_id"] for item in detections}):
        candidates = sorted((item for item in detections if item["class_id"] == class_id),
                            key=lambda item: item["score"], reverse=True)
        while candidates:
            best = candidates.pop(0)
            output.append(best)
            candidates = [item for item in candidates if iou(best["xyxy"], item["xyxy"]) <= threshold]
    return sorted(output, key=lambda item: item["score"], reverse=True)


def average_precision(samples: list[tuple[float, bool]], ground_truth_count: int) -> float | None:
    """101-point interpolated AP; classes with no ground truth are excluded."""
    if ground_truth_count == 0:
        return None
    ordered = sorted(samples, key=lambda item: item[0], reverse=True)
    true_positives = 0
    false_positives = 0
    points = []
    index = 0
    while index < len(ordered):
        score = ordered[index][0]
        group = []
        while index < len(ordered) and ordered[index][0] == score:
            group.append(ordered[index][1])
            index += 1
        # Equal-score detections enter the curve as one group, so AP cannot
        # depend on their input order.
        true_positives += sum(int(is_true) for is_true in group)
        false_positives += sum(int(not is_true) for is_true in group)
        points.append((true_positives / ground_truth_count,
                       true_positives / (true_positives + false_positives)))
    total = 0.0
    for index in range(101):
        recall_level = index / 100
        precision = max((value for recall, value in points if recall >= recall_level), default=0.0)
        total += precision
    return total / 101


def _match_class(ground_truth: list[dict], predictions: list[dict], threshold: float):
    unmatched = set(range(len(ground_truth)))
    samples = []
    true_positives = 0
    scores = sorted({prediction["score"] for prediction in predictions}, reverse=True)
    for score in scores:
        group = [index for index, prediction in enumerate(predictions)
                 if prediction["score"] == score]
        group.sort(key=lambda index: predictions[index]["xyxy"])
        eligible = {}
        for prediction_index in group:
            candidates = []
            for truth_index in unmatched:
                overlap = iou(ground_truth[truth_index]["xyxy"],
                              predictions[prediction_index]["xyxy"])
                if overlap >= threshold:
                    candidates.append((truth_index, overlap))
            candidates.sort(key=lambda item: (-item[1], ground_truth[item[0]]["xyxy"]))
            eligible[prediction_index] = [item[0] for item in candidates]
        assignments = {}

        def assign(prediction_index, visited):
            for truth_index in eligible[prediction_index]:
                if truth_index in visited:
                    continue
                visited.add(truth_index)
                previous = assignments.get(truth_index)
                if previous is None or assign(previous, visited):
                    assignments[truth_index] = prediction_index
                    return True
            return False

        for prediction_index in group:
            assign(prediction_index, set())
        matched_predictions = set(assignments.values())
        unmatched.difference_update(assignments)
        true_positives += len(matched_predictions)
        samples.extend((score, index in matched_predictions) for index in group)
    false_positives = len(predictions) - true_positives
    return true_positives, false_positives, len(unmatched), samples


def evaluate_scene_set(corpus: SceneCorpus, predictions: dict, backend: str) -> dict:
    classes = corpus.manifest["classes"]
    per_class = {}
    map50_values = []
    map50_95_values = []
    for class_id, name in enumerate(classes):
        support = sum(item["class_id"] == class_id
                      for truth in corpus.ground_truth.values() for item in truth)
        tp50 = fp50 = fn50 = 0
        samples50 = []
        ap_values = []
        for index in range(10):
            threshold = (10 + index) / 20
            samples = []
            for scene_id in sorted(corpus.scene_ids):
                ground_truth = [item for item in corpus.ground_truth[scene_id]
                                if item["class_id"] == class_id]
                class_predictions = [item for item in predictions[(scene_id, backend)]
                                     if item["class_id"] == class_id]
                tp, fp, fn, scene_samples = _match_class(
                    ground_truth, class_predictions, threshold)
                samples.extend(scene_samples)
                if index == 0:
                    tp50 += tp
                    fp50 += fp
                    fn50 += fn
            if index == 0:
                samples50 = samples
            ap_values.append(average_precision(samples, support))
        precision50 = tp50 / (tp50 + fp50) if tp50 + fp50 else None
        recall50 = tp50 / support if support else None
        ap50 = average_precision(samples50, support)
        ap50_95 = (sum(value for value in ap_values if value is not None) / len(ap_values)
                   if support else None)
        per_class[name] = {
            "support": support,
            "true_positives50": tp50,
            "false_positives50": fp50,
            "false_negatives50": fn50,
            "precision50": precision50,
            "recall50": recall50,
            "ap50": ap50,
            "ap50_95": ap50_95,
        }
        if support:
            map50_values.append(ap50)
            map50_95_values.append(ap50_95)
    return {
        "backend": backend,
        "scene_count": len(corpus.scene_ids),
        "per_class": per_class,
        "map50": sum(map50_values) / len(map50_values) if map50_values else None,
        "map50_95": sum(map50_95_values) / len(map50_95_values) if map50_95_values else None,
        "empty_class_rule": "classes with no ground truth are excluded from mAP; P/R/AP are null",
        "ap_interpolation": "101-point maximum-precision envelope, IoU 0.50:0.05:0.95",
    }


def _percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(quantile * len(ordered)) - 1)]


def _timing(result: dict, corpus: SceneCorpus, backend: str) -> dict | None:
    if "_evidence" in result:
        timing = result["_evidence"][backend]["timing"]
    else:
        timings = result.get("timing")
        if not isinstance(timings, dict):
            return None
        timing = timings.get(backend)
    if not isinstance(timing, dict) or timing.get("kind") != "application_end_to_end":
        return None
    samples = timing.get("samples")
    if not isinstance(samples, list):
        return None
    by_scene = {}
    for sample in samples:
        if not isinstance(sample, dict) or sample.get("scene_id") not in corpus.scene_ids:
            return None
        scene_id = sample["scene_id"]
        if scene_id in by_scene or not isinstance(sample.get("initialization"), str) \
                or not sample["initialization"]:
            return None
        try:
            by_scene[scene_id] = _number(sample.get("duration_ms"), "application duration",
                                         positive=True)
        except AcceptanceError:
            return None
    if set(by_scene) != corpus.scene_ids:
        return None
    values = list(by_scene.values())
    return {
        "kind": "application_end_to_end",
        "count": len(values),
        "p50_ms": _percentile(values, 0.50),
        "p95_ms": _percentile(values, 0.95),
        "p99_ms": _percentile(values, 0.99),
        "initializations": sorted({sample["initialization"] for sample in samples}),
    }


def _energy(result: dict, backend: str, corpus: SceneCorpus | None = None) -> dict | None:
    if "_evidence" in result:
        energy = result["_evidence"][backend]["energy"]
    else:
        energies = result.get("energy")
        if not isinstance(energies, dict):
            return None
        energy = energies.get(backend)
    if not isinstance(energy, dict) or energy.get("source") not in {"external_power_meter", "battery_estimate"}:
        return None
    try:
        value = _number(energy.get("energy_per_frame_mj"), "energy per frame", positive=True)
    except AcceptanceError:
        return None
    if energy["source"] == "battery_estimate" and not energy.get("limitations"):
        return None
    if "_evidence" in result:
        samples = energy.get("samples")
        if corpus is None or not isinstance(samples, list):
            return None
        by_scene = {}
        for sample in samples:
            if not isinstance(sample, dict) or sample.get("scene_id") not in corpus.scene_ids \
                    or sample["scene_id"] in by_scene:
                return None
            try:
                by_scene[sample["scene_id"]] = _number(
                    sample.get("energy_mj"), "scene energy", positive=True)
            except AcceptanceError:
                return None
        if set(by_scene) != corpus.scene_ids:
            return None
        measured = math.fsum(by_scene.values()) / len(by_scene)
        if not math.isclose(value, measured, rel_tol=1e-9, abs_tol=1e-9):
            raise AcceptanceError(f"{backend} declared energy does not match per-scene records")
    return {"energy_per_frame_mj": value, "source": energy["source"],
            "limitations": energy.get("limitations", "")}


def adoption_decision(accuracy: dict, timing: dict, integration: dict, energy: dict,
                      budget: dict) -> dict:
    """Return a recommendation only; this function never changes the detector."""
    incomplete = []
    for backend in ("hta", "production_cpu"):
        if timing.get(backend) is None:
            incomplete.append(f"{backend} end-to-end application timing")
        if energy.get(backend) is None:
            incomplete.append(f"{backend} energy evidence")
    for key in ("real_camera_application", "thermal_verified", "recovery_verified"):
        if integration.get(key) is not True:
            incomplete.append(key)
    hta_accuracy = accuracy.get("hta", {})
    cpu_accuracy = accuracy.get("production_cpu", {})
    regressions = []
    if hta_accuracy.get("map50") is None or cpu_accuracy.get("map50") is None \
            or hta_accuracy.get("map50_95") is None or cpu_accuracy.get("map50_95") is None:
        incomplete.append("nonempty-class mAP evidence")
    else:
        for key, budget_key in (("map50", "max_map50_drop"),
                                ("map50_95", "max_map50_95_drop")):
            allowance = budget.get(budget_key, 0.0)
            _number(allowance, budget_key)
            if allowance != 0:
                raise AcceptanceError("application adoption requires zero accuracy-regression allowance")
            if cpu_accuracy[key] - hta_accuracy[key] > allowance:
                regressions.append(key)
        for name, cpu_class in cpu_accuracy.get("per_class", {}).items():
            hta_class = hta_accuracy.get("per_class", {}).get(name, {})
            if not cpu_class.get("support"):
                continue
            for metric, budget_key in (("precision50", "max_per_class_precision_drop"),
                                       ("recall50", "max_per_class_recall_drop")):
                allowance = budget.get(budget_key, 0.0)
                _number(allowance, budget_key)
                if allowance != 0:
                    raise AcceptanceError("application adoption requires zero accuracy-regression allowance")
                if hta_class.get(metric) is None or cpu_class.get(metric) is None:
                    incomplete.append(f"{name} {metric}")
                elif cpu_class[metric] - hta_class[metric] > allowance:
                    regressions.append(f"{name} {metric}")
    speedup = None
    if timing.get("hta") is not None and timing.get("production_cpu") is not None:
        speedup = timing["production_cpu"]["p50_ms"] / timing["hta"]["p50_ms"]
        if not math.isfinite(speedup):
            raise AcceptanceError("application speedup is not finite")
    if incomplete:
        return {"status": "incomplete", "passed": False, "cpu_default": True,
                "recommendation": "keep_cpu", "missing": sorted(set(incomplete)),
                "accuracy_regressions": regressions, "application_speedup": speedup}
    passed = not regressions and speedup is not None and speedup >= 2.0
    reasons = list(regressions)
    if speedup is None or speedup < 2.0:
        reasons.append("less than 2x production-CPU application speed")
    return {"status": "complete", "passed": passed, "cpu_default": not passed,
            "recommendation": "eligible_for_human_hta_opt_in" if passed else "keep_cpu",
            "missing": [], "accuracy_regressions": regressions,
            "application_speedup": speedup, "reasons": reasons}


def _bind_stack_and_calibration(corpus: SceneCorpus, result: dict,
                                stack_path: Path | None, firmware_path: Path | None) -> None:
    if stack_path is None or firmware_path is None:
        raise AcceptanceError("production evaluation requires --stack and --firmware")
    stack = validate_stack(stack_path)
    firmware_report = inspect_firmware(firmware_path.parent)
    validate_firmware_manifest(firmware_report, load_json(firmware_path))
    if (result["stack_sha256"] != _sha256(stack_path)
            or result["firmware_sha256"] != _sha256(firmware_path)):
        raise AcceptanceError("result is not bound to the selected stack and firmware")
    model = stack["models"].get(result["case"])
    if model is None:
        raise AcceptanceError("result case is absent from the selected stack")
    hta = result["backends"]["hta"]
    expected_hta = {
        "model_sha256": model["onnx"]["sha256"],
        "context_sha256": model["context"]["sha256"],
        "backend_sha256": stack["qairt"]["backend_staged"]["sha256"],
    }
    for key, value in expected_hta.items():
        if hta[key] != value:
            raise AcceptanceError(f"HTA result has the wrong {key}")
    for scene in corpus.manifest["scenes"]:
        native = scene["native"]
        if (native["dtype"] != model["input_dtype"] or native["layout"] != model["layout"]
                or native["shape"] != model["input_shape"]):
            raise AcceptanceError(f"{scene['scene_id']} native input does not match the selected model")
        if model["input_dtype"] == "uint8":
            expected = model["input_quantization"]
            actual = native["quantization"]
            if (actual["offset"] != expected["offset"]
                    or not math.isclose(actual["scale"], expected["scale"],
                                        rel_tol=1e-9, abs_tol=1e-12)):
                raise AcceptanceError(f"{scene['scene_id']} quantization differs from the model")
    calibration = model["calibration"]["manifest"]
    if corpus.manifest.get("calibration_manifest_sha256") != calibration["sha256"]:
        raise AcceptanceError("scene corpus is not bound to the model calibration manifest")
    mapping_path = _record(corpus.root, corpus.manifest.get("calibration_map"),
                           "calibration scene map")
    mapping = load_json(mapping_path)
    entries = mapping.get("entries") if isinstance(mapping, dict) else None
    if (not isinstance(mapping, dict) or mapping.get("schema") != 1
            or not isinstance(entries, list) or len(entries) < 16):
        raise AcceptanceError("calibration scene map needs at least 16 unique entries")
    ids = set()
    sources = set()
    native_hashes = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise AcceptanceError("invalid calibration map entry")
        scene_id = entry.get("scene_id")
        source_hash = _hex64(entry.get("source_sha256"), "calibration source")
        native_hash = _hex64(entry.get("native_sha256"), "calibration native input")
        if scene_id in ids or source_hash in sources or native_hash in native_hashes:
            raise AcceptanceError("duplicate calibration scene/source/native input")
        ids.add(scene_id)
        sources.add(source_hash)
        native_hashes.add(native_hash)
    if (ids != set(corpus.manifest["calibration_scene_ids"])
            or sources != set(corpus.manifest["calibration_source_sha256"])):
        raise AcceptanceError("calibration map differs from the disclosed source separation")
    calibration_content = load_json(verify_record(stack_path.parent, calibration))
    calibration_hashes = {record["sha256"] for record in calibration_content["files"]}
    if native_hashes != calibration_hashes:
        raise AcceptanceError("calibration map does not match the model's actual native inputs")


def _same_model_efficiency(accuracy: dict, timing: dict, energy: dict) -> dict | None:
    if "same_model_cpu" not in accuracy:
        return None
    backends = ("hta", "same_model_cpu")
    if any(timing.get(backend) is None or energy.get(backend) is None for backend in backends):
        return {"status": "incomplete"}
    result = {
        "status": "complete",
        "speedup": timing["same_model_cpu"]["p50_ms"] / timing["hta"]["p50_ms"],
        "throughput_fps": {backend: 1000 / timing[backend]["p50_ms"] for backend in backends},
        "energy_per_frame_mj": {backend: energy[backend]["energy_per_frame_mj"]
                                for backend in backends},
    }
    if not math.isfinite(result["speedup"]):
        raise AcceptanceError("same-model speedup is not finite")
    correct = {}
    for backend in backends:
        true_positives = sum(values["true_positives50"]
                             for values in accuracy[backend]["per_class"].values())
        scene_count = accuracy[backend]["scene_count"]
        detections = true_positives / scene_count
        correct[backend] = (energy[backend]["energy_per_frame_mj"] / detections
                            if detections > 0 else None)
    result["energy_per_correct_detection_mj"] = correct
    return result


def evaluate_application(dataset_path: Path, results_path: Path,
                         budget_path: Path | None = None, stack_path: Path | None = None,
                         firmware_path: Path | None = None) -> dict:
    corpus = validate_scene_dataset(dataset_path)
    validated = validate_predictions(corpus, results_path)
    _bind_stack_and_calibration(corpus, validated["manifest"], stack_path, firmware_path)
    budget = load_json(budget_path) if budget_path is not None else {}
    if not isinstance(budget, dict):
        raise AcceptanceError("external accuracy budget must be an object")
    result = validated["manifest"]
    accuracy = {
        backend: evaluate_scene_set(corpus, validated["predictions"], backend)
        for backend in result["backends"]
    }
    timing = {backend: _timing(result, corpus, backend) for backend in result["backends"]}
    energy = {backend: _energy(result, backend, corpus) for backend in result["backends"]}
    integration = (result["_evidence"]["hta"]["integration"] if "_evidence" in result
                   else result.get("integration", {}))
    if not isinstance(integration, dict):
        raise AcceptanceError("integration must be an object")
    decision = adoption_decision(accuracy, timing, integration, energy, budget)
    return {
        "schema": 1,
        "device": "kebab",
        "dataset_sha256": _sha256(dataset_path),
        "results_sha256": _sha256(results_path),
        "stack_sha256": result["stack_sha256"],
        "firmware_sha256": result["firmware_sha256"],
        "evidence_manifests_sha256": {
            name: record["sha256"] for name, record in result["evidence"].items()
        },
        "trust_boundary": (
            "host validation proves internal consistency of owner-approved raw records; "
            "the owner's review, not this host, attests physical collection and scene authenticity"
        ),
        "accuracy_budget_sha256": _sha256(budget_path) if budget_path is not None else None,
        "accuracy_budget": budget,
        "preprocessing_sha256": result["preprocessing_sha256"],
        "decode_sha256": result["decode_sha256"],
        "backends": result["backends"],
        "accuracy": accuracy,
        "timing": timing,
        "energy": energy,
        "same_model_efficiency": _same_model_efficiency(accuracy, timing, energy),
        "decision": decision,
        "note": "offline evaluation of supplied records; no new HTA, timing, energy, or scene evidence was generated",
    }
