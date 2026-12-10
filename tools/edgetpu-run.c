// SPDX-License-Identifier: MIT
// edgetpu-run: drive the stock Jainero runtime (libedgetpu_util.so) against
// the mainline janeiro driver, for bring-up. It is not a general runtime.
//
// The vendor library exports a C API (DarwinnDelegate_*, DarwinnApi2_*). The
// prototypes below are the ones the phone's Abrolhos/Janeiro build uses; the
// arguments were checked against the library's disassembly. The client is
// freestanding on purpose: it builds with the pinned Android clang and the
// bionic libc from an extracted vendor chroot, with no NDK headers.
//
// Run it inside the vendor chroot:
//   chroot ROOT /vendor/bin/edgetpu-run /vendor/model.tflite
//
// It creates a virtual device on /dev/edgetpu, allocates a device buffer with
// the model (the graph container from an Edge TPU-compiled .tflite), registers
// the graph and prints the input/output tensor counts. No inference yet.
typedef unsigned long size_t;
typedef long ssize_t;

#ifndef SETUP_SCRATCH_IOVA
#define SETUP_SCRATCH_IOVA 0
#endif
#ifndef SETUP_SCRATCH_SIZE
#define SETUP_SCRATCH_SIZE 0x1000000UL
#endif

extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern int open(const char *, int, ...);
extern void *mmap(void *, size_t, int, int, int, long);
extern long read(int, void *, size_t);
extern long lseek(int, long, int);
extern int close(int);
extern long write(int, const void *, size_t);
extern void *malloc(size_t);
extern void _exit(int);
extern void *dlsym(void *, const char *);
extern void *dlopen(const char *, int);
extern long syscall(long, ...);
extern int ioctl(int, unsigned long, ...);
extern char *getenv(const char *);
extern int mallopt(int, int);
extern int usleep(unsigned int);
extern unsigned long strtoul(const char *, char **, int);
extern void *memcpy(void *, const void *, size_t);
extern int memcmp(const void *, const void *, size_t);

/* serve mode, once ready: no per-call hook lines unless a call fails */
static int g_quiet;

// libdarwinn_hal.so is the stock NNAPI HAL runtime (self-contained: libc, libm,
// libdl, liblog). Its only exported entry point returns a table of function
// pointers whose first word is a version; the AIDL service calls entry [1]
// with an out pointer and entry [3] with the service object. "hal" mode just
// dumps the table so the entries can be mapped to file offsets; "halcall" then
// calls entries in that table.
// The HAL is a debug-only dependency (hal/halcall modes). Resolve it lazily so
// the normal delegate path does not load the 37 MB library, whose startup
// re-runs the stock driver-provider check.
typedef void *(*hal_functions_fn)(void);
static void *g_hal_functions;
static int g_hal_tried;

static void *hal_functions(void) {
  if (!g_hal_tried) {
    void *h = dlopen("/vendor/lib64/libdarwinn_hal.so", 2 /* RTLD_NOW */);

    if (h) g_hal_functions = dlsym(h, "GetDarwinnHalFunctions");
    g_hal_tried = 1;
  }
  return g_hal_functions ? ((hal_functions_fn)g_hal_functions)() : 0;
}

// AllocateBuffer returns an opaque pointer to a native shared_ptr, not an
// inline shared_ptr (libedgetpu_util.so 0xf26c0-0xf26e8).
typedef void DarwinnApi2Buffer;

extern long DarwinnDelegate_CreateVirtualDevice(int, int, int, int,
                                                const char *const *, int,
                                                void **);
extern long DarwinnDelegate_GetDefaultDeviceSpec(int *, char *, int *, int *,
                                                 const char ***, int *);
extern void *DarwinnDelegate_EdgeTpuDevice_GetVirtualDevice(void *);
extern void *DarwinnApi2_VirtualDevice_GetBufferFactory(void *);
extern long DarwinnApi2_BufferFactory_GetSupportedOptions(void *, void ***,
                                                          int *);
extern void DarwinnApi2_BufferFactory_FreeSupportedOptions(void **);
extern int DarwinnApi2_MemoryOptions_IsReplicated(void *);
extern void DarwinnApi2_MemoryOptions_Free(void *);
extern void *DarwinnApi2_AllocateBufferOptions(int, int);
extern void DarwinnApi2_BufferOptions_Free(void *);
/* Checked against util 2026-12-02 (CP2A 90908694): AllocateBuffer forwards
   (memory options, buffer options, size) to driver2::BufferFactory slot 0x20
   (0x191408), which looks up the allocator from the MemoryOptions and calls
   HostBufferAllocator::Allocate (0x109ba8) with (buffer options, size,
   alignment). Buffer CopyTo/CopyFrom are memcpy of (size) bytes at (offset)
   in the buffer (MallocBuffer 0x10d740/0x10d7f0). */
extern long DarwinnApi2_BufferFactory_AllocateBuffer(void *factory,
                                                     void *memory_options,
                                                     void *buffer_options,
                                                     size_t size,
                                                     DarwinnApi2Buffer **);
extern long DarwinnApi2_Buffer_CopyFrom(DarwinnApi2Buffer *, const void *,
                                        size_t size, size_t offset);
extern long DarwinnApi2_Buffer_CopyTo(DarwinnApi2Buffer *, void *, size_t size,
                                      size_t offset);
extern void DarwinnApi2_Buffer_Free(DarwinnApi2Buffer *);
extern long DarwinnApi2_VirtualDevice_CreateInferenceRequest(void *, void *,
                                                             void **);
extern long DarwinnApi2_InferenceRequest_AddInput(void *, int,
                                                  DarwinnApi2Buffer *);
extern long DarwinnApi2_InferenceRequest_AddOutput(void *, int,
                                                   DarwinnApi2Buffer *);
extern void DarwinnApi2_InferenceRequest_Free(void *);
extern long DarwinnApi2_VirtualDevice_Submit(void *, void *);
/* util 0xf8154: x0 is CreateInferenceRequest's wrapper; calls Request::Wait. */
extern long DarwinnApi2_Request_Wait(void *);
extern long DarwinnApi2_VirtualDevice_RegisterGraphByBuffer(
    void *, DarwinnApi2Buffer *, DarwinnApi2Buffer *, int, int, void **);
extern long DarwinnApi2_VirtualDevice_RegisterGraph(void *, const void *,
                                                    size_t, const void *,
                                                    size_t, int, int, void **);
/* util 0xf3860/0xf38d8: status (graph, index, TensorInfo **out); the
   TensorInfo is written through the third argument (D1, 2026-12-02). */
extern long DarwinnApi2_Graph_GetInputTensor(void *, int, void **);
extern long DarwinnApi2_Graph_GetOutputTensor(void *, int, void **);
static void *graph_tensor(void *graph, int output, int index) {
  void *ti = 0;
  long st = output ? DarwinnApi2_Graph_GetOutputTensor(graph, index, &ti)
                   : DarwinnApi2_Graph_GetInputTensor(graph, index, &ti);
  return st ? 0 : ti;
}
extern size_t DarwinnApi2_TensorInfo_SizeBytes(void *);
extern int DarwinnApi2_Graph_NumInputTensors(void *);
extern int DarwinnApi2_Graph_NumOutputTensors(void *);

// The runtime picks the chip family from ro.board.platform. A chroot has no
// Android property service, so answer that one property here; the executable
// exports it and the vendor library's PLT binds to this definition.
int __system_property_get(const char *name, char *value) {
  static const char key[] = "ro.board.platform";
  static const char val[] = "gs201";
  int i = 0;

  while (key[i] && name[i] == key[i]) i++;
  if (key[i] || name[i]) {
    value[0] = 0;
    return 0;
  }
  for (i = 0; val[i]; i++) value[i] = val[i];
  value[i] = 0;
  return i;
}

// The runtime creates its metrics logger inside CreateVirtualDevice, and the
// logger asks Android's servicemanager whether the stats service is declared.
// A chroot has no stats service, and libbinder's defaultServiceManager() waits
// for one in a sleep(1) loop forever, which stalls CreateVirtualDevice before
// any TPU setup. Answer only that one query locally; every other lookup (the
// Edge TPU app and vendor services, which hand out the device fd) must reach
// the real libbinder_ndk that the vendor client library loads.
static int has(const char *s, const char *kw) {
  size_t i, k;

  for (i = 0; s[i]; i++) {
    for (k = 0; kw[k] && s[i + k] == kw[k]; k++)
      ;
    if (!kw[k]) return 1;
  }
  return 0;
}

static int (*real_is_declared)(const char *);
static void *(*real_get_service)(const char *);
static void *(*real_check_service)(const char *);
static void *(*real_wait_service)(const char *);

int AServiceManager_isDeclared(const char *instance) {
  if (instance && has(instance, "stats")) return 0;
  if (!real_is_declared)
    real_is_declared = (int (*)(const char *))dlsym(
        (void *)-1, "AServiceManager_isDeclared");
  return real_is_declared ? real_is_declared(instance) : 0;
}

void *AServiceManager_getService(const char *instance) {
  if (!real_get_service)
    real_get_service = (void *(*)(const char *))dlsym(
        (void *)-1, "AServiceManager_getService");
  return real_get_service ? real_get_service(instance) : 0;
}

void *AServiceManager_checkService(const char *instance) {
  if (!real_check_service)
    real_check_service = (void *(*)(const char *))dlsym(
        (void *)-1, "AServiceManager_checkService");
  return real_check_service ? real_check_service(instance) : 0;
}

void *AServiceManager_waitForService(const char *instance) {
  if (!real_wait_service)
    real_wait_service = (void *(*)(const char *))dlsym(
        (void *)-1, "AServiceManager_waitForService");
  return real_wait_service ? real_wait_service(instance) : 0;
}

// bionic's crt is not in the vendor chroot; __libc_init does its job. It
// dereferences the structors array without a null check, so pass a zeroed one.
struct structors_array {
  void (**preinit_array)(void);
  size_t preinit_array_size;
  void (**init_array)(void);
  size_t init_array_size;
  void (**fini_array)(void);
  size_t fini_array_size;
};
struct structors_array structors;

#ifndef EDGETPU_RUN_HOST_TEST
__attribute__((naked)) void _start(void) {
  __asm__ volatile(
      "mov x0, sp\n"
      "mov x1, xzr\n"
      "adrp x2, main\n"
      "add x2, x2, :lo12:main\n"
      "adrp x3, structors\n"
      "add x3, x3, :lo12:structors\n"
      "bl __libc_init\n");
}
#endif

static void put(const char *s) {
  size_t n = 0;
  while (s[n]) n++;
  write(1, s, n);
}

static void putc(char c) {
  write(1, &c, 1);
}

