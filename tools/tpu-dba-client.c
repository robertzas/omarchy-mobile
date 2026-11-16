// SPDX-License-Identifier: MIT
//
// tpu-dba-client: create a session on the stock Edge TPU DBA service.
//
// Route C of device/cheetah/TPU-PLAN.md. The DBA service registers
// com.google.edgetpu.dba.IDevice/default but creates no device at startup
// (U432/U451); the device is created by a client call. This tool is that
// call, and it is deliberately only createSession: if the runtime's device
// create sends the firmware setup, it does so here, and dmesg says which KCI
// or VII line appeared.
//
// The parcel layout is read from the vendor's own generated client,
// /vendor/lib64/com.google.edgetpu.dba-V1-ndk.so:
//   BpDevice::createSession (0x125a0)
//     writeInt32(1)                       non-null parcelable marker
//     SessionConfig::writeToParcel (0x13540)
//       int32 length, int32, bool, int32, bool
//     AIBinder_transact(code = 1, flags = 0x10000000)
//   The reply is an AStatus header followed by IDevice.CreateSessionReturn.
//
// Run it in the vendor chroot as the system uid, on a boot whose first
// /dev/edgetpu opener is the DBA service (see the plan's R6). It must never
// run while tpu-hold owns the boot: a second opener wedges the TPU (U381).
//
// Build with tools/tpu-dba-client.sh (the host has no bionic toolchain).
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct AIBinder AIBinder;
typedef struct AParcel AParcel;
typedef struct AStatus AStatus;

extern AIBinder *AServiceManager_getService(const char *instance);
extern int32_t AIBinder_prepareTransaction(AIBinder *binder, AParcel **in);
extern int32_t AIBinder_transact(AIBinder *binder, uint32_t code,
                                 AParcel **in, AParcel **out, uint32_t flags);
typedef struct AIBinder_Class AIBinder_Class;
extern AIBinder_Class *AIBinder_Class_define(const char *descriptor,
	void *(*onCreate)(void *), void (*onDestroy)(void *),
	int32_t (*onTransact)(AIBinder *, uint32_t, const AParcel *, AParcel *));
extern void AIBinder_associateClass(AIBinder *binder, const AIBinder_Class *clazz);
extern void AIBinder_decStrong(AIBinder *binder);
extern AParcel *AParcel_create(void);
extern void AParcel_delete(AParcel *parcel);
extern int32_t AParcel_writeInt32(AParcel *parcel, int32_t value);
extern int32_t AParcel_writeBool(AParcel *parcel, bool value);
extern int32_t AParcel_readStatusHeader(const AParcel *parcel, AStatus **status);
extern int32_t AParcel_getDataSize(const AParcel *parcel);
extern int32_t AStatus_isOk(const AStatus *status);
extern int32_t AStatus_getExceptionCode(const AStatus *status);
extern const char *AStatus_getMessage(const AStatus *status);
extern void AStatus_delete(AStatus *status);

extern long write(int fd, const void *buf, size_t count);
extern void _exit(int status);
extern void __libc_init(void *raw_args, void *reserved,
                        int (*main)(int, char **, char **), void *structors);
extern unsigned int sleep(unsigned int seconds);

#define SERVICE "com.google.edgetpu.dba.IDevice/default"
#define CODE_CREATE_SESSION 1
#define TRANSACT_FLAGS 0x10000000u

struct structors_array {
	void (**preinit_array)(void);
	size_t preinit_array_size;
	void (**init_array)(void);
	size_t init_array_size;
	void (**fini_array)(void);
	size_t fini_array_size;
};

struct structors_array structors;

__attribute__((naked)) void _start(void)
{
	__asm__ volatile(
	    "mov x0, sp\n"
	    "mov x1, xzr\n"
	    "adrp x2, main\n"
	    "add x2, x2, :lo12:main\n"
	    "adrp x3, structors\n"
	    "add x3, x3, :lo12:structors\n"
	    "bl __libc_init\n");
}

static void put(const char *s)
{
	size_t n = 0;

	if (!s)
		s = "(null)";
	while (s[n])
		n++;
	write(1, s, n);
}

static void putdec(long v)
{
	char b[24];
	int i = 23;
	int neg = v < 0;
	unsigned long u = neg ? (unsigned long)-v : (unsigned long)v;

	b[i--] = 0;
	do {
		b[i--] = '0' + (char)(u % 10);
		u /= 10;
	} while (u);
	if (neg)
		b[i--] = '-';
	put(&b[i + 1]);
}

