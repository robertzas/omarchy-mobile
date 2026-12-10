# Capture genuine CP2A post-map state and DGD0, then kill before registration.
# Run only in the documented private mount namespace with pristine HAL .orig.
set pagination off
set confirm off
set breakpoint pending off
set follow-exec-mode same
set follow-fork-mode parent
set detach-on-fork on
set sysroot /
set solib-search-path /var/lib/omamobile-tpu/chroot/system/bin:/var/lib/omamobile-tpu/chroot/apex/com.android.runtime/bin:/var/lib/omamobile-tpu/chroot/vendor/lib64:/var/lib/omamobile-tpu/chroot/system/lib64:/var/lib/omamobile-tpu/chroot/system_ext/lib64:/var/lib/omamobile-tpu/chroot/apex/com.android.tethering/lib64:/var/lib/omamobile-tpu/chroot/apex/com.android.runtime/lib64/bionic
set environment LD_LIBRARY_PATH=/vendor/lib64:/system/lib64:/system_ext/lib64:/apex/com.android.tethering/lib64:/apex/com.android.runtime/lib64/bionic
set environment HAL_CAPTURE_ONLY=1
unset environment HAL_MODEL_INFO
unset environment HAL_SECOND_MODEL
unset environment LD_PRELOAD
file /usr/bin/chroot
set args --userspec=10000:10000 --groups=1000 /var/lib/omamobile-tpu/chroot /vendor/bin/edgetpu-run-capture halcall device 0 /tmp/mini-compiled.dgc0

define capture_fail
  printf "CAPTURE FAIL: invalid state; killing before registration-command construction\n"
  kill
  quit
end

catch exec
set $exec_bp = $bpnum
run

if !$_isvoid($_exitcode) || !$_isvoid($_exitsignal)
  printf "CAPTURE FAIL: inferior exited before exec stop\n"
  quit
end
if $_hit_bpnum != $exec_bp
  capture_fail
end

# Require the post-exec client symbols before any continue into halcall.
tbreak *(unsigned long long)&main
set $main_bp = $bpnum
continue
if !$_isvoid($_exitcode) || !$_isvoid($_exitsignal)
  printf "CAPTURE FAIL: inferior exited before main\n"
  quit
end
printf "MAIN STOP pc=%p main=%p hit=%u expected=%u\n", $pc, &main, $_hit_bpnum, $main_bp
if (unsigned long long)$pc != (unsigned long long)&main
  capture_fail
end
delete $exec_bp
sharedlibrary libedgetpu_util

# The public symbol must be the util export, not a client PLT or wrong module.
python
try:
    addr = int(gdb.parse_and_eval("(unsigned long long)&DarwinnApi2_VirtualDevice_RegisterGraph"))
    soname = gdb.solib_name(addr)
    if soname is None or not soname.endswith("/libedgetpu_util.so"):
        raise gdb.GdbError("public RegisterGraph is not exported by libedgetpu_util.so")
except Exception:
    gdb.execute("kill")
    raise
gdb.set_convenience_variable("public_entry", addr)
gdb.write("PUBLIC SYMBOL %s in %s\n" % (hex(addr), soname))
end

break *$public_entry
set $public_bp = $bpnum
info breakpoints $public_bp
if !$_isvoid($symbol_check_only)
  kill
  printf "SYMBOL CHECK PASS: public breakpoint resolved at main; inferior killed before halcall\n"
  quit
end
continue

if !$_isvoid($_exitcode) || !$_isvoid($_exitsignal)
  printf "CAPTURE FAIL: inferior exited before the public registration hook\n"
  quit
end
printf "PUBLIC STOP pc=%p expected=%p\n", $pc, $public_entry
if (unsigned long long)$pc != $public_entry
  capture_fail
end
printf "PUBLIC HIT: pc=%p module-verified public registration entry\n", $pc

# Public entry: validate the actual HAL target and all fail-closed stop sites.
set $vd = (unsigned long long)$x0
if $vd == 0
  capture_fail
end
set $target = *(unsigned long long *)(*(unsigned long long *)$vd + 0x40)
sharedlibrary libdarwinn_hal
set $halbase = (unsigned long long)&GetDarwinnHalFunctions - 0x16946ec
printf "public vd=%p target=%p halbase=%p\n", $vd, $target, $halbase
if *(unsigned long long *)$vd != $halbase + 0x21cd0e0
  capture_fail
end
if $target != $halbase + 0x14dae3c
  capture_fail
end
if *(unsigned int *)($halbase + 0x1509530) != 0xd10243ff
  capture_fail
end
if *(unsigned int *)($halbase + 0x15094d4) != 0x14000009
  capture_fail
end
if *(unsigned int *)($halbase + 0x14eea64) != 0x9400669f
  capture_fail
end

break *($halbase + 0x1509530)
commands
  silent
  printf "post-map SetRegistrationInfo scratch=%p/%u params=%p/%u executable=%p model-info=%p/%u builder=%p skip=%u\n", $x0, $w1, $x2, $w3, $x4, $x5, $w6, $x7, *(unsigned char *)$sp
  if $w3 > 4096 || ($w3 != 0 && (unsigned long long)$x2 == 0) || (unsigned long long)$x7 == 0
    capture_fail
  end
  set $entry_params = (unsigned long long)$x2
  set $entry_nparams = (unsigned int)$w3
  if $entry_nparams != 0
    dump binary memory /var/lib/omamobile-tpu/capture/entry-parameters.bin $entry_params $entry_params + $entry_nparams * 16
  end
  dump binary memory /var/lib/omamobile-tpu/capture/entry-builder-pointer.bin $x7 $x7 + 0x20
  continue
end

break *($halbase + 0x15094d4)
commands
  silent
  printf "DGD0 result stop: result=%p options=%p params=%p/%u live-x21=%p live-w20=%u\n", $x19, $x23, $entry_params, $entry_nparams, $x21, $w20
  if (unsigned long long)$x19 == 0 || (unsigned long long)$x23 == 0
    capture_fail
  end
  if *(unsigned long long *)$x19 != 1
    capture_fail
  end
  set $dgd0 = *(unsigned long long *)($x19 + 0x10)
  set $dgd0_len = *(unsigned long long *)($x19 + 0x18)
  if $dgd0 == 0 || $dgd0_len == 0 || $dgd0_len > 16777216
    capture_fail
  end
  if *(unsigned int *)($dgd0 + 4) != 0x30444744
    capture_fail
  end
  if $entry_nparams > 4096 || ($entry_nparams != 0 && $entry_params == 0)
    capture_fail
  end
  dump binary memory /var/lib/omamobile-tpu/capture/postmap-options.bin $x23 $x23 + 0x38
  if $entry_nparams != 0
    dump binary memory /var/lib/omamobile-tpu/capture/postmap-parameters.bin $entry_params $entry_params + $entry_nparams * 16
  end
  dump binary memory /var/lib/omamobile-tpu/capture/captured.dgd0 $dgd0 $dgd0 + $dgd0_len
  kill
  printf "CAPTURE SUCCESS: dgd0=%p length=%llu; inferior killed before registration-command construction\n", $dgd0, $dgd0_len
  quit
end

break *($halbase + 0x14eea64)
commands
  silent
  printf "CAPTURE FAIL: serialization missing or failed before registration-command construction\n"
  kill
  quit
end

continue
printf "CAPTURE FAIL: unexpected stop before a valid capture stop\n"
capture_fail
