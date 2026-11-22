#!/bin/sh
# SPDX-License-Identifier: MIT
# Intentional fail-safe placeholder, not an NPU implementation.
#
# The old comment-only stub returned success without doing anything and named
# device-changing commands that did not exist. Do not infer NPU support from
# this file. The source analysis, offline work, identity gates, and attended
# runbook are in device/kebab/NPU-PLAN.md.

printf '%s\n' 'npu-enable-pmos.sh is not implemented; no action taken. See device/kebab/NPU-PLAN.md.' >&2
exit 3
