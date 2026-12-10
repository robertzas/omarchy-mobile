# SPDX-License-Identifier: MIT
# CP3A cold-NNAPI pre-registration capture. No inference or public registration.
python
import sys
sys.dont_write_bytecode = True

import ctypes
import hashlib
import importlib.util
import json
import math
import mmap as mmap_module
import os
from pathlib import Path
import re
import stat
import struct
import time

import gdb

OFFLINE = os.environ.get('TPU_CP3A_OFFLINE_CHECK') == '1'
PAYLOAD_VALUE = os.environ.get('TPU_CP3A_PAYLOAD')
ROOT_VALUE = os.environ.get('TPU_CP3A_ROOT')
CAP_VALUE = os.environ.get('TPU_CP3A_CAPTURE')
STATE_VALUE = os.environ.get('TPU_CP3A_STATE')
PAYLOAD = Path(PAYLOAD_VALUE or '')
ROOT = Path(ROOT_VALUE or '')
CAP = Path(CAP_VALUE or '')
STATE = Path(STATE_VALUE or '')
BASE = PAYLOAD.parent
HAL = PAYLOAD / 'lib/libdarwinn_hal.so'
SERVICE = PAYLOAD / 'bin/android.hardware.neuralnetworks@service-darwinn-aidl'
SERVICE_NAME = 'android.hardware.neuralnetworks@service-darwinn-aidl'
HAL_SHA = '6c0bb7ddaa30d7c729871e107cdb7361823f2acc7f92a0ae2d9254a2f305bba8'
SERVICE_SHA = '905937ccd2c36d6497de35d97fff3253d1ad109b6084239551a5428c5237aa91'
HAL_BUILD_ID = '3a71f48f917589e527e1823d0e9a868e'
SERVICE_BUILD_ID = 'a1fee09b782c863f2b13ffc0cea01c80'

HAL_OPS = {
    0x152fe0c: 0xd10283ff, 0x152fef8: 0xd10143ff,
    0x152fa08: 0x97f957e1, 0x152fa10: 0xb40005b3,
    0x152fa18: 0x940002a5, 0x152fa1c: 0x52801800,
    0x152fa24: 0xf9400be8, 0x152fa38: 0x940003aa,
    0x152fa50: 0xd63f0100, 0x152fa54: 0xaa1403e0, 0x152fa58: 0x940003c1,
    0x152fa5c: 0xf100041f, 0x152fa64: 0x54000141,
    0x152fa98: 0x94000380, 0x152faa4: 0x97e0ff5e,
    0x152faac: 0x97d10952,
    0x1539dd4: 0xa9ba7bfd, 0x153a358: 0xd63f0120,
    0x1531184: 0xa9ba7bfd, 0x15314c8: 0x940001b9,
    0x1536c48: 0xd63f0100, 0x1536c70: 0xb100041f,
    0x1532aa4: 0xd10643ff, 0x1532b68: 0x94000b78,
    0x1532c94: 0x97fffdb2, 0x153235c: 0xd10583ff,
    0x153244c: 0x97fffe6a, 0x1533538: 0xd10103ff,
    0x1533580: 0xd63f0140, 0x153a368: 0x9101a3e0,
    0x153a440: 0x97fffdee, 0x1547b30: 0xf81c0ffd,
    0x15480ec: 0xa9ba7bfd, 0x1c85498: 0x35000269,
    0x1de5090: 0xa9ba7bfd, 0x1de52a0: 0xf9406ff4,
    0x1de52ac: 0x9400040b, 0x1de52c8: 0x97af507f,
    0x1de52cc: 0xaa1f03f4, 0x1538fc0: 0xd10503ff,
    0x1539018: 0x910263e3, 0x1539048: 0xd63f0120,
    0x13334fc: 0xa9ba7bfd,
    0x1331fe8: 0xd10183ff, 0x1332154: 0xd10503ff, 0x133257c: 0x528000a8,
    0x1332584: 0x39000288, 0x13323b8: 0x9400007f, 0x13325b4: 0xa9ba7bfd,
    0x1332414: 0x91060268, 0x1332418: 0x52800029,
    0x133241c: 0x089ffd09, 0x1332420: 0xf9006fe9,
    0x1333194: 0x97fffbf0,
    0x137e7dc: 0xd101c3ff, 0x137e7fc: 0x340004c0,
    0x137e91c: 0xd101c3ff,
    0x137eabc: 0xd101c3ff, 0x137eadc: 0x340004e0,
}
SHARED_MEMORY_RETURN_OFFSET = 0x1536c4c
SHARED_MEMORY_RETURN_OPCODE = 0x37f808c0
SERVICE_SHARED_MEMORY_LABELS = {1: 'model_fd', 2: 'options_fd'}
SHARED_MEMORY_LABELS = {1: 'model_fd', 2: 'options_fd', 3: 'output_fd'}
SHARED_MEMORY_ROLES = {1: 'service', 2: 'service', 3: 'worker'}
MAP_FAILED = 0xffffffffffffffff

SERVICE_OPS = {
    0x1f19c: 0xb9400268, 0x1f1c8: 0xd63f0100,
    0x1f1cc: 0x340000e0, 0x1f200: 0xd63f0100,
    0x1f204: 0x340000e0, 0x1f2e0: 0xf9400ee0,
    0x1ff94: 0x940284af, 0x1ff98: 0xf85e03b4,
    0x2009c: 0x94028475, 0x23544: 0xd63f02e0,
    0x23548: 0x2a0003f6,
}


class CaptureError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CaptureError(message)


