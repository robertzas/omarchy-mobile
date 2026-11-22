#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the stage 2 DTB for the kebab kexec chain-loader.

Usage: stage2-dtb.py <built kebab.dtb> <live.dtb> <out.dtb> [ramoops] [splash] [fb] [peripheral] [hs] [rscpd]

ABL fills the root `memory@…` node at boot and kexec does not, so its reg
is taken from the phone's live FDT (/sys/firmware/fdt from a rooted capture,
kept outside git). The built DTB's root memory node keeps size 0.

DTB text here comes from `dtc -O dts`, which drops labels: reservations are
matched by unit address (e.g. `memory@9c000000`), never by label.

ramoops  add a ramoops node at 0xb0000000 (the layout our sm8250 board
         DTS already carries) when the built DTB lacks one. No-op on
         today's kebab DTB, which already has it.
splash   the ABL splash buffer (0x9c000000, 0x2300000, no-map) is already
         reserved by our board DTS as framebuffer_mem, and the working
         reference boots its simple-framebuffer from it with no mdss
         identity map. So this only verifies the reservation exists and
         refuses at pack time when it does not. No SMMU or mdss edit:
         revisit on hardware if the display ever needs one.
fb       add a 1080x2400 simple-framebuffer over the splash buffer when
         the built DTB lacks one. No-op on today's kebab DTB, which
         already has it (chosen framebuffer-0 over framebuffer_mem).
peripheral  not needed: USB OTG works on our DTB, so this is a no-op.
hs          not yet characterized on sm8250: refuses at pack time.
rscpd       drop power-domains from the apps RSC, so RPMh does not wait
            on PSCI's cpuidle genpd, which does not bind after kexec.

Kebab specifics (sm8250-oneplus-kebab.dts and the working reference):
  framebuffer_mem: 0x9c000000, size 0x2300000 (no-map)
  panel: 1080x2400
"""
import re
import subprocess
import sys


def dts(path):
    return subprocess.run(["dtc", "-q", "-I", "dtb", "-O", "dts", path],
                          capture_output=True, text=True, check=True).stdout


def node_span(s, header):
    i = s.index(header)
    depth = 0
    for k in range(i, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                return i, k
    raise ValueError(header)


def memory_span(s):
    """ABL / live FDT uses `memory {`; the kebab DTS uses `memory@…`."""
    for header in ("\n\tmemory {",):
        try:
            return node_span(s, header)
        except ValueError:
            pass
    m = re.search(r"\n\tmemory@[0-9a-fA-F]+ \{", s)
    if not m:
        raise ValueError("no memory node")
    return node_span(s, m.group(0))


def insert_in(s, header, text):
    _, j = node_span(s, header)
    line = s.rindex("\n", 0, j)
    return s[:line] + text.rstrip("\n") + s[line:]


def require_kebab(source, path):
    """Never import memory or reservations from another board's live FDT."""
    compatible = re.search(r'^\tcompatible = ([^\n]+);', source, re.MULTILINE)
    model = re.search(r'^\tmodel = "OnePlus 8T";', source, re.MULTILINE)
    if not compatible or '"oneplus,kebab"' not in compatible.group(1):
        raise SystemExit(f"{path}: root compatible is not oneplus,kebab")
    if not model:
        raise SystemExit(f'{path}: root model is not OnePlus 8T')


built, live, out, *opts = sys.argv[1:]
ours, theirs = dts(built), dts(live)
require_kebab(ours, built)
require_kebab(theirs, live)

i, j = memory_span(theirs)
live_reg = re.search(r"reg = <[^>]*>;", theirs[i:j]).group(0)
i, j = memory_span(ours)
block = ours[i:j]
ours = ours[:i] + block.replace(re.search(r"reg = <[^>]*>;", block).group(0), live_reg) + ours[j:]

# One top-level memory node only. A second hardcoded map beside
# memory@a0000000 (filled above) hung a RAM boot on the reference
# qcom-abl port, so keep the memory_span-picked node and drop the rest.
extras = list(re.finditer(r"\n\tmemory@[0-9a-fA-F]+ \{", ours))
# memory_span already picked one; drop any other memory@… at root depth.
if len(extras) > 1:
    keep = memory_span(ours)[0]
    for m in reversed(extras):
        if m.start() == keep:
            continue
        a, b = node_span(ours, m.group(0))
        # Include the node's semicolon and trailing newline.
        end = b + 1
        if end < len(ours) and ours[end] == ";":
            end += 1
        if end < len(ours) and ours[end] == "\n":
            end += 1
        ours = ours[:a] + ours[end:]

if "ramoops" in opts and "ramoops" not in ours:
    ours = insert_in(ours, "reserved-memory {", """
		ramoops@b0000000 {
			compatible = "ramoops";
			reg = <0x0 0xb0000000 0x0 0x400000>;
			record-size = <0x40000>;
			console-size = <0x40000>;
			ftrace-size = <0x40000>;
			pmsg-size = <0x200000>;
			ecc-size = <0x0>;
		};
""")

has_splash_reservation = re.search(r"memory@9c000000\s*\{", ours)

if "splash" in opts and not has_splash_reservation:
    raise SystemExit("no framebuffer_mem reservation for the splash buffer")

if "fb" in opts and 'compatible = "simple-framebuffer"' not in ours:
    if not has_splash_reservation:
        ours = insert_in(ours, "reserved-memory {", """
		framebuffer_mem: memory@9c000000 {
			reg = <0x0 0x9c000000 0x0 0x2300000>;
			no-map;
		};
""")
    ours = insert_in(ours, "\n\tchosen {", """
		framebuffer@9c000000 {
			compatible = "simple-framebuffer";
			reg = <0x0 0x9c000000 0x0 0x2300000>;
			width = <1080>;
			height = <2400>;
			stride = <4320>;
			format = "a8r8g8b8";
		};
""")


if "hs" in opts:
    raise SystemExit("hs not yet characterized on sm8250")

if "peripheral" in opts:
    # No-op on kebab: USB OTG already works on our DTB (it carries
    # usb-role-switch with no forced dr_mode), so there is nothing to flip.
    # The opt exists only so callers can pass dodge's option set verbatim.
    pass

# The apps RSC's only supplier is PSCI's power-domain genpd. After
# kexec the PSCI cpuidle domain does not bind, so fw_devlink holds the RSC
# (and RPMh clocks, GCC, regulators, everything after) unprobed. Without
# power-domains rpmh-rsc uses its CPU PM notifier instead
if "rscpd" in opts:
    i, j = node_span(ours, "\n\t\trsc@18200000 {")
    # Three tabs: the RSC's own property, not a child's.
    m = re.search(r"\n\t\t\tpower-domains = <0x[0-9a-f]+>;", ours[i:j])
    if not m:
        raise SystemExit("expected power-domains on the apps RSC")
    ours = ours[:i + m.start()] + ours[i + m.end():]

subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", out, "-"],
               input=ours, text=True, check=True)
