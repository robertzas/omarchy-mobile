// SPDX-License-Identifier: GPL-2.0-only
/* Host-only synthetic fixtures for the module's bounded ELF parser. */

#include <stdio.h>
#include <string.h>

#include "npu-pas-elf.h"

#define TEST_MDT_SIZE		512U
#define TEST_RESERVED_SIZE	0x500000U
#define TEST_LINK_BASE		0x20000000U

static unsigned int test_number;
static unsigned int failures;

static void put_le16(u8 *p, u16 value)
{
	p[0] = value & 0xff;
	p[1] = value >> 8;
}

static void put_le32(u8 *p, u32 value)
{
	p[0] = value & 0xff;
	p[1] = (value >> 8) & 0xff;
	p[2] = (value >> 16) & 0xff;
	p[3] = value >> 24;
}

static u8 *phdr(u8 *mdt, unsigned int index)
{
	return mdt + 52 + index * 32;
}

static void make_valid(u8 *mdt)
{
	static const u32 file_sizes[KEBAB_NPU_PAS_LOAD_COUNT] = {
		64, 96, 32, 128, 16, 0
	};
	static const u32 mem_sizes[KEBAB_NPU_PAS_LOAD_COUNT] = {
		128, 128, 64, 256, 32, 16
	};
	unsigned int i;

	memset(mdt, 0, TEST_MDT_SIZE);
	mdt[EI_MAG0] = ELFMAG0;
	mdt[EI_MAG1] = ELFMAG1;
	mdt[EI_MAG2] = ELFMAG2;
	mdt[EI_MAG3] = ELFMAG3;
	mdt[EI_CLASS] = ELFCLASS32;
	mdt[EI_DATA] = ELFDATA2LSB;
	mdt[EI_VERSION] = EV_CURRENT;
	put_le16(mdt + 16, ET_EXEC);
	put_le32(mdt + 20, EV_CURRENT);
	put_le32(mdt + 28, 52);
	put_le16(mdt + 40, 52);
	put_le16(mdt + 42, 32);
	put_le16(mdt + 44, KEBAB_NPU_PAS_PHDR_COUNT);

	put_le32(phdr(mdt, 0), PT_NULL);
	put_le32(phdr(mdt, 0) + 4, 0);
	put_le32(phdr(mdt, 0) + 16, TEST_MDT_SIZE);
	put_le32(phdr(mdt, 0) + 20, TEST_MDT_SIZE);
	put_le32(phdr(mdt, 0) + 28, 4);

	put_le32(phdr(mdt, 1), PT_NULL);
	put_le32(phdr(mdt, 1) + 4, 1024);
	put_le32(phdr(mdt, 1) + 16, 128);
	put_le32(phdr(mdt, 1) + 20, 128);
	put_le32(phdr(mdt, 1) + 24, QCOM_MDT_TYPE_HASH);
	put_le32(phdr(mdt, 1) + 28, 4);

	for (i = 0; i < KEBAB_NPU_PAS_LOAD_COUNT; ++i) {
		unsigned int index = i + KEBAB_NPU_PAS_FIRST_LOAD_PHDR;
		u8 *p = phdr(mdt, index);

		put_le32(p, PT_LOAD);
		put_le32(p + 4, 0x10000 + index * 0x1000);
		put_le32(p + 8, TEST_LINK_BASE + i * 0x1000);
		put_le32(p + 12, TEST_LINK_BASE + i * 0x1000);
		put_le32(p + 16, file_sizes[i]);
		put_le32(p + 20, mem_sizes[i]);
		put_le32(p + 24, QCOM_MDT_RELOCATABLE | PF_R | PF_W);
		put_le32(p + 28, 0x1000);
	}
}

static int parse(u8 *mdt, struct kebab_npu_pas_image *image)
{
	return kebab_npu_pas_elf_parse(mdt, TEST_MDT_SIZE,
				       TEST_RESERVED_SIZE, image);
}

