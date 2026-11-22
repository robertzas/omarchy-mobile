#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
module_dir=${KEBAB_NPU_PAS_DIR:-${KEBAB_KERNEL_DIR:?set KEBAB_KERNEL_DIR}/drivers/soc/qcom/kebab-npu-pas}
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/kebab-npu-pas-tests.XXXXXX")
trap 'rm -rf "$build_dir"' EXIT HUP INT TERM

: "${CC:=cc}"
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
	-I"$module_dir" \
	"$module_dir/npu-pas-elf.c" \
	"$script_dir/test_npu_pas_elf.c" \
	-o "$build_dir/test_npu_pas_elf"
"$build_dir/test_npu_pas_elf"

"$CC" -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
	-I"$module_dir" \
	"$module_dir/npu-pas-hfi.c" \
	"$script_dir/test_npu_pas_hfi.c" \
	-o "$build_dir/test_npu_pas_hfi"
"$build_dir/test_npu_pas_hfi"
