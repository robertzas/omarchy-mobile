#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Write the SSD post-processing assets the TPU detector service needs.

Reads a model with a TFLite_Detection_PostProcess op with LiteRT on the
laptop and writes the op's options, its input quantization and its quantized
anchors as JSON: either the full detector (detect.tflite from the public SSD
MobileNet v1 zip) or the CPU half alone (out/bench/post20.tflite). The output
comes from the model, so it stays out of the repository like the model does;
tools/tpu-provision copies it to the phone
(/var/lib/omamobile-tpu/models/ssd-post.json).

  tools/tpu-detector-assets.py [--max-detections N] MODEL.tflite OUT.json

--max-detections replaces the model's own count (detect.tflite has 10; the
validated detector, post20, uses 20).
"""
import argparse
import json
import struct

import numpy as np
from ai_edge_litert.interpreter import Interpreter
from flatbuffers import flexbuffers


def custom_options(blob):
    key = blob.find(b"max_detections")
    if key < 0:
        raise SystemExit("no TFLite_Detection_PostProcess options in the model")
    for p in range(max(0, key - 4096), key):
        size = struct.unpack_from("<I", blob, p)[0]
        if 16 < size < 8192 and p + 4 + size > key and p + 4 + size <= len(blob):
            try:
                value = flexbuffers.Loads(blob[p + 4:p + 4 + size])
            except Exception:  # noqa: BLE001 - a wrong candidate offset
                continue
            if isinstance(value, dict) and "max_detections" in value:
                return value
    raise SystemExit("cannot parse the post-processing options")


def postprocess_inputs(blob):
    """Tensor indices of the post-processing op's boxes, scores and anchors."""
    from ai_edge_litert import schema_py_generated as schema

    model = schema.Model.GetRootAsModel(blob, 0)
    graph = model.Subgraphs(0)
    for i in range(graph.OperatorsLength()):
        op = graph.Operators(i)
        code = model.OperatorCodes(op.OpcodeIndex()).CustomCode()
        if code == b"TFLite_Detection_PostProcess":
            return [int(op.Inputs(j)) for j in range(3)]
    raise SystemExit("no TFLite_Detection_PostProcess op in the model")


def main(model, out, max_detections=None):
    blob = open(model, "rb").read()
    opts = custom_options(blob)
    it = Interpreter(model_path=model)
    it.allocate_tensors()
    details = {t["index"]: t for t in it.get_tensor_details()}
    boxes, scores, anchors = (details[i] for i in postprocess_inputs(blob))
    a = it.get_tensor(anchors["index"])
    if a.dtype != np.uint8:
        raise SystemExit("expected uint8 anchors")
    n = a.shape[0]
    if tuple(boxes["shape"][1:]) != (n, 4) or scores["shape"][1] != n:
        raise SystemExit("boxes and scores do not match the anchors")
    assets = {
        "source_model": model.rsplit("/", 1)[-1],
        "num_classes": int(opts["num_classes"]),
        "max_detections": int(max_detections or opts["max_detections"]),
        "max_classes_per_detection": int(opts.get("max_classes_per_detection", 1)),
        "use_regular_nms": bool(opts.get("use_regular_nms", False)),
        "nms_iou_threshold": float(opts["nms_iou_threshold"]),
        "nms_score_threshold": float(opts["nms_score_threshold"]),
        "y_scale": float(opts["y_scale"]),
        "x_scale": float(opts["x_scale"]),
        "h_scale": float(opts["h_scale"]),
        "w_scale": float(opts["w_scale"]),
        "boxes_quant": [float(boxes["quantization"][0]), int(boxes["quantization"][1])],
        "scores_quant": [float(scores["quantization"][0]), int(scores["quantization"][1])],
        "anchors_quant": [float(anchors["quantization"][0]), int(anchors["quantization"][1])],
        "anchors": a.tolist(),
    }
    with open(out, "w", encoding="utf-8") as sink:
        json.dump(assets, sink)
    print("anchors", n, "classes", assets["num_classes"], "->", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-detections", type=int)
    parser.add_argument("model")
    parser.add_argument("out")
    args = parser.parse_args()
    main(args.model, args.out, args.max_detections)
