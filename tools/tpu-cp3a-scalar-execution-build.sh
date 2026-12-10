#!/bin/sh
# SPDX-License-Identifier: MIT
# Offline-only build and mock tests for the conditional CP3A scalar client.
# No phone command, staging payload, capture change, registration, or execution.
# Runtime remains blocked on populated/correlated DGD0 evidence and the separate
# registration/execution debugger gates and runner audits in the reviewed design.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
OUT=${OUT:-"$ROOT/out/tpu-cp3a-scalar-execution"}
CP3A_OUT=${CP3A_OUT:-"$ROOT/out/tpu-cp3a-rev220"}
NDK=${NDK:-/opt/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64}
CC=${CC:-"$NDK/bin/aarch64-linux-android35-clang"}
CFLAGS="-std=c17 -O2 -Wall -Wextra -Werror -Wno-deprecated-declarations -fPIE -fno-stack-protector"
LDFLAGS="-Wl,--build-id=sha1 -Wl,-z,relro,-z,now -pie -Wl,--no-undefined"
LIB=$CP3A_OUT/lib/libneuralnetworks.so

mkdir -p "$OUT/bin" "$OUT/manifest" "$OUT/log" "$OUT/tests"
: > "$OUT/log/build.log"
log() { printf '%s\n' "$*" | tee -a "$OUT/log/build.log"; }
run() { printf '+ %s\n' "$*" >> "$OUT/log/build.log"; "$@"; }

[ "$OUT" != "$CP3A_OUT" ] || { log "FAIL: output must be separate from capture output"; exit 1; }
[ -x "$CC" ] || { log "FAIL: Android clang not executable: $CC"; exit 1; }
[ -f "$LIB" ] && [ ! -L "$LIB" ] || { log "FAIL: reviewed CP3A libneuralnetworks.so missing: $LIB"; exit 1; }
log "CC=$CC"
run "$CC" --version >> "$OUT/log/build.log" 2>&1

# The explicit macro separates this source from the capture-only client. It is
# a build namespace guard, not runtime authorization or a replacement for DGD0.
run "$CC" $CFLAGS $LDFLAGS -Wl,--allow-shlib-undefined \
	-DTPU_CP3A_SCALAR_EXECUTION_CLIENT=1 \
	-fdebug-prefix-map="$ROOT"=/usr/src/omarchy-mobile \
	"$ROOT/tools/tpu-cp3a-scalar-execution.c" "$LIB" \
	-o "$OUT/bin/tpu-cp3a-scalar-execution"

python3 - "$ROOT" "$OUT" "$LIB" <<'PY'
import json
from pathlib import Path
import subprocess
import sys

root, out, library = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
client = out / "bin/tpu-cp3a-scalar-execution"
allowed = {
    "ANeuralNetworks_getDeviceCount",
    "ANeuralNetworks_getDevice",
    "ANeuralNetworksDevice_getName",
    "ANeuralNetworksDevice_getType",
    "ANeuralNetworksModel_create",
    "ANeuralNetworksModel_addOperand",
    "ANeuralNetworksModel_setOperandValue",
    "ANeuralNetworksModel_addOperation",
    "ANeuralNetworksModel_identifyInputsAndOutputs",
    "ANeuralNetworksModel_finish",
    "ANeuralNetworksCompilation_createForDevices",
    "ANeuralNetworksCompilation_setPreference",
    "ANeuralNetworksCompilation_finish",
    "ANeuralNetworksExecution_create",
    "ANeuralNetworksExecution_setInput",
    "ANeuralNetworksExecution_setOutput",
    "ANeuralNetworksExecution_compute",
}
failures = []
text = subprocess.check_output(["readelf", "-Ws", str(client)], text=True)
imports = set()
for line in text.splitlines():
    fields = line.split()
    if len(fields) >= 8 and fields[6] == "UND" and "ANeuralNetworks" in fields[-1]:
        imports.add(fields[-1].split("@", 1)[0])
for name in sorted(imports - allowed):
    failures.append(f"forbidden or unreviewed NNAPI import: {name}")
