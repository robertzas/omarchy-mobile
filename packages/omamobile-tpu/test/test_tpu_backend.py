# SPDX-License-Identifier: MIT
"""SSD post-processing and the TPU backend's process protocol, without a phone.

The TPU server is replaced by a Python fake that speaks the same framed
protocol on fd 0/1 (the launcher normally hands them over as fd 3/4).
"""
import os
from pathlib import Path
import struct
import sys
import tempfile
import textwrap
import time
import unittest

import numpy as np

from omamobile_tpu.protocol import BackendError, InferenceRequest, NativeResult
from omamobile_tpu.ssd import SsdPostProcess
from omamobile_tpu.tpu import TpuDetectionBackend

# Synthetic assets: 4 anchors, 3 classes (+ background); anchor quant 1/100.
ANCHORS = [[50, 50, 20, 20], [52, 52, 20, 20], [20, 80, 10, 10], [80, 20, 30, 30]]


def assets(**over):
    a = {
        "num_classes": 3,
        "max_detections": 3,
        "max_classes_per_detection": 1,
        "use_regular_nms": False,
        "nms_iou_threshold": 0.5,
        "nms_score_threshold": 1e-8,
        "y_scale": 10.0, "x_scale": 10.0, "h_scale": 5.0, "w_scale": 5.0,
        "boxes_quant": [0.1, 128],
        "scores_quant": [1 / 256, 0],
        "anchors_quant": [0.01, 0],
        "anchors": ANCHORS,
    }
    a.update(over)
    return a


def reference(post, boxes_q, scores_q):
    """A plain-loop rendering of TFLite's fast NMS, for cross-checking."""
    n = len(ANCHORS)
    boxes = post.decode(boxes_q)
    s = scores_q.reshape(n, post.num_classes + 1)[:, 1:]
    cand = []
    for i in range(n):
        c = int(np.argmax(s[i]))
        score = post._score_lut[s[i, c]]
        if score >= post.score_threshold:
            cand.append((score, i, c))
    cand.sort(key=lambda t: -t[0])  # stable
    out, alive = [], [True] * len(cand)
    for k, (score, i, c) in enumerate(cand):
        if not alive[k]:
            continue
        out.append((i, c, score))
        if len(out) == post.max_detections:
            break
        for m in range(k + 1, len(cand)):
            j = cand[m][1]
            a, b = boxes[i], boxes[j]
            ai = (a[2] - a[0]) * (a[3] - a[1]); aj = (b[2] - b[0]) * (b[3] - b[1])
            if ai <= 0 or aj <= 0:
                continue
            ih = max(min(a[2], b[2]) - max(a[0], b[0]), 0)
            iw = max(min(a[3], b[3]) - max(a[1], b[1]), 0)
            if ih * iw / (ai + aj - ih * iw) > post.iou_threshold:
                alive[m] = False
    return out


