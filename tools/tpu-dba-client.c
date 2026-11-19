// SPDX-License-Identifier: MIT
//
// tpu-dba-client: drive the stock Edge TPU DBA service over binder-ndk.
//
// Usage:
//   tpu-dba-client [F0 B0 F1 B1]                  createSession only
//   tpu-dba-client compile [MODEL]                createSession, then
//                                                 createCompilation(model)
//   MODEL defaults to /vendor/etc/model.tflite.
//
// Route C of device/cheetah/TPU-PLAN.md. The DBA service publishes
// com.google.edgetpu.dba.IDevice/default; it creates no device at startup, so
// the client's createSession is the call that does. The layouts are read from
// the vendor's generated client, com.google.edgetpu.dba-V1-ndk.so:
//
//   BpDevice::createSession (0x125a0), code 1
//     int32 1, SessionConfig::writeToParcel (0x13540: length, int32, bool,
//     int32, bool), transact 0x10000000
//     reply: AStatus, CreateSessionReturn (length, IDeviceSession binder,
//     5x int64, bool, int32)
//   BpDeviceSession::createCompilation (0x14910), code 3
//     int32 1, AHardwareBuffer_writeToParcel(hb, parcel),
//     int32 1, CompilationConfig (empty, length 4)
//     reply: AStatus, ICompilation binder
//
// Run it in the vendor chroot on the system binder domain with TPU_LP first,
// on a boot whose power-up is owned by tpu-hold (R6). A second opener of
// /dev/edgetpu after a finalize with wakelock 0 wedges the TPU (U54, U488).
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct AIBinder AIBinder;
typedef struct AIBinder_Class AIBinder_Class;
typedef struct AParcel AParcel;
typedef struct AStatus AStatus;
typedef struct AHardwareBuffer AHardwareBuffer;

extern AIBinder *AServiceManager_checkService(const char *instance);
extern void ABinderProcess_setThreadPoolMaxThreadCount(int);
extern void ABinderProcess_startThreadPool(void);
extern int32_t AIBinder_prepareTransaction(AIBinder *binder, AParcel **in);
extern int32_t AIBinder_transact(AIBinder *binder, uint32_t code,
				 AParcel **in, AParcel **out, uint32_t flags);
extern void AIBinder_associateClass(AIBinder *binder,
				    const AIBinder_Class *clazz);
extern void AIBinder_decStrong(AIBinder *binder);
extern AIBinder_Class *AIBinder_Class_define(const char *descriptor,
	void *(*onCreate)(void *), void (*onDestroy)(void *),
	int32_t (*onTransact)(AIBinder *, uint32_t, const AParcel *, AParcel *));
extern AParcel *AParcel_create(void);
extern void AParcel_delete(AParcel *parcel);
extern int32_t AParcel_writeInt32(AParcel *parcel, int32_t value);
extern int32_t AParcel_writeBool(AParcel *parcel, bool value);
extern int32_t AParcel_readInt32(const AParcel *parcel, int32_t *value);
extern int32_t AParcel_readStrongBinder(const AParcel *parcel,
					AIBinder **binder);
extern int32_t AParcel_readStatusHeader(const AParcel *parcel, AStatus **status);
extern int32_t AParcel_getDataSize(const AParcel *parcel);
extern int32_t AStatus_isOk(const AStatus *status);
extern int32_t AStatus_getExceptionCode(const AStatus *status);
extern const char *AStatus_getMessage(const AStatus *status);
extern void AStatus_delete(AStatus *status);

extern int32_t AHardwareBuffer_allocate(const void *desc, AHardwareBuffer **out);
extern int32_t AHardwareBuffer_lock(AHardwareBuffer *buffer, uint64_t usage,
				    int32_t fence, const void *rect, void **out);
extern int32_t AHardwareBuffer_unlock(AHardwareBuffer *buffer, int32_t *fence);
extern int32_t AHardwareBuffer_writeToParcel(const AHardwareBuffer *buffer,
					     AParcel *parcel);

extern int open(const char *path, int flags, ...);
extern long read(int fd, void *buf, size_t count);
extern long lseek(int fd, long offset, int whence);
extern int close(int fd);
extern long write(int fd, const void *buf, size_t count);
extern void _exit(int status);
extern unsigned int sleep(unsigned int seconds);

#define SERVICE "com.google.edgetpu.dba.IDevice/default"
#define CODE_CREATE_SESSION 1
#define CODE_CREATE_COMPILATION 3
#define TRANSACT_FLAGS 0x10000000u
#define MODEL_DEFAULT "/vendor/etc/model.tflite"

#define AHB_FORMAT_BLOB 33
#define AHB_USAGE_CPU_READ_OFTEN 3ULL
#define AHB_USAGE_CPU_WRITE_OFTEN (3ULL << 4)

struct ahb_desc {
	uint32_t width;
	uint32_t height;
	uint32_t layers;
	uint32_t format;
	uint64_t usage;
	uint32_t stride;
	uint32_t rfu0;
	uint64_t rfu1;
} __attribute__((packed));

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

static void *class_create(void *args)
{
	(void)args;
	return NULL;
}

