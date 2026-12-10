// SPDX-License-Identifier: MIT
// tpu-svcwait: wait until binder services are registered, as init's
// "wait_for_service" would, so the Edge TPU chain starts each service once the
// one before it answers instead of after a fixed sleep.
//
//   tpu-svcwait TIMEOUT_MS NAME...
//
// Polls AServiceManager_checkService(NAME) every 20 ms for each NAME in turn;
// exits 0 once all are registered, 1 on timeout, 2 on usage or load errors.
// Which service manager it asks follows the libbinder the library path picks,
// as for the services themselves: the vendor copy (/vendor/lib64 first) talks
// to /dev/vndbinder, the system copy to /dev/binder. A service manager that is
// not up yet is waited for the same way (libbinder retries the context object).
// The name "manager" is the service manager itself.
//
// Build (NDK): clang --target=aarch64-linux-android30 -O2 -fPIE -pie \
//                -o tpu-svcwait tools/tpu-svcwait.c -ldl
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

typedef struct AIBinder AIBinder;

static long now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

int main(int argc, char **argv)
{
	AIBinder *(*check)(const char *);
	void (*dec)(AIBinder *);
	struct timespec tick = { 0, 20 * 1000000L };
	long deadline;
	void *ndk;
	int i;

	if (argc < 3) {
		fprintf(stderr, "usage: tpu-svcwait TIMEOUT_MS NAME...\n");
		return 2;
	}
	ndk = dlopen("libbinder_ndk.so", RTLD_NOW);
	if (!ndk) {
		fprintf(stderr, "tpu-svcwait: %s\n", dlerror());
		return 2;
	}
	check = (AIBinder *(*)(const char *))dlsym(ndk, "AServiceManager_checkService");
	dec = (void (*)(AIBinder *))dlsym(ndk, "AIBinder_decStrong");
	if (!check || !dec) {
		fprintf(stderr, "tpu-svcwait: libbinder_ndk lacks checkService\n");
		return 2;
	}
	deadline = now_ms() + atol(argv[1]);
	for (i = 2; i < argc; i++) {
		AIBinder *b;

		while (!(b = check(argv[i]))) {
			if (now_ms() > deadline) {
				fprintf(stderr, "tpu-svcwait: %s not registered\n", argv[i]);
				return 1;
			}
			nanosleep(&tick, NULL);
		}
		dec(b);
	}
	return 0;
}
