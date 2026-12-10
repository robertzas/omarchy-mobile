# SPDX-License-Identifier: MIT
"""One-outstanding native call executor with deadline and reset isolation.

Python cannot safely kill a thread stuck in native code. A timed-out worker is
therefore quarantined: its result is discarded, no second native call starts,
and the backend must complete an explicit worker-session reset before another
request is accepted. The ZMQ thread remains free to return bounded errors.
"""
from dataclasses import dataclass, field
import logging
import queue
import threading
import time

from .protocol import (
    BackendError,
    ProtocolError,
    exception_text,
    validate_result,
    validate_worker_session,
)

LOGGER = logging.getLogger(__name__)


@dataclass
class _Call:
    request: object
    done: threading.Event = field(default_factory=threading.Event)
    result: object = None
    error: object = None
    cancelled: bool = False


class NativeExecutor:
    def __init__(self, backend, execution_timeout_ms=750):
        if (
            isinstance(execution_timeout_ms, bool)
            or not isinstance(execution_timeout_ms, int)
            or not 1 <= execution_timeout_ms <= 60000
        ):
            raise ValueError("execution_timeout_ms must be from 1 through 60000")
        self.backend = backend
        self.execution_timeout_ms = execution_timeout_ms
        self._queue = queue.Queue()
        self._state = threading.Condition()
        self._pending = None
        self._worker = None
        self._closed = False
        self._last_sequences = {}
        self._required_worker_session = None
        self._reset_error = None

    def _ensure_worker_locked(self):
        if self._worker is None:
            self._worker = threading.Thread(
                target=self._run,
                name="omamobile-native-executor",
                daemon=True,
            )
            self._worker.start()

    def execute(self, request):
        timeout = self.execution_timeout_ms / 1000
        request.deadline_monotonic = time.monotonic() + timeout
        request.cancel_event = threading.Event()
        call = _Call(request)
        with self._state:
            if self._closed:
                raise BackendError(
                    "executor_closed", "native executor is closed", request_id=request.request_id
                )
            if self._reset_error is not None:
                raise BackendError(
                    "worker_reset_failed", self._reset_error, request_id=request.request_id
                )
            if self._pending is not None:
                code = "worker_reset_pending" if self._pending.cancelled else "busy"
                raise BackendError(
                    code,
                    "another native call is outstanding; no work was queued",
                    request_id=request.request_id,
                )
            self._pending = call
            self._ensure_worker_locked()
            self._queue.put(call)

        if not call.done.wait(timeout):
            with self._state:
                if not call.done.is_set():
                    call.cancelled = True
                    request.cancel_event.set()
                    self._state.notify_all()
                    raise BackendError(
                        "native_timeout",
                        f"native execution exceeded {self.execution_timeout_ms} ms; worker reset required",
                        request_id=request.request_id,
                    )

        try:
            with self._state:
                if call.error is not None:
                    if call.error.request_id != request.request_id:
                        raise ProtocolError("backend error request_id echo does not match")
                    raise call.error
                result = validate_result(
                    request.request_id,
                    call.result,
                    self._last_sequences,
                    self._required_worker_session,
                )
                if result.source != "native":
                    raise ProtocolError("a native backend returned a non-native result")
                self._last_sequences[result.worker_session] = result.native_sequence
                self._required_worker_session = None
                return result
        finally:
            with self._state:
                if self._pending is call:
                    self._pending = None
                    self._state.notify_all()

    def _late_worker_session(self, call):
        candidate = None
        if call.result is not None:
            candidate = getattr(call.result, "worker_session", None)
        elif call.error is not None:
            candidate = getattr(call.error, "worker_session", None)
        return candidate if isinstance(candidate, str) else None

    def _reset_after_timeout(self, call):
        late_worker_session = self._late_worker_session(call)
        try:
            new_session = validate_worker_session(
                self.backend.reset_worker_session()
            )
            if new_session == late_worker_session or new_session in self._last_sequences:
                raise ProtocolError("worker reset did not identify a fresh worker session")
            with self._state:
                self._required_worker_session = new_session
                self._reset_error = None
        except Exception as error:
            LOGGER.error("native worker reset failed: %s", error)
            with self._state:
                self._reset_error = exception_text(error)[:512]
        finally:
            with self._state:
                if self._pending is call:
                    self._pending = None
                    self._state.notify_all()

    def _run(self):
        while True:
            call = self._queue.get()
            if call is None:
                return
            with self._state:
                cancelled = call.cancelled
            if not cancelled:
                try:
                    call.result = self.backend.infer(call.request)
                except BackendError as error:
                    call.error = error
                except Exception as error:
                    call.error = BackendError(
                        "backend_error",
                        exception_text(error),
                        request_id=call.request.request_id,
                    )
                with self._state:
                    cancelled = call.cancelled
                    if not cancelled:
                        # Publish completion under the same lock used by the
                        # timeout path, closing the timeout/late-result race.
                        call.done.set()
            if cancelled:
                # The late result is never returned and never advances freshness.
                self._reset_after_timeout(call)

    def wait_idle(self, timeout=1.0):
        """Testing/shutdown helper; never waits for an unbounded native call."""
        deadline = time.monotonic() + timeout
        with self._state:
            while self._pending is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._state.wait(remaining)
            return True

    def close(self):
        with self._state:
            if self._closed:
                return
            self._closed = True
            self._state.notify_all()
            if self._worker is not None:
                self._queue.put(None)