static void class_destroy(void *user)
{
	(void)user;
}

static int32_t class_transact(AIBinder *binder, uint32_t code,
			      const AParcel *in, AParcel *out)
{
	(void)binder;
	(void)code;
	(void)in;
	(void)out;
	return 0;
}

static void show_status(const char *what, AStatus *status)
{
	put(what);
	put(": ok=");
	putdec(AStatus_isOk(status));
	put(" exception=");
	putdec(AStatus_getExceptionCode(status));
	put(" message=");
	put(AStatus_getMessage(status));
	put("\n");
}

static AHardwareBuffer *model_buffer(const char *path, long *size_out)
{
	struct ahb_desc desc = {0};
	AHardwareBuffer *hb = NULL;
	void *vaddr = NULL;
	long size, done = 0;
	int fd, rc;

	fd = open(path, 0);
	if (fd < 0) {
		put("open ");
		put(path);
		put(" failed\n");
		return NULL;
	}
	size = lseek(fd, 0, 2);
	if (size <= 0) {
		put("model size ");
		putdec(size);
		put("\n");
		close(fd);
		return NULL;
	}
	if (lseek(fd, 0, 0) < 0) {
		close(fd);
		return NULL;
	}

	desc.width = (uint32_t)size;
	desc.height = 1;
	desc.layers = 1;
	desc.format = AHB_FORMAT_BLOB;
	desc.usage = AHB_USAGE_CPU_READ_OFTEN | AHB_USAGE_CPU_WRITE_OFTEN;
	rc = AHardwareBuffer_allocate(&desc, &hb);
	put("AHardwareBuffer_allocate ");
	putdec(rc);
	put(" hb ");
	puthex((unsigned long)hb);
	put(" size ");
	putdec(size);
	put("\n");
	if (rc || !hb) {
		close(fd);
		return NULL;
	}
	rc = AHardwareBuffer_lock(hb, AHB_USAGE_CPU_WRITE_OFTEN, -1, NULL, &vaddr);
	put("lock ");
	putdec(rc);
	put(" vaddr ");
	puthex((unsigned long)vaddr);
	put("\n");
	if (rc || !vaddr) {
		close(fd);
		return NULL;
	}
	while (done < size) {
		long n = read(fd, (char *)vaddr + done, (size_t)(size - done));

		if (n <= 0) {
			put("read stopped at ");
			putdec(done);
			put("\n");
			close(fd);
			AHardwareBuffer_unlock(hb, NULL);
			return NULL;
		}
		done += n;
	}
	close(fd);
	rc = AHardwareBuffer_unlock(hb, NULL);
	put("unlock ");
	putdec(rc);
	put(" read ");
	putdec(done);
	put("\n");
	if (rc)
		return NULL;
	*size_out = size;
	return hb;
}