static void puthex(unsigned long v) {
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

static void putdec(long v) {
  char b[24];
  int i = 23, neg = v < 0;
  unsigned long u = neg ? (unsigned long)-v : (unsigned long)v;
  b[i--] = 0;
  do {
    b[i--] = '0' + u % 10;
    u /= 10;
  } while (u);
  if (neg) b[i--] = '-';
  put(&b[i + 1]);
}

static void status(const char *what, long st) {
  put(what);
  put(": ");
  putdec(st);
  put("\n");
}

static int streq(const char *a, const char *b) {
  while (*a && *a == *b) a++, b++;
  return *a == *b;
}

// The stock runtime opens /dev/edgetpu but, without Android's vendor service,
// does not take the driver wakelock. The driver then skips the VII attach and
// the KCI group join at finalize, and the runtime waits forever for a VII
// response. Interpose open() and take the wakelock on the runtime's own fd.
// bionic's ioctl syscall is 29; EDGETPU_ACQUIRE_WAKE_LOCK is _IO(0xED, 26).
static int (*real_open)(const char *, int, ...);

// The fd the stock HAL opened inside this process, so a watchdog thread can
// map the group the HAL created and dump its queues while the HAL is blocked.
static volatile int tpu_fd = -1;
static unsigned long g_scratch_iova;
static void *g_scratch;
static unsigned char *g_setup;
static size_t g_setup_len;
static int g_setup_fd;
static void *g_setup_user;
static int g_setup_patched;
static unsigned long g_dummy_iova;
static unsigned long g_hal_lowphys;

int open(const char *path, int flags, ...) {
  __builtin_va_list ap;
  int mode = 0;
  int fd;

  if (!real_open) real_open = dlsym((void *)-1, "open");
  if (flags & 0100) {
    __builtin_va_start(ap, flags);
    mode = __builtin_va_arg(ap, int);
    __builtin_va_end(ap);
  }
  fd = real_open(path, flags, mode);
  if (fd >= 0 && streq(path, "/dev/edgetpu")) {
    long r = 0;

    tpu_fd = fd;
    /* TPU_NO_CLIENT_WAKELOCK: leave the wakelock count to the runtime. The
       extra reference kept the count above zero when util released its
       wakelock on idle, so the firmware context never closed and util's
       re-sent setup was refused ("Setup is already done", error 9; D3). With
       tpu-hold keeping the power, util's release/acquire then only closes
       and reopens the context. */
    if (!getenv("TPU_NO_CLIENT_WAKELOCK")) r = syscall(29, fd, 0xed1a, 0);
    put("runtime wakelock on fd ");
    putdec(fd);
    put(": ");
    putdec(r);
    put("\n");
    /* The 16 MiB scratch is mapped later, on the first MAP_DMABUF: the
       master fd has no group in open(), and MAP_BUFFER then returns -1. */
  }
  return fd;
}

// The runtime may map the VII queues or mailbox registers. Log every mmap so a
// stall shows whether the runtime got as far as userspace queue access.
struct maprec {
  int fd;
  void *addr;
  size_t len;
};
static struct maprec maps[64];
static int nmaps;

struct iovec_l {
  void *base;
  unsigned long len;
};
extern long process_vm_readv(int pid, const struct iovec_l *local,
                             unsigned long liovcnt, const struct iovec_l *remote,
                             unsigned long riovcnt, unsigned long flags);
extern int getpid(void);

// Dump the head of every buffer the runtime mapped. process_vm_readv fails on a
// mapping that is gone instead of taking a SIGSEGV, so this is safe to run after
// a failed create.
static void dump_maps(void) {
  int i, j;

  for (i = 0; i < nmaps; i++) {
    unsigned char buf[64];
    struct iovec_l local = {buf, 64};
    struct iovec_l remote = {maps[i].addr, 64};
    long n = process_vm_readv(getpid(), &local, 1, &remote, 1, 0);

    put("map fd ");
    putdec(maps[i].fd);
    put(" at ");
    puthex((unsigned long)maps[i].addr);
    if (n != 64) {
      put(" unreadable\n");
      continue;
    }
    put(" bytes");
    for (j = 0; j < 64; j += 4)
      puthex(*(unsigned *)(buf + j));
    put("\n");
  }
}

static void *(*real_mmap)(void *, size_t, int, int, int, long);

void *mmap(void *addr, size_t len, int prot, int flags, int fd, long off) {
  void *r;

  if (!real_mmap) real_mmap = dlsym((void *)-1, "mmap");
  r = real_mmap ? real_mmap(addr, len, prot, flags, fd, off)
                : (void *)syscall(222, addr, len, prot, flags, fd, off);
  if (!g_quiet || (long)r == -1) {
    put("mmap fd ");
    putdec(fd);
    put(" len ");
    puthex(len);
    put(" off ");
    puthex((unsigned long)off);
    put(" -> ");
    puthex((unsigned long)r);
    put("\n");
  }
  if (fd > 0 && fd != 3 && len == 0x1000 && r && (long)r != -1) {
    g_setup_fd = fd;
    g_setup_user = r;
  }
  if (fd >= 0 && len >= 64 && r && (long)r != -1 && nmaps < 64) {
    maps[nmaps].fd = fd;
    maps[nmaps].addr = r;
    maps[nmaps].len = len;
    nmaps++;
  }
  return r;
}

// Put @n bytes on the driver's low physical page (the same debugfs mechanism
// tpu-vii's VII_PHYS uses): the firmware parses a VII payload at a physical
// address, while the HAL's own 4 KiB dmabuf is only mapped at an iova
// (0xfffff000), which the firmware reads as zeroes ("type 0", U614). The page
// is allocated when the HAL maps its payload; the HAL stores that address in
// its element, and the sync re-allocates the page with the final contents.
static int low_alloc(const void *buf, unsigned long n, unsigned long *phys) {
  char b[32], digits[24];
  unsigned long v = 0, left = n;
  long w, r;
  int fd, i, nd = 0;

  fd = open("/sys/kernel/debug/edgetpu/janeiro/kci_payload", 1);
  if (fd < 0) return -1;
  w = syscall(64, fd, buf, n);
  syscall(57, fd);
  if (w != (long)n) return -2;
  do {
    digits[nd++] = (char)('0' + left % 10);
    left /= 10;
  } while (left);
  for (i = 0; i < nd; i++) b[i] = digits[nd - 1 - i];
  b[nd] = '\n';
  fd = open("/sys/kernel/debug/edgetpu/janeiro/kci_lowmem", 1);
  if (fd < 0) return -3;
  w = syscall(64, fd, b, nd + 1);
  syscall(57, fd);
  if (w != nd + 1) return -4;
  fd = open("/sys/kernel/debug/edgetpu/janeiro/kci_lowmem", 0);
  if (fd < 0) return -5;
  r = syscall(63, fd, b, sizeof(b) - 1);
  syscall(57, fd);
  if (r <= 0) return -6;
  for (i = 0; i < r; i++) {
    int c = b[i], d;
    if (c >= '0' && c <= '9') d = c - '0';
    else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
    else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
    else break;
    v = (v << 4) | (unsigned long)d;
  }
  if (!v) return -7;
  *phys = v;
  return 0;
}

static const void *g_graph_bytes;
static unsigned long g_graph_bytes_len;
static unsigned long g_graph_phys;
static unsigned long g_graph_iova;
static int g_capture_only;
/* TPU_IOVA_ONLY: pass every ioctl through unchanged. The physical-address
   substitutions below predate the kernel that programs the TPU's PASID
   contexts (2026-12-02); this mode tests the stock HAL's own IOVAs. */
static int g_iova_only;

// Log every runtime ioctl and its result, so a stall names the operation.
static int (*real_ioctl)(int, unsigned long, ...);

int ioctl(int fd, unsigned long req, ...) {
  __builtin_va_list ap;
  void *arg;
  long r;
  int graph_unmap = 0;

  if (!real_ioctl) real_ioctl = dlsym((void *)-1, "ioctl");
  __builtin_va_start(ap, req);
  arg = __builtin_va_arg(ap, void *);
  __builtin_va_end(ap);
  if (g_iova_only) {
    r = real_ioctl ? real_ioctl(fd, req, arg) : syscall(29, fd, req, arg);
    goto logged;
  }
  /* The HAL's setup payload names its own 1 MiB scratch at 0xfff00000, which
     the publisher cannot use. Point it at the 16 MiB scratch mapped above. */
  /* The HAL maps its 1 MiB scratch first at 0xfff00000. Map ours just before
     that, while the group exists: the downward allocator then puts 16 MiB at
     0xfe000000 and the HAL's 1 MiB at 0xfff00000. */
  /* The HAL allocates its setup scratch as 1 MiB. Make that allocation 16 MiB
     so the HAL builds the setup with the known-good scratch size itself. */
  if (req == 0xc0184800 && arg) {
    unsigned long *m = arg;
    if (m[0] == 0x100000) {
      m[0] = 0x1000000;
      put("alloc 1m -> 16m\n");
    }
  }
  if (req == 0xc028ed11 && !g_scratch) {
    unsigned long *m = arg;
    /* m[2] is the device-address OUT field (0 before the ioctl, 0xfff00000
       after); test the size of the HAL's first 1 MiB dmabuf instead. */
    if (m && (m[1] == 0x100000 || m[1] == 0x1000000)) {
      /* The HAL's dmabuf is now 16 MiB; map the whole thing. */
      m[1] = 0x1000000;
      /* The driver aligns 16 MiB down from the top, so the HAL's own map
         would take 0xff000000 and wrap. A dummy 16 MiB takes that slot
         first; the HAL's map then lands at 0xfe000000. Unmap the dummy
         after the HAL's ioctl so it cannot take 0xff000000 back. */
      void *dummy_page = (void *)syscall(222, 0, 16U << 20, 3, 0x22, -1, 0);
      if ((long)dummy_page > 0) {
        unsigned long dmap[5] = {(unsigned long)dummy_page, 16U << 20, 0, 0, 0};
        long dr = real_ioctl ? real_ioctl(fd, 0xc020ed00, dmap)
                             : syscall(29, fd, 0xc020ed00, dmap);
        put("scratch dummy map ");
        putdec(dr);
        put(" iova ");
        puthex(dmap[2]);
        put("\n");
        if (dr == 0 && dmap[2]) {
          g_scratch = dummy_page;
          g_dummy_iova = dmap[2];
        }
      }
    }
  }
  if (req == 0x40086200 && fd == g_setup_fd && g_setup_user &&
      g_scratch_iova && !g_setup_patched) {
    /* The HAL syncs its filled setup payload here (before the mmaps and the
       doorbell). Patch the same mapping the HAL filled; the HAL's real sync
       then flushes it. */
    unsigned long *u = g_setup_user;
    put("setup payload pre-read base ");
    puthex(u[7]);
    put(" size ");
    puthex(u[8]);
    put(" sentinel ");
    puthex(u[15]);
    put("\n");
    unsigned long sync[1] = {4};
    syscall(29, fd, 0x40086200, sync);
    u[7] = SETUP_SCRATCH_IOVA ? SETUP_SCRATCH_IOVA : g_scratch_iova;
    u[8] = SETUP_SCRATCH_SIZE;
    u[15] = 0xdeadbeefUL;
    sync[0] = 5;
    syscall(29, fd, 0x40086200, sync);
    put("setup payload readback base ");
    puthex(u[7]);
    put(" size ");
    puthex(u[8]);
    put(" sentinel ");
    puthex(u[15]);
    put("\n");
    {
      unsigned long phys = 0;
      int tries;

      /* The page was allocated when the HAL mapped its payload; writing the
         final payload frees and re-allocates it, and the allocator normally
         hands the same page back. */
      for (tries = 0; tries < 8; tries++) {
        if (low_alloc((unsigned char *)u, 0x80, &phys) != 0) break;
        if (!g_hal_lowphys || phys == g_hal_lowphys) break;
      }
      put("low page phys ");
      puthex(phys);
      put(" want ");
      puthex(g_hal_lowphys);
      put("\n");
      if (!g_hal_lowphys) g_hal_lowphys = phys;
    }
    g_setup_patched = 1;
  }
  if ((req == 0x4020ed04 || req == 0x4028ed12) && arg && g_graph_phys) {
    unsigned long *um = arg;
    if (um[2] == g_graph_phys) {
      /* The HAL must see success when it releases the substituted address;
         the driver can only unmap the original IOVA. DMA-buf cleanup uses
         EDGETPU_UNMAP_DMABUF (0x4028ed12), not UNMAP_BUFFER (0x4020ed04). */
      um[2] = g_graph_iova;
      graph_unmap = 1;
      put("graph payload unmap restored iova\n");
    }
  }
  r = real_ioctl ? real_ioctl(fd, req, arg) : syscall(29, fd, req, arg);
  if ((req == 0x4020ed04 || req == 0x4028ed12) && r == 0 && graph_unmap) {
    g_graph_phys = 0;
    g_graph_iova = 0;
  }
  if (req == 0xc028ed11 && g_scratch) {
    unsigned long *m = arg;
    unsigned long um[5] = {0, 0, g_dummy_iova, 0, 0};
    long ur = real_ioctl ? real_ioctl(fd, 0x4020ed04, um)
                         : syscall(29, fd, 0x4020ed04, um);
    put("scratch dummy unmap ");
    putdec(ur);
    put("\n");
    if (m && m[2]) g_scratch_iova = m[2];
    g_scratch = 0;
  }
  if (req == 0xc028ed11 && r == 0 && arg && g_graph_bytes &&
      !g_capture_only) {
    unsigned long *m = arg;
    /* RegisterGraph's DIVE points inside this buffer (DWS0 is at +0x1d40
       for the mini DGC0). The firmware reads it through a low physical
       address, not the ordinary high-IOVA mapping. The dmabuf allocation
       is page-rounded even when the graph file is not. */
    if (m[1] == ((g_graph_bytes_len + 0xfff) & ~0xfffUL)) {
      unsigned long phys = 0;
      if (low_alloc(g_graph_bytes, g_graph_bytes_len, &phys) == 0) {
        g_graph_iova = m[2];
        g_graph_phys = phys;
        m[2] = phys;
        put("graph payload addr phys ");
        puthex(phys);
        put("\n");
      } else {
        put("graph payload low page failed\n");
      }
    }
  }
  if (req == 0xc028ed11 && r == 0 && arg && !g_hal_lowphys) {
    unsigned long *m = arg;
    /* The HAL's 4 KiB setup payload: give it a firmware-readable physical
       address instead of the driver's iova. The HAL stores this value in its
       VII element. */
    if (m[1] == 0x1000) {
      static unsigned char zero[0x80];
      unsigned long phys = 0;
      if (low_alloc(zero, sizeof(zero), &phys) == 0) {
        g_hal_lowphys = phys;
        m[2] = phys;
        put("setup payload addr phys ");
        puthex(phys);
        put("\n");
      } else {
        put("setup payload low page failed\n");
      }
    }
  }
logged:
  if (g_quiet && r >= 0) return (int)r;
  put("ioctl fd ");
  putdec(fd);
  put(" req ");
  puthex(req);
  put(" -> ");
  putdec(r);
  // EDGETPU_SET_EVENTFD carries { u32 event_id; s32 fd; }.
  if (req == 0x4008ed05 && arg) {
    put(" event_id ");
    putdec(((int *)arg)[0]);
    put(" efd ");
    putdec(((int *)arg)[1]);
  }
  // EDGETPU_CREATE_GROUP carries struct edgetpu_mailbox_attr: the queue sizes
  // in KiB and the size of one command and response element in bytes. The
  // firmware reads the command queue in elements, so a wrong element size makes
  // it read a different command than the runtime wrote.
  if (req == 0x4014ed06 && arg) {
    unsigned *a = arg;

    put(" attr cmdq_kb ");
    putdec((int)a[0]);
    put(" rspq_kb ");
    putdec((int)a[1]);
    put(" cmd ");
    putdec((int)a[2]);
    put(" rsp ");
    putdec((int)a[3]);
    put(" flags ");
    puthex(a[4]);
  }
  // EDGETPU_MAP_BUFFER carries { host_address, size, device_address, flags,
  // die_index }.
  // EDGETPU_MAP_DMABUF: the same shape as MAP_BUFFER, with a dma-buf fd.
  if (req == 0xc028ed11 && arg && r == 0) {
    unsigned long *m = arg;
    int k;

    put(" dmabuf");
    for (k = 0; k < 5; k++) {
      put(" ");
      puthex(m[k]);
    }
  }
  if (req == 0xc020ed00 && arg) {
    unsigned long *m = arg;

    put(" host ");
    puthex(m[0]);
    put(" size ");
    puthex(m[1]);
    put(" dev ");
    puthex(m[2]);
    put(" flags ");
    puthex(m[3] & 0xffffffff);
  }
  put("\n");
  return (int)r;
}

// "raw": create and finalize a group ourselves, mmap the queues and the
// command-queue CSRs, then write candidate VII setup elements and ring the
// tail. The firmware reads a u16 at +8 and a u8 at +10 of the 48-byte element;
// the stock runtime writes a per-command type at +10 and leaves +8 zero, so the
// candidates vary +8 and keep +10 at the runtime's setup value (11). One boot
// per run: the group is left finalized and the module must be reloaded by a
// reboot.
static void raw_mode(void) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *csr;
  unsigned char *cq;
  unsigned char *rq;
  int fd;
  int efd;
  int i;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("raw: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  // The stock runtime holds the driver wakelock from open to close; without
  // it the driver skips the VII attach at finalize. EDGETPU_ACQUIRE_WAKE_LOCK
  // is _IO(0xED, 26).
  r = syscall(29, fd, 0xed1a, 0);
  put("raw: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0); /* eventfd(0, 0) */
  ev[1] = efd;
  r = ioctl(fd, 0x4008ed05, ev);
  put("raw: eventfd ");
  putdec(efd);
  put(" -> ");
  putdec(r);
  put("\n");
  r = ioctl(fd, 0x4014ed06, attr);
  put("raw: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("raw: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  put("raw: csr ");
  puthex((unsigned long)csr);
  put(" cq ");
  puthex((unsigned long)cq);
  put(" rq ");
  puthex((unsigned long)rq);
  put("\n");
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0)
    return;

  for (i = 0; i < 16; i++) {
    unsigned char *e = cq + i * 48;
    int k;
    int t;

    for (k = 0; k < 48; k++)
      e[k] = 0;
    *(unsigned long *)(e + 0) = (unsigned long)(i + 1);
    *(unsigned short *)(e + 8) = (unsigned short)i;
    e[10] = 11;
    *(unsigned long *)(e + 16) = 0xffeff000UL;
    *(unsigned long *)(e + 24) = 0x80;
    *(volatile unsigned *)(csr + 12) = (unsigned)(i + 1);
    *(volatile unsigned *)(csr + 0) = 1;
    for (t = 0; t < 400000; t++)
      __asm__ __volatile__("");
    put("raw: type8=");
    putdec(i);
    put(" rsp");
    for (t = 0; t < 24; t += 4) {
      put(" ");
      puthex(*(unsigned *)(rq + i * 24 + t));
    }
    put(" csr");
    for (t = 0; t < 16; t += 4) {
      put(" ");
      puthex(*(volatile unsigned *)(csr + t));
    }
    put("\n");
  }
}

static unsigned long argdec(const char *s) {
  unsigned long v = 0;

  while (*s >= '0' && *s <= '9')
    v = v * 10 + (unsigned long)(*s++ - '0');
  return v;
}

// "hold": take the driver wakelock and keep it. While it runs, later clients
// create and finalize groups without a hardware power cycle, so one boot can
// run several experiments; the TPU powers down (and stays wedged) when the
// holder exits.
static void hold_mode(void) {
  int fd = open("/dev/edgetpu", 2);

  put("hold: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  for (;;) {
    struct {
      long sec;
      long nsec;
    } ts = {3600, 0};

    syscall(101, &ts, 0); /* nanosleep */
  }
}

// "probe": create and finalize a group and submit one element whose every
// plausible type field carries a distinct marker. The firmware's own log line
// ("... received a command of type N") then names the value it read, which
// identifies the field: 17 = u16 +4, 34 = u16 +6, 51 = u16 +8, 85 = u8 +11,
// 102 = u16 +12, 119 = u16 +14, 21828 = u16 +10. Byte +10 is the command's
// priority (the firmware rejected 68 there, "Invalid priority"), so it holds
// the runtime's valid 11 instead of a marker.
static void probe_mode(void) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *csr, *cq, *rq, *e;
  int fd, efd, i;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("probe: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("probe: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("probe: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("probe: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0)
    return;
  e = cq;
  for (i = 0; i < 48; i++)
    e[i] = 0;
  *(unsigned long *)(e + 0) = 1;
  *(unsigned short *)(e + 4) = 0x0011;
  *(unsigned short *)(e + 6) = 0x0022;
  *(unsigned short *)(e + 8) = 0x0033;
  e[10] = 0x0b;
  e[11] = 0x55;
  *(unsigned short *)(e + 12) = 0x0066;
  *(unsigned short *)(e + 14) = 0x0077;
  *(unsigned long *)(e + 16) = 0xffeff000UL;
  *(unsigned long *)(e + 24) = 0x80;
  put("probe: element");
  for (i = 0; i < 48; i += 4) {
    put(" ");
    puthex(*(unsigned *)(e + i));
  }
  put("\n");
  *(volatile unsigned *)(csr + 12) = 1;
  *(volatile unsigned *)(csr + 0) = 1;
  for (i = 0; i < 400000; i++)
    __asm__ __volatile__("");
  put("probe: rsp");
  for (i = 0; i < 24; i += 4) {
    put(" ");
    puthex(*(unsigned *)(rq + i));
  }
  put("\n");
}

// "setup OFFSET WIDTH VALUE": one group, one element with VALUE stored at
// OFFSET as 1, 2 or 4 bytes, the runtime's setup payload arguments, and the
// response printed as bytes.
static void setup_mode(const char *off_s, const char *w_s, const char *val_s) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *csr, *cq, *rq, *e;
  int off = (int)argdec(off_s);
  int w = (int)argdec(w_s);
  unsigned long val = argdec(val_s);
  int fd, efd, i;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("setup: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("setup: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("setup: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("setup: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0)
    return;
  e = cq;
  for (i = 0; i < 48; i++)
    e[i] = 0;
  *(unsigned long *)(e + 0) = 1;
  if (w == 1)
    e[off] = (unsigned char)val;
  else if (w == 2)
    *(unsigned short *)(e + off) = (unsigned short)val;
  else
    *(unsigned *)(e + off) = (unsigned)val;
  *(unsigned long *)(e + 16) = 0xffeff000UL;
  *(unsigned long *)(e + 24) = 0x80;
  *(volatile unsigned *)(csr + 12) = 1;
  *(volatile unsigned *)(csr + 0) = 1;
  for (i = 0; i < 400000; i++)
    __asm__ __volatile__("");
  put("setup: rsp");
  for (i = 0; i < 24; i += 4) {
    put(" ");
    puthex(*(unsigned *)(rq + i));
  }
  put("\n");
}

// "payload": the element's DMA descriptor must point at memory the firmware can
// read. Userspace cannot read the queue's IOVA from the context CSRs (kernel
// only), but the driver prints it at group finalize, so parse /dev/kmsg for the
// newest "cmdq iova=0x...". The payload lives inside the command queue itself,
// at element 0 + 0x1000, so no dma-buf is needed.
static int kmsg_tail(void) {
  int fd = open("/dev/kmsg", 0x800);

  if (fd >= 0)
    lseek(fd, 0, 2);
  return fd;
}

static unsigned long read_cmdq_iova(int fd) {
  static char buf[8192];
  unsigned long best = 0;
  int i;

  for (i = 0; i < 400 && !best; i++) {
    long n = read(fd, buf, sizeof(buf) - 1);
    long k;

    if (n > 0) {
      buf[n] = 0;
      for (k = 0; k + 12 < n; k++) {
        if (buf[k] == 'c' && buf[k + 1] == 'm' && buf[k + 2] == 'd' &&
            buf[k + 3] == 'q' && buf[k + 4] == ' ' && buf[k + 5] == 'i' &&
            buf[k + 6] == 'o' && buf[k + 7] == 'v' && buf[k + 8] == 'a' &&
            buf[k + 9] == '=' && buf[k + 10] == '0' && buf[k + 11] == 'x') {
          unsigned long v = 0;
          long m;

          for (m = k + 12; m < n; m++) {
            char c = buf[m];
            int d;

            if (c >= '0' && c <= '9')
              d = c - '0';
            else if (c >= 'a' && c <= 'f')
              d = c - 'a' + 10;
            else
              break;
            v = (v << 4) | (unsigned)d;
          }
          best = v;
        }
      }
    } else {
      struct {
        long sec;
        long nsec;
      } ts = {0, 10000000};

      syscall(101, &ts, 0);
    }
  }
  return best;
}

static void payload_mode(unsigned code, unsigned p0) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *csr, *cq, *rq, *e, *pl;
  unsigned long iova;
  int fd, efd, i, kfd;
  long r;

  kfd = kmsg_tail();
  fd = open("/dev/edgetpu", 2);
  put("payload: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("payload: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("payload: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("payload: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  iova = read_cmdq_iova(kfd);
  if (kfd >= 0)
    close(kfd);
  put("payload: cmdq iova ");
  puthex(iova);
  put("\n");
  if (!iova)
    return;
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0)
    return;
  pl = cq + 0x1000;
  for (i = 0; i < 0x80; i++)
    pl[i] = 0;
  if (p0)
    *(unsigned *)(pl + 0) = p0;
  e = cq;
  for (i = 0; i < 48; i++)
    e[i] = 0;
  *(unsigned long *)(e + 0) = 1;
  *(unsigned short *)(e + 8) = (unsigned short)code;
  e[10] = 0x0b;
  *(unsigned long *)(e + 16) = iova + 0x1000;
  *(unsigned long *)(e + 24) = 0x80;
  put("payload: element");
  for (i = 0; i < 48; i += 4) {
    put(" ");
    puthex(*(unsigned *)(e + i));
  }
  put("\n");
  *(volatile unsigned *)(csr + 12) = 1;
  *(volatile unsigned *)(csr + 0) = 1;
  for (i = 0; i < 400000; i++)
    __asm__ __volatile__("");
  put("payload: rsp");
  for (i = 0; i < 24; i += 4) {
    put(" ");
    puthex(*(unsigned *)(rq + i));
  }
  put("\n");
}

static unsigned envu(const char *name, unsigned dflt) {
  const char *s = getenv(name);
  char *end;
  unsigned long v;

  if (!s || !*s) return dflt;
  v = strtoul(s, &end, 0);
  return end == s ? dflt : (unsigned)v;
}

// "mapped": the firmware only accepts a DMA descriptor whose address it can
// reach, and the command queue is not in that set ("Buffer cannot be reached by
// firmware"). EDGETPU_MAP_BUFFER pins a user page and returns the device
// address, so use that for the payload instead.
static void mapped_mode(unsigned code, unsigned p0, const char *file,
                        unsigned type12, unsigned repeat) {
  unsigned plen = 0x80;
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *page, *csr, *cq, *rq, *e;
  unsigned long map[4];
  int fd, efd, i;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("mapped: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("mapped: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("mapped: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("mapped: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0) {
    put("mapped: page mmap failed\n");
    return;
  }
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (p0)
    *(unsigned *)(page + 0) = p0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        put("mapped: payload ");
        putdec(plen);
        put(" bytes\n");
      }
      syscall(57, ffd);
    }
  }
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("mapped: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0)
    return;
  e = cq;
  for (i = 0; i < 48; i++)
    e[i] = 0;
  *(unsigned long *)(e + 0) = 1;
  *(unsigned short *)(e + 8) = (unsigned short)code;
  /* T10 sweeps the u8 the firmware reads as the command type. Every mode
   * used to pin it to 11 (the HAL's value); the DBA HAL's own setup command
   * carries union type 5, and this field was never varied. */
  e[10] = (unsigned char)envu("T10", 0x0b);
  *(unsigned *)(e + 12) = type12;
  *(unsigned long *)(e + 16) = map[2];
  *(unsigned long *)(e + 24) = plen;
  *(unsigned *)(e + 28) = envu("E28", 0);
  *(unsigned *)(e + 36) = envu("E36", 0);
  *(unsigned *)(e + 44) = envu("E44", 0);
  put("mapped: element");
  for (i = 0; i < 48; i += 4) {
    put(" ");
    puthex(*(unsigned *)(e + i));
  }
  put("\n");
  *(volatile unsigned *)(csr + 12) = 1;
  *(volatile unsigned *)(csr + 0) = 1;
  for (i = 0; i < 400000; i++)
    __asm__ __volatile__("");
  put("mapped: rsp");
  for (i = 0; i < 24; i += 4) {
    put(" ");
    puthex(*(unsigned *)(rq + i));
  }
  put("\n");
  if (type12) {
    unsigned char *e2 = cq + 48;

    for (i = 0; i < 48; i++)
      e2[i] = 0;
    *(unsigned long *)(e2 + 0) = 2;
    *(unsigned short *)(e2 + 8) = (unsigned short)code;
    e2[10] = (unsigned char)envu("T10", 0x0b);
    *(unsigned *)(e2 + 12) = type12;
    *(unsigned long *)(e2 + 16) = map[2];
    *(unsigned long *)(e2 + 24) = plen;
    *(volatile unsigned *)(csr + 12) = 2;
    *(volatile unsigned *)(csr + 0) = 1;
    for (i = 0; i < 400000; i++)
      __asm__ __volatile__("");
    put("mapped: rsp2");
    for (i = 0; i < 24; i += 4) {
      put(" ");
      puthex(*(unsigned *)(rq + 24 + i));
    }
    put("\n");
  }
  /* REPEAT>1 sends the same element again in the same group. The firmware's
     setup is a two-step handshake: the first sync completes it (event 0x16),
     the next sync consumes the global scratch. Stock's SetupFirmware sends
     five, so a single-element run can never see the gate open. */
  if (repeat > (type12 ? 2U : 1U)) {
    unsigned rep;

    for (rep = type12 ? 2 : 1; rep < repeat; rep++) {
      unsigned char *ex = cq + 48 * rep;

      for (i = 0; i < 48; i++)
        ex[i] = 0;
      *(unsigned long *)(ex + 0) = rep + 1;
      *(unsigned short *)(ex + 8) = (unsigned short)code;
      ex[10] = (unsigned char)envu("T10", 0x0b);
      *(unsigned *)(ex + 12) = type12;
      *(unsigned long *)(ex + 16) = map[2];
      *(unsigned long *)(ex + 24) = plen;
      *(volatile unsigned *)(csr + 12) = rep + 1;
      *(volatile unsigned *)(csr + 0) = 1;
      for (i = 0; i < 400000; i++)
        __asm__ __volatile__("");
      put("mapped: rsp");
      putdec(rep + 1);
      for (i = 0; i < 24; i += 4) {
        put(" ");
        puthex(*(unsigned *)(rq + 24 * rep + i));
      }
      put("\n");
    }
  }
}

// "seq": submit one element per payload file, all in one group and one
// power-up, and stay alive long enough for the driver's payload dump to read
// them. The setup path's alternatives (the HAL's own command, the corrected
// scratch vector, a type probe) then cost one boot, not one boot each.
// Elements are numbered from 1 in command-queue order; SEQ_CODE is the u16 at
// +8 (default 1), SEQ_T10 the u8 at +10 (default 0x0b), TYPE12 the u32 at +12
// (default 0), SEQ_HOLD the seconds to stay alive afterwards (default 3).
static void seq_mode(int argc, char **argv) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  unsigned code = envu("SEQ_CODE", 1);
  unsigned t10 = envu("SEQ_T10", 0x0b);
  unsigned type12 = envu("TYPE12", 0);
  unsigned hold = envu("SEQ_HOLD", 3);
  int ev[2] = {0, -1};
  unsigned char *csr, *cq, *rq, *page, *e;
  unsigned long devs[64];
  unsigned lens[64];
  int n = 0, fd, efd, i, k;
  long r;

  if (argc < 3) {
    put("seq: no payload files\n");
    return;
  }
  if (argc - 2 > 64) {
    put("seq: at most 64 payloads\n");
    return;
  }
  fd = open("/dev/edgetpu", 2);
  put("seq: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("seq: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("seq: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("seq: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;

  for (k = 0; k < argc - 2; k++) {
    unsigned long map[4];
    long fsz;
    int ffd;

    page = mmap(0, 0x1000, 3, 0x22, -1, 0);
    if ((long)page < 0) {
      put("seq: page mmap failed\n");
      return;
    }
    for (i = 0; i < 0x1000; i++)
      page[i] = 0;
    ffd = (int)syscall(56, -100, argv[2 + k], 0, 0);
    if (ffd < 0) {
      put("seq: cannot open ");
      put(argv[2 + k]);
      put("\n");
      return;
    }
    fsz = syscall(62, ffd, 0, 2);
    syscall(62, ffd, 0, 0);
    if (fsz <= 0 || fsz > 0x1000 || syscall(63, ffd, page, fsz) != fsz) {
      put("seq: cannot read ");
      put(argv[2 + k]);
      put("\n");
      return;
    }
    syscall(57, ffd);
    map[0] = (unsigned long)page;
    map[1] = 0x1000;
    map[2] = 0;
    map[3] = 0;
    r = ioctl(fd, 0xc020ed00, map);
    put("seq: ");
    put(argv[2 + k]);
    put(" ");
    putdec(fsz);
    put(" map_buffer -> ");
    putdec(r);
    put(" dev ");
    puthex(map[2]);
    put("\n");
    if (r || !map[2])
      return;
    devs[n] = map[2];
    lens[n] = (unsigned)fsz;
    n++;
  }

  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0) {
    put("seq: queue mmap failed\n");
    return;
  }
  for (k = 0; k < n; k++) {
    e = cq + 48 * k;
    for (i = 0; i < 48; i++)
      e[i] = 0;
    *(unsigned long *)(e + 0) = (unsigned long)(k + 1);
    *(unsigned short *)(e + 8) = (unsigned short)code;
    e[10] = (unsigned char)t10;
    *(unsigned *)(e + 12) = type12;
    *(unsigned long *)(e + 16) = devs[k];
    *(unsigned long *)(e + 24) = lens[k];
    put("seq: element");
    for (i = 0; i < 48; i += 4) {
      put(" ");
      puthex(*(unsigned *)(e + i));
    }
    put("\n");
    *(volatile unsigned *)(csr + 12) = k + 1;
    *(volatile unsigned *)(csr + 0) = 1;
    for (i = 0; i < 400000; i++)
      __asm__ __volatile__("");
    put("seq: rsp ");
    putdec(k + 1);
    for (i = 0; i < 24; i += 4) {
      put(" ");
      puthex(*(unsigned *)(rq + 24 * k + i));
    }
    put("\n");
  }
  /* Keep the group (and its host mappings) alive: the driver's payload dump
     runs on a workqueue and cannot read the mappings after the close. */
  if (hold)
    usleep(hold * 1000000);
}

static void scratch_mode(unsigned code, unsigned flags) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *page, *csr, *cq, *rq, *e;
  unsigned long map[4];
  int fd, efd, i;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("mapped: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("mapped: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("mapped: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("mapped: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0) {
    put("mapped: page mmap failed\n");
    return;
  }
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("mapped: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  /* the setup payload: one global scratch { addr, size } */
  *(unsigned long *)(page + 0) = map[2];
  *(unsigned long *)(page + 8) = 0x1000;
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)csr < 0 || (long)cq < 0 || (long)rq < 0)
    return;
  e = cq;
  for (i = 0; i < 48; i++)
    e[i] = 0;
  *(unsigned long *)(e + 0) = 1;
  *(unsigned short *)(e + 8) = (unsigned short)code;
  e[10] = (unsigned char)envu("T10", 0x0b);
  *(unsigned long *)(e + 16) = map[2];
  *(unsigned long *)(e + 24) = 16;
  *(unsigned long *)(e + 28) = flags;
  put("mapped: element");
  for (i = 0; i < 48; i += 4) {
    put(" ");
    puthex(*(unsigned *)(e + i));
  }
  put("\n");
  *(volatile unsigned *)(csr + 12) = 1;
  *(volatile unsigned *)(csr + 0) = 1;
  for (i = 0; i < 400000; i++)
    __asm__ __volatile__("");
  put("mapped: rsp");
  for (i = 0; i < 24; i += 4) {
    put(" ");
    puthex(*(unsigned *)(rq + i));
  }
  put("\n");
}

