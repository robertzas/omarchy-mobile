// SPDX-License-Identifier: MIT
// android-regok-shim: make a vendor service's registration CHECK pass.
//
// This chroot's libbinder_ndk returns a *status code* from
// AServiceManager_registerLazyService* (0 = STATUS_OK), not an AStatus
// pointer: tachyon's `CHECK(status == STATUS_OK)` failed with the pointer
// AStatus_newOk() returned, exactly as U71 saw -129 as a plain value from the
// old servicemanager. Return 0 so the service reaches its real work.
//
// This does not publish the name (servicemanager never sees it); it is for a
// service whose local GXP/Tachyon work is what the experiment needs.
//
// Build: clang --target=aarch64-linux-android30 -shared -fPIC -nostdlib \
//          -fno-stack-protector -o libregok.so tools/android-regok-shim.c
#include <stdint.h>

typedef struct AIBinder AIBinder;

static long write_(int fd, const void *buf, unsigned long count);

static void mark(const char *what)
{
	write_(2, "REGOK-SHIM ", 11);
	while (*what)
		write_(2, what++, 1);
	write_(2, "\n", 1);
}

long AServiceManager_registerLazyService(AIBinder *binder, const char *instance)
{
	(void)binder;
	mark(instance ? instance : "(null)");
	return 0;
}

long AServiceManager_registerLazyServiceWithFlags(AIBinder *binder,
						  const char *instance,
						  uint32_t flags)
{
	(void)binder;
	(void)flags;
	mark(instance ? instance : "(null)");
	return 0;
}

long AServiceManager_addService(AIBinder *binder, const char *instance)
{
	(void)binder;
	mark(instance ? instance : "(null)");
	return 0;
}

static long write_(int fd, const void *buf, unsigned long count)
{
	register long x8 __asm__("x8") = 64; /* write */
	register long x0 __asm__("x0") = fd;
	register long x1 __asm__("x1") = (long)buf;
	register long x2 __asm__("x2") = count;

	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory");
	return x0;
}
