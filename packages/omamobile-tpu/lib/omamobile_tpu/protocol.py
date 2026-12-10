# SPDX-License-Identifier: MIT
"""Versioned request/session protocol for fixed native detector output.

Every request and response is [header, JSON metadata, tensor payload]. Native
successes carry a backend-echoed request_id, an identified worker session and a
non-null sequence. Recorded CPU replay is explicitly marked as such and does
not masquerade as a native execution.
"""
from dataclasses import dataclass
import json
import re
import threading
from typing import Optional

import numpy as np

PROTOCOL_HEADER = b"OMAMOBILE-TPU\x02"
DETECTION_SHAPE = (20, 6)
DETECTION_DTYPE = np.dtype("<f4")
DETECTION_BYTES = DETECTION_DTYPE.itemsize * DETECTION_SHAPE[0] * DETECTION_SHAPE[1]
NATIVE_LAYOUT = ("ymin", "xmin", "ymax", "xmax", "class_id", "score")
MAX_METADATA_BYTES = 64 * 1024
MAX_INPUT_BYTES = 16 * 1024 * 1024
MAX_ERROR_CODE = 128
MAX_ERROR_MESSAGE = 4096
UINT64_MAX = (1 << 64) - 1
SESSION_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
SOURCES = ("native", "recorded")


class ProtocolError(ValueError):
    """A message or backend result violates the transport contract."""


@dataclass(frozen=True)
class NativeError:
    code: str
    message: str


@dataclass
class NativeResult:
    detections: np.ndarray
    count: int
    native_sequence: Optional[int] = None
    error: Optional[NativeError] = None
    request_id: Optional[int] = None
    worker_session: Optional[str] = None
    source: str = "native"


@dataclass
class InferenceRequest:
    request_id: int
    client_session: str
    tensor: np.ndarray
    deadline_monotonic: Optional[float] = None
    cancel_event: Optional[threading.Event] = None


class BackendError(RuntimeError):
    """A backend failure with optional native correlation information."""

    def __init__(
        self,
        code,
        message,
        native_sequence=None,
        request_id=None,
        worker_session=None,
        source="native",
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.native_sequence = native_sequence
        self.request_id = request_id
        self.worker_session = worker_session
        self.source = source


def _uint64(value, name, allow_none=False):
    if value is None and allow_none:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 <= value <= UINT64_MAX
    ):
        raise ProtocolError(f"{name} must be an unsigned 64-bit integer")
    return value