// "fbsweep FILE": locate the Command flatbuffer's type field and the setup
// type value in one group. The captured runtime payload (FILE, the sync
// command the firmware rejects with "Setup is not done yet ... type 0") is
// pinned with EDGETPU_MAP_BUFFER and submitted element by element: first
// unmutated (the baseline response), then with one byte at a time replaced by
// the marker 0x5a, then with candidate type values 1..64 at every position
// whose marker changed the response's error word. The firmware's own log
// ("... received a command of type N") in dmesg names the type field once the
// run is over; the response words here name it during the run. Sequential
// submit/drain: poll the cmd-queue head CSR (csr+8) and read the response at
// rq + (k % 512) * 24.
static unsigned char *g_csr, *g_cq, *g_rq;
static unsigned char *g_log;
static unsigned g_idx;
static int g_kmsg = -1;

static int haslen(const char *s, int n, const char *kw) {
  int i, k;

  for (i = 0; i < n; i++) {
    for (k = 0; kw[k] && i + k < n && s[i + k] == kw[k]; k++)
      ;
    if (!kw[k])
      return 1;
  }
  return 0;
}

// Scan the firmware log ring for readable messages. The driver's own printer
// is ratelimited, but the ring keeps the entries.
static void fwlog_scan_g(unsigned char *g_log) {
  int i, start, n;
  static const char *kw[] = {"command of type", "Setup", "scratch", "parse",
                             "vii_", "Unknown", "tracker", 0};

  if (!g_log)
    return;
  /* The ring can hold a thousand old gate lines; a scan of all of them can
   * outlast the caller's timeout. FWLOG=0 skips the dump for a response-only
   * run. */
  if (!envu("FWLOG", 1))
    return;
  {
    unsigned t = *(unsigned *)(g_log + 0x40);
    unsigned lim;

    put("fwlog head ");
    puthex(*(unsigned *)(g_log + 0));
    put(" tail ");
    puthex(t);
    put(" dropped ");
    putdec(*(unsigned *)(g_log + 0x44));
    put("\n");
    /* only the region the firmware wrote this boot (single lap) */
    lim = (t & 0xffff);
    if (t & 0x10000)
      lim = 0x10000;
    if (lim < 128) {
      put("fwlog: ring empty this boot\n");
      return;
    }
    if (lim > 0x10000)
      lim = 0x10000;
    for (i = 128; i < (int)lim - 8; i++) {
      if (g_log[i] < 0x20 || g_log[i] >= 0x7f)
        continue;
      start = i;
      while (i < (int)lim && g_log[i] >= 0x20 && g_log[i] < 0x7f)
        i++;
      n = i - start;
      if (n >= 12) {
        int k, hit = 0;
        for (k = 0; kw[k] && !hit; k++)
          hit = haslen((const char *)(g_log + start), n, kw[k]);
        if (hit) {
          put("log@");
          puthex(start);
          put(": ");
          for (k = 0; k < n; k++)
            putc(g_log[start + k]);
          put("\n");
        }
      }
      i--;
    }
  }
}

static int haskw(const char *s) {
  static const char *kw[] = {"command of type", "Setup", "scratch", "parse",
                             "vii_", "tracker", "lockup", 0};
  int i;

  for (i = 0; kw[i]; i++) {
    const char *a = s, *b = kw[i];
    while (*a && *b && *a == *b) {
      a++;
      b++;
    }
    if (!*b)
      return 1;
  }
  return 0;
}

