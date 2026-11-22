#!/bin/sh
# SPDX-License-Identifier: MIT
# The reference-only NPU stub must fail closed, never report false success.
set -eu

sh -n scripts/npu-enable-pmos.sh
[ -x scripts/npu-enable-pmos.sh ]

if output=$(scripts/npu-enable-pmos.sh 2>&1); then
	echo 'not ok - NPU stub returned success' >&2
	exit 1
else
	rc=$?
fi
[ "$rc" -eq 3 ] || {
	echo "not ok - NPU stub exited $rc, expected 3" >&2
	exit 1
}
printf '%s\n' "$output" | grep -F 'not implemented; no action taken' >/dev/null
printf '%s\n' "$output" | grep -F 'device/kebab/NPU-PLAN.md' >/dev/null

echo 'ok - NPU stub refuses every invocation without device access'