for name in sorted(allowed - imports):
    failures.append(f"required reviewed NNAPI import missing: {name}")
header = subprocess.check_output(["readelf", "-hW", str(client)], text=True)
if "AArch64" not in header or "DYN (Position-Independent Executable file)" not in header:
    failures.append("client is not an AArch64 PIE")
if b"/data/local/tmp/tpu-output.bin\0" not in client.read_bytes():
    failures.append("reviewed production output path is absent")
capture = (root / "tools/tpu-cp3a-nnapi.c").read_text()
runner = (root / "tools/tpu-cp3a-run.sh").read_text()
if "ANeuralNetworksExecution_" in capture:
    failures.append("capture-only client gained an execution API")
if "tpu-cp3a-scalar-execution" in runner:
    failures.append("capture runner references the execution client")
if "/mnt/bin/tpu-cp3a-nnapi" not in runner:
    failures.append("capture runner no longer names its separate capture client")
report = {
    "ok": not failures,
    "hardware_execution": False,
    "runtime_go": False,
    "evidence": "offline ELF/API audit only",
    "allowed_nnapi_imports": sorted(allowed),
    "actual_nnapi_imports": sorted(imports),
    "failures": failures,
}
(out / "manifest/offline-build-checks.json").write_text(
    json.dumps(report, indent=2, sort_keys=True) + "\n")
if failures:
    for failure in failures:
        print("FAIL:", failure, file=sys.stderr)
    sys.exit(1)
print("NDK ELF/API AUDIT PASS: exact reviewed imports; no cache, fence, destructor, or fallback")
PY

# The tests execute only a host binary linked to generated NNAPI mocks. They
# never execute the AArch64 artifact and explicitly report hardware_execution=false.
run env PYTHONDONTWRITEBYTECODE=1 TPU_CP3A_TEST_OUT="$OUT/tests" \
	python3 "$ROOT/tests/test-tpu-cp3a-scalar-execution.py"

python3 - "$ROOT" "$OUT" "$CP3A_OUT" "$CC" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

root, out, capture_out, compiler = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

files = {
    "source": root / "tools/tpu-cp3a-scalar-execution.c",
    "build_script": root / "tools/tpu-cp3a-scalar-execution-build.sh",
    "test_script": root / "tests/test-tpu-cp3a-scalar-execution.py",
    "android_client": out / "bin/tpu-cp3a-scalar-execution",
    "cp3a_libneuralnetworks": capture_out / "lib/libneuralnetworks.so",
    "offline_build_checks": out / "manifest/offline-build-checks.json",
    "offline_test_results": out / "tests/offline-results.json",
}
tests = json.loads(files["offline_test_results"].read_text())
if not tests.get("ok") or tests.get("hardware_execution") is not False:
    raise SystemExit("offline tests did not pass with an explicit no-hardware record")
manifest = {
    "ok": True,
    "hardware_execution": False,
    "runtime_go": False,
    "compiler": compiler,
    "sha256": {name: digest(path) for name, path in files.items()},
    "paths": {name: str(path) for name, path in files.items()},
    "remaining_runtime_integration": [
        "fresh cold-boot populated direct DGD0 and byte-identical embedded DGD0 with pinned hashes",
        "one identity-bound public RegisterGraphByBuffer and completion under a separately reviewed runbook",
        "debugger gates for direct non-fenced execution, inference completion, execution return, and process death",
        "runner-owned /data/local/tmp root:1000 mode 0770 setup and one-byte regular-file/no-extras audit",
        "independent runtime CPU-oracle comparison and CLIENT_VERIFIED only after output and identity checks",
        "fault-injection review for invalid gates, early/fenced/second execution, wrong output, signals, and crashes",
    ],
}
(out / "manifest/build.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
print("ANDROID CLIENT SHA256:", manifest["sha256"]["android_client"])
print("OFFLINE BUILD/TEST MANIFEST:", out / "manifest/build.json")
PY

log "OFFLINE BUILD PASS: no hardware execution evidence and no runtime GO"