static void puthex(unsigned long v)
{
	char b[18];
	int i = 17;

	b[i--] = 0;
	do {
		b[i--] = "0123456789abcdef"[v & 0xf];
		v >>= 4;
	} while (v);
	b[i--] = 'x';
	b[i--] = '0';
	put(&b[i + 1]);
}

static void *dba_create(void *args)
{
	(void)args;
	return NULL;
}

static void dba_destroy(void *user)
{
	(void)user;
}

static int32_t dba_transact(AIBinder *binder, uint32_t code, const AParcel *in,
			    AParcel *out)
{
	(void)binder;
	(void)code;
	(void)in;
	(void)out;
	return 0;
}

static long num(const char *s)
{
	long v = 0;
	int neg = 0;

	if (*s == '-') {
		neg = 1;
		s++;
	}
	while (*s >= '0' && *s <= '9')
		v = v * 10 + (*s++ - '0');
	return neg ? -v : v;
}

int main(int argc, char **argv)
{
	AIBinder *service;
	AIBinder_Class *clazz;
	long f0 = argc > 1 ? num(argv[1]) : 0;
	long b0 = argc > 2 ? num(argv[2]) : 0;
	long f1 = argc > 3 ? num(argv[3]) : 0;
	long b1 = argc > 4 ? num(argv[4]) : 0;
	AParcel *in, *out = 0;
	AStatus *status = 0;
	int32_t rc, size;

	put("dba service: ");
	service = AServiceManager_getService(SERVICE);
	puthex((unsigned long)service);
	put("\n");
	if (!service) {
		put("AServiceManager_getService failed (is the chain up?)\n");
		return 1;
	}

	/* A remote transaction needs the AIDL interface class associated or
	 * AIBinder_prepareTransaction refuses it (-38). */
	clazz = AIBinder_Class_define("com.google.edgetpu.dba.IDevice",
				      dba_create, dba_destroy, dba_transact);
	if (!clazz) {
		put("AIBinder_Class_define failed\n");
		return 1;
	}
	AIBinder_associateClass(service, clazz);

	/* AIBinder_transact needs a parcel associated with the binder; an
	 * AParcel_create parcel is not, and the binder refuses it with
	 * "parcel is associated with binder object ... but called with 0x0". */
	rc = AIBinder_prepareTransaction(service, &in);
	if (rc || !in) {
		put("AIBinder_prepareTransaction -> ");
		putdec(rc);
		put("\n");
		return 1;
	}

	/* IDevice.SessionConfig: non-null, length 20, then int32, bool,
	 * int32, bool. A non-privileged session is the one that does not
	 * need the EdgeTpu app-service authorization. */
	rc = AParcel_writeInt32(in, 1);
	rc |= AParcel_writeInt32(in, 20);
	rc |= AParcel_writeInt32(in, (int32_t)f0);	/* session type */
	rc |= AParcel_writeBool(in, b0 != 0);	/* privileged */
	rc |= AParcel_writeInt32(in, (int32_t)f1);	/* priority / version */
	rc |= AParcel_writeBool(in, b1 != 0);
	if (rc) {
		put("parcel write failed ");
		putdec(rc);
		put("\n");
		return 1;
	}

	rc = AIBinder_transact(service, CODE_CREATE_SESSION, &in, &out,
			       TRANSACT_FLAGS);
	put("config ");
	putdec(f0);
	put(" ");
	putdec(b0);
	put(" ");
	putdec(f1);
	put(" ");
	putdec(b1);
	put("\n");
	put("transact -> ");
	putdec(rc);
	put(" out ");
	puthex((unsigned long)out);
	if (!rc && out) {
		size = AParcel_getDataSize(out);
		put(" size ");
		putdec(size);
	}
	put("\n");

	if (!rc && out) {
		rc = AParcel_readStatusHeader(out, &status);
		put("status header -> ");
		putdec(rc);
		if (status) {
			put(" ok ");
			putdec(AStatus_isOk(status));
			put(" exception ");
			putdec(AStatus_getExceptionCode(status));
			put(" message ");
			put(AStatus_getMessage(status));
			AStatus_delete(status);
		}
		put("\n");
	}

	/* Keep the session (and with it the device) alive long enough for the
	 * runtime's create to finish and for dmesg to be read afterwards. */
	put("holding 10 s\n");
	sleep(10);
	/* Deleting the reply parcel aborts on a truncated tagged pointer in
	 * bionic; the process is about to exit, so skip the teardown. */
	_exit(0);
}