def sha256_file(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


class Elf64:
    PT_LOAD = 1
    PT_NOTE = 4

    def __init__(self, path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        require(self.data[:6] == b'\x7fELF\x02\x01', f'{self.path}: not ELF64 little-endian')
        header = struct.unpack_from('<16sHHIQQQIHHHHHH', self.data, 0)
        self.machine = header[2]
        self.phoff = header[5]
        self.phentsize = header[9]
        self.phnum = header[10]
        require(self.machine == 183, f'{self.path}: not AArch64')
        self.loads = []
        self.notes = []
        for index in range(self.phnum):
            at = self.phoff + index * self.phentsize
            fields = struct.unpack_from('<IIQQQQQQ', self.data, at)
            p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = fields
            item = dict(type=p_type, flags=p_flags, offset=p_offset, vaddr=p_vaddr,
                        filesz=p_filesz, memsz=p_memsz, align=p_align)
            if p_type == self.PT_LOAD:
                self.loads.append(item)
            elif p_type == self.PT_NOTE:
                self.notes.append(item)
        require(self.loads, f'{self.path}: no PT_LOAD segments')

    def vma_bytes(self, address, size):
        require(size >= 0 and address >= 0, 'invalid ELF VMA range')
        for segment in self.loads:
            start = segment['vaddr']
            if start <= address and address + size <= start + segment['filesz']:
                offset = segment['offset'] + address - start
                return self.data[offset:offset + size]
        raise CaptureError(f'{self.path}: VMA 0x{address:x}+0x{size:x} is not file-backed')

    def build_id(self):
        for note in self.notes:
            data = self.data[note['offset']:note['offset'] + note['filesz']]
            at = 0
            while at + 12 <= len(data):
                namesz, descsz, note_type = struct.unpack_from('<III', data, at)
                at += 12
                name = data[at:at + namesz]
                at = (at + namesz + 3) & ~3
                desc = data[at:at + descsz]
                at = (at + descsz + 3) & ~3
                if note_type == 3 and name.rstrip(b'\0') == b'GNU':
                    return desc.hex()
        raise CaptureError(f'{self.path}: GNU build ID absent')

    def bias_for_mapping(self, start, file_offset, map_length):
        candidates = []
        page = 0x1000
        require(map_length > 0, 'mapping length must be positive')
        for segment in self.loads:
            # mmap offsets and addresses are page-aligned even when p_offset and
            # p_vaddr are not. A mapping can therefore begin before p_offset.
            first = segment['offset'] & -page
            last = (segment['offset'] + segment['filesz'] + page - 1) & -page
            # The mapping may extend past p_filesz for BSS or RELRO. Its
            # aligned start owns the file-backed page; all mapped images are
            # then required to agree on exactly one bias by intersection.
            if first <= file_offset < last:
                candidates.append(start - file_offset + segment['offset'] - segment['vaddr'])
        return candidates


def validate_elf(elf, expected_sha, expected_build, opcodes):
    require(not elf.path.is_symlink() and elf.path.is_file(), f'{elf.path}: not a regular file')
    require(sha256_file(elf.path) == expected_sha, f'{elf.path}: hash mismatch')
    require(elf.build_id() == expected_build, f'{elf.path}: build ID mismatch')
    for address, expected in opcodes.items():
        actual = struct.unpack('<I', elf.vma_bytes(address, 4))[0]
        require(actual == expected,
                f'{elf.path}: 0x{address:x} opcode 0x{actual:08x}, expected 0x{expected:08x}')


def validate_bias_math(elf):
    synthetic = 0x100000000
    for segment in elf.loads:
        file_offset = segment['offset'] & -0x1000
        virtual = segment['vaddr'] & -0x1000
        candidates = elf.bias_for_mapping(synthetic + virtual, file_offset, 0x1000)
        require(synthetic in candidates,
                f'{elf.path}: aligned mapping bias failed for segment 0x{segment["offset"]:x}')
        extended = elf.bias_for_mapping(synthetic + virtual, file_offset, 0x3000)
        require(synthetic in extended,
                f'{elf.path}: extended mapping bias failed for segment 0x{segment["offset"]:x}')


def validate_cp3a_table(elf):
    version = struct.unpack('<I', elf.vma_bytes(0x1f81148, 4))[0]
    require(version == 4, f'{elf.path}: CP3A HAL table version is {version}, expected 4')


def load_payload_module():
    path = PAYLOAD / 'tools/tpu-cp3a-payload.py'
    spec = importlib.util.spec_from_file_location('tpu_cp3a_payload', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def proc_tail(pid):
    data = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
    return data


def process_record(role, pid):
    tail = proc_tail(pid)
    require(tail[0] != b'Z', f'{role}: process is a zombie')
    return {
        'role': role,
        'pid': int(pid),
        'start': int(tail[19]),
        'exe': os.path.realpath(f'/proc/{pid}/exe'),
        'root': os.path.realpath(f'/proc/{pid}/root'),
    }


def write_new(path, data):
    path = Path(path)
    require(not path.exists() and not path.is_symlink(), f'artifact already exists: {path}')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)


def write_json_new(path, value):
    write_new(path, (json.dumps(value, sort_keys=True) + '\n').encode())


def update_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    require(not temporary.exists() and not temporary.is_symlink(), f'temporary exists: {temporary}')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write((json.dumps(value, sort_keys=True) + '\n').encode())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def current_pid():
    return int(gdb.selected_inferior().pid)


def current_thread():
    return int(gdb.selected_thread().global_num)


def reg(name):
    return int(gdb.selected_frame().read_register(name)) & 0xffffffffffffffff


def read_mem(address, size):
    require(0 < size <= 64 * 1024 * 1024, f'invalid memory read size: {size}')
    return bytes(gdb.selected_inferior().read_memory(address, size))


def read_u64(address):
    return struct.unpack('<Q', read_mem(address, 8))[0]


def read_u32(address):
    return struct.unpack('<I', read_mem(address, 4))[0]


def read_cstring(address, maximum=256):
    data = read_mem(address, maximum)
    end = data.find(b'\0')
    require(end >= 0, 'unterminated inferior string')
    return data[:end].decode('ascii')


SETUP_PREFIX = bytes.fromhex('140000000000000000000a001200080007000c000a00000000000005')
KCI_PAYLOAD = Path('/sys/kernel/debug/edgetpu/janeiro/kci_payload')
KCI_LOWMEM = Path('/sys/kernel/debug/edgetpu/janeiro/kci_lowmem')


def validate_setup_request(payload, scratch_iova):
    require(len(payload) == 0x80, 'setup request is not 128 bytes')
    require(payload[:len(SETUP_PREFIX)] == SETUP_PREFIX, 'setup request is not the stock type-5 schema')
    require(struct.unpack_from('<Q', payload, 56)[0] == scratch_iova,
            'setup scratch base changed before final sync')
    require(struct.unpack_from('<Q', payload, 64)[0] == 0x100000,
            'setup scratch size is not the proven stock 1 MiB')
    require(payload[68:] == bytes(len(payload) - 68), 'setup request has unexpected trailing data')
    return hashlib.sha256(payload).hexdigest()


def validate_setup_request_self_test():
    require(SETUP_PREFIX == struct.pack('<7I', 0x14, 0, 0x000a0000, 0x00080012,
                                       0x000c0007, 0x0000000a, 0x05000000),
            'setup prefix endianness self-check failed')
    payload = bytearray(0x80)
    payload[:len(SETUP_PREFIX)] = SETUP_PREFIX
    struct.pack_into('<Q', payload, 56, 0xfff00000)
    struct.pack_into('<Q', payload, 64, 0x100000)
    validate_setup_request(payload, 0xfff00000)
    mutations = []
    wrong_schema = bytearray(payload)
    wrong_schema[27] = 0
    mutations.append(wrong_schema)
    wrong_scratch = bytearray(payload)
    struct.pack_into('<Q', wrong_scratch, 56, 0xfe000000)
    mutations.append(wrong_scratch)
    wrong_size = bytearray(payload)
    struct.pack_into('<Q', wrong_size, 64, 0x1000000)
    mutations.append(wrong_size)
    trailing = bytearray(payload)
    trailing[-1] = 1
    mutations.append(trailing)
    for candidate in mutations:
        try:
            validate_setup_request(candidate, 0xfff00000)
        except CaptureError:
            continue
        raise CaptureError('setup-request negative control passed unexpectedly')


def write_whole_file(path, data):
    require(not path.is_symlink() and path.is_file(), f'debugfs target is not a regular file: {path}')
    fd = os.open(path, os.O_WRONLY)
    try:
        require(os.write(fd, data) == len(data), f'short debugfs write: {path}')
    finally:
        os.close(fd)


def lowmem_provision(capture, payload):
    require(os.geteuid() == 0, 'lowmem provisioning requires the root capture process')
    require(len(payload) == 0x80, 'lowmem payload must be 128 bytes')
    capture.identity()
    write_whole_file(KCI_PAYLOAD, payload)
    capture.identity()
    write_whole_file(KCI_LOWMEM, b'4096\n')
    fd = os.open(KCI_LOWMEM, os.O_RDONLY)
    try:
        text = os.read(fd, 32)
    finally:
        os.close(fd)
    physical = int(text.strip(), 16)
    require(0x11000000 <= physical < 0x100000000 and physical & 0xfff == 0,
            f'invalid DMA32 physical page: 0x{physical:x}')
    return physical


def write_inferior_u64(capture, address, value):
    capture.identity()
    gdb.selected_inferior().write_memory(address, struct.pack('<Q', value))
    require(read_u64(address) == value, 'inferior u64 write readback failed')


class Capture:
    def __init__(self, payload_module):
        self.payload = payload_module
        self.graph = payload_module.graph_module()
        self.terminating = False
        self.succeeded = False
        self.execs = 0
        self.forks_seen = 0
        self.forks_assigned = 0
        self.fork_parents = []
        self.roles = {}
        self.h = None
        self.s = None
        self.device = None
        self.device_handle = None
        self.setup_this = None
        self.setup_normal_open = False
        self.setup_guarded_open = False
        self.setup_entry = False
        self.setup_submit = False
        self.setup_completion_path = False
        self.type5_setup = False
        self.device_open = False
        self.scratch_iova = None
        self.pending_map = None
        self.setup_original_iova = None
        self.setup_physical = None
        self.setup_transport_armed = False
        self.setup_transport_finalized = False
        self.setup_sync_complete = False
        self.setup_request_sha = None
        self.pending_syncs = {}
        self.model_cache_handle = None
        self.init_gates = set()
        self.cold = False
        self.chain = set()
        self.service_spawner = None
        self.spawner_loop = None
        self.request_id = None
        self.proxy_thread = None
        self.worker_request = None
        self.worker_thread = None
        self.shared_memory = []
        self.pending_shared_call = None
        self.pending_shared_allocation = None
        self.local_compiler = None
        self.service_compile_args = None
        self.worker_compile_args = None
        self.builder_mode = None
        self.direct = None
        self.copy_complete = False
        self.private_data_audit = False
        self.common = False
        self.client = None
        self.breakpoints = []

    def identity(self):
        if OFFLINE:
            return
        kernel = os.environ.get('TPU_EXPECTED_KERNEL')
        boot = os.environ.get('TPU_EXPECTED_BOOT_ID')
        require(kernel and boot, 'expected kernel/boot identity is missing')
        compatible = Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[0]
        require(compatible == b'google,gs201-cheetah', 'intrinsic cheetah identity failed')
        require(os.uname().release == kernel, 'kernel identity changed')
        actual = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        require(actual == boot, 'boot identity changed')
        bootconfig = Path('/proc/bootconfig').read_text()
        require('androidboot.slot_suffix = "_b"\n' in bootconfig, 'slot B identity failed')

    def artifact_json(self, path, value):
        self.identity()
        write_json_new(path, value)

    def publish_role(self, role, pid, update=False, parent=None):
        record = process_record(role, pid)
        if parent is not None:
            require(parent['child_role'] == role, f'{role}: fork parent child-role mismatch')
            require(int(proc_tail(pid)[1]) == parent['pid'], f'{role}: fork parent PID mismatch')
            record['parent_role'] = parent['role']
            record['parent_pid'] = parent['pid']
        path = STATE / f'{role}.json'
        if update:
            previous = json.loads(path.read_text())
            require(previous['pid'] == record['pid'] and
                    int(previous['start']) == record['start'], f'{role}: PID identity changed')
            for key in ('parent_role', 'parent_pid'):
                if key in previous:
                    record[key] = previous[key]
            self.identity()
            update_json(path, record)
        else:
            self.artifact_json(path, record)
        self.roles[role] = record
        return record

    def require_role(self, role):
        require(current_pid() == self.roles[role]['pid'], f'expected {role}, got PID {current_pid()}')
        self.publish_role(role, current_pid(), update=True)

    def record_client(self):
        path = STATE / 'client.json'
        deadline = time.monotonic() + 120
        while not path.exists():
            require(time.monotonic() < deadline, 'client identity record timeout')
            time.sleep(0.05)
        record = json.loads(path.read_text())
        require(record['role'] == 'client', 'client role mismatch')
        require(record['exe'] == str(ROOT / 'mnt/bin/tpu-cp3a-nnapi'), 'client executable mismatch')
        require(record['root'] == str(ROOT), 'client root mismatch')
        current = process_record('client', record['pid'])
        for key in ('pid', 'start', 'exe', 'root'):
            require(current[key] == record[key], f'client {key} changed')
        self.client = current

    def kill_role(self, role, allow_exec_change=False):
        record = self.roles.get(role) if role != 'client' else self.client
        if not record:
            return True
        try:
            self.identity()
            tail = proc_tail(record['pid'])
            if tail[0] == b'Z':
                return True
            require(int(tail[19]) == int(record['start']), f'{role}: PID reused')
            require(os.path.realpath(f"/proc/{record['pid']}/root") == record['root'],
                    f'{role}: root changed')
            executable = os.path.realpath(f"/proc/{record['pid']}/exe")
            if not allow_exec_change:
                require(executable == record['exe'], f'{role}: executable changed')
            else:
                allowed = {record['exe'], str(ROOT / 'mnt/bin/tpu-system-exec'),
                           str(ROOT / 'vendor/bin/hw' / SERVICE_NAME)}
                require(executable in allowed, f'{role}: unexpected executable')
            os.kill(record['pid'], 9)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                try:
                    if proc_tail(record['pid'])[0] == b'Z':
                        return True
                except FileNotFoundError:
                    return True
                time.sleep(0.05)
            return False
        except (CaptureError, FileNotFoundError, ProcessLookupError) as error:
            print(f'CP3A CLEANUP NOTE: {role}: {error}', flush=True)
            return False

    def stop_all(self):
        deaths = {}
        self.terminating = True
        for role in ('client', 'worker', 'loop', 'service'):
            deaths[role] = self.kill_role(role, allow_exec_change=(role == 'service'))
        for inferior in list(gdb.inferiors()):
            pid = inferior.pid
            if not pid or any(r.get('pid') == pid for r in self.roles.values()):
                continue
            try:
                self.identity()
                os.kill(pid, 9)
            except (ProcessLookupError, CaptureError):
                pass
        return deaths

    def fatal(self, message):
        print(f'CP3A CAPTURE FAIL: {message}', flush=True)
        if not self.terminating:
            self.stop_all()
        self.succeeded = False
        gdb.execute('quit 1')

    def gate(self, function):
        def wrapped():
            try:
                sync_forks(self)
                function()
                return False
            except Exception as error:
                self.fatal(f'{function.__name__}: {error}')
                return True
        return wrapped

    def breakpoint(self, base, offset, function, fatal_only=False):
        require(base is not None, f'breakpoint base missing for 0x{offset:x}')
        address = base + offset
        handler = (lambda: self.fatal(f'forbidden stop reached: 0x{offset:x}')) if fatal_only else function
        point = GatePoint(address, self.gate(handler))
        self.breakpoints.append(point)
        return point

    def catchpoint(self, spec, function):
        before = {point.number for point in gdb.breakpoints()}
        gdb.execute(f'catch {spec}')
        created = [point for point in gdb.breakpoints() if point.number not in before]
        require(len(created) == 1, f'could not create catchpoint: {spec}')
        number = created[0].number
        CATCH_HANDLERS[number] = self.gate(function)
        # Return catchpoint stops to the outer resume loop. A command-level
        # continue only resumes the first fork; the second fork returns to run().
        gdb.execute(f'commands {number}\npython catch_dispatch({number})\nend')
        return number

    def dump(self, name, address, length):
        require(0 < length <= 64 * 1024 * 1024, f'{name}: invalid length {length}')
        data = read_mem(address, length)
        self.identity()
        write_new(CAP / name, data)
        return data


class GatePoint(gdb.Breakpoint):
    def __init__(self, spec, handler, temporary=False):
        self.handler = handler
        super().__init__(f'*0x{spec:x}', gdb.BP_BREAKPOINT, internal=True, temporary=temporary)

    def stop(self):
        return self.handler()


CATCH_HANDLERS = {}


def catch_dispatch(number):
    CATCH_HANDLERS[number]()


def mapped_bias(capture, pid, elf, host_path):
    host_path = str(host_path)
    mappings = []
    for line in Path(f'/proc/{pid}/maps').read_text().splitlines():
        fields = line.split(None, 5)
        if len(fields) != 6:
            continue
        addresses, perms, offset, dev, inode, path = fields
        if path != host_path or int(inode) == 0 or 'r' not in perms:
            continue
        start, end = (int(value, 16) for value in addresses.split('-'))
        file_offset = int(offset, 16)
        mapped = Path(f'/proc/{pid}/map_files/{addresses}')
        require(mapped.exists(), f'map_files entry missing: {mapped}')
        require(sha256_file(mapped) == sha256_file(elf.path), f'mapped image hash mismatch: {mapped}')
        candidates = elf.bias_for_mapping(start, file_offset, end - start)
        require(candidates, f'no PT_LOAD owns mapping {addresses} offset=0x{file_offset:x} '
                            f'length=0x{end-start:x} of {host_path}')
        mappings.append(set(candidates))
    require(mappings, f'no mapped image found for {host_path}')
    biases = set.intersection(*mappings)
    require(len(biases) == 1, f'ambiguous or inconsistent load bias for {host_path}: {biases}')
    return biases.pop()


def verify_runtime_opcodes(capture, bias, opcodes):
    for offset, expected in opcodes.items():
        actual = read_u32(bias + offset)
        require(actual == expected,
                f'runtime 0x{offset:x} opcode 0x{actual:08x}, expected 0x{expected:08x}')


def symbol_address(expression):
    return int(gdb.parse_and_eval(f'&{expression}')) & 0xffffffffffffffff


def resolve_service(capture):
    pid = current_pid()
    capture.s = mapped_bias(capture, pid, capture.service_elf,
                            ROOT / 'vendor/bin/hw' / SERVICE_NAME)
    verify_runtime_opcodes(capture, capture.s, SERVICE_OPS)
    gdb.execute(f'add-symbol-file {capture.service_elf.path} 0x{capture.s + 0x1f000:x}')
    create = '_ZN7android7darwinn26EdgeTpuServiceAppConnector6CreateEv'
    require(symbol_address(create) == capture.s + 0x3e950, 'service Create symbol mismatch')
    capture.install_service_gates()


def resolve_hal(capture):
    capture.h = mapped_bias(capture, current_pid(), capture.hal_elf,
                            ROOT / 'vendor/lib64/libdarwinn_hal.so')
    verify_runtime_opcodes(capture, capture.h, HAL_OPS)
    gdb.execute(f'add-symbol-file {capture.hal_elf.path} 0x{capture.h + 0x9246a0:x}')
    require(symbol_address('GetDarwinnHalFunctions') == capture.h + 0x152f9ec,
            'HAL GetDarwinnHalFunctions symbol mismatch')
    capture.install_hal_gates()


def verify_role_hal(capture, role):
    require(capture.h is not None, f'{role}: service HAL bias is unresolved')
    validate_elf(capture.hal_elf, HAL_SHA, HAL_BUILD_ID, HAL_OPS)
    bias = mapped_bias(capture, current_pid(), capture.hal_elf,
                       ROOT / 'vendor/lib64/libdarwinn_hal.so')
    require(bias == capture.h,
            f'{role}: HAL bias mismatch: actual=0x{bias:x} service=0x{capture.h:x}')
    verify_runtime_opcodes(capture, bias, HAL_OPS)
    print(f'CP3A HAL IDENTITY {role}: bias=0x{bias:x} matches service', flush=True)


def on_exec(capture):
    capture.execs += 1
    require(capture.execs <= 3, 'fourth exec is forbidden')
    pid = current_pid()
    if capture.execs == 1:
        record = capture.publish_role('service', pid)
        require(record['exe'] == str(ROOT / 'system/bin/toybox'),
                'first exec is not /system/bin/env (toybox)')
        require(record['root'] == str(ROOT), 'first exec root mismatch')
        return
    if capture.execs == 2:
        record = capture.publish_role('service', pid, update=True)
        require(record['exe'] == str(ROOT / 'mnt/bin/tpu-system-exec'),
                'second exec is not tpu-system-exec')
        require(record['root'] == str(ROOT), 'second exec root mismatch')
        return
    record = capture.publish_role('service', pid, update=True)
    require(record['exe'] == str(ROOT / 'vendor/bin/hw' / SERVICE_NAME), 'third exec is not NNAPI')
    require(record['root'] == str(ROOT), 'third exec root mismatch')
    resolve_service(capture)


def sync_forks(capture):
    if 'service' not in capture.roles:
        return
    known = {record['pid'] for record in capture.roles.values()}
    new = [inferior.pid for inferior in gdb.inferiors()
           if inferior.pid and inferior.pid not in known]
    pending = capture.forks_seen - capture.forks_assigned
    require(len(new) <= pending, f'unexpected new inferior(s): {new}')
    for pid in new:
        require(capture.forks_assigned < capture.forks_seen, 'fork appeared before its catch event')
        role = 'loop' if capture.forks_assigned == 0 else 'worker'
        parent = capture.fork_parents[capture.forks_assigned]
        require(parent['child_role'] == role, f'{role}: fork parent record mismatch')
        capture.publish_role(role, pid, parent=parent)
        capture.forks_assigned += 1


def on_fork(capture):
    capture.forks_seen += 1
    require(capture.forks_seen <= 2, 'extra compiler/request-worker fork is forbidden')
    child_role = 'loop' if capture.forks_seen == 1 else 'worker'
    parent_role = 'service' if capture.forks_seen == 1 else 'loop'
    require(parent_role in capture.roles and current_pid() == capture.roles[parent_role]['pid'],
            f'{child_role}: fork parent is not {parent_role}')
    capture.fork_parents.append({
        'role': parent_role, 'pid': current_pid(), 'child_role': child_role,
    })
    require(len(capture.fork_parents) == capture.forks_seen, 'fork parent history mismatch')


def service_gate(capture, offset):
    print(f'CP3A GATE service+0x{offset:x} pid={current_pid()}', flush=True)
    require(capture.s is not None, 'service base unresolved')
    if offset == 0x1f19c:
        require(capture.execs == 3 and current_pid() == capture.roles['service']['pid'], 'HAL table gate role')
        resolve_hal(capture)
        table = reg('x19')
        require(table == capture.h + 0x1f81148, 'HAL table address mismatch')
        capture.hal_version = read_u32(table)
        # S+0x1f1a4 b.lt only skips an optional log message and proceeds to
        # HAL +0x08; it does not reject versions below 6. This exact CP3A
        # table has version 4 in the stock image.
        require(capture.hal_version == 4, f'CP3A HAL table version mismatch: {capture.hal_version}')
        capture.hal_table = table
    elif offset == 0x1f1c8:
        require(reg('x8') == capture.h + 0x152f9f8, 'HAL +0x08 init target mismatch')
    elif offset == 0x1f1cc:
        require((reg('x0') & 0xffffffff) == 0, 'HAL +0x08 init failed')
        capture.model_cache_handle = read_u64(reg('sp') + 0x30)
        require(capture.model_cache_handle != 0, 'model-cache handle is zero')
    elif offset == 0x1f200:
        require(reg('x8') == capture.h + 0x152fb2c, 'HAL +0x18 init target mismatch')
        capture.device_open = True
    elif offset == 0x1f204:
        require((reg('x0') & 0xffffffff) == 0, 'HAL +0x18 init failed')
        capture.device_handle = read_u64(reg('sp') + 0x28)
        require(capture.device_handle != 0, 'device handle is zero')
    elif offset == 0x1f2e0:
        capture.device = reg('x23')
        require(read_u64(capture.device + 0x50) == capture.h + 0x1f81148, 'Device HAL table mismatch')
        require(read_u64(capture.device + 0x58) == capture.device_handle, 'Device handle mismatch')
    elif offset == 0x1ff94:
        name = read_cstring(reg('x1'))
        require(name == 'android.hardware.neuralnetworks.IDevice/google-edgetpu',
                f'unexpected binder service: {name}')
    elif offset == 0x1ff98:
        require((reg('x0') & 0xffffffff) == 0, 'addService failed')
    elif offset == 0x2009c:
        required = {0x1f19c, 0x1f1c8, 0x1f1cc, 0x1f200, 0x1f204,
                    0x1f2e0, 0x1ff94, 0x1ff98}
        require(required <= capture.init_gates, 'service readiness gates are incomplete')
        capture.artifact_json(CAP / 'READY', {'pid': current_pid(), 'ready': True})
        capture.record_client()
    capture.init_gates.add(offset)


def hal08_gate(capture, offset):
    if offset == 0x152fa50:
        print(f'CP3A GATE hal08+0x{offset:x} pid={current_pid()} x0=0x{reg("x0"):x} '
              f'target=0x{reg("x8"):x} h=0x{capture.h:x}', flush=True)
    elif offset == 0x152fa5c:
        print(f'CP3A GATE hal08+0x{offset:x} pid={current_pid()} x0=0x{reg("x0"):x}', flush=True)
    else:
        print(f'CP3A GATE hal08+0x{offset:x} pid={current_pid()}', flush=True)


def read_shared_fd_page(pid, fd):
    # Anon-inode dma-bufs cannot be reopened through /proc/pid/fd. Duplicate
    # the exact fd with pidfd_getfd(2) under the existing root ptrace gate.
    pidfd = os.pidfd_open(pid)
    try:
        duplicate = ctypes.CDLL(None, use_errno=True).syscall(438, pidfd, fd, 0)
        if duplicate < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error), f'pidfd_getfd({pid}, {fd})')
    finally:
        os.close(pidfd)
    try:
        with mmap_module.mmap(duplicate, 0x1000, flags=mmap_module.MAP_SHARED,
                              prot=mmap_module.PROT_READ) as view:
            payload = view[:0x80]
    finally:
        os.close(duplicate)
    require(len(payload) == 0x80, 'short read from setup dma-buf')
    return payload


