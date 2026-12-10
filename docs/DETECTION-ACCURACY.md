<!-- SPDX-License-Identifier: MIT -->
# Offline detector accuracy evaluation

`tools/evaluate-detection-accuracy.py` evaluates schema-v1 detection manifests
against the frozen `coco20` annotations. It uses only the Python standard
library, reads existing files, and does not decode video or run inference.
The reference evaluated below is the existing host CPU `detect20` output in
`raw-post20-full300.json`.

## Frozen inputs and generated files

SHA-256 values from the 2026-12-01 offline run:

| File | SHA-256 |
| --- | --- |
| `out/bench/coco20.json` | `57b7b58c9b6b9ae58ccd14269f1c97e623a2ca7b36b3c0fd7034f73586984db7` |
| `out/bench/labelmap.txt` | `c7e79c855f73cbba9f33d649d60e1676eb0a974021a41696d1ac0d4b7f7e0211` |
| `out/bench/raw-post20-full300.json` | `cd1bd0ef30d139c11a50cbd56d3dcc8840fa310527ffbc5289737f204a522e5a` |
| `tools/evaluate-detection-accuracy.py` | `15aa6cf45fd8059bbf3bd94230b08ea9bedcf3434b8e509dc01a58ceed152286` |
| `tests/detection-accuracy.py` | `95ba25a06e62e7bbbaa6b45f87e36bf70cda4409b62e0d252c378268c4573dc2` |
| `out/bench/accuracy-host-cpu-full300.json` | `9a972f06e7021a66212c41cab721225ef2ffbd21accad6aeabbc4839bb889e82` |
| `out/bench/accuracy-self-compare-full300.json` | `7b03318cecde43e89348233f0df76d95f2c79227503bd6b9b4933ed5d7a181a4` |

The manifest's declared `detect20` model hash is
`514c3e22c622d9ca5d51f57e03661bc0152e95a0d7c77c06bcb7a365d222874b`, and its
video hash is
`1b6a5a7511cc785c1a43c2e3efa67669e6236cb3b97b7253a8bb7b3a6c5aac55`.
The report carries these declared values. The evaluator recomputes hashes for
the annotation, label and manifest files themselves; it does not reopen the
model or video.

## Class mapping

`labelmap.txt` uses the detector's background/placeholder convention. Line 1 is
`???`; for later lines, the model class ID is the zero-based line index minus
one. Empty and `???` lines preserve their slots and do not renumber subsequent
classes. Thus line 2 is model class 0 (`person`), line 14 is model class 12
(`stop sign`), and line 91 is model class 89 (`toothbrush`). Manifest detection
rows contain these zero-based model class IDs, not `category_id` values.

For this fixture, every ground-truth object also satisfies
`category_id = class + 1`, and `class_name` must agree with the mapped label.
The evaluator checks both relationships instead of guessing a mapping from
class names at evaluation time.

## Exact metric contract

The acceptance documents specify mAP/recall at IoU 0.5 but do not specify an AP
interpolation rule. This evaluator makes that rule reproducible:

- **AP50:** for each annotated class, sort all active detections of that class
  by descending score. Equal scores use frame, raw box coordinates and row
  index as deterministic tie-breakers. At each detection, select the
  highest-IoU unmatched ground-truth object in the same frame and class, with
  object ID breaking an IoU tie. IoU must be at least 0.5, inclusively. A
  ground-truth object can be matched only once; later duplicates are false
  positives.
- Predicted normalized `[ymin, xmin, ymax, xmax]` boxes are clipped to `[0,1]`
  before IoU. A clipped box with no positive area is a false positive and cannot
  match. Ground-truth boxes must already be normalized with positive area.
- Compute the precision envelope over the ranked TP/FP list and sample it at the
  101 recall points `0.00, 0.01, ..., 1.00`, as in COCO-style interpolated AP.
  A class with ground truth but no true positives has AP 0.
- **mAP50:** the unweighted arithmetic mean of AP50 over the 20 classes present
  in ground truth. Classes without ground truth are not added to the
  denominator.
- **Recall50:** one-to-one matched TP divided by ground-truth objects, both per
  class and in the aggregate. All active detections participate; there is no
  additional confidence cutoff. Aggregate recall is micro recall, 1,800 / 6,000
  for this reference, not the mean of per-class recalls.
- The reported micro precision and FP totals cover detections in annotated
  classes. Detections in other labelmap classes do not alter the 20-class mAP;
  they are counted separately as `detection_only_classes`.

Only rows before `detect20_count`, `raw_post20_count`, or the corresponding key
for another selected detection field are active. Rows after that count are
padding and are ignored even if their contents are malformed. Empty active
lists are valid. Frame indices must exactly match the annotation set; missing,
extra and duplicate frames are errors. Active rows must have six finite values,
a known integer class ID and a score in `[0,1]`.

When a per-frame packed detection hash is present, the evaluator verifies the
SHA-256 of every stored row (including padding) as C-order little-endian
`float32[6]`. This validates the existing manifest hashes without making padding
part of the accuracy metric.

