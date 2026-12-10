// SPDX-License-Identifier: MIT
// tpu-vii: submit a list of VII commands to the janeiro firmware in one
// power-up, from a mapped page per command.
//
// Measured facts this tool is built on (TPU-PLAN rev 108, U540-U544):
//   * One open powers the island, and only once per boot. A process that keeps
//     the fd open can submit many commands, so a whole runbook fits in one
//     reboot.
//   * The element's input buffer is any iova in the firmware's window
//     [0x11000000, 0xFFFFFFFF]; a host page mapped with EDGETPU_MAP_BUFFER
//     works (the old one-payload-per-boot kci_lowmem page is not needed).
//   * The payload of the type-5 setup names the 16 MiB global scratch. After
//     the setup the firmware owns that scratch and its allocator overwrites
//     anything put there, so command payloads and the model must live in
//     separate mappings (U542).
//   * EDGETPU_SYNC_BUFFER takes the *start* of a mapping; a sync at an offset
//     inside a bigger mapping fails, and the firmware then reads whatever is
//     in RAM (a zeroed page reads as command type 0). Every submitted page is
//     therefore its own mapping (U544).
//
// Usage, inside the vendor chroot through tpu-exec.py:
//   tpu-vii SETUP.bin CMD1.bin [CMD2.bin ...]
//
// Environment:
//   VII_SCRATCH  scratch size, hex (default 0x1000000)
//   VII_SCADDR   expected scratch iova, hex (default 0xfe000000)
//   VII_BLOB     model/parameter region size, hex (default 0x800000)
//   VII_BADDR    expected blob iova, hex (default 0 = accept and print)
//   VII_COPY     HOSTFILE@OFFSET[,HOSTFILE@OFFSET...]: copied into the blob
//                region before the commands (offset hex, blob-relative)
//   VII_SCOPY    HOSTFILE@OFFSET[,HOSTFILE@OFFSET...]: copied into the global
//                scratch after the setup (offset hex, scratch-relative)
//   VII_CODE     element code u32 at +8 (default 5, the working setup's value)
//   VII_T10      element byte +10 (default 11, the stock HAL's priority)
//   VII_HOLD     seconds to stay alive after the last command (default 3)
//   VII_SETUP_DUMMY  1: deliver the setup from the first mapped page (the
//                known-good layout, U545) instead of one of its own
//   VII_SETUP_FIRST  1: map the setup's page before the scratch and the blob
//   VII_SETUP_CODE   element code u32 at +8 for the setup only (0 = VII_CODE)
//   VII_SYNC_SETUP   1: sync the setup's dummy page before submitting it
//                (default 0: the known-good run did not, U547)
//   VII_SYNC_MAP     0: leave every page mapping unsynced before its submit
//   VII_MAPFLAGS     EDGETPU_MAP_BUFFER flags (default 0). Bits [8:5] are the
//                PBHA value (U550). The mapping's flags are printed by the
//                driver's mmu_map line.
//   VII_SETUP_PHYS   hex address: submit the setup from this address without
//                mapping anything, for a payload the driver already put at a
//                firmware-readable physical address (`kci_lowmem`, U551).
//   VII_SETUP_IN_SCRATCH  hex offset: copy the setup into the mapped scratch
//                at this offset and submit it from there (the only addresses
//                that ever delivered a payload were inside the scratch, U549)
//   VII_PHYS     1: put every payload (setup and commands) on the driver's
//                kci_lowmem page and submit it from that page's *physical*
//                address. The firmware reads a VII payload at a physical
//                address, not an iova (U551).
//   VII_SETUP_OPTIONAL  1: after a refused setup, go on to the commands (for a
//                firmware that answers "Setup is already done", U551).
//   VII_PATCH    off:value[,off:value...] hex: bytes patched into every
//                provisioned payload (4 bytes for <= 8 digits, 8 for more).
//                The setup does not read field 0 (0x1c), so it is safe there.
//   VII_SETUP_SWEEP  1: try setup element codes 0..7 in one run and stop at the
//                first accepted (the firmware's "CopyData" message says code 5
//                is a command, not the setup; U555).
//   VII_CMD_SWEEP  1: submit the first command with element codes 0..7, to find
//                the code the firmware dispatches (U556).
//   VII_TYPE_SWEEP  1: after the setup, submit the setup payload with its field
//                1 (byte 0x1b: the table's vtable puts field 1 at table+7; 0x1c
//                is field 0's u32) set to 1..7. The gate dispatches on that
//                field, and a handler that parses its own fields logs a line
//                that names the type (S3a, U557).
//   VII_TYPE_FIRST / VII_TYPE_LAST  the sweep's range (default 1..7). One
//                type per boot: a handler that crashes resets the A32.

/* The driver's bring-up page: write kci_payload, allocate kci_lowmem, read the
 * physical address back (see edgetpu-fs.c, U551). */
#define KCI_PAYLOAD "/sys/kernel/debug/edgetpu/janeiro/kci_payload"
#define KCI_LOWMEM "/sys/kernel/debug/edgetpu/janeiro/kci_lowmem"
typedef unsigned long size_t;

/* VII_DGD0EARLY: the DGD0 page mapped before the 16 MiB scratch, at the top
 * of the host window (U596). The firmware allocator owns the pages around
 * the scratch; the top is outside its heap and the A32 may read it. */
static unsigned char *g_dgd_page;
static unsigned long g_dgd_dev;

extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern int open(const char *, int, ...);
extern int close(int);
extern long syscall(long, ...);
extern long write(int, const void *, size_t);
extern long read(int, void *, size_t);
extern void *mmap(void *, size_t, int, int, int, long);
extern char *getenv(const char *);
extern int usleep(unsigned int);
extern int *__errno(void);