def read_shared_fd_page_self_test():
    fd = os.memfd_create('tpu-cp3a-fd-source-control', 0)
    try:
        expected = bytes(range(0x80))
        os.ftruncate(fd, 0x1000)
        target = os.readlink(f'/proc/{os.getpid()}/fd/{fd}')
        require(target.startswith('/memfd:') and target != '/dev/ashmem',
                f'memfd fdlink self-check failed: {target}')
        require(os.pwrite(fd, expected, 0) == len(expected), 'memfd write failed')
        require(read_shared_fd_page(os.getpid(), fd) == expected,
                'independent fd mapping did not return the stock bytes')
    finally:
        os.close(fd)


def map_dmabuf_gate(capture, offset):
    require(capture.device_open, 'MAP_DMABUF outside device open')
    if offset == 0x137e7dc:
        if capture.type5_setup:
            return
        arg = reg('x2')
        size = read_u64(arg + 8)
        if size == 0x100000:
            require(capture.scratch_iova is None, 'multiple stock setup scratch mappings')
            kind = 'scratch'
        elif size == 0x1000:
            require(capture.setup_original_iova is None,
                    'unexpected additional 4 KiB MAP_DMABUF during setup')
            require(capture.scratch_iova is not None, 'setup payload mapped before its scratch')
            kind = 'setup'
        else:
            return
        capture.require_role('service')
        require(capture.pending_map is None, 'nested MAP_DMABUF gate')
        capture.pending_map = {'kind': kind, 'arg': arg, 'fd': read_u32(arg + 24),
                               'pid': current_pid(), 'thread': current_thread()}
        return
    require(offset == 0x137e7fc, 'unknown MAP_DMABUF return gate')
    pending = capture.pending_map
    if pending is None:
        return
    capture.require_role('service')
    require(pending['pid'] == current_pid() and pending['thread'] == current_thread(),
            'MAP_DMABUF return changed process or thread')
    capture.pending_map = None
    require((reg('x0') & 0xffffffff) == 0, f'{pending["kind"]} MAP_DMABUF failed')
    original = read_u64(pending['arg'] + 16)
    require(original != 0 and original & 0xfff == 0, 'MAP_DMABUF returned an invalid IOVA')
    if pending['kind'] == 'scratch':
        capture.scratch_iova = original
        print(f'CP3A SETUP SCRATCH iova=0x{original:x} size=0x100000', flush=True)
        return
    require(original != capture.scratch_iova, 'setup payload and scratch IOVAs overlap')
    physical = lowmem_provision(capture, bytes(0x80))
    write_inferior_u64(capture, pending['arg'] + 16, physical)
    capture.setup_original_iova = original
    capture.setup_physical = physical
    capture.setup_fd = pending['fd']
    capture.setup_transport_armed = True
    print(f'CP3A SETUP TRANSPORT original=0x{original:x} physical=0x{physical:x}', flush=True)