def _session(value, name, allow_none=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or not SESSION_RE.fullmatch(value):
        raise ProtocolError(f"{name} must be 1-128 ASCII letters, digits, '.', '_' or '-'")
    return value


def validate_worker_session(value):
    return _session(value, "worker_session")


def _count(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 20:
        raise ProtocolError("detection count must be an integer from 0 through 20")
    return value


def canonical_detections(values, count):
    """Return a finite, contiguous float32[20][6], zeroed after count."""
    count = _count(count)
    array = np.asarray(values)
    if array.shape != DETECTION_SHAPE:
        raise ProtocolError(
            f"detections have shape {array.shape}, expected {DETECTION_SHAPE}"
        )
    try:
        array = np.asarray(array, dtype=np.float32)
    except (TypeError, ValueError) as error:
        raise ProtocolError("detections must contain numeric float32 values") from error
    if not np.isfinite(array).all():
        raise ProtocolError("detections must contain only finite values")
    packed = np.zeros(DETECTION_SHAPE, dtype=np.float32)
    packed[:count] = array[:count]
    return np.ascontiguousarray(packed, dtype=np.float32)


def zero_error_result(code, message, request_id=None, source="native"):
    return NativeResult(
        np.zeros(DETECTION_SHAPE, np.float32),
        0,
        error=NativeError(code, message),
        request_id=request_id,
        source=source,
    )


def _safe_text(value, fallback):
    if not isinstance(value, str):
        return fallback
    value = value.encode("utf-8", errors="replace").decode("utf-8")
    return "".join(
        character if character >= " " or character in "\n\t" else "�"
        for character in value
    )


def exception_text(error):
    """Safely render even an exception with a broken __str__ method."""
    try:
        return _safe_text(str(error), "unprintable backend error")
    except Exception:
        return "unprintable backend error"


def sanitize_native_error(error, default_code="backend_error"):
    """Bound arbitrary backend error data instead of failing the reply loop."""
    if not isinstance(error, NativeError):
        return NativeError(default_code, "invalid backend error metadata")
    code = _safe_text(error.code, default_code).strip()
    code = re.sub(r"[^A-Za-z0-9_.-]", "_", code)[:MAX_ERROR_CODE]
    if not code:
        code = default_code
    message = _safe_text(error.message, "invalid backend error message")
    return NativeError(code, message[:MAX_ERROR_MESSAGE])


def _error_metadata(error):
    if not isinstance(error, NativeError):
        raise ProtocolError("error must be a NativeError")
    if (
        not isinstance(error.code, str)
        or not 1 <= len(error.code) <= MAX_ERROR_CODE
        or not isinstance(error.message, str)
        or len(error.message) > MAX_ERROR_MESSAGE
    ):
        raise ProtocolError("invalid native error code or message")
    try:
        error.code.encode("utf-8", errors="strict")
        error.message.encode("utf-8", errors="strict")
    except UnicodeEncodeError as unicode_error:
        raise ProtocolError("native error metadata is not valid UTF-8") from unicode_error
    return {"code": error.code, "message": error.message}


def validate_result(request_id, result, last_sequences=None, required_worker_session=None):
    """Validate backend echo and native session/sequence semantics.

    A changed worker_session starts a new sequence epoch. Returning to an older
    worker session never resets its high-water mark. request_id is deliberately
    unrelated to native_sequence.
    """
    if not isinstance(result, NativeResult):
        raise ProtocolError("backend did not return NativeResult")
    if result.request_id != request_id:
        raise ProtocolError(
            f"backend request_id echo {result.request_id!r} does not match {request_id!r}"
        )
    if result.source not in SOURCES:
        raise ProtocolError("result source must be native or recorded")
    _uint64(result.native_sequence, "native_sequence", allow_none=True)
    _session(result.worker_session, "worker_session", allow_none=True)
    if result.error is not None:
        return result
    if result.source == "recorded":
        if result.worker_session is not None:
            raise ProtocolError("recorded replay cannot identify a native worker session")
    else:
        _uint64(result.native_sequence, "native_sequence")
        _session(result.worker_session, "worker_session")
        if (
            required_worker_session is not None
            and result.worker_session != required_worker_session
        ):
            raise ProtocolError(
                "native result did not come from the required post-reset worker session"
            )
        if last_sequences is not None:
            previous = last_sequences.get(result.worker_session)
            if previous is not None and result.native_sequence <= previous:
                raise ProtocolError(
                    "native_sequence is not newer within its worker session"
                )
    canonical_detections(result.detections, result.count)
    return result


def _metadata_bytes(metadata):
    try:
        payload = json.dumps(
            metadata, allow_nan=False, separators=(",", ":"), sort_keys=True
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as error:
        raise ProtocolError("metadata is not finite UTF-8 JSON") from error
    if len(payload) > MAX_METADATA_BYTES:
        raise ProtocolError("metadata exceeds the 64 KiB limit")
    return payload


def _read_metadata(payload):
    if len(payload) > MAX_METADATA_BYTES:
        raise ProtocolError("metadata exceeds the 64 KiB limit")
    try:
        metadata = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProtocolError("metadata is not valid UTF-8 JSON") from error
    if not isinstance(metadata, dict):
        raise ProtocolError("metadata must be a JSON object")
    return metadata


def _check_frames(frames):
    if not isinstance(frames, (list, tuple)) or len(frames) != 3:
        raise ProtocolError("a message must have exactly three frames")
    if any(not isinstance(frame, bytes) for frame in frames):
        raise ProtocolError("all message frames must be bytes")
    if frames[0] != PROTOCOL_HEADER:
        raise ProtocolError("unsupported detector protocol header")


def recover_request_identity(frames):
    """Salvage independently valid IDs for malformed-payload error replies."""
    try:
        if not isinstance(frames, (list, tuple)) or len(frames) < 2:
            return None, None
        metadata = _read_metadata(frames[1])
    except (ProtocolError, AttributeError, TypeError):
        return None, None
    try:
        request_id = _uint64(metadata.get("request_id"), "request_id")
    except ProtocolError:
        request_id = None
    try:
        client_session = _session(metadata.get("client_session"), "client_session")
    except ProtocolError:
        client_session = None
    return request_id, client_session


def encode_request(request_id, tensor, client_session):
    request_id = _uint64(request_id, "request_id")
    client_session = _session(client_session, "client_session")
    array = np.asarray(tensor)
    if array.dtype != np.uint8:
        raise ProtocolError(f"input dtype must be uint8, got {array.dtype}")
    if array.ndim != 4 or array.shape[0] != 1 or array.shape[3] != 3:
        raise ProtocolError(
            f"input must be NHWC (1, height, width, 3), got {array.shape}"
        )
    if array.shape[1] < 1 or array.shape[2] < 1:
        raise ProtocolError("input height and width must be positive")
    array = np.ascontiguousarray(array, dtype=np.uint8)
    if array.nbytes > MAX_INPUT_BYTES:
        raise ProtocolError("input tensor exceeds the 16 MiB limit")
    metadata = {
        "operation": "detect",
        "request_id": request_id,
        "client_session": client_session,
        "input": {
            "dtype": "|u1",
            "shape": list(array.shape),
            "nbytes": array.nbytes,
        },
    }
    return [PROTOCOL_HEADER, _metadata_bytes(metadata), array.tobytes(order="C")]


def decode_request(frames):
    _check_frames(frames)
    metadata = _read_metadata(frames[1])
    if metadata.get("operation") != "detect":
        raise ProtocolError("operation must be detect")
    request_id = _uint64(metadata.get("request_id"), "request_id")
    client_session = _session(metadata.get("client_session"), "client_session")
    description = metadata.get("input")
    if not isinstance(description, dict):
        raise ProtocolError("input metadata must be an object")
    if description.get("dtype") != "|u1":
        raise ProtocolError("input metadata dtype must be |u1")
    shape = description.get("shape")
    if (
        not isinstance(shape, list)
        or len(shape) != 4
        or any(isinstance(value, bool) or not isinstance(value, int) for value in shape)
        or shape[0] != 1
        or shape[3] != 3
        or shape[1] < 1
        or shape[2] < 1
    ):
        raise ProtocolError("input metadata has an invalid NHWC shape")
    nbytes = shape[1] * shape[2] * 3
    if nbytes > MAX_INPUT_BYTES or description.get("nbytes") != nbytes:
        raise ProtocolError("input metadata byte count is invalid")
    if len(frames[2]) != nbytes:
        raise ProtocolError(f"input payload has {len(frames[2])} bytes, expected {nbytes}")
    tensor = np.frombuffer(frames[2], dtype=np.uint8).reshape(shape)
    return InferenceRequest(
        request_id, client_session, np.ascontiguousarray(tensor)
    )


def _detection_description():
    return {
        "dtype": DETECTION_DTYPE.str,
        "shape": list(DETECTION_SHAPE),
        "layout": list(NATIVE_LAYOUT),
        "nbytes": DETECTION_BYTES,
        "padding": "zero",
    }


def encode_response(request_id, client_session, result):
    failed = result.error is not None
    request_id = _uint64(request_id, "request_id", allow_none=failed)
    client_session = _session(client_session, "client_session", allow_none=failed)
    if failed:
        if result.request_id is not None and result.request_id != request_id:
            raise ProtocolError("backend error request_id echo does not match the request")
        _uint64(result.native_sequence, "native_sequence", allow_none=True)
        _session(result.worker_session, "worker_session", allow_none=True)
        if result.source not in SOURCES:
            raise ProtocolError("result source must be native or recorded")
        count = 0
        detections = canonical_detections(np.zeros(DETECTION_SHAPE, np.float32), 0)
        error = _error_metadata(sanitize_native_error(result.error))
    else:
        _uint64(request_id, "request_id")
        _session(client_session, "client_session")
        validate_result(request_id, result)
        count = _count(result.count)
        detections = canonical_detections(result.detections, count)
        error = None
    metadata = {
        "request_id": request_id,
        "client_session": client_session,
        "status": "error" if failed else "ok",
        "source": result.source,
        "worker_session": result.worker_session,
        "native_sequence": result.native_sequence,
        "count": count,
        "error": error,
        "detections": _detection_description(),
    }
    payload = detections.astype("<f4", copy=False).tobytes(order="C")
    return [PROTOCOL_HEADER, _metadata_bytes(metadata), payload]


def safe_encode_response(request_id, client_session, result):
    """Always emit a bounded response, even for invalid backend metadata."""
    try:
        return encode_response(request_id, client_session, result)
    except Exception:
        pass
    try:
        request_id = _uint64(request_id, "request_id", allow_none=True)
        client_session = _session(client_session, "client_session", allow_none=True)
    except Exception:
        request_id, client_session = None, None
    fallback = zero_error_result(
        "protocol_error", "response encoding failed", request_id=request_id
    )
    try:
        return encode_response(request_id, client_session, fallback)
    except Exception:
        # This static, bounded path does not depend on backend-controlled data.
        metadata = {
            "request_id": request_id if isinstance(request_id, int) else None,
            "client_session": client_session if isinstance(client_session, str) else None,
            "status": "error",
            "source": "native",
            "worker_session": None,
            "native_sequence": None,
            "count": 0,
            "error": {"code": "protocol_error", "message": "response encoding failed"},
            "detections": _detection_description(),
        }
        try:
            encoded = _metadata_bytes(metadata)
        except Exception:
            encoded = b'{"error":{"code":"protocol_error","message":"response encoding failed"}}'
        return [PROTOCOL_HEADER, encoded, bytes(DETECTION_BYTES)]


def _wire_detections(payload, count):
    if len(payload) != DETECTION_BYTES:
        raise ProtocolError(
            f"detection payload has {len(payload)} bytes, expected {DETECTION_BYTES}"
        )
    values = np.frombuffer(payload, dtype=DETECTION_DTYPE).reshape(DETECTION_SHAPE)
    if not np.isfinite(values).all():
        raise ProtocolError("detections must contain only finite values")
    if np.any(values[count:] != 0):
        raise ProtocolError("detection padding after count is not zero")
    return np.ascontiguousarray(values, dtype=np.float32)


def decode_response(frames, expected_request_id, expected_client_session):
    _check_frames(frames)
    expected_request_id = _uint64(expected_request_id, "expected_request_id")
    expected_client_session = _session(expected_client_session, "expected_client_session")
    metadata = _read_metadata(frames[1])
    request_id = _uint64(metadata.get("request_id"), "response request_id")
    client_session = _session(metadata.get("client_session"), "response client_session")
    if request_id != expected_request_id or client_session != expected_client_session:
        raise ProtocolError("response request/session identity does not match the request")
    if metadata.get("detections") != _detection_description():
        raise ProtocolError("response detection descriptor does not match the fixed native layout")
    status = metadata.get("status")
    if status not in ("ok", "error"):
        raise ProtocolError("response status must be ok or error")
    source = metadata.get("source")
    worker_session = _session(metadata.get("worker_session"), "worker_session", allow_none=True)
    sequence = _uint64(metadata.get("native_sequence"), "native_sequence", allow_none=True)
    count = _count(metadata.get("count"))
    error_metadata = metadata.get("error")
    if status == "error":
        if count != 0:
            raise ProtocolError("an error response must have zero detections")
        if not isinstance(error_metadata, dict):
            raise ProtocolError("an error response must carry error metadata")
        error = NativeError(error_metadata.get("code"), error_metadata.get("message"))
        _error_metadata(error)
    else:
        if error_metadata is not None:
            raise ProtocolError("a successful response cannot carry an error")
        error = None
    detections = _wire_detections(frames[2], count)
    result = NativeResult(
        detections,
        count,
        sequence,
        error,
        request_id=request_id,
        worker_session=worker_session,
        source=source,
    )
    validate_result(request_id, result)
    return result
