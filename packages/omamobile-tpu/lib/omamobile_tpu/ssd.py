# SPDX-License-Identifier: MIT
"""SSD box decoding and fast NMS, as TFLite_Detection_PostProcess does it.

The detector's backbone runs on the TPU and returns the raw uint8 box
encodings [1917, 4] and class scores [1917, 91]. This module is the CPU half
that the shared post20 model did in validation: dequantize, decode the boxes
against the anchors, take each box's best class (max_classes_per_detection 1,
the fast path, no regular NMS) and run greedy class-agnostic NMS. The
parameters and the quantized anchors come from a JSON assets file made from
the model on the laptop (tools/tpu-detector-assets.py), never from this repo.

Arithmetic follows TFLite's kernel: float32 dequantization, decoding in
double then cast to float, a stable sort by score, IoU in float32.

NMS works on the top BLOCK candidates at once: their pairwise IoU is one
float32 matrix (the same elementwise operations as the one-row-at-a-time
loop, so the same bits), and the greedy pass walks it. A frame that needs
more candidates than that continues with the row loop from where the block
ended. Few numpy calls matter here: the post-processing runs just after the
thread has slept through the TPU request, on a core clocked down, where each
call costs several times its warm price (TPU-STATUS D8).
"""
import json
from pathlib import Path

import numpy as np

REQUIRED = (
    "num_classes", "max_detections", "nms_iou_threshold", "nms_score_threshold",
    "y_scale", "x_scale", "h_scale", "w_scale", "boxes_quant", "scores_quant",
    "anchors_quant", "anchors",
)


def _deq(q, scale, zero_point):
    return (q.astype(np.int32) - np.int32(zero_point)).astype(np.float32) * np.float32(scale)