def unmap_dmabuf_gate(capture):
    if not capture.setup_transport_armed:
        return
    capture.require_role('service')
    arg = reg('x2')
    address = read_u64(arg + 16)
    if address == capture.setup_original_iova:
        return
    require(address == capture.setup_physical, 'unexpected setup UNMAP_DMABUF address')
    write_inferior_u64(capture, arg + 16, capture.setup_original_iova)
    print('CP3A SETUP UNMAP restored original IOVA', flush=True)


def dma_sync_gate(capture):
    require(capture.device_open, 'DMA_BUF_IOCTL_SYNC outside device open')
    if not capture.setup_transport_armed or capture.setup_transport_finalized:
        return
    # As in MAP_DMABUF, entry w1 is the fd (here the dma-buf fd), x2 its arg.
    fd = reg('x1') & 0xffffffff
    if fd != capture.setup_fd:
        return
    capture.require_role('service')
    key = (current_pid(), current_thread(), fd)
    flags = read_u64(reg('x2'))
    require(key not in capture.pending_syncs, 'nested setup dma-buf sync')
    require(flags in (1, 2, 3, 5, 6, 7), f'unexpected setup dma-buf sync flags: {flags}')
    require(capture.setup_submit, 'setup dma-buf sync occurred outside the VII sender')
    capture.pending_syncs[key] = flags
    if not flags & 4:
        print(f'CP3A SETUP CPU SYNC START flags={flags}', flush=True)
        return
    require(capture.setup_entry, 'setup final sync occurred before SetupFirmware entry')
    link = os.readlink(f'/proc/{current_pid()}/fd/{fd}')
    require(link in ('/dev/dma_heap/system', '/dmabuf:system'),
            f'unexpected setup dma-buf source: {link}')
    payload = read_shared_fd_page(current_pid(), fd)
    request_sha = validate_setup_request(payload, capture.scratch_iova)
    physical = lowmem_provision(capture, payload)
    require(physical == capture.setup_physical,
            f'lowmem page moved: 0x{capture.setup_physical:x} -> 0x{physical:x}')
    capture.identity()
    write_new(CAP / 'setup-request.bin', payload)
    capture.setup_request_sha = request_sha
    capture.artifact_json(CAP / 'setup-transport.json', {
        'request_sha256': request_sha,
        'request_bytes': len(payload),
        'payload_modified': False,
        'request_source': 'independent shared mapping of the stock setup dma-buf fd',
        'original_iova': f'0x{capture.setup_original_iova:x}',
        'physical_address': f'0x{physical:x}',
        'scratch_iova': f'0x{capture.scratch_iova:x}',
        'scratch_size': 0x100000,
        'sync': 'DMA_BUF_IOCTL_SYNC ' + {5: 'END|READ', 6: 'END|WRITE', 7: 'END|RW'}[flags],
    })
    capture.setup_transport_finalized = True
    print(f'CP3A SETUP FINAL request={request_sha} physical=0x{physical:x}', flush=True)