static void put(const char *s);
static void putdec(long v);
static void puthex(unsigned long v);

static void puterrno(const char *what, long r) {
  put(what);
  put(" -> ");
  putdec(r);
  put(" errno ");
  putdec(*__errno());
  put("\n");
}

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

static unsigned char *g_csr, *g_cq, *g_rq, *g_log;
static unsigned g_idx;
static unsigned long g_mapflags;

static void put(const char *s) {
  size_t n = 0;
  while (s[n]) n++;
  write(1, s, n);
}

static void puthex(unsigned long v) {
  char b[20];
  int i = 19;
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
  int i = 23;
  unsigned long u = v < 0 ? (unsigned long)-v : (unsigned long)v;
  b[i--] = 0;
  do {
    b[i--] = '0' + (u % 10);
    u /= 10;
  } while (u);
  if (v < 0) b[i--] = '-';
  put(&b[i + 1]);
}

static unsigned long hexstr(const char *s) {
  unsigned long v = 0;
  int any = 0;
  if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) s += 2;
  for (; *s; s++) {
    int d;
    if (*s >= '0' && *s <= '9') d = *s - '0';
    else if (*s >= 'a' && *s <= 'f') d = *s - 'a' + 10;
    else if (*s >= 'A' && *s <= 'F') d = *s - 'A' + 10;
    else break;
    v = v * 16 + (unsigned long)d;
    any = 1;
  }
  return any ? v : (unsigned long)-1;
}

static unsigned long envhex(const char *name, unsigned long dflt) {
  const char *s = getenv(name);
  unsigned long v;
  if (!s || !*s) return dflt;
  v = hexstr(s);
  return v == (unsigned long)-1 ? dflt : v;
}

static unsigned envu(const char *name, unsigned dflt) {
  const char *s = getenv(name);
  unsigned v = 0;
  int any = 0;
  if (!s || !*s) return dflt;
  for (; *s >= '0' && *s <= '9'; s++) {
    v = v * 10 + (unsigned)(*s - '0');
    any = 1;
  }
  return any ? v : dflt;
}

static long slurp(const char *path, void *dst, size_t max) {
  int fd = open(path, 0);
  size_t done = 0;
  if (fd < 0) return -1;
  while (done < max) {
    long n = read(fd, (char *)dst + done, max - done);
    if (n <= 0) break;
    done += (size_t)n;
  }
  close(fd);
  return (long)done;
}

static int map_buffer(int fd, void *host, size_t size, unsigned long *dev) {
  unsigned long m[4];
  long r;

  m[0] = (unsigned long)host;
  m[1] = size;
  m[2] = 0;
  m[3] = g_mapflags;
  r = syscall(29, fd, 0xc020ed00, m);
  *dev = m[2];
  return (int)r;
}

static int sync_buffer(int fd, unsigned long dev, unsigned size) {
  struct {
    unsigned long dev, size, off;
    unsigned die, flags;
  } s;

  s.dev = dev;
  s.size = size;
  s.off = 0;
  s.die = 0;
  s.flags = 1; /* DMA_TO_DEVICE */
  return (int)syscall(29, fd, 0x4020ed10, &s);
}

// Map one host page, fill it from a file, sync it and return its iova. Each
// page is its own mapping because the driver's sync ioctl needs a mapping's
// start, not an offset inside one (U544).
static long page_from_file(int fd, const char *path, unsigned long *dev,
                           unsigned char **page) {
  unsigned char *p = mmap(0, 0x1000, 3, 0x22, -1, 0);
  long n;
  int i;

  if ((long)p < 0) return -2;
  for (i = 0; i < 0x1000; i++) p[i] = 0;
  n = slurp(path, p, 0x1000);
  if (n <= 0) return -1;
  if (map_buffer(fd, p, 0x1000, dev) != 0 || !*dev) return -3;
  /* The sync is optional: the known-good setup (U545) was submitted from a
   * page that was never synced, and a sync on a one-page mapping is the one
   * call those runs did not make (U547). */
  if (envu("VII_SYNC_MAP", 1) && sync_buffer(fd, *dev, 0x1000) != 0)
    return -4;
  *page = p;
  return n;
}