class SsdTests(unittest.TestCase):
    def test_decode_zero_encoding_is_the_anchor(self):
        post = SsdPostProcess(assets())
        boxes = post.decode(np.full((4, 4), 128, np.uint8))
        np.testing.assert_allclose(boxes[0], [0.4, 0.4, 0.6, 0.6], atol=1e-6)

    def test_overlapping_boxes_are_suppressed_and_order_is_by_score(self):
        post = SsdPostProcess(assets())
        boxes = np.full((4, 4), 128, np.uint8)
        scores = np.zeros((4, 4), np.uint8)
        scores[0, 2] = 200  # anchor 0, class 1
        scores[1, 1] = 220  # anchor 1 overlaps anchor 0 and scores higher
        scores[2, 3] = 100
        scores[3, 3] = 0    # below threshold: dropped
        det, count = post(boxes, scores)
        self.assertEqual(count, 2)
        self.assertEqual(det[0, 4], 0)  # anchor 1's class 0 wins
        self.assertAlmostEqual(float(det[0, 5]), 220 / 256)
        self.assertEqual(det[1, 4], 2)
        self.assertTrue(np.all(det[2] == 0))
        ref = reference(post, boxes, scores)
        self.assertEqual([r[1] for r in ref], [int(det[k, 4]) for k in range(count)])

    def test_random_inputs_match_the_reference(self):
        rng = np.random.default_rng(7)
        post = SsdPostProcess(assets(max_detections=4))
        for _ in range(200):
            boxes = rng.integers(0, 256, (4, 4), dtype=np.uint8)
            scores = rng.integers(0, 256, (4, 4), dtype=np.uint8)
            det, count = post(boxes, scores)
            ref = reference(post, boxes, scores)
            self.assertEqual(count, len(ref))
            decoded = post.decode(boxes)
            for k, (i, c, score) in enumerate(ref):
                np.testing.assert_array_equal(det[k, :4], decoded[i])
                self.assertEqual(det[k, 4], c)
                self.assertEqual(det[k, 5], score)

    def test_ties_keep_the_lower_class_and_anchor(self):
        post = SsdPostProcess(assets())
        boxes = np.full((4, 4), 128, np.uint8)
        scores = np.zeros((4, 4), np.uint8)
        scores[2, 1] = scores[2, 3] = 90
        scores[3, 2] = 90
        det, count = post(boxes, scores)
        self.assertEqual(count, 2)
        self.assertEqual((det[0, 4], det[1, 4]), (0, 1))

    def test_block_nms_matches_the_row_loop(self):
        # Many clustered anchors so NMS suppresses a lot; some boxes with no
        # area. Small blocks force the continuation past the block, the
        # default block covers everything: both must select exactly what the
        # one-row-at-a-time loop selects, bit for bit.
        rng = np.random.default_rng(11)
        n = 300
        centres = rng.integers(20, 80, (6, 2))
        anchors = []
        for i in range(n):
            cy, cx = centres[i % 6] + rng.integers(-4, 5, 2)
            h, w = rng.integers(0, 30, 2) if i % 37 else (0, 10)
            anchors.append([int(cy), int(cx), int(h), int(w)])
        for block in (1, 7, 64, SsdPostProcess.BLOCK):
            post = SsdPostProcess(assets(anchors=anchors, max_detections=20))
            post.BLOCK = block
            for _ in range(20):
                boxes = rng.integers(0, 256, (n, 4), dtype=np.uint8)
                scores = rng.integers(0, 256, (n, 4), dtype=np.uint8)
                det, count = post(boxes, scores)
                sq = scores.reshape(n, 4)[:, 1:]
                best = post._score_lut[sq[np.arange(n), np.argmax(sq, axis=1)]]
                keep = np.nonzero(best >= post.score_threshold)[0]
                order = keep[np.argsort(-best[keep], kind="stable")]
                b = post.decode(boxes)[order]
                area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
                want = post._nms_rows(b, area, np.ones(len(order), bool), [], -1)
                self.assertEqual(post._nms(b, area), want, f"block {block}")
                self.assertEqual(count, len(want))

    def test_refuses_regular_nms(self):
        with self.assertRaises(ValueError):
            SsdPostProcess(assets(use_regular_nms=True))


FAKE = textwrap.dedent('''
    import os, struct, sys, time
    mode = os.environ.get("FAKE_MODE", "ok")
    din, dout = 0, 1
    sizes = [16, 16]
    if mode == "badhello":
        os.write(dout, b"NOPE" + bytes(12)); sys.exit(0)
    if mode == "wrongsizes":
        sizes = [8, 8]
    os.write(dout, struct.pack("<4sIII", b"TPUS", 1, 12, len(sizes)) + struct.pack("<%dI" % len(sizes), *sizes))
    n = 0
    def rd(k):
        b = b""
        while len(b) < k:
            c = os.read(din, k - len(b))
            if not c: sys.exit(0)
            b += c
        return b
    while True:
        magic, seq, ln = struct.unpack("<4sQI", rd(16))
        frame = rd(ln)
        n += 1
        if mode == "hang" and n == 2:
            time.sleep(60)
        if mode == "fail" and n == 2:
            os.write(dout, struct.pack("<4sQiI", b"TRSP", seq, 9, 0)); sys.exit(1)
        # boxes all 128 (zero encoding); class (frame[0] % 3) + 1 scores frame[1]
        boxes = bytes([128]) * 16
        scores = bytearray(16)
        scores[(frame[0] % 3) + 1] = frame[1]
        os.write(dout, struct.pack("<4sQiI", b"TRSP", seq, 0, 1234) + boxes + bytes(scores))
''')


class FakeServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = Path(self.tmp.name) / "fake.py"
        self.fake.write_text(FAKE)
        os.environ.pop("FAKE_MODE", None)

    def tearDown(self):
        os.environ.pop("FAKE_MODE", None)
        self.tmp.cleanup()

    def backend(self, mode="ok", **kw):
        # The launcher passes its own environment through only PATH, so the
        # mode goes in as a wrapper argument the fake reads back.
        wrapper = Path(self.tmp.name) / f"launch-{mode}.py"
        wrapper.write_text(
            "import os, sys\n"
            f"os.environ['FAKE_MODE'] = {mode!r}\n"
            f"os.execv(sys.executable, [sys.executable, {str(self.fake)!r}])\n"
        )
        post = SsdPostProcess(assets(anchors=ANCHORS))
        return TpuDetectionBackend(
            "/model", post, launcher=[sys.executable, str(wrapper)],
            start_timeout_s=10, **kw,
        )

    def request(self, rid, a, b):
        t = np.zeros((1, 2, 2, 3), np.uint8)
        t.flat[0], t.flat[1] = a, b
        return InferenceRequest(rid, "client", t, deadline_monotonic=time.monotonic() + 2)

    def test_round_trip_and_sequence(self):
        be = self.backend()
        try:
            session = be.start()
            r1 = be.infer(self.request(10, 1, 200))
            r2 = be.infer(self.request(11, 2, 100))
            self.assertIsInstance(r1, NativeResult)
            self.assertEqual((r1.worker_session, r1.native_sequence), (session, 1))
            self.assertEqual(r2.native_sequence, 2)
            self.assertEqual(r1.count, 1)
            self.assertEqual(r1.detections[0, 4], 1)
            self.assertAlmostEqual(float(r1.detections[0, 5]), 200 / 256)
            self.assertEqual(r2.detections[0, 4], 2)
            self.assertEqual(be.last_us, 1234)
        finally:
            be.close()

    def test_wrong_input_size_is_refused_without_losing_the_session(self):
        be = self.backend()
        try:
            session = be.start()
            bad = InferenceRequest(1, "c", np.zeros((1, 3, 3, 3), np.uint8))
            with self.assertRaises(BackendError) as ctx:
                be.infer(bad)
            self.assertEqual(ctx.exception.code, "input_shape_mismatch")
            self.assertEqual(be.worker_session, session)
        finally:
            be.close()

    def test_failed_request_ends_the_session_and_the_next_starts_fresh(self):
        be = self.backend("fail")
        try:
            first = be.start()
            be.infer(self.request(1, 0, 10))
            with self.assertRaises(BackendError) as ctx:
                be.infer(self.request(2, 0, 10))
            self.assertEqual(ctx.exception.code, "tpu_request_failed")
            self.assertEqual(ctx.exception.request_id, 2)
            self.assertFalse(be.alive())
            r = be.infer(self.request(3, 0, 10))
            self.assertNotEqual(r.worker_session, first)
            self.assertEqual(r.native_sequence, 1)
        finally:
            be.close()

    def test_a_hung_server_is_killed_at_the_deadline(self):
        be = self.backend("hang", reply_grace_s=0.2)
        try:
            be.start()
            be.infer(self.request(1, 0, 10))
            req = self.request(2, 0, 10)
            req.deadline_monotonic = time.monotonic() + 0.3
            t = time.monotonic()
            with self.assertRaises(BackendError) as ctx:
                be.infer(req)
            self.assertLess(time.monotonic() - t, 5)
            self.assertEqual(ctx.exception.code, "native_server_lost")
            self.assertFalse(be.alive())
        finally:
            be.close()

    def test_bad_hello_and_wrong_outputs_fail_the_start(self):
        for mode in ("badhello", "wrongsizes"):
            be = self.backend(mode)
            with self.assertRaises(BackendError) as ctx:
                be.start()
            self.assertEqual(ctx.exception.code, "native_start_failed")
            self.assertFalse(be.alive())
            be.close()


if __name__ == "__main__":
    unittest.main()