def dma_sync_return_gate(capture):
    # x1 now holds the request constant; the wrapper saved entry fd at sp+0x5c.
    key = (current_pid(), current_thread(), read_u32(reg('sp') + 0x5c))
    if key not in capture.pending_syncs:
        return
    capture.require_role('service')
    flags = capture.pending_syncs.pop(key)
    require((reg('x0') & 0xffffffff) == 0, 'setup dma-buf sync ioctl failed')
    if flags & 4:
        require(capture.setup_transport_finalized,
                'setup sync returned without finalized physical request evidence')
        capture.setup_sync_complete = True
        print('CP3A SETUP CPU SYNC END verified', flush=True)


def setup_gate(capture, offset):
    print(f'CP3A GATE setup+0x{offset:x} pid={current_pid()} '
          f'x0=0x{reg("x0"):x} x1=0x{reg("x1"):x} x2=0x{reg("x2"):x}', flush=True)
    if offset == 0x1333194:
        require((reg('x1') | reg('x2')) == 0, 'normal-open setup arguments are not zero')
        capture.setup_this = reg('x20')
        require(capture.setup_this != 0, 'normal-open Device is null')
        capture.setup_normal_open = True
        capture.setup_entry = False
        capture.setup_completion_path = False
    elif offset == 0x1331fe8:
        require(reg('x1') == 1 and reg('x2') == 0x100000000,
                'guarded-open setup arguments mismatch')
        capture.setup_this = reg('x0')
        require(capture.setup_this != 0, 'guarded-open Device is null')
        capture.setup_guarded_open = True
        capture.setup_entry = False
        capture.setup_completion_path = False
    elif offset == 0x1332154:
        require(reg('x0') == capture.setup_this, 'type-5 setup Device mismatch')
        if reg('x1') == 0 and reg('x2') == 0:
            require(capture.setup_normal_open, 'type-5 zero/zero setup lacks normal open')
        elif reg('x1') == 1 and reg('x2') == 0x100000000:
            require(capture.setup_guarded_open, 'type-5 guarded setup lacks guarded open')
        else:
            raise CaptureError(f'type-5 setup arguments are not stock: x1=0x{reg("x1"):x} x2=0x{reg("x2"):x}')
        capture.setup_entry = True
    elif offset == 0x13325b4:
        require(capture.setup_entry, 'type-5 submission without setup entry')
        require(not capture.setup_submit, 'multiple type-5 setup submissions are forbidden')
        capture.setup_submit = True
    elif offset == 0x133241c:
        require(capture.setup_entry and capture.setup_submit, 'type-5 completion without setup submission')
        require(capture.setup_transport_finalized and capture.setup_sync_complete,
                'type-5 completion lacks physical request and sync evidence')
        require(reg('x19') == capture.setup_this, 'type-5 completion Device mismatch')
        require(reg('x8') == capture.setup_this + 0x180, 'type-5 completion flag address mismatch')
        require((reg('x9') & 0xffffffff) == 1, 'type-5 completion value is not one')
        capture.artifact_json(CAP / 'setup-complete.json', {
            'hal_completion_path': True,
            'request_sha256': capture.setup_request_sha,
            'physical_address': f'0x{capture.setup_physical:x}',
            'payload_modified': False,
            'physical_transport_verified': True,
        })
        capture.setup_completion_path = True
    elif offset == 0x1332420:
        require(capture.setup_completion_path, 'type-5 success flag store was not observed')
        require(read_mem(capture.setup_this + 0x180, 1) == b'\x01',
                'type-5 setup completion flag is not set')
        capture.type5_setup = True
    else:
        raise CaptureError(f'unknown type-5 setup gate: 0x{offset:x}')


def cold_gate(capture):
    print(f'CP3A GATE cold+0x23544 pid={current_pid()}', flush=True)
    capture.require_role('service')
    require(capture.device is not None and capture.device_handle is not None, 'cold Device missing')
    live_table = read_u64(capture.device + 0x50)
    live_handle = read_u64(capture.device + 0x58)
    require(live_table == capture.h + 0x1f81148, 'cold live Device HAL table mismatch')
    require(live_handle == capture.device_handle, 'cold live Device handle changed')
    require(reg('x23') == capture.h + 0x152fe0c, 'cold HAL +0x48 target mismatch')
    require(reg('x26') == capture.device + 0x50, 'cold table argument mismatch')
    require(reg('x22') == live_handle, 'cold handle argument mismatch')
    capture.cold = True


def cold_returned(capture):
    if not capture.succeeded:
        raise CaptureError('cold prepareModel returned before successful terminal completion')


def require_shared_memory_complete(capture, worker_output=False):
    labels = SHARED_MEMORY_LABELS if worker_output else SERVICE_SHARED_MEMORY_LABELS
    require(capture.pending_shared_call is None and capture.pending_shared_allocation is None,
            'shared-memory allocation is still pending')
    require(len(capture.shared_memory) == len(labels),
            f'shared-memory mapping set is incomplete: expected {len(labels)}')
    for sequence, label in labels.items():
        evidence = capture.shared_memory[sequence - 1]
        require(evidence['role'] == SHARED_MEMORY_ROLES[sequence] and
                evidence['sequence'] == sequence and evidence['label'] == label and
                evidence['fdlink'].startswith('/memfd:') and
                evidence['mmap_result'] != f'0x{MAP_FAILED:x}',
                f'shared-memory evidence is incomplete or invalid for {label}')


def require_worker_output_context(capture):
    require(0x15314c8 in capture.chain and capture.request_id == 0,
            'worker output_fd allocation without service request ID zero')
    require(0x153a368 not in capture.chain, 'worker output_fd allocation after service return')
    require(capture.worker_request is not None and capture.worker_thread is not None,
            'worker output_fd allocation before worker request binding')
    # The allocator prologue clobbers live x19 with its result pointer. The
    # request pointer saved at H+0x153244c remains the authoritative identity.
    require(read_u64(capture.worker_request + 0x8) == capture.request_id,
            'worker output_fd request ID mismatch')
    require(0x1de5090 in capture.chain, 'worker output_fd allocation before builder DGD0 path')


def shared_memory_call_gate(capture):
    print(f'CP3A GATE shared-memory-call+0x1536c48 pid={current_pid()}', flush=True)
    require(capture.pending_shared_call is None and capture.pending_shared_allocation is None,
            'nested shared-memory allocation')
    role = next((name for name, record in capture.roles.items()
                 if record['pid'] == current_pid()), 'unknown')
    require(role in ('service', 'worker'), f'unexpected shared-memory role: {role}')
    capture.require_role(role)
    sequence = len(capture.shared_memory) + 1
    require(sequence in SHARED_MEMORY_LABELS, 'unexpected additional shared-memory allocation')
    if role == 'service':
        require(capture.cold and 0x1531184 in capture.chain,
                'shared-memory call before compiler proxy')
        require(0x15314c8 not in capture.chain and capture.request_id is None,
                'shared-memory call after compiler proxy submission')
        require(sequence in SERVICE_SHARED_MEMORY_LABELS,
                'service shared-memory allocation order mismatch')
        require(current_thread() == capture.proxy_thread,
                'shared-memory call changed service thread')
    else:
        require(sequence == 3, 'worker output_fd allocation order mismatch')
        require_shared_memory_complete(capture)
        require_worker_output_context(capture)
        require(current_thread() == capture.worker_thread,
                'worker output_fd allocation changed worker thread')
    label = SHARED_MEMORY_LABELS[sequence]
    sp = reg('sp')
    name = read_u64(sp + 0x78)
    name_length = read_u64(sp + 0x80)
    require(name_length == len(label), f'{label}: allocation label length mismatch')
    require(read_mem(name, name_length) == label.encode('ascii'),
            f'{label}: allocation order or label mismatch')
    require(read_u32(capture.h + SHARED_MEMORY_RETURN_OFFSET) == SHARED_MEMORY_RETURN_OPCODE,
            'shared-memory post-call opcode mismatch')
    # One persistent post-call breakpoint is installed with the other HAL gates.
    # Never add, delete or modify a breakpoint from its own stop() callback.
    capture.pending_shared_call = {'role': role, 'sequence': sequence, 'label': label,
                                   'request_id': capture.request_id,
                                   'thread': current_thread()}


