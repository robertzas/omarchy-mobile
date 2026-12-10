# SPDX-License-Identifier: MIT
"""Guarded ZMQ sidecar: Edge TPU inference, or recorded CPU replay for tests."""
import argparse
import logging
import signal
import threading

import numpy as np

from .executor import NativeExecutor
from .protocol import (
    BackendError,
    NativeError,
    NativeResult,
    ProtocolError,
    decode_request,
    exception_text,
    recover_request_identity,
    safe_encode_response,
    validate_result,
    zero_error_result,
)
from .recorded import RecordedDetectionBackend

LOGGER = logging.getLogger(__name__)


def _error_result(error):
    return NativeResult(
        np.zeros((20, 6), np.float32),
        0,
        native_sequence=error.native_sequence,
        error=NativeError(error.code, error.message),
        request_id=error.request_id,
        worker_session=error.worker_session,
        source=error.source,
    )


def handle_message(backend, frames, executor=None, execution_timeout_ms=750):
    """Return a bounded response for every request and every backend failure."""
    request_id, client_session = recover_request_identity(frames)
    owned_executor = None
    try:
        request = decode_request(frames)
        request_id, client_session = request.request_id, request.client_session
        if getattr(backend, "native", True):
            if executor is None:
                owned_executor = NativeExecutor(backend, execution_timeout_ms)
                executor = owned_executor
            result = executor.execute(request)
        else:
            result = validate_result(request.request_id, backend.infer(request))
        return safe_encode_response(request_id, client_session, result)
    except ProtocolError as error:
        result = zero_error_result(
            "protocol_error", str(error), request_id=request_id
        )
    except BackendError as error:
        if error.request_id != request_id:
            result = zero_error_result(
                "protocol_error",
                "backend error request_id echo does not match",
                request_id=request_id,
            )
        else:
            result = _error_result(error)
    except Exception as error:
        LOGGER.exception("detector backend/request handling failed")
        result = zero_error_result(
            "backend_error", exception_text(error), request_id=request_id
        )
    finally:
        if owned_executor is not None:
            owned_executor.close()
    return safe_encode_response(request_id, client_session, result)


class SidecarServer:
    def __init__(
        self,
        backend,
        endpoint,
        poll_ms=100,
        execution_timeout_ms=750,
    ):
        if (
            isinstance(poll_ms, bool)
            or not isinstance(poll_ms, int)
            or not 1 <= poll_ms <= 60000
        ):
            raise ValueError("poll_ms must be an integer from 1 through 60000")
        import zmq

        self._zmq = zmq
        self.backend = backend
        self.executor = (
            NativeExecutor(backend, execution_timeout_ms)
            if getattr(backend, "native", True)
            else None
        )
        self.requested_endpoint = endpoint
        self.endpoint = None
        self.poll_ms = poll_ms
        self._context = None
        self._socket = None

    def bind(self):
        if self._socket is not None:
            return self.endpoint
        self._context = self._zmq.Context()
        self._socket = self._context.socket(self._zmq.REP)
        self._socket.setsockopt(self._zmq.LINGER, 0)
        self._socket.bind(self.requested_endpoint)
        self.endpoint = self._socket.getsockopt(self._zmq.LAST_ENDPOINT).decode("ascii")
        return self.endpoint

    def serve_forever(self, stop_event=None):
        self.bind()
        stop_event = stop_event or threading.Event()
        while not stop_event.is_set():
            try:
                if not self._socket.poll(self.poll_ms):
                    continue
                request = self._socket.recv_multipart()
                try:
                    response = handle_message(self.backend, request, self.executor)
                except Exception as error:  # last-resort loop guard
                    LOGGER.exception("unexpected guarded reply failure")
                    request_id, client_session = recover_request_identity(request)
                    response = safe_encode_response(
                        request_id,
                        client_session,
                        zero_error_result(
                            "backend_error", exception_text(error), request_id=request_id
                        ),
                    )
                self._socket.send_multipart(response)
            except self._zmq.ZMQError as error:
                if stop_event.is_set() or self._socket is None:
                    break
                raise error

    def wait_idle(self, timeout=1.0):
        return self.executor is None or self.executor.wait_idle(timeout)

    def close(self):
        if self.executor is not None:
            self.executor.close()
        if self._socket is not None:
            self._socket.close(linger=0)
            self._socket = None
        if self._context is not None:
            self._context.term()
            self._context = None


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="ipc:///run/omamobile/tpu-detector.ipc")
    parser.add_argument(
        "--backend",
        choices=("tpu", "recorded"),
        default="tpu",
        help="tpu: run the model on the Edge TPU; recorded: replay a manifest (tests)",
    )
    parser.add_argument(
        "--recorded-manifest",
        help="validate-raw-post20 JSON manifest; exact input hashes select replies",
    )
    parser.add_argument(
        "--model",
        default="/tmp/detect-raw.dgc0",
        help="compiled graph, as a path inside the chroot",
    )
    parser.add_argument(
        "--assets",
        default="/var/lib/omamobile-tpu/models/ssd-post.json",
        help="SSD post-processing assets (tools/tpu-detector-assets.py)",
    )
    parser.add_argument("--root", default="/var/lib/omamobile-tpu/chroot")
    parser.add_argument("--server", default="/vendor/bin/edgetpu-run-iova")
    parser.add_argument("--server-log", default="/run/omamobile/tpu-server.log")
    parser.add_argument(
        "--poll-ms",
        type=int,
        default=100,
        help="sidecar receive/shutdown poll interval",
    )
    parser.add_argument(
        "--execution-timeout-ms",
        type=int,
        default=750,
        help="native watchdog deadline; recorded replay does not execute a model",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if not 1 <= args.poll_ms <= 60000:
        raise SystemExit("--poll-ms must be from 1 through 60000")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    if args.backend == "recorded":
        if not args.recorded_manifest:
            raise SystemExit("--backend recorded needs --recorded-manifest")
        backend = RecordedDetectionBackend(args.recorded_manifest)
        what = "recorded-tensor replay; no inference is executed"
    else:
        from .tpu import TpuDetectionBackend

        backend = TpuDetectionBackend(
            args.model, args.assets, root=args.root, server=args.server,
            log_path=args.server_log,
        )
        backend.start()
        what = "Edge TPU inference"
    server = SidecarServer(
        backend,
        args.endpoint,
        args.poll_ms,
        execution_timeout_ms=args.execution_timeout_ms,
    )
    LOGGER.info("detector sidecar listening at %s: %s", server.bind(), what)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        server.serve_forever(stop)
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if hasattr(backend, "close"):
            backend.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