// Consume /dev/kmsg and print only firmware-relevant records, so the ring
// buffer does not overflow mid-run and the per-command log stays in order.
static void kmsg_drain(void) {
  static char buf[8192];
  long n;
  char *p, *nl;

  if (g_kmsg < 0)
    return;
  for (;;) {
    n = syscall(63, g_kmsg, buf, sizeof(buf) - 1);
    if (n <= 0)
      break;
    buf[n] = 0;
    p = buf;
    while (p && *p) {
      nl = p;
      while (*nl && *nl != '\n')
        nl++;
      if (*nl)
        *nl = 0;
      if (haskw(p)) {
        put("fw: ");
        put(p);
        put("\n");
      }
      p = *nl ? nl + 1 : 0;
    }
  }
}

static void submit_elem(const unsigned char *elem) {
  unsigned char *e = g_cq + (g_idx % 512) * 48;
  struct { long s, ns; } ts = {0, 1000000}; /* 1 ms */
  int k, w;

  for (k = 0; k < 48; k++)
    e[k] = elem[k];
  *(volatile unsigned *)(g_csr + 12) = g_idx + 1; /* tail */
  *(volatile unsigned *)(g_csr + 0) = 1;           /* doorbell */
  /* wait for this element's response: the firmware echoes the seq in
     response word 0 at slot (seq-1) % 512 */
  for (w = 0; w < 400; w++) {
    if (*(volatile unsigned *)(g_rq + (g_idx % 512) * 24) == g_idx + 1)
      break;
    syscall(101, &ts, 0); /* nanosleep */
  }
  put("k=");
  putdec(g_idx);
  if (w == 400)
    put(" TIMEOUT");
  put(" rsp");
  for (k = 0; k < 24; k += 4) {
    put(" ");
    puthex(*(unsigned *)(g_rq + (g_idx % 512) * 24 + k));
  }
  put("\n");
  kmsg_drain();
  g_idx++;
}

static void make_elem(unsigned char *e, unsigned code, unsigned prio,
                      unsigned long dma, unsigned long size) {
  int k;

  for (k = 0; k < 48; k++)
    e[k] = 0;
  *(unsigned long *)(e + 0) = g_idx + 1;
  *(unsigned short *)(e + 8) = (unsigned short)code;
  e[10] = (unsigned char)prio;
  *(unsigned long *)(e + 16) = dma;
  *(unsigned *)(e + 24) = (unsigned)size;
  *(unsigned *)(e + 28) = 0;
}

