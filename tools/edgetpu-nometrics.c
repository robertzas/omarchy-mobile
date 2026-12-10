// SPDX-License-Identifier: MIT
/*
 * The stock Edge TPU delegate calls AServiceManager_isDeclared() while it
 * creates its metrics logger. On Android that reaches servicemanager through
 * binder; on a Linux userspace there is no servicemanager, and libbase waits
 * for its property in a loop, so DarwinnDelegate_CreateVirtualDevice never
 * returns (TPU-PLAN U23). Pretending no service is declared skips the stats
 * client and lets device creation continue.
 *
 * Usage in the vendor chroot:
 *   LD_PRELOAD=/vendor/lib64/libnometrics.so /vendor/bin/edgetpu-run MODEL
 */
#include <stdbool.h>

#ifndef METRICS_ONLY
bool AServiceManager_isDeclared(const char *name)
{
	(void)name;
	return false;
}
#endif

/* The NNAPI AIDL service additionally requires a non-null metrics logger,
 * unlike the delegate. Return the same eight-entry ABI as
 * GetDarwinnMetricsLoggerFunctions(), but keep telemetry out of this bring-up
 * chroot. Entry 0 is create(&handle); the real library's remaining entries
 * are destroy/log calls whose integer status is zero on success. */
static int metrics_create(void **handle)
{
	if (handle)
		*handle = (void *)1;
	return 0;
}

static int metrics_noop(void)
{
	return 0;
}

static const void *const metrics_functions[8] = {
	metrics_create,
	metrics_noop,
	metrics_noop,
	metrics_noop,
	metrics_noop,
	metrics_noop,
	metrics_noop,
	metrics_noop,
};

const void *const *GetDarwinnMetricsLoggerFunctions(void)
{
	return metrics_functions;
}
