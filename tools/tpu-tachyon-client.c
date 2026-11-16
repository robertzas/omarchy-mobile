// SPDX-License-Identifier: MIT
// tpu-tachyon-client: drive libedgetpu_tachyon.google.so's C API.
//
// ABI, read from the library's own disassembly (U480):
//   AStatus *TachyonComputeService_create(const Config *cfg, void **out);
//     cfg = { void *cookie, void (*onUnlinked)(void *), void *death_cookie }
//     (x0 is the config and x1 the out slot: 0x108f8 str x21,[x20]).
//   void *TachyonComputeSessionConfig_create(void);        // 0x28 bytes
//   void TachyonComputeSessionConfig_setPrivileged(void *, int); // byte 0
//   AStatus *TachyonComputeService_createSession(void *svc, void *cfg,
//                                                void *ret);
//     svc is the object create() returned; ret receives CreateSessionReturn.
//
// The client is bionic, so it runs in the vendor chroot with the phone's
// linker and resolves the service through libbinder_ndk like the service's
// own registerLazyService did.
typedef unsigned long size_t;
extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern long write(int, const void *, size_t);
extern void *dlsym(void *, const char *);
extern void *dlopen(const char *, int);
extern void *memset(void *, int, size_t);

struct structors_array {
  void (**preinit_array)(void);
  size_t preinit_array_size;
  void (**init_array)(void);
  size_t init_array_size;
  void (**fini_array)(void);
  size_t fini_array_size;
};
struct structors_array structors;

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

static void put(const char *s) {
  size_t n = 0;
  while (s[n]) n++;
  write(1, s, n);
}

static void puthex(unsigned long v) {
  char b[18];
  int i = 17;
  b[i--] = 0;
  do {
    b[i--] = "0123456789abcdef"[v & 0xf];
    v >>= 4;
  } while (v);
  put("0x");
  put(b + i + 1);
}

static void putdec(long v) {
  char b[24];
  int i = 23;
  unsigned long u = v < 0 ? (unsigned long)-v : (unsigned long)v;
  b[i--] = 0;
  do {
    b[i--] = '0' + (u % 10);
    u /= 10;
  } while (u);
  if (v < 0) b[i--] = '-';
  put(b + i + 1);
}

static void on_unlinked(void *cookie) {
  (void)cookie;
}

struct tachyon_cfg {
  void *cookie;
  void (*on_unlinked)(void *);
  void *death_cookie;
};

int main(int argc, char **argv) {
  int privileged = !(argc > 1 && argv[1][0] == '0');
  void *h;
  void *(*create)(void *, void **);
  void *(*cfg_create)(void);
  void (*set_priv)(void *, int);
  void *(*create_session)(void *, void *, void *);
  int (*status_is_ok)(void *);
  const char *(*status_msg)(void *);
  struct tachyon_cfg cfg;
  void *svc = 0;
  void *st = 0;
  unsigned char ret[256];
  unsigned long *w = (unsigned long *)ret;
  int i;

  h = dlopen("/vendor/lib64/libedgetpu_tachyon.google.so", 2);
  put("dlopen "); puthex((unsigned long)h); put("\n");
  if (!h) return 1;
  create = (void *(*)(void *, void **))dlsym(
      h, "TachyonComputeService_create");
  cfg_create = (void *(*)(void))dlsym(h, "TachyonComputeSessionConfig_create");
  set_priv = (void (*)(void *, int))dlsym(
      h, "TachyonComputeSessionConfig_setPrivileged");
  create_session = (void *(*)(void *, void *, void *))dlsym(
      h, "TachyonComputeService_createSession");
  put("create "); puthex((unsigned long)create); put("\n");
  put("cfg_create "); puthex((unsigned long)cfg_create); put("\n");
  put("set_priv "); puthex((unsigned long)set_priv); put("\n");
  put("create_session "); puthex((unsigned long)create_session); put("\n");
  if (!create || !cfg_create || !set_priv || !create_session) return 1;

  {
    /* AStatus helpers live in libbinder_ndk; use them only to explain a
     * failure, never as the pass signal. */
    void *bn = dlopen("libbinder_ndk.so", 2);
    if (bn) {
      status_is_ok = (int (*)(void *))dlsym(bn, "AStatus_isOk");
      status_msg = (const char *(*)(void *))dlsym(bn, "AStatus_getMessage");
    }
  }

  cfg.cookie = &cfg;
  cfg.on_unlinked = on_unlinked;
  cfg.death_cookie = &cfg;
  put("calling create\n");
  st = create(&cfg, &svc);
  put("create -> status "); puthex((unsigned long)st);
  put(" service "); puthex((unsigned long)svc); put("\n");
  if (!svc) {
    if (status_is_ok && status_msg) {
      put("  ok "); putdec(status_is_ok(st));
      put(" msg ");
      if (status_msg(st)) put(status_msg(st));
      put("\n");
    }
    put("no service object; stop\n");
    return 1;
  }
  {
    void *scfg = cfg_create();
    put("cfg "); puthex((unsigned long)scfg); put("\n");
    put("privileged "); putdec(privileged); put("\n");
    set_priv(scfg, privileged);
    memset(ret, 0, sizeof ret);
    put("calling createSession\n");
    st = create_session(svc, scfg, ret);
    put("createSession -> status "); puthex((unsigned long)st); put("\n");
    if (st && status_is_ok && status_msg) {
      put("  ok "); putdec(status_is_ok(st));
      put(" msg ");
      if (status_msg(st)) put(status_msg(st));
      put("\n");
    }
    for (i = 0; i < 12; i++) {
      put("  ret["); putdec(i); put("] "); puthex(w[i]); put("\n");
    }
  }
  return 0;
}