class SsdPostProcess:
    def __init__(self, assets):
        if isinstance(assets, (str, Path)):
            with Path(assets).open("r", encoding="utf-8") as source:
                assets = json.load(source)
        missing = [k for k in REQUIRED if k not in assets]
        if missing:
            raise ValueError("SSD assets lack " + ", ".join(missing))
        if assets.get("max_classes_per_detection", 1) != 1 or assets.get("use_regular_nms", False):
            raise ValueError("only the fast NMS path (one class per box) is implemented")
        anchors_q = np.asarray(assets["anchors"], dtype=np.uint8)
        if anchors_q.ndim != 2 or anchors_q.shape[1] != 4:
            raise ValueError("anchors must be [N, 4] uint8")
        self.num_boxes = anchors_q.shape[0]
        self.num_classes = int(assets["num_classes"])
        self.max_detections = int(assets["max_detections"])
        self.iou_threshold = np.float32(assets["nms_iou_threshold"])
        self.score_threshold = np.float32(assets["nms_score_threshold"])
        self.scales = [np.float64(np.float32(assets[k])) for k in ("y_scale", "x_scale", "h_scale", "w_scale")]
        self.boxes_quant = tuple(assets["boxes_quant"])
        self.scores_quant = tuple(assets["scores_quant"])
        a = _deq(anchors_q, *assets["anchors_quant"]).astype(np.float64)
        self._anchor = a  # y, x, h, w
        # Score dequantization is a fixed table for uint8 input.
        self._score_lut = _deq(np.arange(256, dtype=np.uint8), *self.scores_quant)
        self._box_lut = _deq(np.arange(256, dtype=np.uint8), *self.boxes_quant).astype(np.float64)

    @property
    def boxes_bytes(self):
        return self.num_boxes * 4

    @property
    def scores_bytes(self):
        return self.num_boxes * (self.num_classes + 1)

    def decode(self, boxes_q):
        e = self._box_lut[np.asarray(boxes_q, np.uint8).reshape(self.num_boxes, 4)]
        a = self._anchor
        sy, sx, sh, sw = self.scales
        yc = (e[:, 0] / sy * a[:, 2] + a[:, 0]).astype(np.float32)
        xc = (e[:, 1] / sx * a[:, 3] + a[:, 1]).astype(np.float32)
        hh = (0.5 * np.exp(e[:, 2] / sh) * a[:, 2]).astype(np.float32)
        hw = (0.5 * np.exp(e[:, 3] / sw) * a[:, 3]).astype(np.float32)
        return np.stack((yc - hh, xc - hw, yc + hh, xc + hw), axis=1)

    # SSD MobileNet v1 on the D4 frames picks its 20th box by candidate 59
    BLOCK = 96

    @staticmethod
    def _iou_rows(b, area, rows, cols):
        """IoU of boxes rows x cols in float32; 0 where a column box has no area."""
        ymin = np.maximum(b[rows, 0][:, None], b[cols, 0][None, :])
        xmin = np.maximum(b[rows, 1][:, None], b[cols, 1][None, :])
        ymax = np.minimum(b[rows, 2][:, None], b[cols, 2][None, :])
        xmax = np.minimum(b[rows, 3][:, None], b[cols, 3][None, :])
        inter = np.maximum(ymax - ymin, np.float32(0)) * np.maximum(xmax - xmin, np.float32(0))
        ac = area[cols][None, :]
        union = area[rows][:, None] + ac - inter
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(ac > 0, inter / union, np.float32(0)).astype(np.float32)

    def _nms(self, b, area):
        """Greedy class-agnostic NMS over score-sorted boxes; the selected indices."""
        n = len(b)
        k = min(n, self.BLOCK)
        active = np.ones(n, bool)
        selected = []
        if k:
            # suppress[i, j]: box i (selected, with area) suppresses later box j
            idx = np.arange(k)
            suppress = self._iou_rows(b, area, idx, idx) > self.iou_threshold
            suppress &= idx[None, :] > idx[:, None]
            suppress[area[:k] <= 0] = False
            block_active = active[:k]
            for i in range(k):
                if not block_active[i]:
                    continue
                selected.append(i)
                if len(selected) >= self.max_detections:
                    return selected
                block_active &= ~suppress[i]
        if k == n:
            return selected
        # Past the block: the block's selections suppress the rest at once,
        # then the row loop goes on from the block's end.
        sel = np.asarray([i for i in selected if area[i] > 0], dtype=np.intp)
        if len(sel):
            rest = np.arange(k, n)
            active[k:] &= ~(self._iou_rows(b, area, sel, rest) > self.iou_threshold).any(axis=0)
        return self._nms_rows(b, area, active, selected, k - 1)

    def _nms_rows(self, b, area, active, selected, i):
        """The one-row-at-a-time greedy loop, from candidate i + 1 on."""
        while len(selected) < self.max_detections:
            # the next still-active candidate, in score order
            nxt = np.flatnonzero(active[i + 1:])
            if not len(nxt):
                break
            i = i + 1 + int(nxt[0])
            selected.append(i)
            if len(selected) >= self.max_detections:
                break
            rest = np.flatnonzero(active[i + 1:]) + i + 1
            if not len(rest) or area[i] <= 0:
                continue
            ymin = np.maximum(b[i, 0], b[rest, 0])
            xmin = np.maximum(b[i, 1], b[rest, 1])
            ymax = np.minimum(b[i, 2], b[rest, 2])
            xmax = np.minimum(b[i, 3], b[rest, 3])
            inter = np.maximum(ymax - ymin, np.float32(0)) * np.maximum(xmax - xmin, np.float32(0))
            union = area[i] + area[rest] - inter
            with np.errstate(divide="ignore", invalid="ignore"):
                iou = np.where(area[rest] > 0, inter / union, np.float32(0)).astype(np.float32)
            active[rest[iou > self.iou_threshold]] = False
        return selected

    def __call__(self, boxes_q, scores_q):
        """Return (detections float32 [max, 6] as ymin,xmin,ymax,xmax,class,score; count)."""
        nc1 = self.num_classes + 1
        sq = np.asarray(scores_q, np.uint8).reshape(self.num_boxes, nc1)
        label_offset = nc1 - self.num_classes
        cls_q = sq[:, label_offset:]
        best = np.argmax(cls_q, axis=1)  # first maximum, as std::max_element
        best_score = self._score_lut[cls_q[np.arange(self.num_boxes), best]]
        boxes = self.decode(boxes_q)
        keep = np.nonzero(best_score >= self.score_threshold)[0]
        order = keep[np.argsort(-best_score[keep], kind="stable")]
        b = boxes[order]
        area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
        selected = self._nms(b, area)
        out = np.zeros((self.max_detections, 6), np.float32)
        for k, i in enumerate(selected):
            j = order[i]
            out[k, 0:4] = boxes[j]
            out[k, 4] = np.float32(best[j])
            out[k, 5] = best_score[j]
        return out, len(selected)