## Running

Reference only:

```sh
python3 tools/evaluate-detection-accuracy.py \
  --output out/bench/accuracy-host-cpu-full300.json
```

Candidate versus the default reference:

```sh
python3 tools/evaluate-detection-accuracy.py \
  --candidate out/bench/candidate.json \
  --candidate-key raw_post20_detections \
  --output out/bench/accuracy-candidate.json
```

`--reference-key` and `--candidate-key` can select another row list. A generic
`detections` list with a per-frame `count` is also accepted. Candidate comparison
requires identical `input_sha256` values on every frame, so accuracy deltas are
not computed across different decoded inputs. Declared video hashes must agree
when both manifests provide them. Supplied annotation/label files must match
any corresponding hashes declared by either manifest.

The comparison report contains overall and per-class AP/recall deltas and TP/FP
deltas. `--enforce-accuracy-gates` returns status 2 if candidate mAP50 is more
than 0.005 below the reference (0.5 mAP point) or recall50 is more than 0.01
below it (one percentage point). Input/validation errors return 1. Without that
option, regressions are reported but do not change the successful exit status.

## Host CPU reference results

Source field: `detect20_detections`; 300 frames, 20 active rows per frame, no
padding and no degenerate active boxes. All 300 packed reference hashes passed.

| Model ID | Class | GT | Detections | TP | FP | AP50 | Recall50 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | person | 300 | 2100 | 300 | 1800 | 0.999901319036 | 1.000 |
| 2 | car | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 5 | bus | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 12 | stop sign | 300 | 300 | 300 | 0 | 1.000 | 1.000 |
| 16 | cat | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 22 | bear | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 30 | handbag | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 45 | wine glass | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 48 | knife | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 51 | banana | 300 | 300 | 300 | 0 | 1.000 | 1.000 |
| 59 | donut | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 60 | cake | 300 | 300 | 0 | 300 | 0.000 | 0.000 |
| 61 | chair | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 62 | couch | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 63 | potted plant | 300 | 300 | 300 | 0 | 1.000 | 1.000 |
| 64 | bed | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 66 | dining table | 300 | 0 | 0 | 0 | 0.000 | 0.000 |
| 71 | tv | 300 | 300 | 300 | 0 | 1.000 | 1.000 |
| 72 | laptop | 300 | 300 | 300 | 0 | 1.000 | 1.000 |
| 75 | keyboard | 300 | 0 | 0 | 0 | 0.000 | 0.000 |

Aggregate results:

| Metric | Value |
| --- | ---: |
| mAP50 | **0.299995065952** (0.300 rounded) |
| Recall50 | **0.300** (1,800 / 6,000) |
| Recalled classes | **6 / 20** |
| TP / FP / FN in annotated classes | **1,800 / 2,100 / 4,200** |
| Micro precision50 in annotated classes | **0.461538461538** |
| Active detections | **6,000** |
| Detections in annotated classes | **3,900** |
| Detection-only-class rows | **2,100** |

The detection-only rows are 300 `suitcase`, 300 `cup`, 300 `bowl`, and 1,200
`teddy bear`. Person AP is slightly below 1 because lower-ranked false positives
affect the interpolated precision envelope; the other five recalled classes
have AP 1. These values reproduce the previously documented rounded mAP50 and
recall50 baseline.

## Offline validation

Run the synthetic controls with:

```sh
python3 tests/detection-accuracy.py
```

All 14 tests passed on 2026-12-01. They cover labelmap holes and category
validation, perfect and known-answer AP, duplicate one-to-one matching, the
inclusive IoU 0.5 boundary, clipping, degenerate boxes, empty frames and
arbitrary padding, zero detections, no ground truth, detection-only classes,
packed-hash tampering, frame/count validation, candidate deltas and gates,
input-hash mismatch, and the CLI JSON/hash contract.

The full self-comparison used the same manifest as both candidate and reference,
selecting `raw_post20_detections` for the candidate. All 300 candidate packed
hashes also passed; mAP50, recall50 and every per-class TP/FP delta were exactly
zero, and both accuracy gates passed.

## Limitations

- This is a single-IoU fixture metric, **not** COCO mAP@[0.50:0.95]. It has no
  area ranges, crowd handling or 100-detection COCO `maxDets` setting; every
  active manifest row participates.
- The fixture is a repeated synthetic mosaic of cropped objects. These numbers
  describe only this frozen workload and are not a general dataset accuracy
  estimate.
- The evaluator does not independently recompute decoded RGB hashes from the
  video. It validates their presence and equality for candidate comparison;
  their original capture remains part of the manifest producer's contract.
- Model/video asset hashes are copied from manifest declarations, while the
  annotation, label, manifest and available packed-detection hashes are
  recomputed. Missing optional packed hashes are reported as zero verified
  hashes, not silently treated as verified.
- No external COCO API implementation was available in the isolated
  environment. The AP implementation is instead pinned by independent
  synthetic known-answer controls and the frozen reference results above.