def shared_memory_return_gate(capture):
    pending = capture.pending_shared_call
    require(pending is not None, 'unexpected shared-memory post-call stop')
    capture.pending_shared_call = None
    role, sequence, label = pending['role'], pending['sequence'], pending['label']
    capture.require_role(role)
    require(current_thread() == pending['thread'], f'{label}: allocator return changed thread')
    if role == 'worker':
        require_worker_output_context(capture)
    fd = reg('x0') & 0xffffffff
    require(fd & 0x80000000 == 0, f'{label}: allocator returned negative result: 0x{fd:08x}')
    try:
        target = os.readlink(f'/proc/{current_pid()}/fd/{fd}')
    except OSError as error:
        raise CaptureError(f'{label}: could not read fd {fd} link: {error.strerror}')
    require(len(target) <= 256 and all(0x20 <= ord(character) <= 0x7e for character in target),
            f'{label}: fdlink target is not bounded printable evidence')
    require(target != '/dev/ashmem', f'{label}: allocator returned /dev/ashmem')
    require(target.startswith('/memfd:'), f'{label}: fdlink is not memfd: {target}')
    evidence = {'role': role, 'pid': current_pid(), 'thread': pending['thread'],
                'sequence': sequence, 'label': label, 'request_id': pending['request_id'],
                'fd': fd, 'fdlink': target}
    capture.pending_shared_allocation = evidence
    print(f'CP3A SHARED MEMORY role={role} sequence={sequence} label={label} '
          f'request_id={pending["request_id"]} fd={fd} fdlink={target}', flush=True)


def shared_memory_mmap_gate(capture):
    print(f'CP3A GATE shared-memory-mmap+0x1536c70 pid={current_pid()}', flush=True)
    pending = capture.pending_shared_allocation
    require(pending is not None, 'mmap without a validated shared-memory FD')
    capture.require_role(pending['role'])
    require(current_thread() == pending['thread'], 'shared-memory mmap changed allocation thread')
    if pending['role'] == 'worker':
        require_worker_output_context(capture)
    require(pending['sequence'] == len(capture.shared_memory) + 1,
            'shared-memory mmap order mismatch')
    result = reg('x0')
    evidence = dict(pending)
    evidence['mmap_result'] = f'0x{result:x}'
    capture.artifact_json(CAP / f"shared-memory-{pending['sequence']}.json", evidence)
    require(result != MAP_FAILED, f"{pending['label']}: mmap returned MAP_FAILED")
    capture.shared_memory.append(evidence)
    capture.pending_shared_allocation = None
    capture.chain.update((0x1536c48, 0x1536c70))
    print(f"CP3A SHARED MEMORY role={pending['role']} sequence={pending['sequence']} "
          f"label={pending['label']} mmap_result=0x{result:x}", flush=True)