static void expect_invalid(const char *name, u8 *mdt)
{
	struct kebab_npu_pas_image image;
	int ret = parse(mdt, &image);

	++test_number;
	if (ret != -EINVAL) {
		++failures;
		printf("not ok %u - %s (returned %d)\n", test_number, name, ret);
		return;
	}
	printf("ok %u - %s\n", test_number, name);
}

static void check(int condition, const char *name)
{
	++test_number;
	if (!condition) {
		++failures;
		printf("not ok %u - %s\n", test_number, name);
		return;
	}
	printf("ok %u - %s\n", test_number, name);
}

#define INVALID_CASE(name, mutation) \
	do { \
		make_valid(mdt); \
		mutation; \
		expect_invalid(name, mdt); \
	} while (0)

int main(void)
{
	struct kebab_npu_pas_image image;
	u8 mdt[TEST_MDT_SIZE];
	unsigned int i;
	int ret;

	check(kebab_npu_pas_elf_parse(NULL, TEST_MDT_SIZE,
				      TEST_RESERVED_SIZE, &image) == -EINVAL,
	      "NULL MDT rejected");
	check(kebab_npu_pas_elf_parse(mdt, TEST_MDT_SIZE,
				      TEST_RESERVED_SIZE, NULL) == -EINVAL,
	      "NULL output rejected");
	check(kebab_npu_pas_elf_parse(mdt, 10, TEST_RESERVED_SIZE,
				      &image) == -EINVAL,
	      "short ELF header rejected");
	check(kebab_npu_pas_elf_parse(mdt, KEBAB_NPU_PAS_MDT_MAX_SIZE + 1,
				      TEST_RESERVED_SIZE, &image) == -EINVAL,
	      "oversized MDT rejected");

	make_valid(mdt);
	ret = parse(mdt, &image);
	check(ret == 0, "valid six-PT_LOAD split image accepted");
	check(image.header_size == TEST_MDT_SIZE && image.hash_size == 128 &&
	      image.metadata_size == TEST_MDT_SIZE + 128,
	      "b00 and b01 metadata sizes parsed");
	check(image.pas_span == 0x6000,
	      "PAS span page-aligned from linked image extent");

	for (i = 0; i < KEBAB_NPU_PAS_LOAD_COUNT; ++i) {
		char name[80];

		snprintf(name, sizeof(name),
			 "phdr %u has split index %u and a bounded relative destination",
			 i + 2, i + 2);
		check(image.segments[i].phdr_index == i + 2 &&
		      image.segments[i].file_index == i + 2 &&
		      image.segments[i].target_offset == i * 0x1000, name);
	}
	check(image.segments[5].file_size == 0 &&
	      image.segments[5].mem_size == 16,
	      "phdr 7 is BSS-only and needs no b07");

	INVALID_CASE("bad ELF magic rejected", mdt[EI_MAG0] = 0);
	INVALID_CASE("non-ELF32 image rejected", mdt[EI_CLASS] = ELFCLASS64);
	INVALID_CASE("big-endian image rejected", mdt[EI_DATA] = ELFDATA2MSB);
	INVALID_CASE("bad identification version rejected", mdt[EI_VERSION] = 0);
	INVALID_CASE("bad ELF version rejected", put_le32(mdt + 20, 0));
	INVALID_CASE("bad ELF header size rejected", put_le16(mdt + 40, 0));
	INVALID_CASE("bad phdr entry size rejected", put_le16(mdt + 42, 0));
	INVALID_CASE("extra phdr rejected", put_le16(mdt + 44, 9));
	INVALID_CASE("phdr table overflow rejected", put_le32(mdt + 28, 0xfffffff0));
	INVALID_CASE("truncated phdr table rejected", put_le32(mdt + 28, 400));
	INVALID_CASE("bad section entry size rejected",
		     put_le16(mdt + 46, 1); put_le16(mdt + 48, 1));
	INVALID_CASE("section table overflow rejected",
		     put_le32(mdt + 32, 0xfffffff0); put_le16(mdt + 46, 40);
		     put_le16(mdt + 48, 1));
	INVALID_CASE("loadable b00 rejected", put_le32(phdr(mdt, 0), PT_LOAD));
	INVALID_CASE("loadable b01 rejected", put_le32(phdr(mdt, 1), PT_LOAD));
	INVALID_CASE("missing b01 hash flag rejected",
		     put_le32(phdr(mdt, 1) + 24, 0));
	INVALID_CASE("hash flag on PT_LOAD rejected",
		     put_le32(phdr(mdt, 2) + 24,
			      QCOM_MDT_TYPE_HASH | QCOM_MDT_RELOCATABLE));
	INVALID_CASE("zero b00 length rejected", put_le32(phdr(mdt, 0) + 16, 0));
	INVALID_CASE("zero b01 length rejected", put_le32(phdr(mdt, 1) + 16, 0));
	INVALID_CASE("b00 shorter than phdr table rejected",
		     put_le32(phdr(mdt, 0) + 16, 100));
	INVALID_CASE("b00 beyond MDT rejected",
		     put_le32(phdr(mdt, 0) + 16, TEST_MDT_SIZE + 1));
	INVALID_CASE("metadata allocation bound enforced",
		     put_le32(phdr(mdt, 1) + 16,
			      KEBAB_NPU_PAS_METADATA_MAX_SIZE));
	INVALID_CASE("non-load phdr 7 rejected", put_le32(phdr(mdt, 7), PT_NULL));
	INVALID_CASE("zero memory-size PT_LOAD rejected",
		     put_le32(phdr(mdt, 2) + 20, 0));
	INVALID_CASE("p_filesz greater than p_memsz rejected",
		     put_le32(phdr(mdt, 2) + 20, 32));
	INVALID_CASE("empty file-backed phdr 2 rejected",
		     put_le32(phdr(mdt, 2) + 16, 0));
	INVALID_CASE("unexpected b07 requirement rejected",
		     put_le32(phdr(mdt, 7) + 16, 1));
	INVALID_CASE("monolithic PT_LOAD rejected",
		     put_le32(phdr(mdt, 2) + 4, 0));
	INVALID_CASE("linked-address overflow rejected",
		     put_le32(phdr(mdt, 7) + 12, 0xfffffff0);
		     put_le32(phdr(mdt, 7) + 20, 0x100));
	INVALID_CASE("reserved-memory overflow rejected",
		     put_le32(phdr(mdt, 7) + 12,
			      TEST_LINK_BASE + TEST_RESERVED_SIZE));

	for (i = 0; i < KEBAB_NPU_PAS_LOAD_COUNT; ++i) {
		char name[64];

		make_valid(mdt);
		put_le32(phdr(mdt, i + 2) + 24, PF_R | PF_W);
		snprintf(name, sizeof(name), "missing relocation flag at phdr %u rejected",
			 i + 2);
		expect_invalid(name, mdt);
	}

	make_valid(mdt);
	put_le32(phdr(mdt, 2) + 12, TEST_LINK_BASE + 0x1000);
	put_le32(phdr(mdt, 3) + 12, TEST_LINK_BASE);
	ret = parse(mdt, &image);
	check(ret == 0 && image.segments[0].target_offset == 0x1000 &&
	      image.segments[1].target_offset == 0,
	      "lowest linked address is only a relocation origin");

	make_valid(mdt);
	put_le32(mdt + 32, 400);
	put_le16(mdt + 46, 40);
	put_le16(mdt + 48, 1);
	check(parse(mdt, &image) == 0, "bounded optional section table accepted");

	printf("1..%u\n", test_number);
	if (failures) {
		printf("%u parser tests failed\n", failures);
		return 1;
	}
	printf("All %u parser tests passed\n", test_number);
	return 0;
}
