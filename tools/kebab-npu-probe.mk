# SPDX-License-Identifier: MIT
# Build the native kebab NPU userspace probe without any proprietary blob.
MUSL_GCC ?= aarch64-linux-musl-gcc
OUTPUT ?= out/npu/kernel/modules/msm-npu-probe
CPPFLAGS += -Idevice/kebab/npu/include/uapi
CFLAGS ?= -O2

.PHONY: all clean
all: $(OUTPUT)

$(OUTPUT): tools/msm-npu-probe.c device/kebab/npu/include/uapi/linux/msm_npu.h
	mkdir -p "$(@D)"
	$(MUSL_GCC) $(CPPFLAGS) $(CFLAGS) -static -Wall -Wextra -Werror \
		tools/msm-npu-probe.c -o "$@"

clean:
	rm -f "$(OUTPUT)"
