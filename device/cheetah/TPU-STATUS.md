<!-- SPDX-License-Identifier: MIT -->
# Edge TPU bring-up: status and benchmark

## 2026-11-16 (rev 106: the setup handler is reached and accepts the scratch; the publisher fails silently)

- **The gate's dispatch target is the setup handler.** The object's vtable is
  `0x100e41a4`, and `+0x68` is `0x100b2a21` (the handler at `0x100b2a20`).
  Seven boots of guessing were spent because the address convention was wrong
  by 0x1000 (U529).
- **The handler reads the scratch list from the payload's field 2 target**:
  count at 52, `{u64 base @56, u64 size @64}`. The old tool wrote the root's
  field 0, which nothing reads (U533).
- **First firmware log from a setup command ever:** with the offsets patched
  into the wrong words, `ERR buffer.h:28 - Cannot create a valid buffer with
  address 0x10000000000000 and size 0`. That is the publisher's Buffer check
  (U533).
- **The Buffer is accepted with a mapped address.** Base `0xffe00000` (a
  1 MiB iova) and size `0x100000` produce **no log** and status 9 (U534).
- **The stock base `0xfff00000` cannot be mapped as 1 MiB**: the allocator
  reserves the top page; 1 MiB lands at `0xffe00000` (U532/U534).
- **`retval` `0x100165cd` is a code address**, not padding (U535).
- Next: S1b, the publisher's silent 9 — sweep size/base, submit setup twice in
  one power-up, and read `0x100b2704` forward from `0x100b2720`.

## 2026-11-16 (rev 105: the setup is dispatched, the handler refuses, and the image identity trap)
