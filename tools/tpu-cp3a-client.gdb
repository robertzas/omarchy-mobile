# SPDX-License-Identifier: MIT
# Attach to the one pre-exec-stopped client; capture its SIGSEGV, then kill it.
python
import gdb
import hashlib
import json
import os
from pathlib import Path
import signal
import time

ROOT = Path(os.environ['TPU_CP3A_ROOT'])
CAP = Path(os.environ['TPU_CP3A_CAPTURE'])
STATE = Path(os.environ['TPU_CP3A_STATE'])
KERNEL = os.environ.get('TPU_EXPECTED_KERNEL', '')
BOOT = os.environ.get('TPU_EXPECTED_BOOT_ID', '')
OFFLINE = os.environ.get('TPU_CP3A_OFFLINE_TEST') == '1'
EXPECTED_EXE = (Path(os.environ['TPU_CP3A_CLIENT_EXE']) if OFFLINE and
                os.environ.get('TPU_CP3A_CLIENT_EXE') else ROOT / 'mnt/bin/tpu-cp3a-nnapi')
EXPECTED_ROOT = os.path.realpath(ROOT)
pid = 0
start = 0


def identity():
    if OFFLINE:
        return
    if not KERNEL or not BOOT:
        raise RuntimeError('expected kernel/boot identity is missing')
    compatible = Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[0]
    if compatible != b'google,gs201-cheetah' or os.uname().release != KERNEL:
        raise RuntimeError('intrinsic cheetah identity failed')
    if Path('/proc/sys/kernel/random/boot_id').read_text().strip() != BOOT:
        raise RuntimeError('boot identity changed')
    if 'androidboot.slot_suffix = "_b"\n' not in Path('/proc/bootconfig').read_text():
        raise RuntimeError('slot B identity failed')


def process_record(expected_exe=None, states='Tt'):
    global pid, start
    tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
    if tail[0].decode() not in states:
        raise RuntimeError(f'client is not stopped in an expected state: {tail[0]!r}')
    current = {
        'role': 'client',
        'pid': pid,
        'start': int(tail[19]),
        'exe': os.path.realpath(f'/proc/{pid}/exe'),
        'root': os.path.realpath(f'/proc/{pid}/root'),
    }
    if (start and current['start'] != start) or current['root'] != EXPECTED_ROOT:
        raise RuntimeError('client start time or root changed')
    if expected_exe is not None and current['exe'] != os.path.realpath(expected_exe):
        raise RuntimeError(f"client executable mismatch: {current['exe']}")
    return current


def write_new(path, record):
    identity()
    data = (json.dumps(record, sort_keys=True) + '\n').encode()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(data)


try:
    inferior = gdb.selected_inferior()
    pid = inferior.pid
    if pid <= 0:
        raise RuntimeError('no attached client inferior')
    initial = process_record(states='Tt')
    start = initial['start']
    identity()
    gdb.execute('set pagination off')
    gdb.execute('set confirm off')
    gdb.execute('set debuginfod enabled off')
    non_stop = gdb.execute('show non-stop', to_string=True)
    if 'off' not in non_stop.lower():
        raise RuntimeError('client debugger requires non-stop mode off')
    gdb.execute('set follow-exec-mode same')
    gdb.execute('set auto-solib-add on')
    gdb.execute(f'set sysroot {ROOT}')
    solib = ':'.join(str(path) for path in (
        ROOT / 'apex/com.android.runtime/lib64',
        ROOT / 'apex/com.google.android.neuralnetworks/lib64',
        ROOT / 'apex/com.android.os.statsd/lib64',
        ROOT / 'system/lib64', ROOT / 'vendor/lib64', ROOT / 'mnt/lib'))
    gdb.execute(f'set solib-search-path {solib}')
    gdb.execute('handle SIGSTOP nostop noprint nopass')
    gdb.execute('handle SIGCONT nostop noprint pass')
    gdb.execute('handle SIGSEGV stop print nopass')
    gdb.execute('catch exec')
    exec_breakpoints = list(gdb.breakpoints() or ())
    if len(exec_breakpoints) != 1 or exec_breakpoints[0].type != gdb.BP_CATCHPOINT:
        raise RuntimeError('client exec catchpoint was not uniquely established')
    exec_number = exec_breakpoints[0].number
    # Resume without re-injecting the pending job-control SIGSTOP.
    gdb.execute('signal 0')
    final = process_record(EXPECTED_EXE, states='Tt')
    stop_description = gdb.execute('info program', to_string=True)
    if f'stopped at breakpoint {exec_number}' not in stop_description.lower():
        raise RuntimeError(f'client did not stop for its final exec: {stop_description!r}')
    write_new(CAP / 'client-exec-ready', dict(final, stopped=True))
    deadline = time.monotonic() + 30
    while not (CAP / 'client-exec.go').exists():
        identity()
        process_record(EXPECTED_EXE, states='Tt')
        if time.monotonic() >= deadline:
            raise RuntimeError('final-exec record release timed out')
        time.sleep(0.05)
    identity()
    final = process_record(EXPECTED_EXE, states='Tt')
    published = json.loads((STATE / 'client.json').read_text())
    for key in ('role', 'pid', 'start', 'exe', 'root'):
        if published.get(key) != final[key]:
            raise RuntimeError(f'published client {key} mismatch')
    for breakpoint in list(gdb.breakpoints() or ()):
        breakpoint.delete()
    gdb.execute('sharedlibrary')
    gdb.execute('continue')
    signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
    if signo != signal.SIGSEGV:
        raise RuntimeError(f'client stopped for signal {signo}, not SIGSEGV')
    frame = gdb.selected_frame()
    pc = int(frame.pc())
    sp = int(gdb.parse_and_eval('$sp'))
    gdb.execute('info threads')
    gdb.execute('info registers')
    backtrace = gdb.execute('bt', to_string=True)
    print(backtrace, end='', flush=True)
    if '#0' not in backtrace:
        raise RuntimeError('client backtrace has no frame zero')
    gdb.execute('info proc mappings')
    gdb.execute('info sharedlibrary')
    gdb.execute('kill')
    diagnostic = dict(final, ok=True, killed=True, signal=signo, pc=pc, sp=sp,
                      backtrace_sha256=hashlib.sha256(backtrace.encode()).hexdigest())
    write_new(CAP / 'client-diagnostic.json', diagnostic)
    print('CP3A CLIENT DIAGNOSTIC PASS', flush=True)
except Exception as error:
    print(f'CP3A CLIENT GDB FAIL: {error}', flush=True)
    cleanup_failed = False
    if pid > 0:
        try:
            identity()
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, FileNotFoundError):
            pass
        except Exception as cleanup_error:
            cleanup_failed = True
            print(f'CP3A CLIENT CLEANUP FAIL: {cleanup_error}', flush=True)
    if not cleanup_failed:
        gdb.execute('quit 1')
    # Never detach a possibly live inferior. The runner or deadman kills the
    # client first and this tracer second; the watchdog remains the last resort.
    while True:
        time.sleep(1000)
end
