# SPDX-License-Identifier: MIT
"""Edge TPU detector backend: a long-lived native server in the vendor chroot.

The TPU half is `edgetpu-run` in serve mode (tools/edgetpu-run.c,
TPU_SERVE=1): it registers one compiled graph through the stock runtime
(libedgetpu_util) and then answers framed requests on fd 3/4 with the raw
output tensors. This backend owns that process: it starts it inside the
chroot (through a fresh single-threaded launcher, never a fork of this
threaded process), checks its hello against the post-processing assets, and
turns each reply into the fixed 20x6 detection rows with the SSD
post-processing in ssd.py (bit-exact to the validated CPU post20 model).

A worker session is one server process. Any failed, short or late reply ends
the process; the next request (or the executor's reset after a timeout)
starts a new session with a fresh sequence. The server needs the TPU stack
running (modules, the vendor services and tpu-hold holding the boot's one
power-up); it does not start any of that itself.
"""
import logging
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import sys
import time
import uuid

import numpy as np

from .protocol import BackendError, InferenceRequest, NativeResult
from .ssd import SsdPostProcess

LOGGER = logging.getLogger(__name__)

HELLO = struct.Struct("<4sIII")
REQUEST = struct.Struct("<4sQI")
REPLY = struct.Struct("<4sQiI")

DEFAULT_ROOT = "/var/lib/omamobile-tpu/chroot"
DEFAULT_SERVER = "/vendor/bin/edgetpu-run-iova"
DEFAULT_PRELOAD = "/system/lib64/liblogstderr.so"
LIBRARY_PATH = (
    "/apex/com.android.tethering/lib64:/system_ext/lib64:/vendor/lib64:"
    "/system/lib64:/apex/com.android.runtime/lib64/bionic"
)
SERVER_ENV = {
    "TPU_INFER": "1",
    "TPU_SERVE": "1",
    "TPU_IOVA_ONLY": "1",
    "TPU_NO_TAGGING": "1",
    "TPU_NO_CLIENT_WAKELOCK": "1",
}


def _read_exact(fd, size, deadline):
    chunks = []
    while size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("native server reply timed out")
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            continue
        chunk = os.read(fd, min(size, 1 << 20))
        if not chunk:
            raise EOFError("native server closed its reply pipe")
        chunks.append(chunk)
        size -= len(chunk)
    return b"".join(chunks)


