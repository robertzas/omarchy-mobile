#!/bin/sh
# SPDX-License-Identifier: MIT
# Build and offline-check the rev220 CP3A capture helpers; never runs a phone.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
OUT=${OUT:-"$ROOT/out/tpu-cp3a-rev220"}
NDK=${NDK:-/opt/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64}
CC=${CC:-"$NDK/bin/aarch64-linux-android35-clang"}
CFLAGS="-std=c17 -O2 -Wall -Wextra -Werror -Wno-deprecated-declarations -fPIE -fno-stack-protector"
LDFLAGS="-Wl,--build-id=sha1 -Wl,-z,relro,-z,now -pie -Wl,--no-undefined"
STATIC_LDFLAGS="-Wl,--build-id=sha1 -Wl,-z,relro,-z,now -Wl,--no-undefined"
mkdir -p "$OUT/bin" "$OUT/lib" "$OUT/manifest" "$OUT/log"

log() { printf '%s\n' "$*" | tee -a "$OUT/log/build.log"; }
run() { printf '+ %s\n' "$*" >> "$OUT/log/build.log"; "$@"; }

[ -x "$CC" ] || { log "FAIL: Android clang not executable: $CC"; exit 1; }
[ -f "$OUT/lib/libneuralnetworks.so" ] || {
	log "FAIL: run tools/tpu-cp3a-payload.py verify first"; exit 1; }
: > "$OUT/log/build.log"
log "CC=$CC"
run "$CC" --version >> "$OUT/log/build.log" 2>&1

# The client links only the exact CP3A framework. --allow-shlib-undefined is
# scoped to that library's already verified stock runtime closure.
run "$CC" $CFLAGS $LDFLAGS -Wl,--allow-shlib-undefined \
	-fdebug-prefix-map="$ROOT"=/usr/src/omarchy-mobile \
	"$ROOT/tools/tpu-cp3a-nnapi.c" "$OUT/lib/libneuralnetworks.so" \
	-o "$OUT/bin/tpu-cp3a-nnapi"

# Freestanding property interposer: no libc or unresolved support calls.
run "$CC" $CFLAGS -ffreestanding -fno-builtin -fPIC -shared -nostdlib \
	-Wl,--build-id=sha1 -Wl,-z,relro,-z,now -Wl,--no-undefined \
	"$ROOT/tools/tpu-cp3a-props.c" -o "$OUT/lib/tpu-cp3a-props.so"

