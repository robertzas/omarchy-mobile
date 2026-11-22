// SPDX-License-Identifier: GPL-2.0-only
/*
 * msm-npu-probe: read-only S2.1-S2.3 gate for the real /dev/msm_npu driver.
 *
 * Default: GET_INFO plus FW_STATE, HARDWARE_VERSION and DRV_VERSION, answered
 * by the driver. --fw sends a firmware GET_PROPERTY (DCVS_MODE) over HFI.
 * --map-buf allocates 64 KiB from /dev/dma_heap/system and round-trips it
 * through MSM_NPU_MAP_BUF/UNMAP_BUF. No shim is involved.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <stdint.h>

#include <linux/dma-heap.h>

#include <linux/msm_npu.h>

#define EXPECTED_HW_VERSION 0x20000000u
#define FW_ENABLED 2u
#define MAP_SIZE (64u * 1024u)

static int get_prop(int fd, uint32_t id, const char *name, uint32_t *value)
{
	struct msm_npu_property prop;
	int rc;

	memset(&prop, 0, sizeof(prop));
	prop.prop_id = id;
	prop.num_of_params = 1;

	rc = ioctl(fd, MSM_NPU_GET_PROP, &prop);
	if (rc < 0) {
		printf("GET_PROP %-17s rc=%d errno=%d (%s)\n",
		       name, rc, errno, strerror(errno));
		return -1;
	}
	printf("GET_PROP %-17s rc=0 value=0x%08x (%u) params=%u\n",
	       name, prop.prop_param[0], prop.prop_param[0],
	       prop.num_of_params);
	*value = prop.prop_param[0];
	return 0;
}

static int map_buf(int fd)
{
	struct dma_heap_allocation_data alloc;
	struct msm_npu_map_buf_ioctl map;
	struct msm_npu_unmap_buf_ioctl unmap;
	int heap, rc, ret = 0;

	heap = open("/dev/dma_heap/system", O_RDWR | O_CLOEXEC);
	if (heap < 0) {
		printf("DMA_HEAP open /dev/dma_heap/system: %s\n",
		       strerror(errno));
		return -1;
	}
	memset(&alloc, 0, sizeof(alloc));
	alloc.len = MAP_SIZE;
	alloc.fd_flags = O_CLOEXEC;
	rc = ioctl(heap, DMA_HEAP_IOCTL_ALLOC, &alloc);
	close(heap);
	if (rc < 0) {
		printf("DMA_HEAP alloc %u: rc=%d errno=%d (%s)\n",
		       MAP_SIZE, rc, errno, strerror(errno));
		return -1;
	}
	printf("DMA_HEAP system fd=%u len=%u\n", alloc.fd, MAP_SIZE);

	memset(&map, 0, sizeof(map));
	map.buf_ion_hdl = (int32_t)alloc.fd;
	map.size = MAP_SIZE;
	rc = ioctl(fd, MSM_NPU_MAP_BUF, &map);
	if (rc < 0) {
		printf("MAP_BUF rc=%d errno=%d (%s)\n",
		       rc, errno, strerror(errno));
		ret = -1;
		goto close_fd;
	}
	printf("MAP_BUF rc=0 npu_phys_addr=0x%016llx\n",
	       (unsigned long long)map.npu_phys_addr);

	memset(&unmap, 0, sizeof(unmap));
	unmap.buf_ion_hdl = (int32_t)alloc.fd;
	unmap.npu_phys_addr = map.npu_phys_addr;
	rc = ioctl(fd, MSM_NPU_UNMAP_BUF, &unmap);
	if (rc < 0) {
		printf("UNMAP_BUF rc=%d errno=%d (%s)\n",
		       rc, errno, strerror(errno));
		ret = -1;
	} else {
		printf("UNMAP_BUF rc=0\n");
	}

close_fd:
	close(alloc.fd);
	return ret;
}

int main(int argc, char **argv)
{
	struct msm_npu_get_info_ioctl info;
	uint32_t fw_state = 0, hw_version = 0, drv_version = 0;
	int want_fw = 0, want_map = 0, i;
	int fd, rc, ret = 0;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--fw"))
			want_fw = 1;
		else if (!strcmp(argv[i], "--map-buf"))
			want_map = 1;
		else if (!strcmp(argv[i], "--all")) {
			want_fw = 1;
			want_map = 1;
		} else {
			fprintf(stderr, "usage: %s [--fw] [--map-buf] [--all]\n",
				argv[0]);
			return 2;
		}
	}

	fd = open("/dev/msm_npu", O_RDWR);
	if (fd < 0) {
		fprintf(stderr, "msm-npu-probe: open /dev/msm_npu: %s\n",
			strerror(errno));
		return 1;
	}

	memset(&info, 0, sizeof(info));
	rc = ioctl(fd, MSM_NPU_GET_INFO, &info);
	if (rc < 0) {
		fprintf(stderr, "msm-npu-probe: GET_INFO: %s\n",
			strerror(errno));
		close(fd);
		return 1;
	}
	printf("GET_INFO rc=0 firmware_version=0x%08x flags=0x%08x (%u pwrlevels)\n",
	       info.firmware_version, info.flags, info.flags);

	if (get_prop(fd, MSM_NPU_PROP_ID_FW_STATE, "FW_STATE", &fw_state) ||
	    get_prop(fd, MSM_NPU_PROP_ID_HARDWARE_VERSION,
		     "HARDWARE_VERSION", &hw_version) ||
	    get_prop(fd, MSM_NPU_PROP_ID_DRV_VERSION, "DRV_VERSION",
		     &drv_version)) {
		ret = 1;
		goto out;
	}

	if (hw_version != EXPECTED_HW_VERSION) {
		fprintf(stderr,
			"msm-npu-probe: HARDWARE_VERSION 0x%08x != expected 0x%08x\n",
			hw_version, EXPECTED_HW_VERSION);
		ret = 2;
		goto out;
	}
	if (fw_state != FW_ENABLED) {
		fprintf(stderr,
			"msm-npu-probe: FW_STATE %u != FW_ENABLED (%u); run scripts/npu-load.sh --attach\n",
			fw_state, FW_ENABLED);
		ret = 3;
		goto out;
	}

	if (want_fw) {
		uint32_t dcvs = 0;

		if (get_prop(fd, MSM_NPU_PROP_ID_DCVS_MODE, "DCVS_MODE",
			     &dcvs)) {
			ret = 4;
			goto out;
		}
	}

	if (want_map) {
		if (map_buf(fd)) {
			ret = 5;
			goto out;
		}
	}

	printf("PASS msm-npu-probe: hw=0x%08x fw_state=%u drv=0x%08x%s%s\n",
	       hw_version, fw_state, drv_version,
	       want_fw ? " fw_prop=1" : "", want_map ? " map_buf=1" : "");

out:
	close(fd);
	return ret;
}