// Put a payload on the driver's lowmem page and return the page's physical
// address: the firmware reads a VII element's payload at a physical address,
// and this is the only page whose address userspace can learn (U551).
static int hexdig(int c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// VII_PATCH=off:value[,off:value...] (hex). A value of 8 digits or fewer is
// written as 4 bytes, a longer one as 8, so a u32 field and a u64 address can
// both be patched.
/* VII_PATCH is for the command payloads, never for the setup: the setup's
 * field 2 is the scratch vector, and a type-3 command's field 2 is a single
 * {base,size} struct (U562). */
static int g_patch_off;

static void apply_patches(unsigned char *buf, long n) {
  const char *c = getenv("VII_PATCH");

  if (g_patch_off) return;
  while (c && *c) {
    unsigned long off = 0, val = 0;
    int digits = 0, width, i;

    while (*c && *c != ':') {
      int d = hexdig(*c);
      if (d < 0) return;
      off = off * 16 + (unsigned long)d;
      c++;
    }
    if (*c != ':') return;
    c++;
    while (*c && *c != ',') {
      int d = hexdig(*c);
      if (d < 0) return;
      val = val * 16 + (unsigned long)d;
      digits++;
      c++;
    }
    if (*c == ',') c++;
    width = digits > 8 ? 8 : 4;
    if (off + (unsigned long)width > (unsigned long)n) continue;
    for (i = 0; i < width; i++) buf[off + i] = (unsigned char)(val >> (8 * i));
  }
}

/* VII_LOWPATCH=off:delta[:width],... writes the low page's physical base plus
 * the graph offset plus delta at off, as a u32 (width 4) or u64 (8).
 * VII_LOWSIZE=off:value,... writes a static u32. A DGD0 element's executable
 * and model-info addresses are offsets into the graph, and the page's address
 * is only known once the driver has allocated it (U585). */
static void patch_low(unsigned char *buf, unsigned long n,
                      unsigned long lphys, unsigned long goff) {
  const char *c = getenv("VII_LOWPATCH");

  while (c && *c) {
    unsigned long off = 0, delta = 0, v;
    int width = 8, i;

    while (*c && *c != ':') {
      int d = hexdig(*c);
      if (d < 0) return;
      off = off * 16 + (unsigned long)d;
      c++;
    }
    if (*c != ':') return;
    c++;
    while (*c && *c != ':' && *c != ',') {
      int d = hexdig(*c);
      if (d < 0) return;
      delta = delta * 16 + (unsigned long)d;
      c++;
    }
    if (*c == ':') {
      c++;
      width = 0;
      while (*c && *c != ',') {
        int d = hexdig(*c);
        if (d < 0) return;
        width = width * 16 + d;
        c++;
      }
    }
    if (*c == ',') c++;
    if (width != 4 && width != 8) continue;
    v = lphys + goff + delta;
    if (off + (unsigned long)width > n) continue;
    for (i = 0; i < width; i++) buf[off + i] = (unsigned char)(v >> (8 * i));
  }
  c = getenv("VII_LOWSIZE");
  while (c && *c) {
    unsigned long off = 0, val = 0;
    int i;

    while (*c && *c != ':') {
      int d = hexdig(*c);
      if (d < 0) return;
      off = off * 16 + (unsigned long)d;
      c++;
    }
    if (*c != ':') return;
    c++;
    while (*c && *c != ',') {
      int d = hexdig(*c);
      if (d < 0) return;
      val = val * 16 + (unsigned long)d;
      c++;
    }
    if (*c == ',') c++;
    if (off + 4 <= n)
      for (i = 0; i < 4; i++) buf[off + i] = (unsigned char)(val >> (8 * i));
  }
}

static long provision_payload(const char *path, unsigned off, int val,
                              unsigned long *phys) {
  static unsigned char buf[4096];
  char b[32];
  long n, r;
  int fd;

  n = slurp(path, buf, sizeof(buf));
  if (n <= 0) return -1;
  if (val >= 0 && off < (unsigned)n) buf[off] = (unsigned char)val;
  apply_patches(buf, n);
  fd = open(KCI_PAYLOAD, 1);
  if (fd < 0) return -2;
  r = write(fd, buf, (size_t)n);
  close(fd);
  if (r != n) return -3;
  fd = open(KCI_LOWMEM, 1);
  if (fd < 0) return -4;
  r = write(fd, "4096\n", 5);
  close(fd);
  if (r != 5) return -5;
  fd = open(KCI_LOWMEM, 0);
  if (fd < 0) return -6;
  r = read(fd, b, sizeof(b) - 1);
  close(fd);
  if (r <= 0) return -7;
  b[r] = 0;
  *phys = hexstr(b);
  if (*phys == (unsigned long)-1) return -8;
  return n;
}

static long provision_phys(const char *path, unsigned long *phys) {
  return provision_payload(path, 0, -1, phys);
}

static int fmtdec(char *b, unsigned long v) {
  char t[24];
  int i = 0, j = 0;

  do {
    t[i++] = (char)('0' + (int)(v % 10));
    v /= 10;
  } while (v);
  while (i) b[j++] = t[--i];
  b[j++] = '\n';
  return j;
}

/* Put a payload and a graph in one DMA32 page: the payload at offset 0, the
 * graph at graph_off, with the payload's graph base (a u64 at VII_LOWGFIELD,
 * default 0x64) set to the page's physical address + graph_off. The firmware
 * reads both at their physical addresses, and a DMA32 page is above
 * 0x11000000 in practice, which RegisterGraph's memory check requires (U567).
 * The driver frees the old page on each kci_lowmem write, so the page is
 * re-allocated until the allocator returns the same one; only then does the
 * content name the address it is actually at. */
static long provision_lowpage(int devfd, const char *payload_path,
                              const char *graph_path, unsigned long graph_off,
                              unsigned long *phys, unsigned long *payload_len) {
  static unsigned char buf[8 * 1024 * 1024 + 0x1000];
  unsigned long total, field = envhex("VII_LOWGFIELD", 0x64);
  unsigned long field2 = envhex("VII_LOWGFIELD2", 0x74);
  const char *dg = getenv("VII_LOWDGD0");
  const char *dgdevs = getenv("VII_DGD0DEV");
  unsigned char dgd[4096];
  unsigned char *dgp = 0;
  unsigned long dglen = 0, dgd_dev = 0;
  char b[32];
  long n, g, w;
  int fd, i, tries;

  n = slurp(payload_path, buf, 0x1000);
  if (n <= 0) return -1;
  if (graph_off < (unsigned long)n || graph_off >= sizeof(buf)) return -2;
  g = slurp(graph_path, buf + graph_off, sizeof(buf) - graph_off);
  if (g <= 0) return -3;
  total = graph_off + (unsigned long)g;
  if (field + 8 > (unsigned long)n) return -4;
  if (field2 + 4 > (unsigned long)n) return -13;
  if (dgdevs) {
    /* The vector is already in a device-window scratch (0x101xxxxx):
     * the driver's kci_scratch, filled through kci_payload/kci_send. Its
     * length word is at dgd_dev and the DGD0 follows. */
    dgd_dev = envhex("VII_DGD0DEV", 0) + envhex("VII_DGD0OFF", 0);
    if (!dgd_dev) return -14;
    put("vii: dgd0 device vector ");
    puthex(dgd_dev);
    put("\n");
  } else if (dg) {
    dglen = (unsigned long)slurp(dg, dgd, sizeof(dgd));
    if (dglen == 0 || dglen + 4 > 0x1000) return -14;
    if (g_dgd_page) {
      dgp = g_dgd_page;
      dgd_dev = g_dgd_dev;
    } else {
      dgp = mmap(0, 0x1000, 3, 0x22, -1, 0);
      if ((long)dgp < 0) return -14;
      if (map_buffer(devfd, dgp, 0x1000, &dgd_dev) != 0 || !dgd_dev) return -14;
    }
    for (i = 0; i < 4; i++) dgp[8 + i] = (unsigned char)(dglen >> (8 * i));
    for (i = 0; i < (int)dglen; i++) dgp[12 + i] = dgd[i];
    if (sync_buffer(devfd, dgd_dev, 0x1000) != 0) return -14;
    put("vii: dgd0 page ");
    puthex(dgd_dev);
    put("\n");
  }
  *payload_len = (unsigned long)n;
  *phys = 0;
  for (tries = 0; tries < 10; tries++) {
    unsigned long prev;

    if (tries) {
      unsigned long v = *phys + graph_off;

      for (i = 0; i < 8; i++) buf[field + i] = (unsigned char)(v >> (8 * i));
      patch_low(buf, total, *phys, graph_off);
      if (dg || dgdevs) {
        unsigned long vec = dgd_dev + (dgp ? 8 : 0);
        unsigned long rel = vec - (*phys + field2);

        /* The device window (0x101xxxxx) can be below the low page, so
         * the field2 uoffset is negative; write its low 32 bits. Whether
         * the firmware sign-extends it is the R8 question. */
        put("vii: dgd0 field2 offset ");
        puthex((unsigned long)(unsigned)rel);
        put("\n");
        for (i = 0; i < 4; i++) buf[field2 + i] = (unsigned char)(rel >> (8 * i));
        if (dgp) {
          unsigned long gphys = *phys + graph_off;

          if (!envu("VII_DGD0NOFIX", 0)) {
            unsigned long gsz = (unsigned long)g;
            unsigned long midelta = envhex("VII_LOWMIDELTA", 0);
            unsigned long misize = envhex("VII_LOWMISIZE", 0);
            unsigned long ebase, esize;

            if (midelta >= gsz) return -17;
            ebase = gphys + midelta;
            esize = misize ? misize : (gsz - midelta);
            /* DGD0 file: element f2 Buffer base 0x48, size 0x50; entry f2
             * Buffer base 0x7c, size 0x84. The old 0x44/0x4c wrote the
             * graph base into the element size and left the base zero. */
            for (i = 0; i < 8; i++) {
              dgp[12 + 0x48 + i] = (unsigned char)(gphys >> (8 * i));
              dgp[12 + 0x7c + i] = (unsigned char)(ebase >> (8 * i));
            }
            for (i = 0; i < 4; i++) {
              dgp[12 + 0x50 + i] = (unsigned char)(gsz >> (8 * i));
              dgp[12 + 0x84 + i] = (unsigned char)(esize >> (8 * i));
            }
          }
          /* VII_DGDPATCH=off:delta[:width],...: write gphys+delta into the
           * DGD0 at off (relative to the DGD0 start). The stock registration
           * info repeats one Buffer per interpreter/cluster, so a three-
           * cluster graph needs three element and three entry addresses. */
          {
            const char *dp = getenv("VII_DGDPATCH");

            while (dp && *dp) {
              unsigned long off = 0, delta = 0, v;
              int width = 8;

              while (*dp && *dp != ':') {
                int hd = hexdig(*dp);
                if (hd < 0) { dp = 0; break; }
                off = off * 16 + (unsigned long)hd;
                dp++;
              }
              if (!dp || *dp != ':') break;
              dp++;
              while (*dp && *dp != ':' && *dp != ',') {
                int hd = hexdig(*dp);
                if (hd < 0) { dp = 0; break; }
                delta = delta * 16 + (unsigned long)hd;
                dp++;
              }
              if (!dp) break;
              if (*dp == ':') {
                dp++;
                width = 0;
                while (*dp && *dp != ',') {
                  int hd = hexdig(*dp);
                  if (hd < 0) { dp = 0; break; }
                  width = width * 16 + hd;
                  dp++;
                }
                if (!dp) break;
              }
              if (*dp == ',') dp++;
              if (width != 4 && width != 8) continue;
              if (off + (unsigned long)width > dglen) continue;
              v = gphys + delta;
              for (i = 0; i < width; i++)
                dgp[12 + off + i] = (unsigned char)(v >> (8 * i));
            }
          }
          if (sync_buffer(devfd, dgd_dev, 0x1000) != 0) return -16;
        }
      }
    }
    fd = open(KCI_PAYLOAD, 1);
    if (fd < 0) return -5;
    w = write(fd, buf, total);
    close(fd);
    if (w != (long)total) return -6;
    w = fmtdec(b, total);
    fd = open(KCI_LOWMEM, 1);
    if (fd < 0) return -7;
    if (write(fd, b, (size_t)w) != w) {
      close(fd);
      return -8;
    }
    close(fd);
    fd = open(KCI_LOWMEM, 0);
    if (fd < 0) return -9;
    w = read(fd, b, sizeof(b) - 1);
    close(fd);
    if (w <= 0) return -10;
    b[w] = 0;
    prev = hexstr(b);
    if (prev == (unsigned long)-1) return -11;
    if (tries && prev == *phys) break;
    *phys = prev;
  }
  if (tries == 10) return -12;
  if (dg && dgp) {
    for (i = 0; i < 4; i++) dgp[8 + i] = (unsigned char)(dglen >> (8 * i));
    if (sync_buffer(devfd, dgd_dev, 0x1000) != 0) return -16;
  }
  return (long)total;
}

static unsigned ring_used(void) {
  return g_log ? (*(unsigned *)(g_log + 0x40) & 0xffff) : 0;
}

static void ring_dump(unsigned from, unsigned to) {
  unsigned i = from;

  if (!g_log || to <= from) return;
  if (to - from > 0x8000) to = from + 0x8000;
  while (i < to) {
    unsigned j = i;
    int n = 0;

    if (g_log[i] < 32 || g_log[i] > 126) {
      i++;
      continue;
    }
    for (j = i; j < to && g_log[j] >= 32 && g_log[j] <= 126; j++) n++;
    if (n > 12) {
      put("  ring ");
      write(1, g_log + i, (size_t)n);
      put("\n");
    }
    i = j + 1;
  }
}

static unsigned g_last[6];

// Every element needs seq = g_idx + 1 at submit time (vii_tracker.h:465), and
// the response belongs to the submitted slot: read it before g_idx advances
// (U537).
static void submit_elem(int fd, unsigned char *elem, unsigned long addr,
                        unsigned size) {
  unsigned char *e = g_cq + (g_idx % 512) * 48;
  volatile unsigned *rq = (volatile unsigned *)(g_rq + (g_idx % 512) * 24);
  struct {
    long s, ns;
  } ts = {0, 1000000};
  unsigned prev = ring_used();
  int k, w;

  /* The queue memory is not zeroed between boots: a response left in this
   * slot by an earlier boot can echo the seq we are about to send, and the
   * wait below would then pass on stale data (U559). Clear it first. */
  for (k = 0; k < 6; k++) rq[k] = 0;
  for (k = 0; k < 48; k++) e[k] = elem[k];
  *(unsigned long *)(e + 0) = g_idx + 1;
  *(unsigned long *)(e + 16) = addr;
  *(unsigned *)(e + 24) = size;
  *(unsigned long *)(e + 32) = addr;
  *(unsigned *)(e + 40) = size;
  *(volatile unsigned *)(g_csr + 12) = g_idx + 1;
  *(volatile unsigned *)(g_csr + 0) = 1;
  for (w = 0; w < 1200; w++) {
    if (rq[0] == g_idx + 1) break;
    syscall(101, &ts, 0);
  }
  if (w == 1200) put(" TIMEOUT");
  /* The builder may write the seq word before the status: give the rest of
   * the 24-byte response time to land. */
  usleep(5000);
  for (k = 0; k < 6; k++) g_last[k] = rq[k];
  put("  rsp");
  for (k = 0; k < 4; k++) {
    put(" ");
    puthex(g_last[k]);
  }
  put(" status ");
  putdec(g_last[2] & 0xffff);
  put("\n");
  {
    unsigned now = ring_used();
    if (now != prev) {
      if (now > prev)
        ring_dump(prev, now);
      else {
        ring_dump(prev, 0x10000);
        ring_dump(0, now);
      }
    }
  }
  g_idx++;
}

static void make_elem(unsigned char *e, unsigned code, unsigned t10,
                      unsigned long dma, unsigned size) {
  int k;

  for (k = 0; k < 48; k++) e[k] = 0;
  *(unsigned *)(e + 8) = code;
  e[10] = (unsigned char)t10;
  *(unsigned long *)(e + 16) = dma;
  *(unsigned *)(e + 24) = size;
  *(unsigned long *)(e + 32) = dma;
  *(unsigned *)(e + 40) = size;
}

int main(int argc, char **argv) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  unsigned long scratch_size = envhex("VII_SCRATCH", 0x1000000);
  unsigned long want = envhex("VII_SCADDR", 0xfe000000);
  unsigned long blob_size = envhex("VII_BLOB", 0x800000);
  unsigned long want_blob = envhex("VII_BADDR", 0);
  unsigned code = envu("VII_CODE", 5);
  unsigned t10 = envu("VII_T10", 11);
  unsigned hold = envu("VII_HOLD", 3);
  unsigned char elem[48];
  unsigned char *page = 0;
  unsigned long page_dev = 0;
  unsigned char *scratch;
  unsigned long scratch_dev = 0;
  unsigned char *blob;
  unsigned long blob_dev = 0;
  unsigned long off;
  int ev[2] = {0, -1};
  int fd, efd, i;
  long r;
  unsigned char *setup_page = 0, *dummy = 0;
  unsigned long setup_dev = 0, dummy_dev = 0;
  long setup_len = 0;
  unsigned setup_dummy = envu("VII_SETUP_DUMMY", 0);
  unsigned setup_first = envu("VII_SETUP_FIRST", 0);
  unsigned setup_code = envu("VII_SETUP_CODE", 0);
  unsigned setup_in_scratch = getenv("VII_SETUP_IN_SCRATCH") != 0;
  unsigned long setup_scratch_off = envhex("VII_SETUP_IN_SCRATCH", 0);
  unsigned setup_phys = getenv("VII_SETUP_PHYS") != 0;
  unsigned long setup_phys_addr = envhex("VII_SETUP_PHYS", 0);
  unsigned provision = envu("VII_PHYS", 0);
  unsigned setup_optional = envu("VII_SETUP_OPTIONAL", 0);
  unsigned setup_sweep = envu("VII_SETUP_SWEEP", 0);
  unsigned setup_code_set = getenv("VII_SETUP_CODE") != 0;
  unsigned cmd_sweep = envu("VII_CMD_SWEEP", 0);
  unsigned setup_attempts = envu("VII_SETUP_ATTEMPTS", provision ? 1 : 3);

  if (argc < 2) {
    put("usage: tpu-vii SETUP.bin [CMD.bin ...]\n");
    return 2;
  }
  g_mapflags = envhex("VII_MAPFLAGS", 0);
  put("vii: map flags ");
  puthex(g_mapflags);
  put("\n");
  for (i = 1; i < argc; i++) {
    if (slurp(argv[i], (void *)0x1, 0) < 0) {
      put("tpu-vii: cannot open ");
      put(argv[i]);
      put("\n");
      return 2;
    }
  }

  fd = open("/dev/janeiro", 2);
  put("vii: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0) return 1;
  r = syscall(29, fd, 0xed1a, 0);
  puterrno("vii: wakelock", r);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  syscall(29, fd, 0x4008ed05, ev);
  r = syscall(29, fd, 0x4014ed06, attr);
  puterrno("vii: create_group", r);
  if (r) return 1;
  r = syscall(29, fd, 0xed08, 0);
  puterrno("vii: finalize", r);
  if (r) return 1;

  /* Queues first: the setup is submitted through the same path. */
  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0 || (long)g_log < 0) {
    put("vii: queue mmap failed\n");
    return 1;
  }

  /* Reserve the top page, then the 16 MiB global scratch the setup names. */
  {
    dummy = mmap(0, 0x1000, 3, 0x22, -1, 0);

    if ((long)dummy < 0) return 1;
    for (i = 0; i < 0x1000; i++) dummy[i] = 0;
    if (map_buffer(fd, dummy, 0x1000, &dummy_dev) != 0 || !dummy_dev) {
      put("vii: dummy map failed\n");
      return 1;
    }
    put("vii: dummy dev ");
    puthex(dummy_dev);
    put("\n");
  }

  /* VII_DGD0EARLY: map the DGD0 page before the 16 MiB scratch. The
   * firmware's allocator owns the pages around the scratch; the top of the
   * host window is outside its heap, and the A32 can read that region. */
  if (getenv("VII_LOWDGD0") && envu("VII_DGD0EARLY", 0)) {
    g_dgd_page = mmap(0, 0x1000, 3, 0x22, -1, 0);
    if ((long)g_dgd_page < 0) return 1;
    for (i = 0; i < 0x1000; i++) g_dgd_page[i] = 0;
    if (map_buffer(fd, g_dgd_page, 0x1000, &g_dgd_dev) != 0 || !g_dgd_dev) {
      put("vii: dgd0 early map failed\n");
      return 1;
    }
    put("vii: dgd0 early page ");
    puthex(g_dgd_dev);
    put("\n");
  }

  /* The setup on its own page, mapped before the scratch and the blob, so a
   * failure can be told from one caused by the mappings after it (U545). */
  if (setup_first) {
    setup_len = page_from_file(fd, argv[1], &setup_dev, &setup_page);
    put("vii: setup page (early) ");
    puthex(setup_dev);
    put(" bytes ");
    putdec(setup_len);
    put("\n");
    if (setup_len <= 0) return 1;
  }
  scratch = mmap(0, scratch_size, 3, 0x22, -1, 0);
  if ((long)scratch < 0) return 1;
  for (off = 0; off < scratch_size; off += 0x1000) scratch[off] = 0;
  if (map_buffer(fd, scratch, scratch_size, &scratch_dev) != 0 ||
      !scratch_dev) {
    put("vii: scratch map failed\n");
    return 1;
  }
  put("vii: scratch dev ");
  puthex(scratch_dev);
  put(" size ");
  putdec((long)scratch_size);
  put("\n");
  if (want && scratch_dev != want) {
    put("vii: scratch is not at the expected iova\n");
    return 1;
  }

  /* The model and its parameters live in this mapping, never in the setup's
   * scratch: after the setup the firmware's allocator owns that scratch and
   * overwrites payloads placed there (U542). VII_BLOB=0 skips it, to tell a
   * mapping's size or address from its being the third mapping (U546). */
  if (blob_size) {
    blob = mmap(0, blob_size, 3, 0x22, -1, 0);
    if ((long)blob < 0) return 1;
    for (off = 0; off < blob_size; off += 0x1000) blob[off] = 0;
    if (map_buffer(fd, blob, blob_size, &blob_dev) != 0 || !blob_dev) {
      put("vii: blob map failed\n");
      return 1;
    }
    put("vii: blob dev ");
    puthex(blob_dev);
    put(" size ");
    putdec((long)blob_size);
    put("\n");
    if (want_blob && blob_dev != want_blob) {
      put("vii: blob is not at the expected iova\n");
      return 1;
    }
  } else {
    put("vii: no blob mapping\n");
  }

  /* The setup's payload is never patched: VII_PATCH is for the commands. */
  g_patch_off = 1;
  /* The setup itself comes from a mapped page: its own by default, or the
   * first page (the known-good layout, U545). */
  {
    int attempt = 0;

    if (provision) {
      setup_len = provision_phys(argv[1], &setup_dev);
      if (setup_len <= 0) {
        put("vii: cannot provision the setup (");
        putdec(setup_len);
        put(")\n");
        return 1;
      }
      put("vii: setup provisioned at phys ");
      puthex(setup_dev);
      put(" bytes ");
      putdec(setup_len);
      put("\n");
    } else if (setup_phys) {
      setup_len = slurp(argv[1], dummy, 0x1000);
      if (setup_len <= 0) return 1;
      setup_dev = setup_phys_addr;
      put("vii: setup from physical address ");
      puthex(setup_dev);
      put(" bytes ");
      putdec(setup_len);
      put("\n");
    } else if (setup_in_scratch) {
      if (setup_scratch_off + 0x1000 > scratch_size) {
        put("vii: VII_SETUP_IN_SCRATCH offset is outside the scratch\n");
        return 1;
      }
      setup_len = slurp(argv[1], scratch + setup_scratch_off, 0x1000);
      if (setup_len <= 0) {
        put("vii: cannot read the setup into the scratch\n");
        return 1;
      }
      setup_dev = scratch_dev + setup_scratch_off;
      setup_page = scratch;
      r = sync_buffer(fd, scratch_dev, (unsigned)scratch_size);
      puterrno("vii: scratch sync", r);
      put("vii: setup in the scratch at ");
      puthex(setup_dev);
      put(" bytes ");
      putdec(setup_len);
      put("\n");
    } else if (setup_dummy) {
      setup_len = slurp(argv[1], dummy, 0x1000);
      if (setup_len <= 0) {
        put("vii: cannot read the setup into the dummy page\n");
        return 1;
      }
      setup_dev = dummy_dev;
      setup_page = dummy;
      if (envu("VII_SYNC_SETUP", 0)) {
        r = sync_buffer(fd, setup_dev, 0x1000);
        puterrno("vii: dummy sync", r);
      }
      put("vii: setup from the dummy page ");
      puthex(setup_dev);
      put(" bytes ");
      putdec(setup_len);
      put("\n");
    } else if (!setup_first) {
      setup_len = page_from_file(fd, argv[1], &setup_dev, &setup_page);
      put("vii: setup page ");
      puthex(setup_dev);
      put(" bytes ");
      putdec(setup_len);
      put("\n");
      if (setup_len <= 0) {
        put("vii: cannot deliver the setup page\n");
        return 1;
      }
    } else {
      put("vii: setup from the early page ");
      puthex(setup_dev);
      put(" bytes ");
      putdec(setup_len);
      put("\n");
    }
    put("vii: setup ");
    putdec(setup_len);
    put(" bytes\n");
    if (setup_sweep) {
      unsigned sc;

      for (sc = 0; sc < 8; sc++) {
        put("vii: setup code ");
        putdec(sc);
        put("\n");
        make_elem(elem, sc, t10, setup_dev, (unsigned)setup_len);
        submit_elem(fd, elem, setup_dev, (unsigned)setup_len);
        if ((g_last[2] & 0xffff) == 0) break;
      }
      if (sc < 8) {
        put("vii: setup accepted with code ");
        putdec(sc);
        put("\n");
        attempt = 0;
      } else {
        attempt = 3;
      }
    } else while (attempt < setup_attempts) {
      make_elem(elem, setup_code_set ? setup_code : code, t10, setup_dev,
                (unsigned)setup_len);
      submit_elem(fd, elem, setup_dev, (unsigned)setup_len);
      if ((g_last[2] & 0xffff) == 0) break;
      attempt++;
      put("vii: setup refused; retrying\n");
      if (!provision) {
        r = sync_buffer(fd, setup_dev, 0x1000);
        puterrno("vii: resync", r);
      }
    }
    if ((g_last[2] & 0xffff) != 0) {
      put("vii: setup failed\n");
      if (!setup_optional) {
        put("vii: stopping before spending more of the boot\n");
        /* Stay alive so the driver's payload dump runs with the group and its
         * mappings still there, not after close() cleared them (U545). */
        if (hold) usleep(hold * 1000000);
        return 1;
      }
      put("vii: continuing anyway (VII_SETUP_OPTIONAL)\n");
    } else {
      put("vii: setup accepted (status 0)\n");
    }
  }
  g_patch_off = 0;

  /* VII_LOWGRAPH=FILE@OFFSET: put the command payload and a graph in one
   * physical DMA32 page (U567). */
  if (getenv("VII_LOWGRAPH")) {
    const char *c = getenv("VII_LOWGRAPH");
    char path[128];
    int p = 0, any = 0;
    unsigned long goff = 0, lphys = 0, lplen = 0;
    long n;

    while (*c && *c != '@' && p < 127) path[p++] = *c++;
    path[p] = 0;
    if (*c == '@') {
      c++;
      while (*c) {
        int d = hexdig(*c);
        if (d < 0) break;
        goff = goff * 16 + (unsigned long)d;
        any = 1;
        c++;
      }
    }
    if (!any) goff = 0x1000;
    n = provision_lowpage(fd, argc > 2 ? argv[2] : argv[1], path, goff,
                          &lphys, &lplen);
    if (n <= 0) {
      put("vii: lowpage failed ");
      putdec(n);
      put("\n");
      return 1;
    }
    put("vii: lowpage payload ");
    puthex(lphys);
    put(" graph ");
    puthex(lphys + goff);
    put(" bytes ");
    putdec(n);
    put("\n");
    make_elem(elem, 0, t10, lphys, (unsigned)lplen);
    submit_elem(fd, elem, lphys, (unsigned)lplen);
    if (hold) usleep(hold * 1000000);
    return 0;
  }

  /* VII_DUMP: did the firmware write into the global scratch? The setup's
   * publisher allocated the app context from it, so a nonzero sum here means
   * the firmware's accesses reach the host pages (U566). */
  if (envu("VII_DUMP", 0)) {
    unsigned long k, sum = 0, nz = 0, v;

    for (k = 0; k < scratch_size; k++) {
      sum += scratch[k];
      if (scratch[k])
        nz++;
    }
    put("vii: scratch sum ");
    puthex(sum);
    put(" nonzero ");
    putdec((long)nz);
    put(" first");
    for (k = 0; k < 4; k++) {
      v = scratch[k * 4] | (scratch[k * 4 + 1] << 8) |
          (scratch[k * 4 + 2] << 16) | ((unsigned long)scratch[k * 4 + 3] << 24);
      put(" ");
      puthex(v);
    }
    put("\n");
  }

  /* Copy files into the global scratch: a type-3 graph must live where the
   * firmware's memory manager can reach it, and the scratch is the one host
   * region the setup published (U563). VII_SCOPY=HOSTFILE@OFFSET[, ...]. */
  {
    const char *c = getenv("VII_SCOPY");

    while (c && *c) {
      char path[128];
      int p = 0;
      unsigned long dst = 0;
      long n;

      while (*c && *c != '@' && *c != ',' && p < 127) path[p++] = *c++;
      path[p] = 0;
      if (*c != '@') break;
      c++;
      {
        unsigned long v = 0;
        int any = 0;
        while (*c && *c != ',') {
          int d;
          if (*c >= '0' && *c <= '9') d = *c - '0';
          else if (*c >= 'a' && *c <= 'f') d = *c - 'a' + 10;
          else if (*c >= 'A' && *c <= 'F') d = *c - 'A' + 10;
          else break;
          v = v * 16 + (unsigned long)d;
          any = 1;
          c++;
        }
        dst = any ? v : 0;
      }
      if (*c == ',') c++;
      if (dst >= scratch_size) {
        put("vii: copy offset outside the scratch\n");
        return 1;
      }
      n = slurp(path, scratch + dst, scratch_size - dst);
      put("vii: scopy ");
      put(path);
      put(" -> scratch+");
      puthex(dst);
      put(" ");
      putdec(n);
      put(" bytes\n");
      if (n <= 0) return 1;
    }
    if (envu("VII_SYNC", 1)) {
      r = sync_buffer(fd, scratch_dev, (unsigned)scratch_size);
      puterrno("vii: scratch sync", r);
    }
  }

  /* Copy the model (and anything else) into the blob region. */
  {
    const char *c = getenv("VII_COPY");

    while (c && *c) {
      char path[128];
      int p = 0;
      unsigned long dst = 0;
      long n;

      if (!blob) {
        put("vii: VII_COPY needs a blob region\n");
        return 1;
      }

      while (*c && *c != '@' && *c != ',' && p < 127) path[p++] = *c++;
      path[p] = 0;
      if (*c != '@') break;
      c++;
      {
        unsigned long v = 0;
        int any = 0;
        while (*c && *c != ',') {
          int d;
          if (*c >= '0' && *c <= '9') d = *c - '0';
          else if (*c >= 'a' && *c <= 'f') d = *c - 'a' + 10;
          else if (*c >= 'A' && *c <= 'F') d = *c - 'A' + 10;
          else break;
          v = v * 16 + (unsigned long)d;
          any = 1;
          c++;
        }
        dst = any ? v : 0;
      }
      if (*c == ',') c++;
      if (dst >= blob_size) {
        put("vii: copy offset outside the blob\n");
        return 1;
      }
      n = slurp(path, blob + dst, blob_size - dst);
      put("vii: copy ");
      put(path);
      put(" -> blob+");
      puthex(dst);
      put(" ");
      putdec(n);
      put(" bytes\n");
      if (n <= 0) return 1;
    }
    if (envu("VII_SYNC", 1)) {
      /* One sync for the blob's start; the copy is done before it. */
      r = sync_buffer(fd, blob_dev, (unsigned)blob_size);
      puterrno("vii: blob sync", r);
    }
  }

  if (envu("VII_TYPE_SWEEP", 0)) {
    unsigned t, tfirst = envu("VII_TYPE_FIRST", 1);
    unsigned tlast = envu("VII_TYPE_LAST", 7);

    for (t = tfirst; t <= tlast; t++) {
      long n2 = provision_payload(argv[1], 0x1b, (int)t, &page_dev);
      unsigned long pdev = page_dev;

      if (n2 <= 0) {
        put("vii: cannot provision type ");
        putdec(t);
        put("\n");
        return 1;
      }
      put("vii: payload type ");
      putdec(t);
      put(" at ");
      puthex(pdev);
      put("\n");
      make_elem(elem, 0, t10, pdev, (unsigned)n2);
      submit_elem(fd, elem, pdev, (unsigned)n2);
    }
    if (hold) usleep(hold * 1000000);
    put("vii: type sweep done\n");
    return 0;
  }

  /* One mapping per command payload, so each page's sync is a mapping start. */
  for (i = 2; i < argc; i++) {
    long n;
    unsigned long pdev;

    if (provision)
      n = provision_phys(argv[i], &pdev);
    else {
      n = page_from_file(fd, argv[i], &page_dev, &page);
      pdev = page_dev;
    }
    if (n <= 0) {
      put("vii: cannot deliver ");
      put(argv[i]);
      put(" (");
      putdec(n);
      put(")\n");
      return 1;
    }
    put("vii: cmd ");
    put(argv[i]);
    put(" ");
    putdec(n);
    put(" bytes at ");
    puthex(pdev);
    put("\n");
    if (cmd_sweep && i == 2) {
      unsigned cc;

      for (cc = 0; cc < 8; cc++) {
        put("vii: cmd code ");
        putdec(cc);
        put("\n");
        make_elem(elem, cc, t10, pdev, (unsigned)n);
        submit_elem(fd, elem, pdev, (unsigned)n);
      }
      continue;
    }
    make_elem(elem, code, t10, pdev, (unsigned)n);
    submit_elem(fd, elem, pdev, (unsigned)n);
  }
  if (hold) usleep(hold * 1000000);
  put("vii: done, submissions ");
  putdec((long)g_idx);
  put("\n");
  return 0;
}