# Existing manager-only SELinux interposer, also freestanding. Its reviewed
# source uses GNU register-asm syntax, so do not force strict C17 here.
run "$CC" -std=gnu17 ${CFLAGS#-std=c17} -ffreestanding -fno-builtin -fPIC -shared -nostdlib \
	-Wl,--build-id=sha1 -Wl,-z,relro,-z,now -Wl,--no-undefined \
	"$ROOT/tools/android-selinux-allow.c" -o "$OUT/lib/android-selinux-allow.so"

# Existing uid/gid launcher. Static linking avoids another runtime dependency.
run "$CC" $CFLAGS -static $STATIC_LDFLAGS \
	"$ROOT/tools/tpu-system-exec.c" -o "$OUT/bin/tpu-system-exec"
run "$CC" -std=gnu17 ${CFLAGS#-std=c17} -static -nostdlib \
	"$ROOT/tools/tpu-hold.c" -o "$OUT/bin/tpu-hold"
run readelf -hW "$OUT/bin/tpu-hold"

python3 - "$ROOT" "$OUT" <<'PY'
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

root, out = Path(sys.argv[1]), Path(sys.argv[2])
failures = []
def check(ok, message):
    if not ok:
        failures.append(message)

def vma_bytes(path, address, size):
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError(f"{path}: not ELF64 little-endian")
    phoff = struct.unpack_from("<Q", data, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 54)
    for index in range(phnum):
        at = phoff + index * phentsize
        p_type, p_flags, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from(
            "<IIQQQQQQ", data, at)
        if p_type == 1 and p_vaddr <= address and address + size <= p_vaddr + p_filesz:
            offset = p_offset + address - p_vaddr
            return data[offset:offset + size]
    raise ValueError(f"{path}: VMA 0x{address:x}+0x{size:x} is not file-backed")

hal = out / "lib/libdarwinn_hal.so"
service = out / "bin/android.hardware.neuralnetworks@service-darwinn-aidl"
hal_opcodes = {
    0x1539dd4: 0xa9ba7bfd,
    0x153a358: 0xd63f0120,
    0x1547b30: 0xf81c0ffd,
    0x15480ec: 0xa9ba7bfd,
    0x1c85498: 0x35000269,
    0x1de5090: 0xa9ba7bfd,
    0x1de52a0: 0xf9406ff4,
    0x1de52ac: 0x9400040b,
    0x1de52c8: 0x97af507f,
    0x1538fc0: 0xd10503ff,
    0x1539018: 0x910263e3,
    0x13334fc: 0xa9ba7bfd, 0x13325b4: 0xa9ba7bfd,
    0x137e7dc: 0xd101c3ff, 0x137e7fc: 0x340004c0,
    0x137e91c: 0xd101c3ff,
    0x137eabc: 0xd101c3ff, 0x137eadc: 0x340004e0,
}
for address, expected in hal_opcodes.items():
    actual = struct.unpack("<I", vma_bytes(hal, address, 4))[0]
    check(actual == expected,
          f"HAL 0x{address:x}: opcode 0x{actual:08x}, expected 0x{expected:08x}")
actual = struct.unpack("<I", vma_bytes(service, 0x23544, 4))[0]
check(actual == 0xd63f02e0, f"service 0x23544 opcode 0x{actual:08x}")

client = out / "bin/tpu-cp3a-nnapi"
text = subprocess.check_output(["readelf", "-Ws", str(client)], text=True)
for forbidden in ("ANeuralNetworksExecution_", "ANeuralNetworksCompilation_setCaching",
                  "ANeuralNetworksCompilation_prepareFromCache"):
    check(forbidden not in text, f"client contains forbidden symbol {forbidden}")
for line in text.splitlines():
    if "ANeuralNetworksCompilation_" in line and " UND " in line:
        check("createForDevices" in line or "setPreference" in line or "finish" in line,
              f"unexpected compilation import: {line}")
check("ANeuralNetworksCompilation_create@@" not in text,
      "client imports default ANeuralNetworksCompilation_create")

for path in (out / "lib/tpu-cp3a-props.so", out / "lib/android-selinux-allow.so",
             out / "bin/tpu-hold"):
    dynamic = subprocess.check_output(["readelf", "-d", str(path)], text=True)
    check("NEEDED" not in dynamic, f"freestanding shim has DT_NEEDED: {path}")
    symbols = subprocess.check_output(["readelf", "-Ws", str(path)], text=True)
    for line in symbols.splitlines():
        fields = line.split()
        # readelf columns are Num/Value/Size/Type/Bind/Vis/Ndx/Name.
        # The mandatory all-zero index-0 entry has Ndx UND but no name.
        if len(fields) >= 8 and fields[6] == "UND":
            check(False, f"unexpected undefined shim symbol in {path}: {line}")

# The client is PIE and all native artifacts are AArch64.
for path in (client, out / "lib/tpu-cp3a-props.so",
             out / "lib/android-selinux-allow.so", out / "bin/tpu-system-exec"):
    header = subprocess.check_output(["readelf", "-h", str(path)], text=True)
    check("AArch64" in header, f"wrong architecture: {path}")

report = {
    "ok": not failures,
    "hal_opcodes": {hex(k): f"0x{v:08x}" for k, v in hal_opcodes.items()},
    "service_cold_opcode": "0xd63f02e0",
    "failures": failures,
}
(out / "manifest/offline-checks.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
if failures:
    for failure in failures:
        print("FAIL:", failure, file=sys.stderr)
    sys.exit(1)
print("NATIVE ELF/OPCODE/API CHECK PASS")
PY

sh -n "$ROOT/tools/tpu-cp3a-run.sh"
sh -n "$ROOT/tools/tpu-cp3a-watchdog.sh"
python3 - "$ROOT/tools/tpu-cp3a-client.gdb" <<'PY'
from pathlib import Path
import sys
text = Path(sys.argv[1]).read_text()
if not text.startswith('# SPDX-License-Identifier: MIT\n') or '\npython\n' not in text or not text.endswith('\nend\n'):
    raise SystemExit('invalid client GDB wrapper')
body = text.split('\npython\n', 1)[1].rsplit('\nend\n', 1)[0]
compile(body, sys.argv[1], 'exec')
print('CLIENT GDB PYTHON SYNTAX PASS')
PY
python3 -m py_compile "$ROOT/tools/tpu-cp3a-payload.py"
python3 "$ROOT/tools/tpu-cp3a-payload.py" self-test --out "$OUT"
python3 "$ROOT/tools/tpu-cp3a-payload.py" verify --factory "$ROOT/out/factory/cp3a" --out "$OUT"
log "BUILD PASS: native artifacts, opcodes, API restrictions and payload checks"

# Materialize only the reviewed runtime file set. Paths in staging.sha256 are
# relative to the phone's rev220 base and contain no logs, caches or sources.
python3 - "$ROOT" "$OUT" <<'PY'
import hashlib, os, shutil, sys
from pathlib import Path
root, out = Path(sys.argv[1]), Path(sys.argv[2])
stage = out / 'staging'
if stage.is_symlink():
    raise SystemExit('staging output must not be a symlink')
if stage.exists():
    shutil.rmtree(stage)
files = {
    'bin/android.hardware.neuralnetworks@service-darwinn-aidl': 'payload/bin/android.hardware.neuralnetworks@service-darwinn-aidl',
    'bin/tpu-cp3a-nnapi': 'payload/bin/tpu-cp3a-nnapi',
    'bin/tpu-system-exec': 'payload/bin/tpu-system-exec',
    'bin/tpu-hold': 'payload/bin/tpu-hold',
    'lib/android-selinux-allow.so': 'payload/lib/android-selinux-allow.so',
    'lib/libdarwinn_hal.so': 'payload/lib/libdarwinn_hal.so',
    '../tpu-client/liblog.so': 'payload/lib/liblog.so',
    'lib/tpu-cp3a-props.so': 'payload/lib/tpu-cp3a-props.so',
    'images/system.img': 'images/system.img',
    'images/vendor.img': 'images/vendor.img',
    'images/runtime.img': 'images/runtime.img',
    'images/nnapi.img': 'images/nnapi.img',
    'images/statsd.img': 'images/statsd.img',
}
for name in ('tpu-cp3a-capture.gdb', 'tpu-cp3a-client.gdb', 'tpu-cp3a-payload.py',
             'tpu-cp3a-run.sh', 'tpu-cp3a-watchdog.sh', 'tpu-graph.py'):
    files[f'tools/{name}'] = f'payload/tools/{name}'
for source_name, target_name in files.items():
    source = root / source_name if source_name.startswith('tools/') else out / source_name
    target = stage / target_name
    if source.is_symlink() or not source.is_file():
        raise SystemExit(f'missing regular staging input: {source}')
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)
def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()

lines = []
for target_name in sorted(files.values()):
    path = stage / target_name
    lines.append(f'{digest(path)}  {target_name}\n')
manifest = stage / 'payload/manifest/staging.sha256'
manifest.parent.mkdir(parents=True, exist_ok=True)
manifest.write_text(''.join(lines))
print(f'STAGING TREE PASS: {len(files)} files; manifest {manifest}')
PY
PYTHONDONTWRITEBYTECODE=1 python3 "$OUT/staging/payload/tools/tpu-cp3a-payload.py" verify-staging "$OUT/staging"
log "STAGING PASS: exact confined phone file set"
# The input manifest covers build.log; regenerate it after the final log write.
python3 "$ROOT/tools/tpu-cp3a-payload.py" verify --factory "$ROOT/out/factory/cp3a" --out "$OUT"
sha256sum "$OUT/staging/payload/manifest/staging.sha256"
