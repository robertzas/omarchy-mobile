# SPDX-License-Identifier: MIT
"""Strict, exact-input replay of known-good recorded CPU detections."""
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np

from .protocol import (
    UINT64_MAX,
    BackendError,
    InferenceRequest,
    NativeResult,
    ProtocolError,
    canonical_detections,
)

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_DESCRIPTOR = {
    "dtype": "float32",
    "shape": [20, 6],
    "layout": ["ymin", "xmin", "ymax", "xmax", "class_id", "score"],
    "sha256_encoding": "C-order little-endian float32 bytes",
}


def _hash(value, name):
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ValueError(f"{name} must be one lowercase SHA-256 hex digest")
    return value


def _shape(value):
    if (
        not isinstance(value, list)
        or len(value) != 4
        or any(isinstance(item, bool) or not isinstance(item, int) for item in value)
        or value[0] != 1
        or value[3] != 3
        or value[1] < 1
        or value[2] < 1
    ):
        raise ValueError("recorded input shape must be (1, height, width, 3)")
    return tuple(value)


class RecordedDetectionBackend:
    """Replay evidence only; no model, delegate or native runner is invoked."""

    native = False

    def __init__(self, manifest):
        if isinstance(manifest, (str, Path)):
            with Path(manifest).open("r", encoding="utf-8") as source:
                manifest = json.load(source)
        if not isinstance(manifest, dict) or not isinstance(manifest.get("frames"), list):
            raise ValueError("recorded manifest must contain a frames list")
        if manifest.get("detections") != EXPECTED_DESCRIPTOR:
            raise ValueError("recorded manifest must carry the complete fixed detection descriptor")
        try:
            raw_input = manifest["models"]["raw"]["input"]
            decode = manifest["decode"]
        except (KeyError, TypeError) as error:
            raise ValueError("recorded manifest lacks model/decode input binding") from error
        if not isinstance(raw_input, dict) or not isinstance(decode, dict):
            raise ValueError("recorded model/decode input binding must be objects")
        if raw_input.get("dtype") != "|u1":
            raise ValueError("recorded model input must be uint8")
        input_shape = _shape(raw_input.get("shape"))
        expected_decode = {
            "pixel_format": "rgb24",
            "layout": "HWC",
            "dtype": "uint8",
            "width": input_shape[2],
            "height": input_shape[1],
            "input_sha256_encoding": "C-order RGB bytes",
        }
        if any(decode.get(key) != value for key, value in expected_decode.items()):
            raise ValueError("recorded decode metadata does not match the model input")
        self.height, self.width = input_shape[1:3]
        self.input_shape = input_shape
        self._frames = {}
        for frame in manifest["frames"]:
            if not isinstance(frame, dict) or frame.get("exact") is not True:
                raise ValueError("every recorded frame must have exact set to true")
            input_hash = _hash(frame.get("input_sha256"), "input_sha256")
            output_hash = _hash(
                frame.get("raw_post20_sha256"), "raw_post20_sha256"
            )
            reference_hash = frame.get("detect20_sha256")
            if reference_hash is not None:
                _hash(reference_hash, "detect20_sha256")
                if reference_hash != output_hash:
                    raise ValueError("exact recorded frame has different output hashes")
            raw_hashes = frame.get("raw_outputs_sha256")
            if raw_hashes is not None:
                if not isinstance(raw_hashes, dict):
                    raise ValueError("raw_outputs_sha256 must be an object")
                for name, value in raw_hashes.items():
                    if not isinstance(name, str) or not name:
                        raise ValueError("raw output tensor names must be non-empty strings")
                    _hash(value, f"raw output {name} hash")
            difference = frame.get("max_abs_diff")
            if difference is not None and (
                isinstance(difference, bool)
                or not isinstance(difference, (int, float))
                or not math.isfinite(difference)
                or difference != 0
            ):
                raise ValueError("exact recorded frame must have zero max_abs_diff")
            frame_shape = _shape(frame.get("input_shape", list(input_shape)))
            if frame_shape != input_shape:
                raise ValueError("per-frame input shape differs from the model input")
            key = (input_hash, frame_shape[2], frame_shape[1], frame_shape)
            if key in self._frames:
                raise ValueError("recorded input/shape keys must be unique")
            count = frame.get("raw_post20_count")
            try:
                source = np.asarray(frame.get("raw_post20_detections"), dtype=np.float32)
                detections = canonical_detections(source, count)
            except (ProtocolError, TypeError, ValueError) as error:
                raise ValueError(f"invalid recorded detections: {error}") from error
            if source.shape == (20, 6) and count is not None and 0 <= count <= 20:
                if np.any(source[count:] != 0):
                    raise ValueError("recorded detection padding must be zero")
            actual_hash = hashlib.sha256(
                detections.astype("<f4", copy=False).tobytes(order="C")
            ).hexdigest()
            if actual_hash != output_hash:
                raise ValueError("recorded detection bytes do not match raw_post20_sha256")
            sequence = frame.get("native_sequence")
            if sequence is not None and (
                isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or not 0 <= sequence <= UINT64_MAX
            ):
                raise ValueError("recorded native_sequence must be null or non-negative")
            self._frames[key] = NativeResult(
                detections, count, sequence, source="recorded"
            )
        if not self._frames:
            raise ValueError("recorded manifest has no frames")

    def infer(self, request):
        if not isinstance(request, InferenceRequest):
            raise TypeError("recorded replay requires an InferenceRequest")
        tensor = request.tensor
        if tensor.shape != self.input_shape:
            raise BackendError(
                "input_shape_mismatch",
                f"request shape {tensor.shape} does not match recorded {self.input_shape}",
                request_id=request.request_id,
                source="recorded",
            )
        input_hash = hashlib.sha256(np.ascontiguousarray(tensor).tobytes()).hexdigest()
        key = (input_hash, tensor.shape[2], tensor.shape[1], tuple(tensor.shape))
        result = self._frames.get(key)
        if result is None:
            raise BackendError(
                "unknown_input",
                "input tensor and shape do not match a recorded known-good frame",
                request_id=request.request_id,
                source="recorded",
            )
        return NativeResult(
            result.detections.copy(),
            result.count,
            result.native_sequence,
            request_id=request.request_id,
            source="recorded",
        )
