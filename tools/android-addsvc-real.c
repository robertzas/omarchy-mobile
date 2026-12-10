// SPDX-License-Identifier: MIT
// Forward AServiceManager_addService to the real libbinder_ndk and print what
// servicemanager answers. The Power HAL ignores the status, so a refused
// registration looks the same as a successful one from outside; this shim is
// the only way to read the code.
//
// dlsym(RTLD_NEXT) finds nothing here (the preload is the first object and the
// chroot's linker config is missing), so open the library by name instead.
//
// Build: clang --target=aarch64-linux-android30 -shared -fPIC -nostdlib \
//          -fno-stack-protector -o libaddsvcreal.so android-addsvc-real.c

#include <stdint.h>

typedef struct AIBinder AIBinder;
typedef struct AStatus AStatus;

extern void *dlopen(const char *name, int flags);
extern void *dlsym(void *handle, const char *symbol);
extern char *getenv(const char *name);
extern int strcmp(const char *a, const char *b);
extern long write(int fd, const void *buf, unsigned long count);

#define RTLD_NOW 2

static void *libbinder(void)
{
	static void *h;

	if (!h)
		h = dlopen("libbinder_ndk.so", RTLD_NOW);
	return h;
}

static void put(const char *s)
{
	unsigned long n = 0;

	while (s[n])
		n++;
	write(2, s, n);
}

static void puthex(unsigned long v)
{
	char b[19];
	int i;

	b[0] = '0';
	b[1] = 'x';
	for (i = 0; i < 16; i++)
		b[2 + i] = "0123456789abcdef"[(v >> (60 - 4 * i)) & 0xf];
	b[18] = '\n';
	write(2, b, 19);
}

static void mark(const char *what, const AStatus *status, int code, int ok)
{
	put("ADDSVC-REAL ");
	put(what);
	put(" p=");
	puthex((unsigned long)status);
	put(" ok=");
	put(ok == 1 ? "1" : "0");
	put(" ex=");
	puthex((unsigned long)code);
}

AStatus *AServiceManager_addService(AIBinder *binder, const char *instance)
{
	typedef AStatus *(*add_fn)(AIBinder *, const char *);
	typedef int (*code_fn)(const AStatus *);
	typedef int (*ok_fn)(const AStatus *);
	add_fn real = (add_fn)dlsym(libbinder(), "AServiceManager_addService");
	code_fn code = (code_fn)dlsym(libbinder(), "AStatus_getExceptionCode");
	ok_fn ok = (ok_fn)dlsym(libbinder(), "AStatus_isOk");
	AStatus *status;
	int exc;

	if (!real) {
		put("ADDSVC-REAL no symbol\n");
		return 0;
	}
	status = real(binder, instance);
	exc = status && code ? code(status) : -999;
	mark(instance ? instance : "(null)", status, exc, status && ok ? ok(status) : -1);
	return status;
}

/* LIBBINDER_NDK34 returns binder_status_t (0 on success), not AStatus *.
 * Forward it so NNAPI IDevice is genuinely published. ADDSVC_INSTANCE adds
 * the instance the NNAPI runtime is configured to find alongside google-edgetpu. */
int AServiceManager_addServiceWithFlags(AIBinder *binder, const char *instance,
					uint32_t flags)
{
	typedef int (*add_fn)(AIBinder *, const char *, uint32_t);
	add_fn real = (add_fn)dlsym(libbinder(),
				    "AServiceManager_addServiceWithFlags");
	const char *forced = getenv("ADDSVC_INSTANCE");
	int status, second = 0;

	if (!real) {
		put("ADDSVC-REAL no flags symbol\n");
		return -1;
	}
	status = real(binder, instance, flags);
	put("ADDSVC-REAL flags ");
	puthex((unsigned long)(long)status);
	/* Keep the stock google-edgetpu declaration usable while also publishing
	 * the explicitly requested default for the NNAPI runtime. */
	if (forced && forced[0] && strcmp(forced, instance)) {
		second = real(binder, forced, flags);
		put("ADDSVC-REAL default ");
		puthex((unsigned long)(long)second);
	}
	return status ? status : second;
}