int main(int argc, char **argv)
{
	AIBinder *service, *session = NULL, *compilation = NULL;
	AIBinder_Class *device_class, *session_class;
	AParcel *in = NULL, *out = NULL;
	AStatus *status = NULL;
	AHardwareBuffer *hb = NULL;
	int compile = 0, dump = 0;
	const char *model = MODEL_DEFAULT;
	long f0, b0, f1, b1;
	long model_size = 0;
	int32_t rc, len, tag, present;

	if (argc > 1 && argv[1][0] == 'd' && argv[1][1] == 'u') {
		dump = 1;
		f0 = b0 = f1 = b1 = 0;
	} else if (argc > 1 && argv[1][0] == 'c' && argv[1][1] == 'o') {
		compile = 1;
		if (argc > 2)
			model = argv[2];
		f0 = b0 = f1 = b1 = 0;
	} else {
		f0 = argc > 1 ? num(argv[1]) : 0;
		b0 = argc > 2 ? num(argv[2]) : 0;
		f1 = argc > 3 ? num(argv[3]) : 0;
		b1 = argc > 4 ? num(argv[4]) : 0;
	}

	if (argc > 1 && argv[1][0] == 'b' && argv[1][1] == 'u') {
		const char *path = argc > 2 ? argv[2] : model;
		return model_buffer(path, &model_size) ? 0 : 1;
	}

	ABinderProcess_setThreadPoolMaxThreadCount(2);
	ABinderProcess_startThreadPool();
	put("dba service: ");
	service = AServiceManager_checkService(SERVICE);
	puthex((unsigned long)service);
	put("\n");
	if (!service) {
		put("AServiceManager_checkService failed (is the chain up?)\n");
		return 1;
	}
	if (argc > 1 && argv[1][0] == 'l' && argv[1][1] == 'o')
		return 0;

	device_class = AIBinder_Class_define("com.google.edgetpu.dba.IDevice",
					     class_create, class_destroy,
					     class_transact);
	session_class = AIBinder_Class_define("com.google.edgetpu.dba.IDeviceSession",
					      class_create, class_destroy,
					      class_transact);
	if (!device_class || !session_class) {
		put("AIBinder_Class_define failed\n");
		return 1;
	}
	AIBinder_associateClass(service, device_class);

	rc = AIBinder_prepareTransaction(service, &in);
	if (rc || !in) {
		put("prepare createSession ");
		putdec(rc);
		put("\n");
		return 1;
	}
	rc = AParcel_writeInt32(in, 1);
	rc |= AParcel_writeInt32(in, 20);
	rc |= AParcel_writeInt32(in, (int32_t)f0);
	rc |= AParcel_writeBool(in, b0 != 0);
	rc |= AParcel_writeInt32(in, (int32_t)f1);
	rc |= AParcel_writeBool(in, b1 != 0);
	if (rc) {
		put("parcel write ");
		putdec(rc);
		put("\n");
		return 1;
	}
	rc = AIBinder_transact(service, CODE_CREATE_SESSION, &in, &out,
			       TRANSACT_FLAGS);
	put("createSession transact ");
	putdec(rc);
	put(" out ");
	puthex((unsigned long)out);
	put("\n");
	if (rc || !out) {
		put("createSession failed\n");
		return 1;
	}
	rc = AParcel_readStatusHeader(out, &status);
	if (rc || !status) {
		put("createSession status read ");
		putdec(rc);
		put("\n");
		return 1;
	}
	show_status("createSession", status);
	if (!AStatus_isOk(status)) {
		AStatus_delete(status);
		return 1;
	}
	AStatus_delete(status);
	status = NULL;

	if (dump) {
		int32_t total = AParcel_getDataSize(out);
		int i;

		put("data size ");
		putdec(total);
		put("\n");
		for (i = 0; i < 24; i++) {
			int32_t v = 0;
			int32_t r = AParcel_readInt32(out, &v);

			put("[");
			putdec(i);
			put("] r=");
			putdec(r);
			put(" v=");
			putdec(v);
			put("\n");
			if (r)
				break;
		}
		_exit(0);
	}

	/* CreateSessionReturn: length, IDeviceSession binder, 4x int64, bool,
	 * int32. Only the binder is needed here. */
	/* The service's status header carries a message-length word (1, empty)
	 * that this client's AParcel_readStatusHeader leaves in the parcel, then
	 * CreateSessionReturn: length, binder, 4x int64, bool, int32. U491. */
	rc = AParcel_readInt32(out, &tag);
	put("status message length ");
	putdec(tag);
	put("\n");
	rc |= AParcel_readInt32(out, &len);
	put("return length ");
	putdec(len);
	put("\n");
	if (rc) {
		put("return parse ");
		putdec(rc);
		put("\n");
		return 1;
	}
	rc = AParcel_readStrongBinder(out, &session);
	put("session binder ");
	putdec(rc);
	put(" ");
	puthex((unsigned long)session);
	put("\n");
	if (rc || !session) {
		put("no session binder\n");
		return 1;
	}
	AIBinder_associateClass(session, session_class);
	AParcel_delete(out);
	out = NULL;

	if (!compile) {
		put("holding 10 s\n");
		sleep(10);
		_exit(0);
	}

	put("compiling ");
	put(model);
	put("\n");
	hb = model_buffer(model, &model_size);
	if (!hb) {
		put("no model buffer\n");
		return 1;
	}

	rc = AIBinder_prepareTransaction(session, &in);
	if (rc || !in) {
		put("prepare createCompilation ");
		putdec(rc);
		put("\n");
		return 1;
	}
	rc = AParcel_writeInt32(in, 1);
	if (!rc)
		rc = AHardwareBuffer_writeToParcel(hb, in);
	put("model parcel ");
	putdec(rc);
	put("\n");
	if (!rc)
		rc = AParcel_writeInt32(in, 1);
	if (!rc)
		rc = AParcel_writeInt32(in, 4);	/* empty CompilationConfig */
	if (rc) {
		put("compile parcel write ");
		putdec(rc);
		put("\n");
		return 1;
	}

	rc = AIBinder_transact(session, CODE_CREATE_COMPILATION, &in, &out,
			       TRANSACT_FLAGS);
	put("createCompilation transact ");
	putdec(rc);
	put(" out ");
	puthex((unsigned long)out);
	put("\n");
	if (rc || !out) {
		put("createCompilation failed\n");
		return 1;
	}
	rc = AParcel_readStatusHeader(out, &status);
	if (rc || !status) {
		put("compile status read ");
		putdec(rc);
		put("\n");
		return 1;
	}
	show_status("createCompilation", status);
	if (!AStatus_isOk(status)) {
		AStatus_delete(status);
		return 1;
	}
	AStatus_delete(status);
	status = NULL;

	rc = AParcel_readInt32(out, &tag);
	put("compile message length ");
	putdec(tag);
	put("\n");
	rc |= AParcel_readInt32(out, &len);
	put("compile return length ");
	putdec(len);
	put("\n");
	if (rc) {
		put("compile reply parse ");
		putdec(rc);
		put("\n");
		return 1;
	}
	rc = AParcel_readStrongBinder(out, &compilation);
	put("compilation binder ");
	putdec(rc);
	put(" ");
	puthex((unsigned long)compilation);
	put("\n");
	put("holding 30 s\n");
	sleep(30);
	_exit(0);
}
