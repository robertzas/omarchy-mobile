# SPDX-License-Identifier: MIT
"""Synchronous client with request/session isolation and native freshness."""
import uuid

from .protocol import (
    NativeError,
    ProtocolError,
    canonical_detections,
    decode_response,
    encode_request,
)


class DetectorClientError(RuntimeError):
    """Base class for local transport and remote inference failures."""


class DetectorTimeout(DetectorClientError):
    """No complete response arrived within the configured timeout."""


class DetectorProtocolError(DetectorClientError):
    """The peer returned malformed, stale or mismatched response metadata."""


class DetectorRemoteError(DetectorClientError):
    """The sidecar reported a backend error in its JSON sideband."""

    def __init__(
        self,
        code,
        message,
        native_sequence=None,
        request_id=None,
        worker_session=None,
    ):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.native_sequence = native_sequence
        self.request_id = request_id
        self.worker_session = worker_session


class ZmqDetectorClient:
    def __init__(self, endpoint, timeout_ms=1000):
        if (
            isinstance(timeout_ms, bool)
            or not isinstance(timeout_ms, int)
            or not 1 <= timeout_ms <= 60000
        ):
            raise ValueError("timeout_ms must be an integer from 1 through 60000")
        if not isinstance(endpoint, str) or not endpoint:
            raise ValueError("endpoint must be a non-empty ZMQ endpoint")
        import zmq

        self._zmq = zmq
        self.endpoint = endpoint
        self.timeout_ms = timeout_ms
        self._context = zmq.Context()
        self._socket = None
        self._request_id = 0
        self.client_session = uuid.uuid4().hex
        self._last_sequences = {}
        self.last_request_id = None
        self.last_client_session = None
        self.last_native_sequence = None
        self.last_worker_session = None
        self.last_source = None
        self.last_error = None
        self.last_count = 0

    @property
    def last_native_metadata(self):
        error = None
        if self.last_error is not None:
            error = {"code": self.last_error.code, "message": self.last_error.message}
        return {
            "request_id": self.last_request_id,
            "client_session": self.last_client_session,
            "worker_session": self.last_worker_session,
            "source": self.last_source,
            "native_sequence": self.last_native_sequence,
            "count": self.last_count,
            "error": error,
        }

    def _new_socket(self):
        socket = self._context.socket(self._zmq.REQ)
        socket.setsockopt(self._zmq.LINGER, 0)
        socket.connect(self.endpoint)
        return socket

    def _reset_socket(self):
        if self._socket is not None:
            self._socket.close(linger=0)
            self._socket = None

    def reset_session(self):
        """Start a new client epoch; request IDs and native high-water marks persist."""
        self._reset_socket()
        self.client_session = uuid.uuid4().hex
        self.last_request_id = None
        self.last_client_session = None
        self.last_native_sequence = None
        self.last_worker_session = None
        self.last_source = None
        self.last_error = None
        self.last_count = 0

    def _record_error(self, code, message, sequence=None):
        self.last_native_sequence = sequence
        self.last_worker_session = None
        self.last_source = None
        self.last_count = 0
        self.last_error = NativeError(code, message)

    def _check_freshness(self, result):
        if result.error is not None or result.source != "native":
            return
        previous = self._last_sequences.get(result.worker_session)
        if previous is not None and result.native_sequence <= previous:
            raise ProtocolError("native_sequence is not newer within its worker session")

    def detect(self, tensor):
        self.last_request_id = None
        self.last_client_session = None
        self.last_native_sequence = None
        self.last_worker_session = None
        self.last_source = None
        self.last_error = None
        self.last_count = 0
        request_id = self._request_id
        self._request_id = (self._request_id + 1) & ((1 << 64) - 1)
        request_session = self.client_session
        self.last_client_session = request_session
        try:
            request = encode_request(request_id, tensor, request_session)
        except ProtocolError as error:
            self._record_error("invalid_input", str(error))
            raise DetectorProtocolError(str(error)) from error
        try:
            if self._socket is None:
                self._socket = self._new_socket()
            self._socket.send_multipart(request)
            if not self._socket.poll(self.timeout_ms):
                raise TimeoutError(
                    f"detector response exceeded {self.timeout_ms} ms at {self.endpoint}"
                )
            response = self._socket.recv_multipart()
        except TimeoutError as error:
            self.reset_session()
            self.last_request_id = request_id
            self.last_client_session = request_session
            self._record_error("timeout", str(error))
            raise DetectorTimeout(str(error)) from error
        except self._zmq.ZMQError as error:
            self.reset_session()
            self.last_request_id = request_id
            self.last_client_session = request_session
            self._record_error("transport_error", str(error))
            raise DetectorClientError(f"detector ZMQ transport failed: {error}") from error
        try:
            result = decode_response(response, request_id, request_session)
            self._check_freshness(result)
        except ProtocolError as error:
            self.reset_session()
            self.last_request_id = request_id
            self.last_client_session = request_session
            self._record_error("protocol_error", str(error))
            raise DetectorProtocolError(str(error)) from error
        self.last_request_id = request_id
        self.last_native_sequence = result.native_sequence
        self.last_worker_session = result.worker_session
        self.last_source = result.source
        self.last_count = result.count
        self.last_error = result.error
        if result.error is not None:
            raise DetectorRemoteError(
                result.error.code,
                result.error.message,
                result.native_sequence,
                request_id,
                result.worker_session,
            )
        if result.source == "native":
            self._last_sequences[result.worker_session] = result.native_sequence
        result.detections = canonical_detections(result.detections, result.count)
        return result

    def close(self):
        self._reset_socket()
        self._context.term()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