def producer_gate(capture, offset):
    print(f'CP3A GATE producer+0x{offset:x} pid={current_pid()}', flush=True)
    require(capture.cold, 'producer entered before cold prepareModel')
    if offset == 0x1539dd4:
        capture.require_role('service')
        capture.chain.add(offset)
    elif offset == 0x153a358:
        require(0x1539dd4 in capture.chain, 'cold compiler entry missing')
        capture.require_role('service')
        actual = reg('x9')
        object_pointer = reg('x0')
        model_compiler = read_u64(reg('x23') + 0x18)
        vtable = read_u64(object_pointer)
        slot_target = read_u64(vtable + 0x10)
        expected = capture.h + 0x1531184
        expected_vtable = capture.h + 0x1ed3568
        local_pointer = read_u64(object_pointer + 0x10)
        local_vtable = read_u64(local_pointer)
        local_slot = read_u64(local_vtable + 0x10)
        expected_local_vtable = capture.h + 0x1ed4080
        expected_local_target = capture.h + 0x1547b30
        object_matches = object_pointer == model_compiler
        role = next((name for name, record in capture.roles.items()
                     if record['pid'] == current_pid()), 'unknown')
        capture.artifact_json(CAP / 'compiler-target.json', {
            'pid': current_pid(), 'role': role,
            'x0': f'0x{object_pointer:x}', 'x9': f'0x{actual:x}',
            'model_0x18': f'0x{model_compiler:x}',
            'object_model_0x18_matches': object_matches,
            'vtable': f'0x{vtable:x}', 'slot_0x10': f'0x{slot_target:x}',
            'load_bias': f'0x{capture.h:x}',
            'expected_vtable': f'0x{expected_vtable:x}', 'expected_x9': f'0x{expected:x}',
            'vtable_matches': vtable == expected_vtable,
            'slot_matches': slot_target == actual,
            'target_matches': actual == expected,
            'local': f'0x{local_pointer:x}', 'local_vtable': f'0x{local_vtable:x}',
            'local_slot_0x10': f'0x{local_slot:x}',
            'expected_local_vtable': f'0x{expected_local_vtable:x}',
            'expected_local_slot_0x10': f'0x{expected_local_target:x}',
            'local_vtable_matches': local_vtable == expected_local_vtable,
            'local_slot_matches': local_slot == expected_local_target,
        })
        require(object_matches, 'compiler object does not match model +0x18')
        require(vtable == expected_vtable,
                f'compiler proxy vtable mismatch: actual=0x{vtable:x} expected=0x{expected_vtable:x}')
        require(slot_target == actual,
                f'compiler proxy slot mismatch: x9=0x{actual:x} slot=0x{slot_target:x}')
        require(actual != capture.h + 0x154130c, 'model-cache method is not a compiler target')
        require(actual == expected,
                f'compiler proxy target mismatch: actual=0x{actual:x} expected=0x{expected:x}')
        require(reg('x8') == reg('sp') + 0x68, 'compiler proxy result pointer mismatch')
        require(local_vtable == expected_local_vtable,
                f'service nested local vtable mismatch: actual=0x{local_vtable:x}')
        require(local_slot == expected_local_target,
                f'service nested local target mismatch: actual=0x{local_slot:x}')
        capture.service_spawner = object_pointer
        capture.local_compiler = local_pointer
        capture.service_compile_args = {name: reg(name) for name in ('x1', 'x2', 'x3', 'x8')}
        capture.chain.add(offset)
    elif offset == 0x1531184:
        require(0x153a358 in capture.chain, 'compiler proxy virtual call missing')
        capture.require_role('service')
        require(reg('x0') == capture.service_spawner, 'compiler proxy object changed')
        require(reg('x30') == capture.h + 0x153a35c, 'compiler proxy entry LR mismatch')
        require(read_u64(reg('x0')) == capture.h + 0x1ed3568, 'compiler proxy entry vtable mismatch')
        require(read_u32(reg('x0') + 0x8) != 0, 'compiler proxy is not active')
        for name, value in capture.service_compile_args.items():
            require(reg(name) == value, f'compiler proxy argument {name} changed')
        capture.proxy_thread = current_thread()
        capture.chain.add(offset)
    elif offset == 0x15314c8:
        require(0x1531184 in capture.chain, 'compiler proxy entry missing')
        capture.require_role('service')
        require_shared_memory_complete(capture)
        require(capture.request_id is None, 'multiple compiler proxy submissions are forbidden')
        require(reg('x0') == capture.service_spawner, 'compiler proxy submit object mismatch')
        request_id = read_u64(reg('x1') + 0x8)
        require(request_id == 0, f'first compiler proxy request ID is not zero: {request_id}')
        require(read_u64(reg('x0') + 0x68) == 1, 'first compiler proxy request counter mismatch')
        capture.request_id = request_id
        capture.chain.add(offset)
    elif offset == 0x1532aa4:
        require(0x15314c8 in capture.chain, 'compiler proxy submission missing')
        capture.require_role('loop')
        require(capture.forks_seen == 1, 'compile request arrived without exactly one loop fork')
        require(reg('x0') == capture.service_spawner + 0x10, 'compile request spawner mismatch')
        capture.spawner_loop = reg('x0')
        capture.chain.add(offset)
    elif offset == 0x1532b68:
        require(0x1532aa4 in capture.chain, 'compile request entry missing')
        capture.require_role('loop')
        require(capture.forks_seen == 1, 'request-worker fork happened before its loop gate')
        require(reg('x20') == capture.spawner_loop, 'request-worker spawner changed before fork')
        capture.chain.add(offset)
    elif offset == 0x1532c94:
        require(0x1532b68 in capture.chain, 'request-worker fork gate missing')
        capture.require_role('worker')
        verify_role_hal(capture, 'worker')
        require(capture.forks_seen == 2, 'request worker is not the second fork')
        require(reg('x20') == capture.spawner_loop, 'request-worker child spawner mismatch')
        require(reg('x0') == capture.spawner_loop, 'request-worker argument spawner mismatch')
        capture.chain.add(offset)
    elif offset == 0x153235c:
        require(0x1532c94 in capture.chain, 'request-worker argument gate missing')
        capture.require_role('worker')
        require(reg('x0') == capture.spawner_loop, 'request-worker entry spawner mismatch')
        require(reg('x30') == capture.h + 0x1532c98, 'request-worker entry LR mismatch')
        capture.chain.add(offset)
    elif offset == 0x153244c:
        require(0x153235c in capture.chain, 'request-worker entry missing')
        capture.require_role('worker')
        require(reg('x0') == capture.spawner_loop, 'worker compile callback spawner mismatch')
        require(read_u64(reg('x1') + 0x8) == capture.request_id, 'worker request ID mismatch')
        capture.worker_request = reg('x1')
        capture.worker_thread = current_thread()
        capture.chain.add(offset)
    elif offset == 0x1533538:
        require(0x153244c in capture.chain, 'worker compile callback was not queued')
        capture.require_role('worker')
        capture.chain.add(offset)
    elif offset == 0x1533580:
        require(0x1533538 in capture.chain, 'worker local compiler callback missing')
        capture.require_role('worker')
        require(reg('x21') == capture.spawner_loop, 'worker local compiler owner mismatch')
        request = read_u64(reg('x20') + 0x8)
        require(request == capture.worker_request, 'worker local request pointer mismatch')
        require(read_u64(request + 0x8) == capture.request_id, 'worker local request ID mismatch')
        object_pointer = reg('x0')
        require(object_pointer == read_u64(reg('x21')),
                'worker local object does not match spawner-owned local')
        require(object_pointer == capture.local_compiler,
                'worker local object does not match service-captured local')
        vtable = read_u64(object_pointer)
        actual = reg('x10')
        slot_target = read_u64(vtable + 0x10)
        require(vtable == capture.h + 0x1ed4080,
                f'worker local vtable mismatch: actual=0x{vtable:x}')
        require(slot_target == actual,
                f'worker local slot mismatch: x10=0x{actual:x} slot=0x{slot_target:x}')
        require(actual != capture.h + 0x154130c, 'model-cache method is not a local compiler target')
        require(actual == capture.h + 0x1547b30,
                f'worker local target mismatch: actual=0x{actual:x}')
        require(reg('x8') == reg('sp'), 'worker local result pointer mismatch')
        capture.local_compiler = object_pointer
        capture.worker_compile_args = {name: reg(name) for name in ('x1', 'x2', 'x3', 'x8')}
        capture.chain.add(offset)
    elif offset == 0x1547b30:
        require(0x1533580 in capture.chain, 'worker local virtual call missing')
        capture.require_role('worker')
        require(reg('x30') == capture.h + 0x1533584, 'worker local compiler entry LR mismatch')
        require(reg('x0') == capture.local_compiler, 'worker local compiler object changed')
        require(read_u64(reg('x0')) == capture.h + 0x1ed4080, 'worker local entry vtable mismatch')
        for name, value in capture.worker_compile_args.items():
            require(reg(name) == value, f'worker local argument {name} changed')
        capture.chain.add(offset)
    elif offset == 0x15480ec:
        capture.require_role('worker')
        require(0x1547b30 in capture.chain, 'compiler implementation missing')
        require(reg('x30') == capture.h + 0x1547e40, 'compiler implementation entry LR mismatch')
        capture.chain.add(offset)
    elif offset == 0x1c85498:
        capture.require_role('worker')
        require(0x15480ec in capture.chain, 'compiler builder entry missing')
        capture.builder_mode = reg('x9') & 0xffffffff
        require(capture.builder_mode == 0, f'builder mode is not zero: {capture.builder_mode}')
        capture.chain.add(offset)
    elif offset == 0x1de5090:
        capture.require_role('worker')
        require(0x1c85498 in capture.chain and capture.builder_mode == 0,
                'normal builder mode-zero path missing')
        capture.chain.add(offset)
    elif offset == 0x1de52a0:
        capture.require_role('worker')
        require(0x1de5090 in capture.chain, 'DGD0 producer entry missing')
        sp = reg('sp')
        pointer = read_u64(sp + 0xd8)
        length = read_u32(sp + 0xc8)
        require(read_u64(sp + 0x378) == capture.h + 0x1c859bc, 'direct DGD0 cold LR mismatch')
        capture.dump('dgd0-direct.bin', pointer, length)
        report = capture.graph.inspect_dgd0(CAP / 'dgd0-direct.bin', 0)
        require(report['populated_candidate'], f"direct DGD0 is not populated: {report['errors']}")
        capture.direct = {'pointer': pointer, 'length': length,
                          'sha256': sha256_file(CAP / 'dgd0-direct.bin')}
    elif offset == 0x1de52cc:
        capture.require_role('worker')
        require(capture.direct is not None, 'copy completion before direct capture')
        require(reg('x20') == capture.direct['pointer'], 'copy-complete pointer mismatch')
        require((reg('x21') & 0xffffffff) == capture.direct['length'], 'copy-complete length mismatch')
        capture.copy_complete = True
    elif offset == 0x153a368:
        require(0x15314c8 in capture.chain, 'service return without proxy request submission')
        capture.require_role('service')
        require(read_u64(reg('sp') + 0x68) == 1, 'compiler service result tag is not one')
        require_shared_memory_complete(capture, worker_output=True)
        require(capture.direct is not None and capture.copy_complete,
                'service return before direct DGD0 copy completion')
        capture.chain.add(offset)
    elif offset == 0x153a440:
        capture.require_role('service')
        require(0x153a368 in capture.chain, 'successful compiler service return missing')
        require(capture.copy_complete, 'cache audit before copy completion')
        require(capture.device is not None and capture.hal_table is not None and
                capture.device_handle is not None, 'cache audit Device state missing')
        audit_private_data(capture)
        capture.private_data_audit = True
    elif offset == 0x1538fc0:
        capture.require_role('service')
        require(capture.private_data_audit, 'common DGC0 before private-data audit')
        require(reg('x30') == capture.h + 0x153a494, 'common DGC0 cold LR mismatch')
        pointer, length = reg('x1'), reg('x2')
        capture.dump('dgc0-common.bin', pointer, length)
        capture.payload.extract_embedded_dgd0(CAP / 'dgc0-common.bin',
                                              CAP / 'dgd0-embedded.bin', create=True)
        capture.payload.verify_capture(CAP)
        capture.common = True
    elif offset == 0x1539018:
        capture.require_role('service')
        require(capture.common, 'terminal stop before common capture')
        sp = reg('sp')
        require(read_mem(sp + 0x98, 1) == b'\0', 'optional model-info byte 0 is engaged')
        require(read_mem(sp + 0xa8, 1) == b'\0', 'optional model-info byte 1 is engaged')
        succeed(capture)
    else:
        raise CaptureError(f'unknown producer gate: 0x{offset:x}')


def audit_private_data(capture):
    root = ROOT / 'data'
    allowed_dirs = {
        root,
        root / 'local',
        root / 'local/tmp',
        root / 'vendor',
        root / 'vendor/hal_neuralnetworks_darwinn',
        root / 'vendor/hal_neuralnetworks_darwinn/checksum_cache',
        root / 'vendor/edgetpu',
        root / 'vendor/edgetpu/cache',
    }
    socket = root / 'vendor/hal_neuralnetworks_darwinn/NnapiHalSocket'
    seen_dirs = set()
    for current, dirs, files in os.walk(root, followlinks=False):
        current = Path(current)
        for name in dirs + files:
            path = current / name
            require(not path.is_symlink(), f'private-data symlink: {path}')
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                seen_dirs.add(path)
                require(path in allowed_dirs, f'unexpected private-data directory: {path}')
            elif path == socket:
                require(stat.S_ISSOCK(mode), 'NnapiHalSocket is not a socket')
            else:
                raise CaptureError(f'unexpected private-data file: {path}')
    require(seen_dirs <= allowed_dirs, 'private-data directory set mismatch')