static void fbsweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  unsigned base_err;
  int changed[64];
  int nchanged = 0;
  int fd, efd, i, v;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("fbsweep: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  r = syscall(29, fd, 0xed1a, 0);
  put("fbsweep: wakelock -> ");
  putdec(r);
  put("\n");
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("fbsweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("fbsweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0) {
    put("fbsweep: page mmap failed\n");
    return;
  }
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
        put("fbsweep: payload ");
        putdec(plen);
        put(" bytes:");
        for (i = 0; i < (int)plen; i += 4) {
          put(" ");
          puthex(*(unsigned *)(base + i));
        }
        put("\n");
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("fbsweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);

  /* baseline: the payload exactly as the runtime sent it */
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  make_elem(elem, 0, 11, map[2], plen);
  submit_elem(elem);
  base_err = *(unsigned *)(g_rq + 8);

  /* phase 1: one marker byte at a time */
  for (i = 0; i < (int)plen && i < 64; i++) {
    for (v = 0; v < (int)plen; v++)
      page[v] = base[v];
    page[i] = 0x5a;
    make_elem(elem, 0, 11, map[2], plen);
    submit_elem(elem);
    if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != base_err &&
        nchanged < 64) {
      changed[nchanged++] = i;
      put("fbsweep: byte ");
      putdec(i);
      put(" changes the response\n");
    }
  }

  /* phase 2: candidate type values at every marker-sensitive position */
  for (i = 0; i < nchanged && g_idx < 200; i++) {
    for (v = 1; v <= 64 && g_idx < 200; v++) {
      int p = changed[i];

      for (r = 0; r < (int)plen; r++)
        page[r] = base[r];
      page[p] = (unsigned char)v;
      make_elem(elem, 0, 11, map[2], plen);
      submit_elem(elem);
    }
  }
  put("fbsweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// "elsweep": submit the captured payload with the element command code at +8
// swept 0..79 (the firmware's "command of type %d" is this field), one at a
// time, serialized. The setup type is in there; its response error word should
// differ from 0xf000009.
static void elsweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int fd, efd, i, code;
  long r;

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("elsweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("elsweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  for (code = 0; code <= 199 && g_idx < 240; code++) {
    make_elem(elem, (unsigned)code, 11, map[2], plen);
    submit_elem(elem);
  }
  put("elsweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// "typesweep": craft a Command flatbuffer whose scalar fields f1..f8 (u8) all
// carry a candidate type value v, f0 (u64) a marker, and sweep v = 1..200.
// payload.bin's table only has 3 fields, so its type field is absent (=0);
// this adds the fields. Any v that is the setup type should change the
// response away from 0xf000009 and the ring log line.
static void typesweep_mode(void) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  int fd, efd, v, k;
  long r;

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("typesweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("typesweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("typesweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  for (v = 1; v <= 200 && g_idx < 240; v++) {
    for (k = 0; k < 64; k++)
      page[k] = 0;
    *(unsigned *)(page + 0) = 0x20;            /* root uoffset -> table @0x20 */
    *(unsigned short *)(page + 4) = 22;        /* vtable size */
    *(unsigned short *)(page + 6) = 24;        /* table size */
    *(unsigned short *)(page + 8) = 8;         /* f0 offset (u64) */
    for (k = 1; k <= 8; k++)
      *(unsigned short *)(page + 8 + 2 * k) = 15 + k; /* f1..f8 u8 @+16..+23 */
    *(unsigned *)(page + 0x20) = 0x20 - 0x04;  /* soffset to vtable @0x04 */
    *(unsigned long *)(page + 0x28) = 0x1000 + v; /* f0 */
    for (k = 0; k < 8; k++)
      page[0x30 + k] = (unsigned char)v;      /* f1..f8 */
    make_elem(elem, 0, 11, map[2], 64);
    submit_elem(elem);
    if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != 0xf000009) {
      put("typesweep: v=");
      putdec(v);
      put(" response changed!\n");
    }
  }
  put("typesweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// "e12sweep": submit the captured payload as DMA but sweep the element's u32
// at +12 (never swept before; the HAL's one captured command had +12 =
// 0x35614856). Also submits one element whose DMA iova is unmapped to see
// whether the firmware logs a reachability/parse error instead of the gate.
static void e12sweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int fd, efd, i, v;
  long r;

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("e12sweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("e12sweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("e12sweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  make_elem(elem, 0, 11, map[2], plen);
  submit_elem(elem);
  for (v = 1; v <= 200 && g_idx < 240; v++) {
    make_elem(elem, 0, 11, map[2], plen);
    *(unsigned *)(elem + 12) = (unsigned)v;
    submit_elem(elem);
    {
      /* struct edgetpu_vii_response_element { u64 seq; u16 code; u8 reserved[6];
         u64 retval }: word 2's low 16 bits are the code, its high 16 bits and
         word 3 are padding the firmware does not clear. Compare the code, not
         the whole word, or stale padding reads as a changed response. */
      unsigned *rp = (unsigned *)(g_rq + ((g_idx - 1) % 512) * 24);

      if ((rp[2] & 0xffff) != 0x9) {
        put("e12sweep: v=");
        putdec(v);
        put(" w2=");
        puthex(rp[2]);
        put(" w3=");
        puthex(rp[3]);
        put(" w4=");
        puthex(rp[4]);
        put(" w5=");
        puthex(rp[5]);
        put("\n");
      }
    }
  }
  /* No unmapped-iova probe: U455 showed it is a firmware Data Abort and
     reload, not a parse error. The +12 sweep itself is the experiment. */
  put("e12sweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// "magic FILE": probe the element's u32 at +12. The one captured stock-runtime
// element had +12 = 0x35614856, and every element this project has sent had 0
// there, so this reproduces stock's word and two neighbours. The firmware logs
// "Invalid priority" for +10, so +10 is priority; +12 is the last header field
// whose stock value has never been reproduced. Six elements, one power-up.
static void magic_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int fd, efd, i, k;
  long r;
  static const struct { unsigned code, prio, t12; } probes[] = {
    {0, 11, 0x00000000u}, {0, 11, 0x35614856u}, {0, 11, 0x35614857u},
    {1, 11, 0x35614856u}, {0, 0, 0x35614856u}, {0, 11, 1u},
  };

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("magic: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("magic: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("magic: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  for (k = 0; k < (int)(sizeof(probes) / sizeof(probes[0])); k++) {
    unsigned *rp;

    make_elem(elem, probes[k].code, probes[k].prio, map[2], plen);
    *(unsigned *)(elem + 12) = probes[k].t12;
    submit_elem(elem);
    rp = (unsigned *)(g_rq + ((g_idx - 1) % 512) * 24);
    put("magic: probe ");
    putdec(k);
    put(" code=");
    putdec(probes[k].code);
    put(" prio=");
    putdec(probes[k].prio);
    put(" t12=");
    puthex(probes[k].t12);
    put(" -> code ");
    puthex(rp[2] & 0xffff);
    put(" w3 ");
    puthex(rp[3]);
    put(" retval ");
    puthex(rp[4]);
    put("\n");
  }
  fwlog_scan_g(g_log);
}

// "codesweep FILE": the element's u16 code at +8 is the field the gate names as
// "type %d" (the plan's U76 reading), but every earlier code sweep went through
// env knobs that tpu-exec.py drops (SEQ_CODE/TYPE12) or through a u16 the tool
// never changed. This one sets the field in-process, prints the code before
// each submission and reads the response, so the run's own log lines say which
// code the firmware saw. 0..24 is the runtime's whole command table. One group,
// one power-up; a response whose low 16 bits are not 9 is a hit.
static void codesweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int fd, efd, i, v, hits = 0;
  long r;

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("codesweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("codesweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("codesweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  for (v = 0; v <= 24 && g_idx < 120; v++) {
    unsigned *rp;

    make_elem(elem, (unsigned)v, 11, map[2], plen);
    put("codesweep: code ");
    putdec(v);
    put("\n");
    submit_elem(elem);
    rp = (unsigned *)(g_rq + ((g_idx - 1) % 512) * 24);
    put("codesweep: code ");
    putdec(v);
    put(" rsp w2=");
    puthex(rp[2]);
    put(" w3=");
    puthex(rp[3]);
    put("\n");
    if ((rp[2] & 0xffff) != 0x9)
      hits++;
  }
  put("codesweep: done, submissions ");
  putdec(g_idx);
  put(", hits ");
  putdec(hits);
  put("\n");
  fwlog_scan_g(g_log);
}

// "t10sweep FILE": sweep the element's u8 at +10 from 0 to 255 with one
// payload, in one group and one power-up. The raw-mode capture found the stock
// runtime leaves +8 zero and writes a per-command type at +10, so the code
// stays 0 here and only +10 varies. A response whose low 16 bits are not 9 is
// the signal: print it and stop there, so the log lines that follow belong to
// that one command.
static void t10sweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int fd, efd, i, v, hits = 0;
  long r;

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("t10sweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("t10sweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("t10sweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  for (v = 0; v <= 255 && g_idx < 300; v++) {
    unsigned *rp;

    make_elem(elem, 0, (unsigned)v, map[2], plen);
    submit_elem(elem);
    rp = (unsigned *)(g_rq + ((g_idx - 1) % 512) * 24);
    if ((rp[2] & 0xffff) != 0x9) {
      hits++;
      put("t10sweep: HIT t10=");
      putdec(v);
      put(" w2=");
      puthex(rp[2]);
      put(" w3=");
      puthex(rp[3]);
      put(" w4=");
      puthex(rp[4]);
      put(" w5=");
      puthex(rp[5]);
      put("\n");
      break;
    }
  }
  put("t10sweep: done, submissions ");
  putdec(g_idx);
  put(", hits ");
  putdec(hits);
  put("\n");
  fwlog_scan_g(g_log);
}

// "gate2 [payload]": one boot, one device create, four phases against the
// VII setup gate:
//  A baseline: captured payload on a host MAP_BUFFER page, code 0 prio 11
//  B element +12 swept as u32 v=1..200 with the same payload as DMA
//  C one element with an unmapped iova (0xdeadbee000) to provoke a
//    reachability/parse log line
//  D the captured payload inside a dma-buf (dma_heap/system) mapped with
//    EDGETPU_MAP_DMABUF (the runtime's 0xffeff000 address class)
//  E a crafted Command flatbuffer (f0 u64 marker, f1..f15 u8 = v) inside the
//    same dma-buf, swept v=1..200
// Any response word2 != 0xf000009 or a changed ring line is reported.
static void gate2_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page, *dbuf;
  unsigned long map[4];
  unsigned long dmap[5];
  unsigned plen = 0;
  int fd, efd, i, v, k, dfd = -1;
  long r;

  fd = open("/dev/edgetpu", 2);
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("gate2: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("gate2: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz) {
        plen = (unsigned)fsz;
        for (i = 0; i < (int)plen; i++)
          base[i] = page[i];
      }
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x80;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("gate2: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;

  /* phase A: baseline; G2CODE picks the element code (type at +8) */
  for (i = 0; i < (int)plen; i++)
    page[i] = base[i];
  make_elem(elem, envu("G2CODE", 0), 11, map[2], plen);
  submit_elem(elem);
  put("gate2: A baseline rsp word2 ");
  puthex(*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8));
  put("\n");

  /* phase B: element +12 swept as u32 (G2B=0 skips the 200-submission flood) */
  if (envu("G2B", 1))
  for (v = 1; v <= 200 && g_idx < 260; v++) {
    make_elem(elem, 0, 11, map[2], plen);
    *(unsigned *)(elem + 12) = (unsigned)v;
    submit_elem(elem);
    if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != 0xf000009) {
      put("gate2: B v=");
      putdec(v);
      put(" response changed!\n");
    }
  }
  put("gate2: B done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);

  /* phase C: unmapped iova. The firmware dereferences the payload before the
   * setup gate, so this is a deliberate firmware Data Abort and reload; keep
   * it behind G2C=0. */
  if (envu("G2C", 1)) {
    make_elem(elem, 0, 11, 0xdeadbee000UL, 64);
    submit_elem(elem);
    put("gate2: C unmapped rsp word2 ");
    puthex(*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8));
    put("\n");
    fwlog_scan_g(g_log);
  }

  /* phase D: dma-buf mapped payload (runtime's address class) */
  if (envu("G2D", 1)) {
    unsigned long alloc[3];
    int hfd = (int)syscall(56, -100, "/dev/dma_heap/system", 2, 0);

    if (hfd >= 0) {
      alloc[0] = 0x1000;   /* len */
      alloc[1] = ((unsigned long)0x80002 << 32); /* fd out (low), fd_flags O_RDWR|O_CLOEXEC (high) */
      alloc[2] = 0;        /* heap_flags */
      r = ioctl(hfd, 0xc0184200UL, alloc);
      put("gate2: dma_heap alloc -> ");
      putdec(r);
      put(" fd ");
      putdec((int)(alloc[1] & 0xffffffff));
      put("\n");
      if (r == 0) {
        dfd = (int)(alloc[1] & 0xffffffff);
        dbuf = mmap(0, 0x1000, 3, 1, dfd, 0);
        put("gate2: dbuf mmap ");
        puthex((unsigned long)dbuf);
        put("\n");
        if ((long)dbuf > 0) {
          for (i = 0; i < 0x1000; i++)
            dbuf[i] = 0;
          for (i = 0; i < (int)plen; i++)
            dbuf[i] = base[i];
          dmap[0] = 0;        /* offset (ignored) */
          dmap[1] = 0x1000;   /* size (ignored) */
          dmap[2] = 0;        /* device_address out */
          dmap[3] = (unsigned long)(unsigned)dfd; /* dmabuf_fd + flags(0) */
          dmap[4] = 0;        /* die_index */
          r = ioctl(fd, 0xc028ed11UL, dmap);
          put("gate2: map_dmabuf -> ");
          putdec(r);
          put(" dev ");
          puthex(dmap[2]);
          put("\n");
          if (r == 0 && dmap[2]) {
            make_elem(elem, envu("G2CODE", 0), 11, dmap[2], plen);
            submit_elem(elem);
            put("gate2: D dmabuf-payload rsp word2 ");
            puthex(*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8));
            put("\n");
            fwlog_scan_g(g_log);
            /* phase E: crafted Command in the dma-buf, f1..f15 = v */
            if (envu("G2E", 1))
            for (v = 1; v <= 200 && g_idx < 500; v++) {
              for (k = 0; k < 0x80; k++)
                dbuf[k] = 0;
              *(unsigned *)(dbuf + 0) = 0x40;         /* root -> table @0x40 */
              *(unsigned short *)(dbuf + 4) = 36;     /* vtable size */
              *(unsigned short *)(dbuf + 6) = 32;     /* table size */
              *(unsigned short *)(dbuf + 8) = 8;      /* f0 u64 @ table+8 */
              for (k = 1; k <= 15; k++)
                *(unsigned short *)(dbuf + 8 + 2 * k) = 15 + k; /* f1..f15 */
              *(unsigned *)(dbuf + 0x40) = 0x40 - 0x04; /* soffset to vtable */
              *(unsigned long *)(dbuf + 0x48) = 0x1000 + v; /* f0 marker */
              for (k = 0; k < 15; k++)
                dbuf[0x50 + k] = (unsigned char)v;   /* f1..f15 */
              make_elem(elem, 0, 11, dmap[2], 0x60);
              submit_elem(elem);
              if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != 0xf000009) {
                put("gate2: E v=");
                putdec(v);
                put(" response changed!\n");
              }
            }
            put("gate2: E done, submissions ");
            putdec(g_idx);
            put("\n");
            fwlog_scan_g(g_log);
          }
        }
      }
      syscall(57, hfd);
    } else {
      put("gate2: no /dev/dma_heap/system\n");
    }
  }
  put("gate2: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// The firmware's log is the only oracle for the payload schema: it parses the
// 48-byte element's payload as a Command flatbuffer and logs the *parsed* type
// ("Setup is not done yet received a command of type %d."), or "Could not
// parse Command flatbuffer." when the payload does not verify. Identical lines
// are deduplicated, so a changed type or a parse failure always shows up as a
// new tail entry.
static int hasat(const unsigned char *s, int n, const char *kw) {
  int k;

  for (k = 0; kw[k] && k < n; k++)
    if (s[k] != (unsigned char)kw[k])
      return 0;
  return !kw[k];
}

// Scan the firmware ring for the newest "command of type N" and for the parse
// error. Returns the last type printed this boot, or -1 when there is none.
static int ring_type(int *parse_err) {
  unsigned t;
  int i, lim, last = -1;

  if (parse_err)
    *parse_err = 0;
  if (!g_log)
    return -1;
  t = *(unsigned *)(g_log + 0x40);
  lim = (int)(t & 0xffff);
  if (lim < 128)
    return -1;
  if (lim > 0x10000)
    lim = 0x10000;
  for (i = 128; i < lim - 4; i++) {
    if (hasat(g_log + i, lim - i, "command of type ")) {
      int v = 0, k = i + 16;

      while (k < lim && g_log[k] >= '0' && g_log[k] <= '9') {
        v = v * 10 + (g_log[k] - '0');
        k++;
      }
      last = v;
      i = k;
    } else if (parse_err && hasat(g_log + i, lim - i, "Could not parse")) {
      *parse_err = 1;
    }
  }
  return last;
}

// Build a Command flatbuffer with NFIELDS scalar fields, so the firmware's
// "type %d" names whichever vtable slot its schema reads as the command type:
// with every field set to i+1, the printed type is (field index + 1). The
// fields are u16 (an 8-bit enum still reads its low byte). Layout: root uoffset
// at 0, vtable at 4, table at 0x48, field i at table+4+4*i.
#define CMD_NFIELDS 32
#define CMD_TABLE 0x48
#define CMD_VT 0x04
#define CMD_LEN (CMD_TABLE + 4 + 4 * CMD_NFIELDS)
static void cmd_build(unsigned char *b, int field, unsigned value) {
  int i;

  for (i = 0; i < CMD_LEN; i++)
    b[i] = 0;
  *(unsigned *)(b + 0) = CMD_TABLE;
  *(unsigned short *)(b + CMD_VT + 0) = (unsigned short)(4 + 2 * CMD_NFIELDS);
  *(unsigned short *)(b + CMD_VT + 2) = (unsigned short)(4 + 4 * CMD_NFIELDS);
  for (i = 0; i < CMD_NFIELDS; i++)
    *(unsigned short *)(b + CMD_VT + 4 + 2 * i) = (unsigned short)(4 + 4 * i);
  *(unsigned *)(b + CMD_TABLE) = CMD_TABLE - CMD_VT;
  if (field >= 0 && field < CMD_NFIELDS)
    *(unsigned short *)(b + CMD_TABLE + 4 + 4 * field) = (unsigned short)value;
}

static void sleep_ms(long ms) {
  struct {
    long sec;
    long nsec;
  } ts = {0, ms * 1000000};

  syscall(101, &ts, 0);
}

// The firmware prints its log from its own thread, so a read right after the
// doorbell can still see the previous tail. Poll until the type changes.
static int ring_settle(int prev) {
  int pe, t = prev, i;

  for (i = 0; i < 40; i++) {
    t = ring_type(&pe);
    if (t != prev || pe)
      return t;
    sleep_ms(5);
  }
  return t;
}

// A Command table whose vtable declares one field per *byte* of the table, not
// one per 4-byte slot: U3's decode of the runtime's payload puts its fields at
// table offsets 8, 7 and 12, and a byte-aligned slot (7) is what a 4-byte
// sweep cannot reach. Field i points at table+4+i and carries one byte.
#define BYTE_SPAN 60
#define BYTE_VT 0x04
#define BYTE_TABLE 0x100
#define BYTE_LEN (BYTE_TABLE + 4 + BYTE_SPAN)
static void byte_build(unsigned char *b, int field, unsigned value,
                       int pattern) {
  int i;

  for (i = 0; i < BYTE_LEN; i++)
    b[i] = 0;
  *(unsigned *)(b + 0) = BYTE_TABLE;
  *(unsigned short *)(b + BYTE_VT + 0) = (unsigned short)(4 + 2 * BYTE_SPAN);
  *(unsigned short *)(b + BYTE_VT + 2) = (unsigned short)(4 + BYTE_SPAN);
  for (i = 0; i < BYTE_SPAN; i++)
    *(unsigned short *)(b + BYTE_VT + 4 + 2 * i) = (unsigned short)(4 + i);
  *(unsigned *)(b + BYTE_TABLE) = BYTE_TABLE - BYTE_VT;
  for (i = 0; i < BYTE_SPAN; i++) {
    unsigned v;

    if (field >= 0)
      v = (unsigned)field == (unsigned)i ? value : 0;
    else if (pattern == 0)
      v = (unsigned)((i % 24) + 1);
    else
      v = (unsigned)(((i * 7) % 24) + 1);
    b[BYTE_TABLE + 4 + i] = (unsigned char)v;
  }
}

// "bytesweep [payload]": the byte-granular version of cmdsweep, with a control
// that proves whether the firmware parses the payload at all.
//   0  all-0xff payload: expect "Could not parse Command flatbuffer." if the
//      parse runs; silence means the setup gate precedes it
//   A  the runtime payload (baseline, expect type 0)
//   B  every byte slot of the table set at once, two patterns
//   C  the found byte swept 0..24, D  each byte alone with 1
static void bytesweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int t0, t1, t2, pe, field = -1, fd, efd, i, v;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("bytesweep: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("bytesweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("bytesweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("bytesweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;

  /* 0: unparseable payload, the control for "is the payload parsed" */
  for (i = 0; i < 64; i++)
    page[i] = 0xff;
  make_elem(elem, 0, 11, map[2], 64);
  submit_elem(elem);
  ring_settle(-1);
  ring_type(&pe);
  put("bytesweep: 0 control parse error ");
  putdec(pe);
  put(" ring type ");
  putdec(ring_type(0));
  put("\n");

  /* A: the runtime payload */
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz)
        plen = (unsigned)fsz;
      syscall(57, ffd);
    }
  }
  t0 = ring_type(0);
  if (plen) {
    make_elem(elem, 0, 11, map[2], plen);
    submit_elem(elem);
    t0 = ring_settle(t0);
    put("bytesweep: A runtime payload type ");
    putdec(t0);
    put("\n");
  }

  /* B: every byte slot at once, two patterns */
  byte_build(page, -1, 0, 0);
  make_elem(elem, 0, 11, map[2], BYTE_LEN);
  submit_elem(elem);
  t1 = ring_settle(t0);
  put("bytesweep: B1 ring type ");
  putdec(t1);
  put("\n");

  byte_build(page, -1, 0, 1);
  make_elem(elem, 0, 11, map[2], BYTE_LEN);
  submit_elem(elem);
  t2 = ring_settle(t1);
  put("bytesweep: B2 ring type ");
  putdec(t2);
  put("\n");

  if (t1 > 0 && t1 <= 24 && t2 > 0 && t2 <= 24) {
    for (i = 0; i < BYTE_SPAN; i++) {
      if ((i % 24) + 1 == t1 && ((i * 7) % 24) + 1 == t2) {
        field = i;
        break;
      }
    }
  }
  put("bytesweep: type byte ");
  putdec(field);
  put("\n");

  if (field >= 0) {
    for (v = 0; v <= 24 && g_idx < 60; v++) {
      byte_build(page, field, (unsigned)v, 0);
      make_elem(elem, 0, 11, map[2], BYTE_LEN);
      submit_elem(elem);
      put("bytesweep: C v=");
      putdec(v);
      put(" ring ");
      putdec(ring_type(&pe));
      put("\n");
      if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != 0xf000009)
        put("bytesweep: C response changed!\n");
    }
  } else {
    for (i = 0; i < BYTE_SPAN; i++) {
      byte_build(page, i, 1, 0);
      make_elem(elem, 0, 11, map[2], BYTE_LEN);
      submit_elem(elem);
      put("bytesweep: D byte ");
      putdec(i);
      put(" ring ");
      putdec(ring_type(&pe));
      put("\n");
    }
  }
  put("bytesweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// "elemsweep [payload]": the payload is out of the picture (bytesweep proved the
// gate runs before the flatbuffer parse), so sweep the element header fields
// that no run has written yet: +4, +12 and the eight u32s at +32..+44, each
// 1..24, and read the firmware's "received a command of type %d" back from the
// ring. +8 (U16) and +4/+6 (probe) are already ruled out; +9 and +11..+15 trip
// the reserved-field check, so they stay zero.
static int g_kci_probe; /* kcisweep: send the KCI codes once the group is live */

/* Send the KCI codes the driver's command set does not implement, through the
   driver's development-only ioctl (_IOW(0xed, 33, u32) = 0x4004ed21), with the
   device open so the response path is live. 4 and 9 are the control: the
   driver sends those at run time, so they must answer. */
static void kci_probe(int fd) {
  static const unsigned codes[] = {4, 9, 6};
  int i;
  long r;

  for (i = 0; i < (int)(sizeof(codes) / sizeof(codes[0])); i++) {
    unsigned c = codes[i];
    r = ioctl(fd, 0x4004ed21, &c);
    put("kci: code ");
    putdec(c);
    put(" -> ");
    putdec(r);
    put("\n");
  }
}

static void kci_variant_probe(int fd) {
  int v;
  long r;
  unsigned spec;

  for (v = 0; v <= 7; v++) {
    spec = 6 | ((unsigned)v << 8);
    r = ioctl(fd, 0x4004ed22, &spec);
    put("kci6 var ");
    putdec(v);
    put(" -> ");
    putdec(r);
    put("\n");
  }
  spec = 4;
  r = ioctl(fd, 0x4004ed22, &spec);
  put("kci4 var0 -> ");
  putdec(r);
  put("\n");
  spec = 9;
  r = ioctl(fd, 0x4004ed22, &spec);
  put("kci9 var0 -> ");
  putdec(r);
  put("\n");
}

static long kci_send_code(int fd, unsigned code, unsigned variant) {
  unsigned spec = (code & 0xff) | (variant << 8);

  return ioctl(fd, 0x4004ed22, &spec);
}

/* "kcistate": where does code 6's precondition live?  Send it right after
   open, then after each group step, and map which codes 0-15 answer at all. */
static void kci_state_mode(void) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  unsigned char *page;
  unsigned long map[4];
  int fd, efd, i;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("state: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  put("state before_group code6 -> ");
  putdec(kci_send_code(fd, 6, 0));
  put("\n");
  for (i = 0; i < 16; i++) {
    put("state map code ");
    putdec(i);
    put(" -> ");
    putdec(kci_send_code(fd, (unsigned)i, 0));
    put("\n");
  }
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  put("state set_eventfd code6 -> ");
  putdec(kci_send_code(fd, 6, 0));
  put("\n");
  r = ioctl(fd, 0x4014ed06, attr);
  put("state create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  put("state after_group code6 -> ");
  putdec(kci_send_code(fd, 6, 0));
  put("\n");
  r = ioctl(fd, 0xed08, 0);
  put("state finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  put("state after_finalize code6 -> ");
  putdec(kci_send_code(fd, 6, 0));
  put("\n");
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("state map_buffer -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  put("state after_map code6 -> ");
  putdec(kci_send_code(fd, 6, 0));
  put("\n");
}

static void elemsweep_mode(const char *file) {
  static const int fields[] = {4, 12, 32, 36, 40, 44};
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int fd, efd, i, v, t, pe;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("elemsweep: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("elemsweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("elemsweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz)
        plen = (unsigned)fsz;
      syscall(57, ffd);
    }
  }
  if (!plen)
    plen = 0x40;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("elemsweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  if (g_kci_probe == 1)
    kci_probe(fd);
  else if (g_kci_probe == 2)
    kci_variant_probe(fd);
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;
  t = ring_settle(-1);
  /* Stay inside one tracker window: past ~128 submissions the firmware's
     expected seq desyncs ("Received command.seq 0x8a, expected
     0x100000002") and every later response is noise. */
  for (i = 0; i < (int)(sizeof(fields) / sizeof(fields[0])); i++) {
    for (v = 1; v <= (g_kci_probe ? 1 : 24) && g_idx < 120; v++) {
      make_elem(elem, 0, 11, map[2], plen);
      *(unsigned *)(elem + fields[i]) = (unsigned)v;
      submit_elem(elem);
      t = ring_settle(t);
      if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != 0xf000009)
        put("elemsweep: response changed!\n");
    }
    put("elemsweep: +");
    putdec(fields[i]);
    put(" swept, ring type ");
    putdec(ring_type(&pe));
    put(pe ? " parse-error\n" : "\n");
  }
  put("elemsweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// "cmdsweep [payload]": locate the Command flatbuffer's type field and the
// setup type in one group, with the firmware's own log line as the read-back.
//   A  the captured runtime payload (baseline: expect "type 0")
//   B  every field i = (i % 24) + 1, then i = (i * 7 % 24) + 1; the two answers
//      name the type field by elimination
//   C  the found field swept 0..24 (the runtime's whole command table); a setup
//      type that clears the gate answers with a different error and the
//      firmware's own strings ("No global scratches were provided in setup
//      command.") instead of the gate line
//   D  if B reads 0 for both patterns, each field alone with 1
static void cmdsweep_mode(const char *file) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  int ev[2] = {0, -1};
  static unsigned char base[0x1000];
  unsigned char elem[48];
  unsigned char *page;
  unsigned long map[4];
  unsigned plen = 0;
  int t1, t2, pe, field = -1, fd, efd, i, v;
  long r;

  fd = open("/dev/edgetpu", 2);
  put("cmdsweep: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0)
    return;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  ioctl(fd, 0x4008ed05, ev);
  r = ioctl(fd, 0x4014ed06, attr);
  put("cmdsweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  r = ioctl(fd, 0xed08, 0);
  put("cmdsweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r)
    return;
  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0)
    return;
  for (i = 0; i < 0x1000; i++)
    page[i] = 0;
  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = ioctl(fd, 0xc020ed00, map);
  put("cmdsweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2])
    return;
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_kmsg = (int)syscall(56, -100, "/dev/kmsg", 0x800, 0);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0)
    return;

  /* A: the runtime's own sync payload, the baseline the firmware logs as 0 */
  if (file) {
    long fsz;
    int ffd = (int)syscall(56, -100, file, 0, 0);

    if (ffd >= 0) {
      fsz = syscall(62, ffd, 0, 2);
      syscall(62, ffd, 0, 0);
      if (fsz > 0 && fsz <= 0x1000 && syscall(63, ffd, page, fsz) == fsz)
        plen = (unsigned)fsz;
      syscall(57, ffd);
    }
    if (plen) {
      make_elem(elem, 0, 11, map[2], plen);
      submit_elem(elem);
      put("cmdsweep: A baseline ring type ");
      putdec(ring_type(&pe));
      put(pe ? " (parse error seen)\n" : "\n");
    }
  }

  /* B: two patterns over 32 fields, all set at once */
  cmd_build(page, -1, 0);
  for (i = 0; i < CMD_NFIELDS; i++)
    *(unsigned short *)(page + CMD_TABLE + 4 + 4 * i) =
        (unsigned short)((i % 24) + 1);
  make_elem(elem, 0, 11, map[2], CMD_LEN);
  submit_elem(elem);
  t1 = ring_type(&pe);
  put("cmdsweep: B1 ring type ");
  putdec(t1);
  put(pe ? " (parse error seen)\n" : "\n");

  cmd_build(page, -1, 0);
  for (i = 0; i < CMD_NFIELDS; i++)
    *(unsigned short *)(page + CMD_TABLE + 4 + 4 * i) =
        (unsigned short)(((i * 7) % 24) + 1);
  make_elem(elem, 0, 11, map[2], CMD_LEN);
  submit_elem(elem);
  t2 = ring_type(&pe);
  put("cmdsweep: B2 ring type ");
  putdec(t2);
  put(pe ? " (parse error seen)\n" : "\n");

  if (t1 > 0 && t1 <= CMD_NFIELDS && t2 > 0 && t2 <= 24) {
    for (i = 0; i < CMD_NFIELDS; i++) {
      if ((i % 24) + 1 == t1 && ((i * 7) % 24) + 1 == t2) {
        field = i;
        break;
      }
    }
  }
  put("cmdsweep: type field ");
  putdec(field);
  put("\n");

  /* C: sweep the found field through the runtime's command table */
  if (field >= 0) {
    for (v = 0; v <= 24 && g_idx < 60; v++) {
      cmd_build(page, field, (unsigned)v);
      make_elem(elem, 0, 11, map[2], CMD_LEN);
      submit_elem(elem);
      put("cmdsweep: C v=");
      putdec(v);
      put(" ring ");
      putdec(ring_type(&pe));
      put("\n");
      if (*(unsigned *)(g_rq + ((g_idx - 1) % 512) * 24 + 8) != 0xf000009)
        put("cmdsweep: C response changed!\n");
    }
  } else {
    /* D: no single-field answer; try each field alone with 1 */
    for (i = 0; i < CMD_NFIELDS; i++) {
      cmd_build(page, i, 1);
      make_elem(elem, 0, 11, map[2], CMD_LEN);
      submit_elem(elem);
      put("cmdsweep: D field ");
      putdec(i);
      put(" ring ");
      putdec(ring_type(&pe));
      put("\n");
    }
  }
  put("cmdsweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  fwlog_scan_g(g_log);
}

// Dumps the VII queues of the group the HAL created, from inside the same
// process: the queues are per-fd, so only a thread that shares the HAL's fd can
// see what it wrote before it blocked.
extern int pthread_create(unsigned long *, const void *, void *(*)(void *),
                            void *);

static void *queue_watch(void *arg) {
  struct {
    long sec;
    long nsec;
  } ts = {10, 0};
  unsigned *csr, *cq, *rq;
  int fd, i;

  (void)arg;
  syscall(101, &ts, 0); /* nanosleep */
  fd = tpu_fd;
  if (fd < 0) {
    put("watch: no /dev/edgetpu fd\n");
    return 0;
  }
  csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  (void)csr;
  put("watch: cq ");
  puthex((unsigned long)cq);
  put(" rq ");
  puthex((unsigned long)rq);
  for (i = 0; i < 12; i++) {
    put(" ");
    puthex(cq[i]);
  }
  put("\nwatch: rq");
  for (i = 0; i < 8; i++) {
    put(" ");
    puthex(rq[i]);
  }
  put("\n");
  return 0;
}

static int read_file(const char *path, void **buf, unsigned long *len) {
  int fd = open(path, 0);
  long sz;
  void *p;

  if (fd < 0) return -1;
  sz = lseek(fd, 0, 2);
  lseek(fd, 0, 0);
  if (sz <= 0) {
    close(fd);
    return -2;
  }
  p = malloc((size_t)sz);
  if (!p || read(fd, p, (size_t)sz) != sz) {
    close(fd);
    return -3;
  }
  close(fd);
  *buf = p;
  *len = (unsigned long)sz;
  return 0;
}

static int mini_rc = -1;

// One deterministic uint8 [1,2,3,4] -> [6] inference. The C API uses the
// virtual device (not the graph) to create the request, and the setters take
// an opaque buffer handle directly (libedgetpu_util.so 0xf62bc, 0xf3a74,
// 0xf3cb4 and 0xf6950).
/* util's MemoryOptions is {u32 location, u8 coherent, u8 cached, u8 replicated}
   (util 0xf7d5c-0xf7d74). Replicated only matters on multi-cluster parts; a
   util-created Janeiro device offers none (F4), so fall back to the first. */
extern int DarwinnApi2_MemoryOptions_GetLocation(void *);
extern int DarwinnApi2_MemoryOptions_IsCoherent(void *);
extern int DarwinnApi2_MemoryOptions_IsCached(void *);
/* util 0xf7584: Buffer::MapToDevice() (MallocBuffer 0x10d3fc), no arguments.
   A request with unmapped buffers fails "Buffer not mapped to device" (F6). */
extern long DarwinnApi2_Buffer_MapToDevice(DarwinnApi2Buffer *);
static void *pick_memory(void **supported, int count) {
  int i, replicated;
  void *pick = 0, *coherent = 0;

  for (i = 0; i < count; i++) {
    put("memory option ");
    putdec(i);
    put(": location ");
    putdec(DarwinnApi2_MemoryOptions_GetLocation(supported[i]));
    put(" coherent ");
    putdec(DarwinnApi2_MemoryOptions_IsCoherent(supported[i]));
    put(" cached ");
    putdec(DarwinnApi2_MemoryOptions_IsCached(supported[i]));
    put(" replicated ");
    replicated = DarwinnApi2_MemoryOptions_IsReplicated(supported[i]);
    putdec(replicated);
    put("\n");
    if (!pick && replicated) pick = supported[i];
    if (!coherent && DarwinnApi2_MemoryOptions_IsCoherent(supported[i]))
      coherent = supported[i];
  }
  if (!pick) pick = coherent;
  if (!pick && count > 0) pick = supported[0];
  return pick;
}

static int mini_inference(void *vd, void *graph) {
  static const unsigned char input[4] = {1, 2, 3, 4};
  DarwinnApi2Buffer *in = 0, *out = 0;
  void *factory = 0, *request = 0, *memory = 0, *buffer_options = 0;
  void **supported = 0;
  int count = 0, i;
  unsigned char result = 0xff;
  long st = 1;

  if (DarwinnApi2_Graph_NumInputTensors(graph) != 1 ||
      DarwinnApi2_Graph_NumOutputTensors(graph) != 1) {
    put("mini inference: expected one input and one output\n");
    return 1;
  }
  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  put("mini: factory ");
  puthex((unsigned long)factory);
  put("\n");
  st = DarwinnApi2_BufferFactory_GetSupportedOptions(factory, &supported,
                                                     &count);
  status("mini: get memory options", st);
  if (st) goto out;
  put("mini: options ");
  putdec(count);
  put("\n");
  memory = pick_memory(supported, count);
  if (!memory) {
    put("no replicated memory option\n");
    st = 1;
    goto out;
  }
  buffer_options = DarwinnApi2_AllocateBufferOptions(1, -1);
  put("mini: buffer options ");
  puthex((unsigned long)buffer_options);
  put("\n");
  if (!buffer_options) goto out;
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                4, &in);
  status("mini: allocate input", st);
  if (st || !in) goto out;
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                1, &out);
  status("mini: allocate output", st);
  if (st || !out) goto out;
  /* TPU_CASES="a,b,c,d=e;...": one request per case on the same graph and
     buffers. The output is pre-filled with 0xAA so an untouched buffer cannot
     pass as a zero result. Default 37,0,0,1=6 holds for both mini models
     (int8 and uint8: all zero points 0, round(0.01 * (16a - 8b + 4c + 8d))). */
  {
    const char *p = getenv("TPU_CASES");
    int ncase = 0, npass = 0, mapped = 0;

    if (!p || !*p) p = "37,0,0,1=6";
    while (*p) {
      long v[5];
      int k;
      unsigned char in4[4], sentinel = 0xaa;

      for (k = 0; k < 5; k++) {
        long sign = 1, n = 0;
        while (*p == ' ' || *p == ',' || *p == '=') p++;
        if (*p == '-') { sign = -1; p++; }
        while (*p >= '0' && *p <= '9') n = n * 10 + (*p++ - '0');
        v[k] = sign * n;
      }
      while (*p && *p != ';') p++;
      if (*p == ';') p++;
      for (k = 0; k < 4; k++) in4[k] = (unsigned char)v[k];
      st = DarwinnApi2_Buffer_CopyFrom(in, in4, sizeof(in4), 0);
      if (!st) st = DarwinnApi2_Buffer_CopyFrom(out, &sentinel, 1, 0);
      status("mini: copy input", st);
      if (st) goto out;
      if (!mapped) {
        st = DarwinnApi2_Buffer_MapToDevice(in);
        status("mini: map input", st);
        if (st) goto out;
        st = DarwinnApi2_Buffer_MapToDevice(out);
        status("mini: map output", st);
        if (st) goto out;
        mapped = 1;
      }
      st = DarwinnApi2_VirtualDevice_CreateInferenceRequest(vd, graph, &request);
      status("create inference request", st);
      if (st || !request) goto out;
      st = DarwinnApi2_InferenceRequest_AddInput(request, 0, in);
      if (!st) st = DarwinnApi2_InferenceRequest_AddOutput(request, 0, out);
      status("add input/output", st);
      if (st) goto out;
      st = DarwinnApi2_VirtualDevice_Submit(vd, request);
      status("submit inference", st);
      if (st) goto out;
      st = DarwinnApi2_Request_Wait(request);
      status("wait inference", st);
      if (st) goto out;
      result = 0x55;
      st = DarwinnApi2_Buffer_CopyTo(out, &result, 1, 0);
      status("copy output", st);
      if (st) goto out;
      DarwinnApi2_InferenceRequest_Free(request);
      request = 0;
      ncase++;
      put("case ");
      putdec(ncase);
      put(" input ");
      for (k = 0; k < 4; k++) {
        putdec(v[k]);
        put(k < 3 ? "," : "");
      }
      put(" output ");
      putdec((long)(signed char)result);
      put(" (0x");
      {
        char h[3] = {"0123456789abcdef"[result >> 4],
                     "0123456789abcdef"[result & 15], 0};
        put(h);
      }
      put(") expected ");
      putdec(v[4]);
      if ((unsigned char)v[4] == result) {
        npass++;
        put(" ok\n");
      } else {
        put(" MISMATCH\n");
      }
    }
    st = ncase > 0 && npass == ncase ? 0 : 1;
    put("cases ");
    putdec(npass);
    put("/");
    putdec(ncase);
    put(st ? " INFERENCE FAIL\n" : " INFERENCE PASS\n");
  }

out:
  if (request) DarwinnApi2_InferenceRequest_Free(request);
  if (out) DarwinnApi2_Buffer_Free(out);
  if (in) DarwinnApi2_Buffer_Free(in);
  if (buffer_options) DarwinnApi2_BufferOptions_Free(buffer_options);
  if (supported) {
    for (i = 0; i < count; i++) DarwinnApi2_MemoryOptions_Free(supported[i]);
    DarwinnApi2_BufferFactory_FreeSupportedOptions(supported);
  }
  return st ? 1 : 0;
}

/* TPU_INPUT=file: run a real graph. The file holds one or more frames of the
   single input tensor (each SizeBytes long); every output tensor of every
   frame is appended to TPU_OUTDIR/out<j>.bin (default /tmp/tpu-out). Outputs
   are pre-filled with 0xAA before each request. TPU_REPEAT=n runs the frames
   n times (files are written on the first pass only) and reports the
   submit-to-wait time of every request. util 90908694: TensorInfo_Name 0xf4564
   (strdup, FreeName = free), GetTensorShape(ti, int *n) 0xf461c,
   GetTensorDataType 0xf45f8. */
extern char *DarwinnApi2_TensorInfo_Name(void *);
extern void DarwinnApi2_TensorInfo_FreeName(char *);
extern int *DarwinnApi2_TensorInfo_GetTensorShape(void *, int *);
extern void DarwinnApi2_TensorInfo_FreeTensorShape(int *);
extern int DarwinnApi2_TensorInfo_GetTensorDataType(void *);
extern int clock_gettime(int, void *);

#define TENSOR_MAX 8

static long now_us(void) {
  long ts[2] = {0, 0};

  clock_gettime(1 /* CLOCK_MONOTONIC */, ts);
  return ts[0] * 1000000L + ts[1] / 1000L;
}

static void describe_tensor(const char *kind, int i, void *ti) {
  char *name = DarwinnApi2_TensorInfo_Name(ti);
  int n = 0, k;
  int *shape = DarwinnApi2_TensorInfo_GetTensorShape(ti, &n);

  put(kind);
  putdec(i);
  put(": ");
  put(name ? name : "?");
  put(" bytes ");
  putdec((long)DarwinnApi2_TensorInfo_SizeBytes(ti));
  put(" type ");
  putdec(DarwinnApi2_TensorInfo_GetTensorDataType(ti));
  put(" shape [");
  for (k = 0; shape && k < n; k++) {
    putdec(shape[k]);
    put(k + 1 < n ? "," : "");
  }
  put("]\n");
  if (shape) DarwinnApi2_TensorInfo_FreeTensorShape(shape);
  if (name) DarwinnApi2_TensorInfo_FreeName(name);
}

static void out_path(char *dst, const char *dir, int j) {
  int n = 0;

  while (*dir && n < 200) dst[n++] = *dir++;
  dst[n++] = '/';
  dst[n++] = 'o';
  dst[n++] = 'u';
  dst[n++] = 't';
  dst[n++] = (char)('0' + j);
  dst[n++] = '.';
  dst[n++] = 'b';
  dst[n++] = 'i';
  dst[n++] = 'n';
  dst[n] = 0;
}

static int write_all(const char *path, const void *p, size_t len, int append) {
  /* aarch64: O_WRONLY 1, O_CREAT 0100, O_TRUNC 01000, O_APPEND 02000 */
  int fd = open(path, 01 | 0100 | (append ? 02000 : 01000), 0644);
  const char *c = p;

  if (fd < 0) return -1;
  while (len) {
    long w = write(fd, c, len);
    if (w <= 0) {
      close(fd);
      return -1;
    }
    c += w;
    len -= (size_t)w;
  }
  close(fd);
  return 0;
}

static int tensor_inference(void *vd, void *graph) {
  DarwinnApi2Buffer *in = 0, *out[TENSOR_MAX] = {0};
  unsigned char *host[TENSOR_MAX] = {0}, *fill = 0;
  size_t in_sz, out_sz[TENSOR_MAX], fill_sz = 0;
  void *factory, *request = 0, *memory, *buffer_options = 0, **supported = 0;
  const char *outdir = getenv("TPU_OUTDIR");
  const char *rep = getenv("TPU_REPEAT");
  void *frames = 0;
  unsigned long frames_len = 0;
  char path[256];
  int ni, no, i, j, count = 0, nframes, repeat = 1, pass, f, nreq = 0;
  long st = 1, t, tmin = -1, tmax = 0, tsum = 0;

  if (!outdir || !*outdir) outdir = "/tmp/tpu-out";
  if (rep && *rep) repeat = (int)strtoul(rep, 0, 10);
  if (repeat < 1) repeat = 1;
  ni = DarwinnApi2_Graph_NumInputTensors(graph);
  no = DarwinnApi2_Graph_NumOutputTensors(graph);
  put("tensor: inputs ");
  putdec(ni);
  put(" outputs ");
  putdec(no);
  put("\n");
  if (ni != 1 || no < 1 || no > TENSOR_MAX) {
    put("tensor: need one input and 1..8 outputs\n");
    return 1;
  }
  {
    void *ti = graph_tensor(graph, 0, 0);
    if (!ti) {
      put("tensor: no input tensor info\n");
      return 1;
    }
    describe_tensor("input ", 0, ti);
    in_sz = DarwinnApi2_TensorInfo_SizeBytes(ti);
  }
  for (j = 0; j < no; j++) {
    void *ti = graph_tensor(graph, 1, j);
    if (!ti) {
      put("tensor: no output tensor info\n");
      return 1;
    }
    describe_tensor("output ", j, ti);
    out_sz[j] = DarwinnApi2_TensorInfo_SizeBytes(ti);
    if (out_sz[j] > fill_sz) fill_sz = out_sz[j];
  }
  if (read_file(getenv("TPU_INPUT"), &frames, &frames_len)) {
    put("tensor: cannot read TPU_INPUT\n");
    return 1;
  }
  if (!in_sz || frames_len % in_sz) {
    put("tensor: input file ");
    putdec((long)frames_len);
    put(" bytes is not a multiple of the input tensor\n");
    return 1;
  }
  nframes = (int)(frames_len / in_sz);
  put("tensor: frames ");
  putdec(nframes);
  put(" repeat ");
  putdec(repeat);
  put(" outdir ");
  put(outdir);
  put("\n");

  fill = malloc(fill_sz);
  if (!fill) return 1;
  for (i = 0; i < (int)fill_sz; i++) fill[i] = 0xaa;
  for (j = 0; j < no; j++) {
    host[j] = malloc(out_sz[j]);
    if (!host[j]) return 1;
    out_path(path, outdir, j);
    if (write_all(path, "", 0, 0)) {
      put("tensor: cannot create ");
      put(path);
      put("\n");
      return 1;
    }
  }

  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  st = DarwinnApi2_BufferFactory_GetSupportedOptions(factory, &supported, &count);
  status("tensor: get memory options", st);
  if (st) goto out;
  memory = pick_memory(supported, count);
  st = 1;
  if (!memory) goto out;
  buffer_options = DarwinnApi2_AllocateBufferOptions(1, -1);
  if (!buffer_options) goto out;
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                in_sz, &in);
  status("tensor: allocate input", st);
  if (st || !in) goto out;
  for (j = 0; j < no; j++) {
    st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory,
                                                  buffer_options, out_sz[j],
                                                  &out[j]);
    status("tensor: allocate output", st);
    if (st || !out[j]) goto out;
  }
  st = DarwinnApi2_Buffer_MapToDevice(in);
  for (j = 0; !st && j < no; j++) st = DarwinnApi2_Buffer_MapToDevice(out[j]);
  status("tensor: map buffers", st);
  if (st) goto out;

  for (pass = 0; pass < repeat; pass++) {
    for (f = 0; f < nframes; f++) {
      st = DarwinnApi2_Buffer_CopyFrom(in, (char *)frames + (size_t)f * in_sz,
                                       in_sz, 0);
      for (j = 0; !st && j < no; j++)
        st = DarwinnApi2_Buffer_CopyFrom(out[j], fill, out_sz[j], 0);
      if (st) {
        status("tensor: copy in", st);
        goto out;
      }
      st = DarwinnApi2_VirtualDevice_CreateInferenceRequest(vd, graph, &request);
      if (st || !request) {
        status("tensor: create request", st);
        st = 1;
        goto out;
      }
      st = DarwinnApi2_InferenceRequest_AddInput(request, 0, in);
      for (j = 0; !st && j < no; j++)
        st = DarwinnApi2_InferenceRequest_AddOutput(request, j, out[j]);
      if (st) {
        status("tensor: add input/output", st);
        goto out;
      }
      t = now_us();
      st = DarwinnApi2_VirtualDevice_Submit(vd, request);
      if (!st) st = DarwinnApi2_Request_Wait(request);
      t = now_us() - t;
      if (st) {
        status("tensor: submit/wait", st);
        goto out;
      }
      DarwinnApi2_InferenceRequest_Free(request);
      request = 0;
      nreq++;
      tsum += t;
      if (tmin < 0 || t < tmin) tmin = t;
      if (t > tmax) tmax = t;
      if (pass == 0) {
        for (j = 0; j < no; j++) {
          long left = 0, k;
          st = DarwinnApi2_Buffer_CopyTo(out[j], host[j], out_sz[j], 0);
          if (st) {
            status("tensor: copy out", st);
            goto out;
          }
          for (k = 0; k < (long)out_sz[j]; k++) left += host[j][k] == 0xaa;
          out_path(path, outdir, j);
          if (write_all(path, host[j], out_sz[j], 1)) {
            put("tensor: write failed\n");
            st = 1;
            goto out;
          }
          put("frame ");
          putdec(f);
          put(" output ");
          putdec(j);
          put(" sentinel bytes left ");
          putdec(left);
          put("/");
          putdec((long)out_sz[j]);
          put("\n");
        }
      }
      put("request ");
      putdec(nreq);
      put(" frame ");
      putdec(f);
      put(" us ");
      putdec(t);
      put("\n");
    }
  }
  put("tensor: requests ");
  putdec(nreq);
  put(" us min ");
  putdec(tmin);
  put(" mean ");
  putdec(nreq ? tsum / nreq : 0);
  put(" max ");
  putdec(tmax);
  put("\ntensor: done\n");
  st = 0;

out:
  if (request) DarwinnApi2_InferenceRequest_Free(request);
  for (j = 0; j < TENSOR_MAX; j++)
    if (out[j]) DarwinnApi2_Buffer_Free(out[j]);
  if (in) DarwinnApi2_Buffer_Free(in);
  if (buffer_options) DarwinnApi2_BufferOptions_Free(buffer_options);
  if (supported) {
    for (i = 0; i < count; i++) DarwinnApi2_MemoryOptions_Free(supported[i]);
    DarwinnApi2_BufferFactory_FreeSupportedOptions(supported);
  }
  return st ? 1 : 0;
}

/* TPU_SERVE=1 (with TPU_INFER): a long-lived inference server for one graph.
   Requests arrive on fd 3 and replies leave on fd 4; stdout/stderr stay the
   log. All integers little-endian.
     hello  "TPUS" u32 version(1) u32 input_bytes u32 n_outputs
            u32 output_bytes[n_outputs]
     request "TREQ" u64 seq u32 length  then length input bytes
     reply   "TRSP" u64 seq i32 status u32 submit_wait_us
            then, when status is 0, every output tensor in order
   A request whose length is not input_bytes gets status -22 and no data; a
   failed request ends the server after its reply (the caller starts a new
   one). EOF on fd 3 ends it cleanly. Outputs are sentinel-filled before each
   request so a request the TPU did not complete cannot pass as a result. */
static int read_full(int fd, void *p, size_t n) {
  char *c = p;

  while (n) {
    long r = read(fd, c, n);
    if (r <= 0) return -1;
    c += r;
    n -= (size_t)r;
  }
  return 0;
}

static int write_full(int fd, const void *p, size_t n) {
  const char *c = p;

  while (n) {
    long w = write(fd, c, n);
    if (w <= 0) return -1;
    c += w;
    n -= (size_t)w;
  }
  return 0;
}

static void le32(unsigned char *b, unsigned v) {
  b[0] = (unsigned char)v;
  b[1] = (unsigned char)(v >> 8);
  b[2] = (unsigned char)(v >> 16);
  b[3] = (unsigned char)(v >> 24);
}

static unsigned rd32(const unsigned char *b) {
  return b[0] | (unsigned)b[1] << 8 | (unsigned)b[2] << 16 | (unsigned)b[3] << 24;
}

static int serve_inference(void *vd, void *graph) {
  DarwinnApi2Buffer *in = 0, *out[TENSOR_MAX] = {0};
  unsigned char *host = 0, *fill = 0, *frame = 0, hdr[16 + 4 * TENSOR_MAX];
  size_t in_sz, out_sz[TENSOR_MAX], fill_sz = 0, host_sz = 0, off;
  void *factory, *request = 0, *memory, *buffer_options = 0, **supported = 0;
  int ni, no, i, j, count = 0, nreq = 0;
  long st = 1, t;

  ni = DarwinnApi2_Graph_NumInputTensors(graph);
  no = DarwinnApi2_Graph_NumOutputTensors(graph);
  if (ni != 1 || no < 1 || no > TENSOR_MAX) {
    put("serve: need one input and 1..8 outputs\n");
    return 1;
  }
  {
    void *ti = graph_tensor(graph, 0, 0);
    if (!ti) return 1;
    describe_tensor("input ", 0, ti);
    in_sz = DarwinnApi2_TensorInfo_SizeBytes(ti);
  }
  for (j = 0; j < no; j++) {
    void *ti = graph_tensor(graph, 1, j);
    if (!ti) return 1;
    describe_tensor("output ", j, ti);
    out_sz[j] = DarwinnApi2_TensorInfo_SizeBytes(ti);
    if (out_sz[j] > fill_sz) fill_sz = out_sz[j];
    host_sz += out_sz[j];
  }
  fill = malloc(fill_sz);
  host = malloc(host_sz);
  frame = malloc(in_sz);
  if (!fill || !host || !frame) return 1;
  for (i = 0; i < (int)fill_sz; i++) fill[i] = 0xaa;

  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  st = DarwinnApi2_BufferFactory_GetSupportedOptions(factory, &supported, &count);
  status("serve: get memory options", st);
  if (st) goto out;
  memory = pick_memory(supported, count);
  st = 1;
  if (!memory) goto out;
  buffer_options = DarwinnApi2_AllocateBufferOptions(1, -1);
  if (!buffer_options) goto out;
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                in_sz, &in);
  if (st || !in) goto fail_alloc;
  for (j = 0; j < no; j++) {
    st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory,
                                                  buffer_options, out_sz[j],
                                                  &out[j]);
    if (st || !out[j]) goto fail_alloc;
  }
  st = DarwinnApi2_Buffer_MapToDevice(in);
  for (j = 0; !st && j < no; j++) st = DarwinnApi2_Buffer_MapToDevice(out[j]);
  status("serve: map buffers", st);
  if (st) goto out;

  memcpy(hdr, "TPUS", 4);
  le32(hdr + 4, 1);
  le32(hdr + 8, (unsigned)in_sz);
  le32(hdr + 12, (unsigned)no);
  for (j = 0; j < no; j++) le32(hdr + 16 + 4 * j, (unsigned)out_sz[j]);
  if (write_full(4, hdr, 16 + 4 * (size_t)no)) {
    put("serve: cannot write hello\n");
    st = 1;
    goto out;
  }
  put("serve: ready\n");
  g_quiet = !getenv("TPU_SERVE_VERBOSE");

  for (;;) {
    unsigned char rq[16], rs[20];
    unsigned len;

    if (read_full(3, rq, 16)) {
      put("serve: end of requests after ");
      putdec(nreq);
      put("\n");
      st = 0;
      break;
    }
    if (memcmp(rq, "TREQ", 4)) {
      put("serve: bad request magic\n");
      st = 1;
      break;
    }
    len = rd32(rq + 12);
    memcpy(rs, "TRSP", 4);
    memcpy(rs + 4, rq + 4, 8);
    if (len != in_sz) {
      /* drain the payload so the stream stays framed */
      while (len) {
        unsigned k = len > in_sz ? (unsigned)in_sz : len;
        if (read_full(3, frame, k)) break;
        len -= k;
      }
      le32(rs + 12, (unsigned)-22);
      le32(rs + 16, 0);
      if (write_full(4, rs, 20)) break;
      continue;
    }
    if (read_full(3, frame, in_sz)) {
      put("serve: short request\n");
      st = 1;
      break;
    }
    st = DarwinnApi2_Buffer_CopyFrom(in, frame, in_sz, 0);
    for (j = 0; !st && j < no; j++)
      st = DarwinnApi2_Buffer_CopyFrom(out[j], fill, out_sz[j], 0);
    if (!st) {
      st = DarwinnApi2_VirtualDevice_CreateInferenceRequest(vd, graph, &request);
      if (!st && !request) st = 1;
    }
    if (!st) st = DarwinnApi2_InferenceRequest_AddInput(request, 0, in);
    for (j = 0; !st && j < no; j++)
      st = DarwinnApi2_InferenceRequest_AddOutput(request, j, out[j]);
    t = now_us();
    if (!st) st = DarwinnApi2_VirtualDevice_Submit(vd, request);
    if (!st) st = DarwinnApi2_Request_Wait(request);
    t = now_us() - t;
    if (request) {
      DarwinnApi2_InferenceRequest_Free(request);
      request = 0;
    }
    for (j = 0, off = 0; !st && j < no; off += out_sz[j], j++)
      st = DarwinnApi2_Buffer_CopyTo(out[j], host + off, out_sz[j], 0);
    le32(rs + 12, (unsigned)(st ? (st > 0 ? st : -st) : 0));
    le32(rs + 16, (unsigned)t);
    if (write_full(4, rs, 20) || (!st && write_full(4, host, host_sz))) {
      put("serve: reply write failed\n");
      st = 1;
      break;
    }
    if (st) {
      status("serve: request failed", st);
      break;
    }
    nreq++;
  }

out:
  if (request) DarwinnApi2_InferenceRequest_Free(request);
  for (j = 0; j < TENSOR_MAX; j++)
    if (out[j]) DarwinnApi2_Buffer_Free(out[j]);
  if (in) DarwinnApi2_Buffer_Free(in);
  if (buffer_options) DarwinnApi2_BufferOptions_Free(buffer_options);
  if (supported) {
    for (i = 0; i < count; i++) DarwinnApi2_MemoryOptions_Free(supported[i]);
    DarwinnApi2_BufferFactory_FreeSupportedOptions(supported);
  }
  return st ? 1 : 0;

fail_alloc:
  status("serve: allocate", st);
  st = 1;
  goto out;
}

// R30: register a complete graph container through the HAL-initialized inner
// VirtualDevice. Keep AllocateBuffer's result opaque all the way through
// CopyFrom, RegisterGraphByBuffer and Buffer_Free; it is not an inline
// SharedPtr. Registration and tensor counts are the gate, so this path does
// not create an inference request.
static int hal_register_graph_by_buffer(void *vd, const void *model,
                                        size_t model_len, void **graph_out) {
  DarwinnApi2Buffer *buffer = 0;
  void *factory = 0, *memory = 0, *buffer_options = 0, *graph = 0;
  void **supported = 0;
  int count = 0, i, rc = 1;
  long st;

  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  if (!factory) {
    put("hal buffer: no buffer factory\n");
    goto out;
  }
  st = DarwinnApi2_BufferFactory_GetSupportedOptions(factory, &supported,
                                                     &count);
  if (st) {
    status("hal buffer: get memory options", st);
    goto out;
  }
  memory = pick_memory(supported, count);
  if (!memory) {
    put("hal buffer: no replicated memory option\n");
    goto out;
  }
  buffer_options = DarwinnApi2_AllocateBufferOptions(1, -1);
  if (!buffer_options) {
    put("hal buffer: cannot allocate buffer options\n");
    goto out;
  }
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                model_len, &buffer);
  status("hal buffer: allocate", st);
  if (st || !buffer) goto out;
  st = DarwinnApi2_Buffer_CopyFrom(buffer, model, model_len, 0);
  status("hal buffer: copy from", st);
  if (st) goto out;
  st = DarwinnApi2_VirtualDevice_RegisterGraphByBuffer(vd, buffer, 0, 1, 0,
                                                       &graph);
  status("hal buffer: register graph", st);
  DarwinnApi2_Buffer_Free(buffer);
  buffer = 0;
  if (st || !graph) goto out;

  put("hal buffer: graph ");
  puthex((unsigned long)graph);
  put(" inputs ");
  putdec(DarwinnApi2_Graph_NumInputTensors(graph));
  put(" outputs ");
  putdec(DarwinnApi2_Graph_NumOutputTensors(graph));
  put("\n");
  if (graph_out) *graph_out = graph;
  rc = 0;

out:
  if (buffer) DarwinnApi2_Buffer_Free(buffer);
  if (buffer_options) DarwinnApi2_BufferOptions_Free(buffer_options);
  if (supported) {
    for (i = 0; i < count; i++) DarwinnApi2_MemoryOptions_Free(supported[i]);
    DarwinnApi2_BufferFactory_FreeSupportedOptions(supported);
  }
  return rc;
}

// Call into the stock HAL's function table (U7, U11). The AIDL service's main
// calls entry[1] to create the LibDarwinnHal object and entry[3] with it, so
// that pair is the HAL's own initialisation path; if any HAL call opens
// /dev/edgetpu and sends the firmware setup the app runtime never sends, it is
// in this path. "call N A0 A1 A2" reaches any other entry by index.
static void halcall_mode(int argc, char **argv) {
  void **t;
  unsigned long h = 0, s = 0;
  long r;

  if (argc > 2 && streq(argv[2], "buffer") &&
      (argc < 4 || !argv[3][0])) {
    mini_rc = 1;
    put("usage: halcall buffer MODEL\n");
    return;
  }
  t = hal_functions();
  put("hal table ");
  puthex((unsigned long)t);
  put(" version ");
  putdec((long)(unsigned)((unsigned *)t)[0]);
  put("\n");
  if (argc < 3) {
    put("usage: halcall init | halcall buffer MODEL | "
        "halcall call N [A0 A1 A2]\n");
    return;
  }
  if (streq(argv[2], "init")) {
    r = ((long (*)(unsigned long *))t[1])(&h);
    status("entry[1]", r);
    put("entry[1] out ");
    puthex(h);
    put("\n");
    if (!h) return;
    r = ((long (*)(unsigned long, unsigned long *))t[3])(h, &s);
    status("entry[3]", r);
    put("entry[3] out ");
    puthex(s);
    put("\n");
    return;
  }
  // The AIDL service's main builds this config on the stack: two ones, the
  // device path, the object entry[1] creates (the compiler spawner) at +0x10,
  // and an fd of -1. Passing zero there leaves the HAL's compiler_ null and
  // it aborts before RegisterGraphByBuffer (U615).
  if (streq(argv[2], "device") || streq(argv[2], "infer") ||
      streq(argv[2], "buffer")) {
    int want_infer = streq(argv[2], "infer");
    int want_buffer = streq(argv[2], "buffer");
    struct {
      unsigned version, flags;
      const char *path;
      unsigned long spawner;
      long fd;
    } cfg = {1, 1, "/dev/edgetpu", 0, -1};
    unsigned long h = 0;
    long pr;

    unsigned long th;
    if (want_infer || want_buffer) mini_rc = 1;

    pr = ((long (*)(unsigned long *))t[1])(&h);
    status("entry[1]", pr);
    put("entry[1] out ");
    puthex(h);
    put("\n");
    cfg.spawner = h;
    pthread_create(&th, 0, queue_watch, 0);
    r = ((long (*)(void *, unsigned long *))t[3])(&cfg, &s);
    status("entry[3]", r);
    put("entry[3] out ");
    puthex(s);
    put("\n");
    // Keep the device (and with it the group and the firmware) alive while the
    // log is read: the HAL sends its setup during the device's lifetime.
    if (!r && s) {
      const char *mp = want_buffer
                           ? argv[3]
                           : (argc > 4 ? argv[4] : getenv("HAL_MODEL"));
      void *model = 0;
      unsigned long mlen = 0;
      void *graph = 0;
      const char *mip = argc > 5 ? argv[5] : getenv("HAL_MODEL_INFO");
      void *model_info = 0;
      unsigned long model_info_len = 0;
      long st;

      if (!mp || !*mp) mp = "/vendor/etc/mini-fc-u8-dgc0.bin";
      put("model path ");
      put(mp);
      put("\n");
      if (read_file(mp, &model, &mlen) == 0) {
        /* entry[3]'s out is the HAL's LibDarwinnHal wrapper; its +8 is the
           platforms::darwinn::driver::VirtualDevice the C API calls take (the
           HAL entry[5] path dereferences the same field). The util's buffer
           factory is on that device, not on the wrapper (U616). */
        void *vd = s ? *(void **)((char *)s + 8) : 0;

        put("model bytes ");
        putdec((long)mlen);
        put("\ninner device ");
        puthex((unsigned long)vd);
        put("\n");
        if (!want_buffer && mip && *mip) {
          if (read_file(mip, &model_info, &model_info_len)) {
            put("cannot read HAL_MODEL_INFO\n");
            return;
          }
          put("model info bytes ");
          putdec((long)model_info_len);
          put("\n");
        }
        /* libedgetpu_util.so 0x13e558-0x13e670 rejects the explicit
           num_interpreters argument when it is non-positive. The stock HAL
           passes one (libdarwinn_hal.so 0x169e0c8). */
        g_graph_bytes = model;
        g_graph_bytes_len = mlen;
        if (want_buffer) {
          mini_rc = hal_register_graph_by_buffer(vd, model, (size_t)mlen, 0);
        } else {
          st = DarwinnApi2_VirtualDevice_RegisterGraph(
              vd, model, mlen, model_info, model_info_len, 1, 0, &graph);
          status("register graph", st);
          put("graph ");
          puthex((unsigned long)graph);
          put("\n");
        }
        if (graph || (want_infer && getenv("HAL_SECOND_MODEL"))) {
          if (graph) {
            put("inputs ");
            putdec(DarwinnApi2_Graph_NumInputTensors(graph));
            put(" outputs ");
            putdec(DarwinnApi2_Graph_NumOutputTensors(graph));
            put("\n");
            if (want_infer) mini_rc = mini_inference(vd, graph);
          }
          if (want_infer && getenv("HAL_SECOND_MODEL")) {
            const char *second_path = getenv("HAL_SECOND_MODEL");
            void *second_model = 0, *second_graph = 0;
            unsigned long second_len = 0;
            int i;

            if (read_file(second_path, &second_model, &second_len)) {
              put("cannot read the second model\n");
            } else {
              g_graph_bytes = second_model;
              g_graph_bytes_len = second_len;
              st = DarwinnApi2_VirtualDevice_RegisterGraph(
                  vd, second_model, second_len, 0, 0, 1, 0, &second_graph);
              status("register second graph", st);
              put("second graph ");
              puthex((unsigned long)second_graph);
              put("\n");
              if (second_graph) {
                int ni = DarwinnApi2_Graph_NumInputTensors(second_graph);
                int no = DarwinnApi2_Graph_NumOutputTensors(second_graph);
                put("second inputs ");
                putdec(ni);
                put(" outputs ");
                putdec(no);
                put("\n");
                for (i = 0; i < ni; i++) {
                  put("second input ");
                  putdec(i);
                  put(" bytes ");
                  putdec((long)DarwinnApi2_TensorInfo_SizeBytes(
                      graph_tensor(second_graph, 0, i)));
                  put("\n");
                }
                for (i = 0; i < no; i++) {
                  put("second output ");
                  putdec(i);
                  put(" bytes ");
                  putdec((long)DarwinnApi2_TensorInfo_SizeBytes(
                      graph_tensor(second_graph, 1, i)));
                  put("\n");
                }
              }
            }
          }
        }
      } else {
        put("cannot read the model\n");
      }
      {
        struct {
          long sec;
          long nsec;
        } ts = {!want_buffer && argc > 3 ? (long)argdec(argv[3]) : 20, 0};

        put("holding the device open\n");
        syscall(101, &ts, 0); /* nanosleep */
      }
    }
    return;
  }
  if (streq(argv[2], "call") && argc > 3) {
    unsigned idx = (unsigned)argdec(argv[3]);
    unsigned long a0 = argc > 4 ? argdec(argv[4]) : 0;
    unsigned long a1 = argc > 5 ? argdec(argv[5]) : 0;
    unsigned long a2 = argc > 6 ? argdec(argv[6]) : 0;
    long (*fn)(unsigned long, unsigned long, unsigned long) =
        (long (*)(unsigned long, unsigned long, unsigned long))t[idx];

    put("call [");
    putdec(idx);
    put("] ");
    puthex((unsigned long)fn);
    put("(");
    puthex(a0);
    put(" ");
    puthex(a1);
    put(" ");
    puthex(a2);
    put(")\n");
    r = fn(a0, a1, a2);
    status("returns", r);
    put("x0 ");
    puthex((unsigned long)r);
    put("\n");
    return;
  }
  put("halcall: unknown request\n");
}

int main(int argc, char **argv) {
  g_capture_only = getenv("HAL_CAPTURE_ONLY") != 0;
  g_iova_only = getenv("TPU_IOVA_ONLY") != 0;
  /* bionic heap pointer tagging (TBI): a handle that loses its top byte on
     the way back to free() aborts the process. M_BIONIC_SET_HEAP_TAGGING_LEVEL
     (-204) to M_HEAP_TAGGING_LEVEL_NONE (0); a bring-up tool, not a runtime. */
  if (getenv("TPU_NO_TAGGING")) {
    put("heap tagging off: ");
    putdec(mallopt(-204, 0));
    put("\n");
  }
  if (g_iova_only) put("TPU_IOVA_ONLY: no address substitution\n");
  /* The preload harness runs its DBA flow on a thread and returns from its
     constructor; this keeps the process (and the thread) alive while it
     works. The constructor cannot hold the process itself: it runs under
     g_dl_mutex (U427). */
  if (getenv("TPU_WAIT")) {
    put("tpu-wait: holding the process for the harness thread\n");
    for (;;) usleep(60000000);
  }
  if (argc > 1 && streq(argv[1], "raw")) {
    raw_mode();
    return 0;
  }
  if (argc > 1 && streq(argv[1], "seq")) {
    seq_mode(argc, argv);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "hold")) {
    hold_mode();
    return 0;
  }
  if (argc > 1 && streq(argv[1], "probe")) {
    probe_mode();
    return 0;
  }
  if (argc > 1 && streq(argv[1], "mapped")) {
    mapped_mode(argc > 2 ? (unsigned)argdec(argv[2]) : 11,
                argc > 3 ? (unsigned)argdec(argv[3]) : 0,
                argc > 4 ? argv[4] : 0,
                argc > 5 ? (unsigned)argdec(argv[5]) : 0,
                argc > 6 ? (unsigned)argdec(argv[6]) : 1);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "payload")) {
    payload_mode(argc > 2 ? (unsigned)argdec(argv[2]) : 11,
                 argc > 3 ? (unsigned)argdec(argv[3]) : 0);
    return 0;
  }
  if (argc > 4 && streq(argv[1], "setup")) {
    setup_mode(argv[2], argv[3], argv[4]);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "fwlog")) {
    int fd = open("/dev/edgetpu", 2);
    unsigned char *lg;
    int i;

    if (fd < 0)
      return 0;
    lg = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
    put("fwlog mmap ");
    puthex((unsigned long)lg);
    put(" head ");
    puthex(*(unsigned *)(lg + 0));
    put(" tail ");
    puthex(*(unsigned *)(lg + 0x40));
    put(" dropped ");
    putdec(*(unsigned *)(lg + 0x44));
    put("\nhex 0x80..0x200:\n");
    for (i = 0x80; i < 0x200; i += 16) {
      int k;
      puthex(i);
      put(": ");
      for (k = 0; k < 16; k++) {
        char b[3];
        b[0] = "0123456789abcdef"[(lg[i + k] >> 4) & 0xf];
        b[1] = "0123456789abcdef"[lg[i + k] & 0xf];
        b[2] = 0;
        put(b);
        put(" ");
      }
      put("\n");
    }
    fwlog_scan_g(lg);
    return 0;
  }
  if (argc > 2 && streq(argv[1], "fbsweep")) {
    fbsweep_mode(argv[2]);
    return 0;
  }
  if (argc > 2 && streq(argv[1], "elsweep")) {
    elsweep_mode(argv[2]);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "typesweep")) {
    typesweep_mode();
    return 0;
  }
  if (argc > 2 && streq(argv[1], "e12sweep")) {
    e12sweep_mode(argv[2]);
    return 0;
  }
  if (argc > 2 && streq(argv[1], "codesweep")) {
    codesweep_mode(argv[2]);
    return 0;
  }
  if (argc > 2 && streq(argv[1], "t10sweep")) {
    t10sweep_mode(argv[2]);
    return 0;
  }
  if (argc > 2 && streq(argv[1], "magic")) {
    magic_mode(argv[2]);
    return 0;
  }
  if (argc > 2 && streq(argv[1], "gate2")) {
    gate2_mode(argv[2]);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "cmdsweep")) {
    cmdsweep_mode(argc > 2 ? argv[2] : 0);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "bytesweep")) {
    bytesweep_mode(argc > 2 ? argv[2] : 0);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "elemsweep")) {
    elemsweep_mode(argc > 2 ? argv[2] : 0);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "kcistate")) {
    kci_state_mode();
    return 0;
  }
  if (argc > 1 && streq(argv[1], "kciv")) {
    g_kci_probe = 2;
    elemsweep_mode(argc > 2 ? argv[2] : 0);
    return 0;
  }
  if (argc > 1 && streq(argv[1], "kcisweep")) {
    g_kci_probe = 1;
    elemsweep_mode(argc > 2 ? argv[2] : 0);
    return 0;
  }
  // "hal": dump the stock HAL function table and exit. Touches no device, so
  // it is safe to run without a fresh boot.
  if (argc > 3 && streq(argv[1], "scratch")) {
    scratch_mode((unsigned)argdec(argv[2]), (unsigned)argdec(argv[3]));
    return 0;
  }
  if (argc > 2 && streq(argv[1], "halcall")) {
    halcall_mode(argc, argv);
    return mini_rc < 0 ? 0 : mini_rc;
  }
  if (argc > 1 && streq(argv[1], "hal")) {
    void **t = hal_functions();
    unsigned long base = (unsigned long)g_hal_functions - 0x16946ecUL;
    int i;

    put("hal table ");
    puthex((unsigned long)t);
    put(" base ");
    puthex(base);
    put(" version ");
    putdec((long)(unsigned)((unsigned *)t)[0]);
    put("\n");
    for (i = 0; i < 24; i++) {
      unsigned long v = (unsigned long)t[i];

      put("  [");
      putdec(i);
      put("] ");
      puthex(v);
      if (v > base) {
        put("  off ");
        puthex(v - base);
      }
      put("\n");
    }
    return 0;
  }
  static const char *const paths[] = {"/dev/edgetpu"};
  void *dev = 0, *vd, *factory, *graph = 0;
  DarwinnApi2Buffer *buffer = 0;
  long st, size;

  if (argc < 2) {
    put("usage: edgetpu-run MODEL\n");
    return 2;
  }

  int fd = open(argv[1], 0);
  if (fd < 0) {
    put("cannot open ");
    put(argv[1]);
    put("\n");
    return 2;
  }
  size = lseek(fd, 0, 2);
  lseek(fd, 0, 0);
  char *model = malloc((size_t)size);
  if (!model || read(fd, model, (size_t)size) != size) {
    put("cannot read the model\n");
    return 2;
  }
  close(fd);
  put("model bytes: ");
  putdec(size);
  put("\n");

  // The load base of the runtime for a debugger: the library's symbol address
  // minus its file offset (0xf07a0) is where the ELF was mapped.
  put("runtime create fn: ");
  puthex((unsigned long)&DarwinnDelegate_CreateVirtualDevice);
  put("\n");

  // With a second argument "waitdbg" the client stops itself here so gdb can
  // attach and set breakpoints in the runtime before it creates the device.
  if (argc > 2 && argv[2][0] == 'w') {
    put("debug stop\n");
    syscall(129, syscall(172), 19);
  }

  // The runtime builds the virtual device from a device spec: platform, flags,
  // die index, priority, device paths and how many. Ask the runtime for its own
  // default spec instead of hardcoding one; the paths it hands back are what it
  // parses to decide how many chips the device has.
  int sa0 = 0, sa2 = 0, sa3 = 0, sa5 = 0;
  char sa1 = 0;
  const char **dpaths = 0;

  put("call get default device spec\n");
  st = DarwinnDelegate_GetDefaultDeviceSpec(&sa0, &sa1, &sa2, &sa3, &dpaths,
                                            &sa5);
  status("default device spec status", st);
  put("spec: ");
  putdec(sa0);
  put(" ");
  putdec(sa1);
  put(" ");
  putdec(sa2);
  put(" ");
  putdec(sa3);
  put(" paths ");
  putdec(sa5);
  put("\n");
  for (int i = 0; i < sa5 && i < 8 && dpaths; i++) {
    put("  path: ");
    put(dpaths[i]);
    put("\n");
  }

  // The runtime clears firmware_setup_done_ when it releases its firmware
  // wakelock, and only sends the firmware "setup" command when that flag is
  // clear. A failed create still releases the wakelock, so retry: a later
  // attempt can send the setup command the first one skipped.
  for (int attempt = 1; attempt <= 3 && !dev; attempt++) {
    put("call create device, attempt ");
    putdec(attempt);
    put("\n");
    st = DarwinnDelegate_CreateVirtualDevice(sa0, sa1, sa2, sa3, dpaths, sa5,
                                             &dev);
    status("create device status", st);
    dump_maps();
    put("device: ");
    puthex((unsigned long)dev);
    put("\n");
  }
  if (!dev) return 1;

  put("call get virtual device\n");
  vd = DarwinnDelegate_EdgeTpuDevice_GetVirtualDevice(dev);
  put("virtual device: ");
  puthex((unsigned long)vd);
  put("\n");
  if (!vd) return 1;

  /* TPU_INFER: register with util's replicated memory option and buffer
     options (NULL options fault in AllocateBuffer, F3), then run the mini
     request. Every object here comes from libedgetpu_util.so; the HAL's
     VirtualDevice (halcall) is the HAL's own static copy of the driver, and
     util's C wrappers reach its buffer factory through mismatched vtable
     slots (F2, 2026-12-02). */
  if (getenv("TPU_INFER")) {
    if (hal_register_graph_by_buffer(vd, model, (size_t)size, &graph) || !graph)
      return 1;
    if (getenv("TPU_SERVE")) return serve_inference(vd, graph);
    if (getenv("TPU_INPUT")) return tensor_inference(vd, graph);
    return mini_inference(vd, graph);
  }

  put("call get buffer factory\n");
  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  put("buffer factory: ");
  puthex((unsigned long)factory);
  put("\n");
  if (!factory) return 1;

  put("call allocate buffer\n");
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, 0, 0, (size_t)size,
                                               &buffer);
  status("allocate status", st);
  put("buffer: ");
  puthex((unsigned long)buffer);
  put("\n");
  if (!buffer) return 1;

  put("call copy\n");
  st = DarwinnApi2_Buffer_CopyFrom(buffer, model, (size_t)size, 0);
  status("copy status", st);

  put("call register graph\n");
  /* The first integer is num_interpreters; zero is rejected at
     libedgetpu_util.so 0x13e558-0x13e670. */
  st = DarwinnApi2_VirtualDevice_RegisterGraphByBuffer(vd, buffer, 0, 1, 0,
                                                       &graph);
  DarwinnApi2_Buffer_Free(buffer);
  status("register graph status", st);
  put("graph: ");
  puthex((unsigned long)graph);
  put("\n");
  if (!graph) return 1;

  put("inputs: ");
  putdec(DarwinnApi2_Graph_NumInputTensors(graph));
  put("\noutputs: ");
  putdec(DarwinnApi2_Graph_NumOutputTensors(graph));
  put("\n");

  return 0;
}