class TpuDetectionBackend:
    native = True

    def __init__(
        self,
        model,
        assets,
        root=DEFAULT_ROOT,
        server=DEFAULT_SERVER,
        preload=DEFAULT_PRELOAD,
        log_path=None,
        start_timeout_s=60.0,
        reply_grace_s=2.0,
        launcher=None,
    ):
        self.post = assets if isinstance(assets, SsdPostProcess) else SsdPostProcess(assets)
        self.model = model
        self.root = root
        self.server = server
        self.preload = preload
        self.log_path = log_path
        self.start_timeout_s = start_timeout_s
        self.reply_grace_s = reply_grace_s
        self.launcher = launcher or [
            sys.executable, "-I", str(Path(__file__).with_name("spawn.py"))
        ]
        self._proc = None
        self._req = None
        self._rsp = None
        self.worker_session = None
        self._sequence = 0
        self.input_bytes = None
        self.output_bytes = ()
        self.last_us = None

    # -- process management -------------------------------------------------
    def _env(self):
        env = {
            "LD_LIBRARY_PATH": LIBRARY_PATH,
            "PATH": "/system/bin:/vendor/bin",
            "ANDROID_ROOT": "/system",
            "ANDROID_DATA": "/data",
        }
        env.update(SERVER_ENV)
        if self.preload:
            env["LD_PRELOAD"] = self.preload
        return env

    def start(self):
        self.stop()
        req_r, req_w = os.pipe()
        rsp_r, rsp_w = os.pipe()
        log = self.log_path or os.devnull
        command = list(self.launcher) + [
            "--root", self.root, "--log", log, "--", self.server, self.model,
        ]
        # The launcher's environment is clean; the server's is passed as
        # arguments so no host process ever sees bionic's LD_PRELOAD.
        for key, value in self._env().items():
            command[len(self.launcher):len(self.launcher)] = ["--env", f"{key}={value}"]
        launcher_env = {"PATH": "/usr/bin:/bin"}
        errors = open(log, "ab") if self.log_path else subprocess.DEVNULL
        try:
            self._proc = subprocess.Popen(
                command,
                stdin=req_r,
                stdout=rsp_w,
                stderr=errors,
                env=launcher_env,
                close_fds=True,
                start_new_session=True,
            )
        finally:
            os.close(req_r)
            os.close(rsp_w)
            if errors is not subprocess.DEVNULL:
                errors.close()
        self._req, self._rsp = req_w, rsp_r
        deadline = time.monotonic() + self.start_timeout_s
        try:
            magic, version, input_bytes, outputs = HELLO.unpack(
                _read_exact(self._rsp, HELLO.size, deadline)
            )
            if magic != b"TPUS" or version != 1 or not 1 <= outputs <= 8:
                raise BackendError("native_start_failed", "native server sent a bad hello")
            sizes = struct.unpack(f"<{outputs}I", _read_exact(self._rsp, 4 * outputs, deadline))
        except (TimeoutError, EOFError, OSError) as error:
            self.stop()
            raise BackendError("native_start_failed", f"native server did not start: {error}")
        except BackendError:
            self.stop()
            raise
        if sizes[:2] != (self.post.boxes_bytes, self.post.scores_bytes):
            self.stop()
            raise BackendError(
                "native_start_failed",
                f"graph outputs {sizes} do not match the post-processing assets",
            )
        self.input_bytes = input_bytes
        self.output_bytes = sizes
        self.worker_session = "tpu-" + uuid.uuid4().hex[:16]
        self._sequence = 0
        LOGGER.info(
            "TPU server %d ready: session %s, input %d bytes, outputs %s",
            self._proc.pid, self.worker_session, input_bytes, list(sizes),
        )
        return self.worker_session

    def stop(self):
        for fd in (self._req, self._rsp):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self._req = self._rsp = None
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    LOGGER.error("TPU server %d did not exit", proc.pid)
        self.worker_session = None

    def alive(self):
        return self._proc is not None and self._proc.poll() is None

    def reset_worker_session(self):
        return self.start()

    def close(self):
        self.stop()

    # -- inference ----------------------------------------------------------
    def raw(self, frame, deadline=None):
        """Run one frame; return (session, sequence, [output arrays], us)."""
        if not self.alive():
            self.start()
        data = np.ascontiguousarray(frame, dtype=np.uint8).tobytes()
        if len(data) != self.input_bytes:
            raise BackendError(
                "input_shape_mismatch",
                f"input is {len(data)} bytes, the graph takes {self.input_bytes}",
            )
        self._sequence += 1
        sequence = self._sequence
        session = self.worker_session
        if deadline is None:
            deadline = time.monotonic() + 10
        deadline += self.reply_grace_s
        try:
            os.write(self._req, REQUEST.pack(b"TREQ", sequence, len(data)))
            view = memoryview(data)
            while view:
                written = os.write(self._req, view)
                view = view[written:]
            magic, echoed, status, us = REPLY.unpack(
                _read_exact(self._rsp, REPLY.size, deadline)
            )
            if magic != b"TRSP" or echoed != sequence:
                raise BackendError("native_protocol", "native server reply out of step")
            if status != 0:
                raise BackendError(
                    "tpu_request_failed",
                    f"TPU request failed with status {status}",
                    native_sequence=sequence,
                    worker_session=session,
                )
            payload = _read_exact(self._rsp, sum(self.output_bytes), deadline)
        except BackendError:
            self.stop()
            raise
        except (TimeoutError, EOFError, OSError) as error:
            self.stop()
            raise BackendError(
                "native_server_lost", str(error), native_sequence=sequence, worker_session=session
            )
        outputs, offset = [], 0
        for size in self.output_bytes:
            outputs.append(np.frombuffer(payload, np.uint8, size, offset))
            offset += size
        self.last_us = us
        return session, sequence, outputs, us

    def infer(self, request):
        if not isinstance(request, InferenceRequest):
            raise TypeError("TPU backend requires an InferenceRequest")
        try:
            session, sequence, outputs, _ = self.raw(request.tensor, request.deadline_monotonic)
        except BackendError as error:
            error.request_id = request.request_id
            raise
        detections, count = self.post(outputs[0], outputs[1])
        return NativeResult(
            detections,
            count,
            native_sequence=sequence,
            request_id=request.request_id,
            worker_session=session,
            source="native",
        )