def succeed(capture):
    require(capture.direct is not None and capture.common and capture.copy_complete and
            capture.private_data_audit and capture.cold and capture.builder_mode == 0 and
            capture.setup_transport_finalized and capture.setup_sync_complete and capture.type5_setup,
            'success gates are incomplete')
    require_shared_memory_complete(capture, worker_output=True)
    required_chain = {
        0x1539dd4, 0x153a358, 0x1531184, 0x1536c48, 0x1536c70,
        0x15314c8, 0x1532aa4,
        0x1532b68, 0x1532c94, 0x153235c, 0x153244c, 0x1533538,
        0x1533580, 0x1547b30, 0x15480ec, 0x1c85498, 0x1de5090,
        0x153a368,
    }
    require(required_chain <= capture.chain, 'success producer chain is incomplete')
    deaths = capture.stop_all()
    require(all(deaths.get(role) is True for role in ('client', 'worker', 'loop', 'service')),
            f'process death verification failed: {deaths}')
    record = {
        'ok': True,
        'terminal': '0x1539018',
        'cold_prepare': True,
        'builder_mode': 0,
        'type5_setup_complete': True,
        'copy_complete': True,
        'private_data_audit': True,
        'public_registration': False,
        'cache_route': False,
        'client_dead': deaths['client'],
        'worker_dead': deaths['worker'],
        'loop_dead': deaths['loop'],
        'service_dead': deaths['service'],
        'artifacts': {},
    }
    for name in ('dgd0-direct.bin', 'dgc0-common.bin', 'dgd0-embedded.bin'):
        path = CAP / name
        require(path.is_file() and not path.is_symlink(), f'missing success artifact: {name}')
        record['artifacts'][name] = {'sha256': sha256_file(path)}
    capture.artifact_json(CAP / 'SUCCESS', record)
    capture.succeeded = True
    print('CP3A CAPTURE SUCCESS: populated correlated pre-registration DGD0', flush=True)
    gdb.execute('quit 0')


def install_service_gates(capture):
    for offset in SERVICE_OPS:
        if offset == 0x23544:
            capture.breakpoint(capture.s, offset, lambda: cold_gate(capture))
        elif offset == 0x23548:
            capture.breakpoint(capture.s, offset, lambda: cold_returned(capture))
        else:
            capture.breakpoint(capture.s, offset,
                               lambda offset=offset: service_gate(capture, offset))


def install_hal_gates(capture):
    for offset in (0x152fef8, 0x1539048, 0x13334fc):
        capture.breakpoint(capture.h, offset, None, fatal_only=True)
    for offset in (0x152fa08, 0x152fa10, 0x152fa18, 0x152fa1c,
                   0x152fa24, 0x152fa38, 0x152fa50, 0x152fa54, 0x152fa58,
                   0x152fa5c, 0x152fa64, 0x152fa98, 0x152faa4, 0x152faac):
        capture.breakpoint(capture.h, offset,
                           lambda offset=offset: hal08_gate(capture, offset))
    for offset in (0x1333194, 0x1331fe8, 0x1332154, 0x13325b4, 0x133241c, 0x1332420):
        capture.breakpoint(capture.h, offset,
                           lambda offset=offset: setup_gate(capture, offset))
    for offset in (0x137e7dc, 0x137e7fc):
        capture.breakpoint(capture.h, offset,
                           lambda offset=offset: map_dmabuf_gate(capture, offset))
    capture.breakpoint(capture.h, 0x137e91c, lambda: unmap_dmabuf_gate(capture))
    capture.breakpoint(capture.h, 0x137eabc, lambda: dma_sync_gate(capture))
    capture.breakpoint(capture.h, 0x137eadc, lambda: dma_sync_return_gate(capture))
    capture.breakpoint(capture.h, 0x1536c48, lambda: shared_memory_call_gate(capture))
    capture.breakpoint(capture.h, SHARED_MEMORY_RETURN_OFFSET,
                       lambda: shared_memory_return_gate(capture))
    capture.breakpoint(capture.h, 0x1536c70, lambda: shared_memory_mmap_gate(capture))
    for offset in (0x1539dd4, 0x153a358, 0x1531184, 0x15314c8,
                   0x1532aa4, 0x1532b68, 0x1532c94,
                   0x153235c, 0x153244c, 0x1533538, 0x1533580,
                   0x1547b30, 0x15480ec, 0x1c85498, 0x1de5090,
                   0x1de52a0, 0x1de52cc, 0x153a368, 0x153a440,
                   0x1538fc0, 0x1539018):
        capture.breakpoint(capture.h, offset,
                           lambda offset=offset: producer_gate(capture, offset))


Capture.install_service_gates = install_service_gates
Capture.install_hal_gates = install_hal_gates


def static_checks():
    require(str(PAYLOAD) not in ('', '.'), 'TPU_CP3A_PAYLOAD is required')
    require(PAYLOAD.is_dir() and not PAYLOAD.is_symlink(), 'payload must be a real directory')
    hal = Elf64(HAL)
    service = Elf64(SERVICE)
    validate_elf(hal, HAL_SHA, HAL_BUILD_ID, HAL_OPS)
    validate_elf(service, SERVICE_SHA, SERVICE_BUILD_ID, SERVICE_OPS)
    validate_bias_math(hal)
    validate_bias_math(service)
    validate_cp3a_table(hal)
    require(struct.unpack('<I', hal.vma_bytes(SHARED_MEMORY_RETURN_OFFSET, 4))[0] ==
            SHARED_MEMORY_RETURN_OPCODE, 'static shared-memory post-call opcode mismatch')
    validate_setup_request_self_test()
    read_shared_fd_page_self_test()
    payload = load_payload_module()
    payload.verify_staging(BASE)
    return hal, service, payload


def on_stop(event):
    capture = globals().get('capture')
    if capture is None or capture.terminating or capture.succeeded:
        return
    if isinstance(event, gdb.BreakpointEvent):
        return
    print(f'CP3A UNEXPECTED STOP: {type(event).__name__}', flush=True)
    for command in ('info inferiors', 'thread apply all bt 12',
                    'info registers pc x0 x8 x19 x30 sp', 'info proc mappings',
                    'info symbol $pc', 'info symbol $x30'):
        try:
            print(gdb.execute(command, to_string=True), flush=True)
        except gdb.error as error:
            print(f'CP3A DIAGNOSTIC ERROR: {error}', flush=True)
    capture.fatal(f'unexpected stop: {type(event).__name__}')


def on_exited(event):
    capture = globals().get('capture')
    if capture is None or capture.terminating or capture.succeeded:
        return
    capture.fatal(f'unexpected inferior exit: {getattr(event, "exit_code", "unknown")}')


def runtime_main(hal, service, payload):
    global capture
    for name, value in (('ROOT', ROOT_VALUE), ('CAPTURE', CAP_VALUE), ('STATE', STATE_VALUE)):
        require(value not in (None, '', '.'), f'TPU_CP3A_{name} is required and must not be dot')
    require(ROOT.is_dir() and not ROOT.is_symlink(), 'runtime root must be a real directory')
    require(CAP.is_dir() and not CAP.is_symlink(), 'capture directory must be real')
    require(STATE.is_dir() and not STATE.is_symlink(), 'state directory must be real')
    capture = Capture(payload)
    capture.hal_elf = hal
    capture.service_elf = service
    capture.identity()
    capture.artifact_json(CAP / 'ARM', {'pid': os.getpid(), 'armed': True})
    deadline = time.monotonic() + 120
    while not (CAP / 'ARM.go').exists():
        require(time.monotonic() < deadline, 'ARM release timeout')
        time.sleep(0.05)

    gdb.execute('set confirm off')
    gdb.execute('set pagination off')
    gdb.execute('set sysroot /')
    gdb.execute('set startup-with-shell off')
    gdb.execute('set follow-fork-mode parent')
    gdb.execute('set detach-on-fork off')
    gdb.execute('set follow-exec-mode same')
    gdb.execute('set schedule-multiple on')
    gdb.execute('set non-stop off')
    gdb.execute('set target-async off')
    gdb.execute('set breakpoint pending off')
    gdb.execute('set breakpoint always-inserted on')
    capture.catchpoint('exec', lambda: on_exec(capture))
    capture.catchpoint('fork', lambda: on_fork(capture))
    capture.catchpoint('vfork', lambda: (_ for _ in ()).throw(CaptureError('vfork is forbidden')))
    gdb.events.stop.connect(on_stop)
    gdb.events.exited.connect(on_exited)

    args = [str(ROOT), '/system/bin/env',
            'LD_PRELOAD=/mnt/lib/tpu-cp3a-props.so', 'TPU_UID=1000', 'TPU_GID=1000',
            '/mnt/bin/tpu-system-exec', '/vendor/bin/hw/' + SERVICE_NAME]
    gdb.execute('file /usr/bin/chroot')
    gdb.execute('set args ' + ' '.join(args))
    gdb.execute('run')
    resumes = 0
    while not capture.succeeded:
        live = [inferior for inferior in gdb.inferiors() if inferior.pid]
        require(live, 'all inferiors exited without capture success')
        resumes += 1
        require(resumes <= 32, 'catchpoint resume limit exceeded')
        if not gdb.selected_inferior().pid:
            gdb.execute(f'inferior {live[0].num}')
        gdb.execute('continue')
    require(capture.succeeded, 'inferior returned without capture success')


try:
    hal_elf, service_elf, payload_module = static_checks()
    if OFFLINE:
        print('CP3A OFFLINE STATIC CHECK PASS: no inferior started', flush=True)
    else:
        runtime_main(hal_elf, service_elf, payload_module)
except Exception as error:
    active = globals().get('capture')
    if active is not None and not OFFLINE:
        active.fatal(str(error))
    else:
        print(f'CP3A OFFLINE CHECK FAIL: {error}', flush=True)
        gdb.execute('quit 1')
end

