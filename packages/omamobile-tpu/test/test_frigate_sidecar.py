# SPDX-License-Identifier: MIT
"""Offline protocol/executor/Frigate tests; no native TPU execution."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import types
import unittest
from enum import Enum
from typing import Any
from unittest import mock

import numpy as np
from pydantic import BaseModel, ConfigDict

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE / "lib"))

from omamobile_tpu.client import (  # noqa: E402
    DetectorProtocolError,
    DetectorRemoteError,
    DetectorTimeout,
    ZmqDetectorClient,
)
from omamobile_tpu.executor import NativeExecutor  # noqa: E402
from omamobile_tpu.protocol import (  # noqa: E402
    DETECTION_BYTES,
    PROTOCOL_HEADER,
    BackendError,
    InferenceRequest,
    NativeError,
    NativeResult,
    ProtocolError,
    canonical_detections,
    decode_request,
    decode_response,
    encode_request,
    encode_response,
    safe_encode_response,
    validate_result,
)
from omamobile_tpu.sidecar import (  # noqa: E402
    RecordedDetectionBackend,
    SidecarServer,
    handle_message,
)


def load_frigate_adapter():
    """Stub only Frigate's two API modules; test the real adapter and pydantic."""
    frigate = types.ModuleType("frigate")
    detectors = types.ModuleType("frigate.detectors")
    plugins = types.ModuleType("frigate.detectors.plugins")
    api_module = types.ModuleType("frigate.detectors.detection_api")
    config_module = types.ModuleType("frigate.detectors.detector_config")

    class DetectionApi:
        pass

    class BaseDetectorConfig(BaseModel):
        model_config = ConfigDict(extra="allow", arbitrary_types_allowed=True)
        model: Any = None

    class ModelTypeEnum(str, Enum):
        ssd = "ssd"

    api_module.DetectionApi = DetectionApi
    config_module.BaseDetectorConfig = BaseDetectorConfig
    config_module.ModelTypeEnum = ModelTypeEnum
    sys.modules.update(
        {
            "frigate": frigate,
            "frigate.detectors": detectors,
            "frigate.detectors.plugins": plugins,
            "frigate.detectors.detection_api": api_module,
            "frigate.detectors.detector_config": config_module,
        }
    )
    name = "frigate.detectors.plugins.omamobile_tpu"
    spec = importlib.util.spec_from_file_location(name, PACKAGE / "frigate" / "omamobile_tpu.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ADAPTER = load_frigate_adapter()


def native_fixture():
    values = np.zeros((20, 6), dtype=np.float32)
    values[0] = [0.1, 0.2, 0.7, 0.8, 3, 0.9]
    values[1] = [0.15, 0.25, 0.55, 0.65, 7, 0.75]
    return values


def tensor_fixture(shape=(1, 2, 3, 3)):
    return np.arange(np.prod(shape), dtype=np.uint8).reshape(shape)


def request_fixture(request_id=0, tensor=None, client_session="client-a"):
    return InferenceRequest(
        request_id,
        client_session,
        tensor_fixture() if tensor is None else tensor,
    )


def result_fixture(request_id=0, sequence=1, worker="worker-a", source="native"):
    return NativeResult(
        native_fixture(),
        2,
        native_sequence=sequence,
        request_id=request_id,
        worker_session=worker if source == "native" else None,
        source=source,
    )


def model_config(width=3, height=2, model_type="ssd"):
    return types.SimpleNamespace(width=width, height=height, model_type=model_type)


def detector(endpoint, timeout=500, width=3, height=2, mode="native"):
    config = ADAPTER.OmamobileTpuDetectorConfig(
        type=ADAPTER.DETECTOR_KEY,
        model=model_config(width, height),
        endpoint=endpoint,
        timeout_ms=timeout,
        mode=mode,
    )
    return ADAPTER.OmamobileTpuDetector(config)


class EchoBackend:
    """Configurable native mock which echoes each request independently."""

    native = True

    def __init__(self, infer=None, reset=None):
        self.requests = []
        self.resets = 0
        self._infer = infer
        self._reset = reset

    def infer(self, request):
        self.requests.append(request)
        if self._infer is not None:
            return self._infer(request)
        return result_fixture(request.request_id)

    def reset_worker_session(self):
        self.resets += 1
        if self._reset is not None:
            return self._reset()
        return "worker-reset"


class ServerHarness:
    def __init__(self, testcase, backend, execution_timeout_ms=750):
        self.server = SidecarServer(
            backend,
            "tcp://127.0.0.1:*",
            poll_ms=5,
            execution_timeout_ms=execution_timeout_ms,
        )
        self.endpoint = self.server.bind()
        self.stop = threading.Event()
        self.errors = []
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        testcase.addCleanup(testcase.assertEqual, self.errors, [])
        testcase.addCleanup(self.close)

    def _run(self):
        try:
            self.server.serve_forever(self.stop)
        except Exception as error:
            self.errors.append(error)

    def wait_idle(self, timeout=1):
        return self.server.wait_idle(timeout)

    def close(self):
        self.stop.set()
        self.thread.join(2)
        self.server.wait_idle(1)
        self.server.close()
        if self.thread.is_alive():
            raise AssertionError("sidecar thread did not stop")


class ProtocolTests(unittest.TestCase):
    def test_fixed_layout_dtype_padding_echo_and_sequence(self):
        source = np.zeros((20, 12), dtype=np.float64)
        source[:, ::2] = native_fixture()
        source[2:, ::2] = 99
        result = result_fixture(2**64 - 2, 2**64 - 1)
        result.detections = source[:, ::2]
        response = encode_response(2**64 - 2, "client-a", result)
        self.assertEqual(len(response[2]), DETECTION_BYTES)
        decoded = decode_response(response, 2**64 - 2, "client-a")
        self.assertEqual(decoded.detections.shape, (20, 6))
        self.assertEqual(decoded.detections.dtype, np.dtype(np.float32))
        self.assertTrue(decoded.detections.flags.c_contiguous)
        np.testing.assert_array_equal(decoded.detections[:2], native_fixture()[:2])
        self.assertFalse(decoded.detections[2:].any())
        self.assertEqual(decoded.native_sequence, 2**64 - 1)
        self.assertEqual(decoded.worker_session, "worker-a")

    def test_request_carries_identity_and_contiguous_nhwc_bytes(self):
        source = np.arange(36, dtype=np.uint8).reshape(1, 2, 3, 6)
        request = encode_request(9, source[:, :, :, ::2], "client-a")
        metadata = json.loads(request[1])
        self.assertEqual(metadata["request_id"], 9)
        self.assertEqual(metadata["client_session"], "client-a")
        self.assertEqual(metadata["input"]["shape"], [1, 2, 3, 3])
        decoded = decode_request(request)
        self.assertEqual(decoded.request_id, 9)
        self.assertEqual(decoded.client_session, "client-a")
        np.testing.assert_array_equal(decoded.tensor, source[:, :, :, ::2])

    def test_bad_shape_payload_padding_and_response_identity_are_rejected(self):
        with self.assertRaisesRegex(ProtocolError, "shape"):
            canonical_detections(np.zeros((19, 6), np.float32), 0)
        response = encode_response(4, "client-a", result_fixture(4, 10))
        with self.assertRaisesRegex(ProtocolError, "identity"):
            decode_response(response, 5, "client-a")
        with self.assertRaisesRegex(ProtocolError, "identity"):
            decode_response(response, 4, "client-b")
        with self.assertRaisesRegex(ProtocolError, "480"):
            decode_response([response[0], response[1], response[2][:-4]], 4, "client-a")
        malformed = bytearray(response[2])
        malformed[2 * 6 * 4] = 1  # row 2 is beyond this fixture's count of 2
        with self.assertRaisesRegex(ProtocolError, "padding"):
            decode_response([response[0], response[1], bytes(malformed)], 4, "client-a")

    def test_native_success_requires_worker_and_nonnull_sequence(self):
        for sequence, worker in ((None, "worker-a"), (1, None)):
            with self.subTest(sequence=sequence, worker=worker):
                result = result_fixture(0, sequence, worker)
                with self.assertRaises(ProtocolError):
                    encode_response(0, "client-a", result)
        recorded = result_fixture(0, None, source="recorded")
        response = encode_response(0, "client-a", recorded)
        decoded = decode_response(response, 0, "client-a")
        self.assertEqual(decoded.source, "recorded")
        self.assertIsNone(decoded.native_sequence)

    def test_backend_echo_is_not_request_sequence_equivalence(self):
        result = result_fixture(request_id=3, sequence=9000)
        validate_result(3, result)
        result.request_id = 4
        with self.assertRaisesRegex(ProtocolError, "echo"):
            validate_result(3, result)

    def test_native_sequence_is_strictly_fresh_per_worker_epoch(self):
        high_water = {}
        first = result_fixture(0, 100, "worker-a")
        validate_result(0, first, high_water)
        high_water[first.worker_session] = first.native_sequence
        for sequence in (100, 99):
            with self.subTest(sequence=sequence):
                with self.assertRaisesRegex(ProtocolError, "newer"):
                    validate_result(1, result_fixture(1, sequence), high_water)
        restarted = result_fixture(2, 1, "worker-b")
        validate_result(2, restarted, high_water, "worker-b")
        high_water[restarted.worker_session] = restarted.native_sequence
        with self.assertRaisesRegex(ProtocolError, "newer"):
            validate_result(3, result_fixture(3, 100, "worker-a"), high_water)
        with self.assertRaisesRegex(ProtocolError, "post-reset"):
            validate_result(4, result_fixture(4, 2, "worker-c"), high_water, "worker-b")

    def test_error_is_sideband_and_payload_is_zero(self):
        result = NativeResult(
            native_fixture(),
            2,
            native_sequence=71,
            error=NativeError("native_fault", "recorded fault"),
            request_id=8,
            worker_session="worker-a",
        )
        response = encode_response(8, "client-a", result)
        decoded = decode_response(response, 8, "client-a")
        self.assertEqual(decoded.count, 0)
        self.assertEqual(decoded.native_sequence, 71)
        self.assertEqual(decoded.error.code, "native_fault")
        self.assertFalse(decoded.detections.any())


class ExecutorTests(unittest.TestCase):
    def executor(self, backend, timeout=100):
        executor = NativeExecutor(backend, timeout)
        self.addCleanup(executor.close)
        return executor

    def test_request_id_deadline_propagation_and_echo_validation(self):
        seen = []

        def mismatched(request):
            seen.append(request)
            return result_fixture(request.request_id + 1)

        backend = EchoBackend(mismatched)
        executor = self.executor(backend)
        with self.assertRaisesRegex(ProtocolError, "echo"):
            executor.execute(request_fixture(44))
        self.assertEqual(seen[0].request_id, 44)
        self.assertEqual(seen[0].client_session, "client-a")
        self.assertIsNotNone(seen[0].deadline_monotonic)
        self.assertIsNotNone(seen[0].cancel_event)

        backend = EchoBackend(lambda request: BackendError("x", "y"))
        executor = self.executor(backend)
        # Raise the error from infer, rather than returning it as a result.
        backend._infer = lambda request: (_ for _ in ()).throw(
            BackendError("bad", "bad", request_id=request.request_id + 1)
        )
        with self.assertRaisesRegex(ProtocolError, "echo"):
            executor.execute(request_fixture(45))

    def test_executor_enforces_sequence_freshness_across_calls(self):
        responses = (
            lambda request: result_fixture(request.request_id, 5, "worker-a"),
            lambda request: result_fixture(request.request_id, 5, "worker-a"),
            lambda request: result_fixture(request.request_id, 1, "worker-b"),
        )
        backend = EchoBackend(lambda request: responses[request.request_id](request))
        executor = self.executor(backend)
        self.assertEqual(executor.execute(request_fixture(0)).native_sequence, 5)
        with self.assertRaisesRegex(ProtocolError, "newer"):
            executor.execute(request_fixture(1))
        restarted = executor.execute(request_fixture(2))
        self.assertEqual(restarted.worker_session, "worker-b")
        self.assertEqual(restarted.native_sequence, 1)

    def test_broken_exception_string_cannot_kill_executor(self):
        class BadStringError(Exception):
            def __str__(self):
                raise RuntimeError("broken string")

        calls = []

        def fail_then_recover(request):
            calls.append(request.request_id)
            if len(calls) == 1:
                raise BadStringError()
            return result_fixture(request.request_id, 8)

        executor = self.executor(EchoBackend(fail_then_recover))
        with self.assertRaises(BackendError) as caught:
            executor.execute(request_fixture(0))
        self.assertEqual(caught.exception.code, "backend_error")
        self.assertEqual(caught.exception.message, "unprintable backend error")
        self.assertEqual(executor.execute(request_fixture(1)).native_sequence, 8)

    def test_one_outstanding_request_is_never_queued(self):
        started = threading.Event()
        release = threading.Event()
        calls = []

        def blocking(request):
            calls.append(request.request_id)
            started.set()
            release.wait(1)
            return result_fixture(request.request_id, 10)

        backend = EchoBackend(blocking)
        executor = self.executor(backend, 500)
        first_result = []

        def run_first():
            first_result.append(executor.execute(request_fixture(0)))

        thread = threading.Thread(target=run_first)
        thread.start()
        self.assertTrue(started.wait(0.5))
        with self.assertRaises(BackendError) as caught:
            executor.execute(request_fixture(1))
        self.assertEqual(caught.exception.code, "busy")
        release.set()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(calls, [0])
        self.assertEqual(first_result[0].native_sequence, 10)

    def test_timeout_quarantines_late_result_and_requires_fresh_worker(self):
        started = threading.Event()
        release = threading.Event()
        calls = []

        def blocking(request):
            calls.append(request.request_id)
            if len(calls) == 1:
                started.set()
                release.wait(1)
                return result_fixture(request.request_id, 999, "worker-a")
            return result_fixture(request.request_id, 1, "worker-b")

        backend = EchoBackend(blocking, reset=lambda: "worker-b")
        executor = self.executor(backend, 25)
        with self.assertRaises(BackendError) as caught:
            executor.execute(request_fixture(0))
        self.assertEqual(caught.exception.code, "native_timeout")
        self.assertTrue(backend.requests[0].cancel_event.is_set())
        self.assertTrue(started.is_set())
        with self.assertRaises(BackendError) as caught:
            executor.execute(request_fixture(1))
        self.assertEqual(caught.exception.code, "worker_reset_pending")
        release.set()
        self.assertTrue(executor.wait_idle(1))
        recovered = executor.execute(request_fixture(1))
        self.assertEqual(recovered.worker_session, "worker-b")
        self.assertEqual(recovered.native_sequence, 1)
        self.assertEqual(recovered.request_id, 1)
        self.assertEqual(backend.resets, 1)

    def test_reused_worker_session_cannot_reset_sequence_epoch(self):
        release = threading.Event()

        def blocking(request):
            release.wait(1)
            return result_fixture(request.request_id, 50, "worker-a")

        backend = EchoBackend(blocking, reset=lambda: "worker-a")
        executor = self.executor(backend, 20)
        with self.assertRaises(BackendError) as caught:
            executor.execute(request_fixture(0))
        self.assertEqual(caught.exception.code, "native_timeout")
        release.set()
        self.assertTrue(executor.wait_idle(1))
        with self.assertRaises(BackendError) as caught:
            executor.execute(request_fixture(1))
        self.assertEqual(caught.exception.code, "worker_reset_failed")


class FrigateRoundTripTests(unittest.TestCase):
    def test_non_ssd_model_is_rejected_during_config_validation(self):
        with self.assertRaisesRegex(ValueError, "only SSD model_type"):
            ADAPTER.OmamobileTpuDetectorConfig(
                type=ADAPTER.DETECTOR_KEY,
                model=model_config(model_type="yolox"),
            )

    def test_non_ssd_model_is_rejected_during_root_model_assignment(self):
        config = ADAPTER.OmamobileTpuDetectorConfig(type=ADAPTER.DETECTOR_KEY)
        with self.assertRaisesRegex(ValueError, "only SSD model_type"):
            config.model = model_config(model_type="yolox")

    def test_layout_metadata_and_request_propagation(self):
        backend = EchoBackend(lambda request: result_fixture(request.request_id, 4242))
        harness = ServerHarness(self, backend)
        client = detector(harness.endpoint)
        self.addCleanup(client.close)
        tensor = tensor_fixture()
        output = client.detect_raw(tensor)
        self.assertEqual(output.shape, (20, 6))
        self.assertEqual(output.dtype, np.float32)
        self.assertTrue(output.flags.c_contiguous)
        expected = np.zeros((20, 6), np.float32)
        expected[:2, 0] = native_fixture()[:2, 4]
        expected[:2, 1] = native_fixture()[:2, 5]
        expected[:2, 2:6] = native_fixture()[:2, 0:4]
        np.testing.assert_array_equal(output, expected)
        metadata = client.last_native_metadata
        self.assertEqual(metadata["request_id"], 0)
        self.assertEqual(metadata["native_sequence"], 4242)
        self.assertEqual(metadata["worker_session"], "worker-a")
        self.assertEqual(metadata["source"], "native")
        self.assertIsNone(metadata["error"])
        self.assertEqual(backend.requests[0].request_id, 0)
        self.assertNotEqual(backend.requests[0].request_id, 4242)
        np.testing.assert_array_equal(backend.requests[0].tensor, tensor)

    def test_recorded_test_mode_rejects_native_results(self):
        harness = ServerHarness(self, EchoBackend())
        client = detector(harness.endpoint, mode="recorded-test")
        self.addCleanup(client.close)
        with self.assertRaisesRegex(
            DetectorProtocolError,
            "recorded-test mode requires recorded results, got native",
        ):
            client.detect_raw(tensor_fixture())

    def test_remote_native_error_reaches_adapter_with_identity(self):
        def fail(request):
            raise BackendError(
                "native_fault",
                "mock failure",
                native_sequence=9001,
                request_id=request.request_id,
                worker_session="worker-a",
            )

        harness = ServerHarness(self, EchoBackend(fail))
        client = detector(harness.endpoint)
        self.addCleanup(client.close)
        with self.assertRaises(DetectorRemoteError) as caught:
            client.detect_raw(tensor_fixture())
        self.assertEqual(caught.exception.code, "native_fault")
        self.assertEqual(caught.exception.native_sequence, 9001)
        self.assertEqual(caught.exception.request_id, 0)
        self.assertEqual(client.last_native_metadata["worker_session"], "worker-a")

    def test_client_timeout_rotates_session_and_late_reply_cannot_poison_next(self):
        release = threading.Event()
        calls = []

        def blocking(request):
            calls.append(request)
            if len(calls) == 1:
                release.wait(1)
                return result_fixture(request.request_id, 999, "worker-a")
            return result_fixture(request.request_id, 1, "worker-b")

        backend = EchoBackend(blocking, reset=lambda: "worker-b")
        harness = ServerHarness(self, backend, execution_timeout_ms=60)
        client = ZmqDetectorClient(harness.endpoint, timeout_ms=10)
        self.addCleanup(client.close)
        old_session = client.client_session
        with self.assertRaises(DetectorTimeout):
            client.detect(tensor_fixture())
        self.assertNotEqual(client.client_session, old_session)
        self.assertEqual(client.last_native_metadata["client_session"], old_session)
        release.set()
        client.timeout_ms = 500
        # The old worker may still be resetting; bounded rejection is safe and
        # must not be mistaken for the late request-0 result.
        for _ in range(100):
            try:
                result = client.detect(tensor_fixture())
                break
            except DetectorRemoteError as error:
                self.assertIn(error.code, ("native_timeout", "worker_reset_pending"))
                time.sleep(0.005)
        else:
            self.fail("post-timeout worker did not recover")
        self.assertEqual(result.request_id, client.last_request_id)
        self.assertGreater(result.request_id, 0)  # request IDs do not reset with sessions
        self.assertEqual(result.native_sequence, 1)
        self.assertEqual(result.worker_session, "worker-b")

    def test_server_deadline_returns_native_timeout_before_client_timeout(self):
        backend = EchoBackend(
            lambda request: (time.sleep(0.08), result_fixture(request.request_id))[1],
            reset=lambda: "worker-b",
        )
        harness = ServerHarness(self, backend, execution_timeout_ms=20)
        client = ZmqDetectorClient(harness.endpoint, timeout_ms=500)
        self.addCleanup(client.close)
        with self.assertRaises(DetectorRemoteError) as caught:
            client.detect(tensor_fixture())
        self.assertEqual(caught.exception.code, "native_timeout")
        self.assertTrue(harness.wait_idle(1))

    def test_invalid_backend_output_becomes_protocol_error_not_death(self):
        backend = EchoBackend(
            lambda request: NativeResult(
                np.zeros((19, 6), np.float32),
                0,
                native_sequence=8,
                request_id=request.request_id,
                worker_session="worker-a",
            )
        )
        harness = ServerHarness(self, backend)
        client = ZmqDetectorClient(harness.endpoint, timeout_ms=500)
        self.addCleanup(client.close)
        with self.assertRaises(DetectorRemoteError) as caught:
            client.detect(tensor_fixture())
        self.assertEqual(caught.exception.code, "protocol_error")
        self.assertIn("shape", caught.exception.args[0])

    def test_oversized_invalid_error_is_sanitized_and_next_call_works(self):
        calls = []

        def invalid_then_valid(request):
            calls.append(request.request_id)
            if len(calls) == 1:
                raise BackendError(
                    object(),
                    "x" * 10000 + "\ud800",
                    request_id=request.request_id,
                )
            return result_fixture(request.request_id, 2)

        harness = ServerHarness(self, EchoBackend(invalid_then_valid))
        client = ZmqDetectorClient(harness.endpoint, timeout_ms=500)
        self.addCleanup(client.close)
        with self.assertRaises(DetectorRemoteError) as caught:
            client.detect(tensor_fixture())
        self.assertEqual(caught.exception.code, "backend_error")
        self.assertLessEqual(len(caught.exception.args[0]), 4200)
        result = client.detect(tensor_fixture())
        self.assertEqual(result.native_sequence, 2)

    def test_client_independently_rejects_stale_native_sequence(self):
        import zmq

        context = zmq.Context()
        socket = context.socket(zmq.REP)
        socket.setsockopt(zmq.LINGER, 0)
        socket.bind("tcp://127.0.0.1:*")
        endpoint = socket.getsockopt(zmq.LAST_ENDPOINT).decode()
        self.addCleanup(context.term)
        self.addCleanup(socket.close, linger=0)

        def raw_server():
            for index in range(2):
                frames = socket.recv_multipart()
                request = decode_request(frames)
                socket.send_multipart(
                    encode_response(
                        request.request_id,
                        request.client_session,
                        result_fixture(request.request_id, 5, "worker-a"),
                    )
                )

        thread = threading.Thread(target=raw_server)
        thread.start()
        client = ZmqDetectorClient(endpoint, timeout_ms=500)
        self.addCleanup(client.close)
        self.assertEqual(client.detect(tensor_fixture()).native_sequence, 5)
        with self.assertRaisesRegex(DetectorProtocolError, "newer"):
            client.detect(tensor_fixture())
        thread.join(1)
        self.assertFalse(thread.is_alive())


class RecordedBackendTests(unittest.TestCase):
    def manifest(self, tensor):
        native = native_fixture()
        output_hash = hashlib.sha256(native.astype("<f4").tobytes()).hexdigest()
        height, width = tensor.shape[1:3]
        return {
            "models": {"raw": {"input": {"shape": list(tensor.shape), "dtype": "|u1"}}},
            "decode": {
                "pixel_format": "rgb24",
                "layout": "HWC",
                "dtype": "uint8",
                "width": width,
                "height": height,
                "input_sha256_encoding": "C-order RGB bytes",
            },
            "detections": {
                "dtype": "float32",
                "shape": [20, 6],
                "layout": ["ymin", "xmin", "ymax", "xmax", "class_id", "score"],
                "sha256_encoding": "C-order little-endian float32 bytes",
            },
            "frames": [
                {
                    "index": 0,
                    "input_sha256": hashlib.sha256(tensor.tobytes()).hexdigest(),
                    "raw_post20_sha256": output_hash,
                    "detect20_sha256": output_hash,
                    "raw_outputs_sha256": {"Squeeze": "0" * 64},
                    "max_abs_diff": 0,
                    "raw_post20_count": 2,
                    "raw_post20_detections": native.tolist(),
                    "exact": True,
                }
            ],
        }

    def test_exact_recorded_input_replays_and_unknown_input_errors(self):
        tensor = tensor_fixture()
        backend = RecordedDetectionBackend(self.manifest(tensor))
        result = backend.infer(request_fixture(12, tensor))
        self.assertEqual(result.source, "recorded")
        self.assertEqual(result.request_id, 12)
        np.testing.assert_array_equal(result.detections, native_fixture())
        with self.assertRaises(BackendError) as caught:
            backend.infer(request_fixture(13, np.zeros_like(tensor)))
        self.assertEqual(caught.exception.code, "unknown_input")
        self.assertEqual(caught.exception.request_id, 13)

    def test_request_shape_is_part_of_keyed_lookup(self):
        tensor = tensor_fixture()
        backend = RecordedDetectionBackend(self.manifest(tensor))
        reshaped = tensor.reshape(1, 3, 2, 3).copy()
        self.assertEqual(hashlib.sha256(tensor.tobytes()).hexdigest(), hashlib.sha256(reshaped.tobytes()).hexdigest())
        with self.assertRaises(BackendError) as caught:
            backend.infer(request_fixture(14, reshaped))
        self.assertEqual(caught.exception.code, "input_shape_mismatch")

    def test_manifest_requires_exact_true_and_complete_descriptor(self):
        tensor = tensor_fixture()
        cases = []
        missing_exact = self.manifest(tensor)
        del missing_exact["frames"][0]["exact"]
        cases.append(missing_exact)
        false_exact = self.manifest(tensor)
        false_exact["frames"][0]["exact"] = False
        cases.append(false_exact)
        missing_descriptor = self.manifest(tensor)
        del missing_descriptor["detections"]
        cases.append(missing_descriptor)
        wrong_encoding = self.manifest(tensor)
        wrong_encoding["detections"]["sha256_encoding"] = "native-endian"
        cases.append(wrong_encoding)
        for manifest in cases:
            with self.subTest(case=cases.index(manifest)):
                with self.assertRaises(ValueError):
                    RecordedDetectionBackend(manifest)

    def test_manifest_hashes_and_output_evidence_are_verified(self):
        tensor = tensor_fixture()
        cases = []
        bad_input = self.manifest(tensor)
        bad_input["frames"][0]["input_sha256"] = "X" * 64
        cases.append(bad_input)
        missing_output = self.manifest(tensor)
        del missing_output["frames"][0]["raw_post20_sha256"]
        cases.append(missing_output)
        wrong_output = self.manifest(tensor)
        wrong_output["frames"][0]["raw_post20_sha256"] = "0" * 64
        cases.append(wrong_output)
        wrong_reference = self.manifest(tensor)
        wrong_reference["frames"][0]["detect20_sha256"] = "0" * 64
        cases.append(wrong_reference)
        bad_raw = self.manifest(tensor)
        bad_raw["frames"][0]["raw_outputs_sha256"]["Squeeze"] = "bad"
        cases.append(bad_raw)
        nonzero_diff = self.manifest(tensor)
        nonzero_diff["frames"][0]["max_abs_diff"] = 0.1
        cases.append(nonzero_diff)
        for index, manifest in enumerate(cases):
            with self.subTest(case=index):
                with self.assertRaises(ValueError):
                    RecordedDetectionBackend(manifest)

    def test_manifest_decode_binding_and_zero_padding_are_enforced(self):
        tensor = tensor_fixture()
        wrong_width = self.manifest(tensor)
        wrong_width["decode"]["width"] += 1
        with self.assertRaisesRegex(ValueError, "decode"):
            RecordedDetectionBackend(wrong_width)
        bad_padding = self.manifest(tensor)
        bad_padding["frames"][0]["raw_post20_count"] = 1
        with self.assertRaisesRegex(ValueError, "padding|hash"):
            RecordedDetectionBackend(bad_padding)

    def test_production_native_mode_rejects_recorded_replay(self):
        tensor = tensor_fixture()
        backend = RecordedDetectionBackend(self.manifest(tensor))
        harness = ServerHarness(self, backend)
        config = ADAPTER.OmamobileTpuDetectorConfig(
            type=ADAPTER.DETECTOR_KEY,
            model=model_config(),
            endpoint=harness.endpoint,
        )
        self.assertEqual(config.mode, "native")
        client = ADAPTER.OmamobileTpuDetector(config)
        self.addCleanup(client.close)
        with self.assertRaisesRegex(
            DetectorProtocolError, "native mode requires native results, got recorded"
        ):
            client.detect_raw(tensor)

    def test_explicit_recorded_test_mode_replays_with_explicit_source(self):
        tensor = tensor_fixture()
        backend = RecordedDetectionBackend(self.manifest(tensor))
        harness = ServerHarness(self, backend)
        client = detector(harness.endpoint, mode="recorded-test")
        self.addCleanup(client.close)
        output = client.detect_raw(tensor)
        self.assertEqual(client.last_native_metadata["source"], "recorded")
        self.assertIsNone(client.last_native_metadata["native_sequence"])
        self.assertEqual(output[1, 0], 7)

    @unittest.skipUnless(
        (ROOT / "out/bench/raw-post20-smoke.json").exists()
        and (ROOT / "out/bench/coco20.mp4").exists()
        and shutil.which("ffmpeg"),
        "local recorded CPU fixture or ffmpeg is unavailable",
    )
    def test_repository_recorded_cpu_tensor_exactly(self):
        with (ROOT / "out/bench/raw-post20-smoke.json").open(encoding="utf-8") as source:
            manifest = json.load(source)
        decode = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(ROOT / "out/bench/coco20.mp4"),
                "-frames:v", "1", "-vf", "scale=300:300", "-f", "rawvideo",
                "-pix_fmt", "rgb24", "pipe:1",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        tensor = np.frombuffer(decode.stdout, np.uint8).reshape(1, 300, 300, 3)
        backend = RecordedDetectionBackend(manifest)
        harness = ServerHarness(self, backend)
        client = detector(harness.endpoint, width=300, height=300, mode="recorded-test")
        self.addCleanup(client.close)
        output = client.detect_raw(tensor)
        native = np.asarray(manifest["frames"][0]["raw_post20_detections"], np.float32)
        expected = np.zeros((20, 6), np.float32)
        count = manifest["frames"][0]["raw_post20_count"]
        expected[:count, 0] = native[:count, 4]
        expected[:count, 1] = native[:count, 5]
        expected[:count, 2:6] = native[:count, 0:4]
        np.testing.assert_array_equal(output, expected)
        self.assertEqual(client.last_native_metadata["source"], "recorded")


class MessageErrorTests(unittest.TestCase):
    def test_malformed_payload_preserves_valid_request_identity(self):
        frames = encode_request(77, tensor_fixture(), "client-a")
        frames[2] = frames[2][:-1]
        backend = EchoBackend()
        response = handle_message(backend, frames)
        metadata = json.loads(response[1])
        self.assertEqual(response[0], PROTOCOL_HEADER)
        self.assertEqual(metadata["request_id"], 77)
        self.assertEqual(metadata["client_session"], "client-a")
        self.assertEqual(metadata["error"]["code"], "protocol_error")
        self.assertEqual(metadata["count"], 0)
        self.assertFalse(np.frombuffer(response[2], dtype="<f4").any())
        self.assertEqual(backend.requests, [])

    def test_valid_request_id_survives_independently_bad_session(self):
        frames = encode_request(78, tensor_fixture(), "client-a")
        metadata = json.loads(frames[1])
        metadata["client_session"] = None
        frames[1] = json.dumps(metadata).encode()
        response = handle_message(EchoBackend(), frames)
        reply = json.loads(response[1])
        self.assertEqual(reply["request_id"], 78)
        self.assertIsNone(reply["client_session"])
        self.assertEqual(reply["error"]["code"], "protocol_error")

    def test_unrecoverable_identity_still_returns_bounded_protocol_error(self):
        response = handle_message(EchoBackend(), [b"wrong"])
        metadata = json.loads(response[1])
        self.assertIsNone(metadata["request_id"])
        self.assertEqual(metadata["status"], "error")
        self.assertEqual(len(response[2]), DETECTION_BYTES)

    def test_final_response_encoding_has_static_guard(self):
        result = result_fixture(88, 1)
        with mock.patch("omamobile_tpu.protocol.encode_response", side_effect=RuntimeError("boom")):
            response = safe_encode_response(88, "client-a", result)
        decoded = decode_response(response, 88, "client-a")
        self.assertEqual(decoded.error.code, "protocol_error")
        self.assertEqual(decoded.error.message, "response encoding failed")
        self.assertFalse(decoded.detections.any())


if __name__ == "__main__":
    unittest.main(verbosity=2)
