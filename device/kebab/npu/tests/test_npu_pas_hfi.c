// SPDX-License-Identifier: GPL-2.0-only
/* Host-only fixtures for the exact pre-PAS HFI table layout. */

#include <stdio.h>
#include <string.h>

#include "npu-pas-hfi.h"

static unsigned int test_number;
static unsigned int failures;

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

int main(void)
{
	static const u32 sizes[KEBAB_NPU_HFI_QUEUE_COUNT] = {
		1024, 4096, 4096, 4096, 4096, 1024,
	};
	struct kebab_npu_hfi_table table;
	u32 offset = sizeof(table);
	unsigned int i;

	memset(&table, 0xa5, sizeof(table));
	check(kebab_npu_hfi_ipc_span() == 18792, "IPC table plus queues is 18792 bytes");
	check(kebab_npu_hfi_build_table(NULL, 0) == -EINVAL, "NULL table is rejected");
	check(kebab_npu_hfi_build_table(&table, sizeof(table) - 1) == -EINVAL,
	      "short table is rejected");
	check(kebab_npu_hfi_build_table(&table, sizeof(table)) == 0,
	      "complete table builds");
	check(table.header.version == KEBAB_NPU_HFI_VERSION, "queue table version");
	check(table.header.table_size == sizeof(table), "queue table byte size");
	check(table.header.first_queue_offset == sizeof(table.header),
	      "first queue header offset");
	check(table.header.queue_header_size == sizeof(table.queues[0]),
	      "14-word queue headers");
	check(table.header.queue_count == 6 && table.header.active_queue_count == 6,
	      "exactly six active queues");

	for (i = 0; i < KEBAB_NPU_HFI_QUEUE_COUNT; ++i) {
		check(table.queues[i].status == 1, "queue is active");
		check(table.queues[i].start_offset == offset, "queue start offset");
		check(table.queues[i].type == (i | KEBAB_NPU_HFI_TX_TYPE |
					      KEBAB_NPU_HFI_RX_TYPE), "queue type");
		check(table.queues[i].queue_size == sizes[i], "queue size");
		check(table.queues[i].packet_size == 0 &&
		      table.queues[i].packet_drop_count == 0, "variable packet sizing");
		check(table.queues[i].rx_watermark == 1 &&
		      table.queues[i].tx_watermark == 1, "watermarks");
		check(table.queues[i].rx_request == 1 &&
		      table.queues[i].tx_request == 0, "initial interrupt requests");
		check(table.queues[i].rx_irq_status == 0 &&
		      table.queues[i].tx_irq_status == 0, "clear interrupt status");
		check(table.queues[i].read_index == 0 &&
		      table.queues[i].write_index == 0, "initially empty queue");
		offset += sizes[i];
	}
	check(offset == kebab_npu_hfi_ipc_span(), "final queue offset is bounded");

	if (failures) {
		printf("HFI tests failed: %u of %u\n", failures, test_number);
		return 1;
	}
	printf("All %u HFI parser tests passed\n", test_number);
	return 0;
}
