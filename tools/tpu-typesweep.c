// SPDX-License-Identifier: MIT
// tpu-typesweep: find which payload byte the firmware reads as a VII command
// type, and map the whole type space, in one group and one power-up.
//
// Why (TPU-PLAN rev 95): the gate line is
//   ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
//   type %d.
// and the %d is not a constant. The stock CP3A HAL's own 128-byte command
// (/vendor/etc/hal-sync.bin, a valid FlatBuffer: root 20, vtable 10, fields at
// table offsets 8/7/12, union type 5, one {0xfff00000, 0x100000} resource)
// prints 255, while every synthetic payload this bring-up built prints 0. So
// the firmware does parse something out of the payload, and the earlier
// "the %d is a constant" reading (U475) was wrong. This tool sweeps one byte
// of a real payload over 0..255 and prints the firmware's own new log lines
// after each submission, which is the read-back the sweeps need.
//
// Usage on the phone, inside the vendor chroot through tpu-exec.py:
//   tpu-typesweep PAYLOAD BYTE [FIRST] [LAST]
//     PAYLOAD  path inside the chroot (e.g. /vendor/etc/hal-sync.bin)
//     BYTE     payload byte offset to sweep (the union type is 27 here)
//     FIRST/LAST  value range, default 0..255
//   TSWEEP_CODE / TSWEEP_PRIO override the element's +8 / +10 (defaults 0/11,
//   the values the stock HAL's own element carries).
//
// One /dev/edgetpu opener still powers the island, so the boot unit must be
// masked and the module loaded by hand (TPU-PLAN R2).
typedef unsigned long size_t;

extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern int open(const char *, int, ...);
extern int close(int);
extern long syscall(long, ...);
extern long write(int, const void *, size_t);
extern long read(int, void *, size_t);
extern void *mmap(void *, size_t, int, int, int, long);
extern char *getenv(const char *);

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

static void put(const char *s) {
  size_t n = 0;
  while (s[n]) n++;
  write(1, s, n);
}

static void puthex(unsigned long v) {
  char b[12];
  int i = 11;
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

static unsigned getu(const char *s) {
  unsigned v = 0;
  while (*s >= '0' && *s <= '9') v = v * 10 + (unsigned)(*s++ - '0');
  return v;
}

static unsigned long envhex(const char *name, unsigned long dflt) {
  const char *s = getenv(name);
  unsigned long v = 0;
  int any = 0;
  if (!s) return dflt;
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
  return any ? v : dflt;
}

static unsigned envu(const char *name, unsigned dflt) {
  const char *s = getenv(name);
  return s && *s ? getu(s) : dflt;
}

/* The driver maps host pages with DMA_ATTR_SKIP_CPU_SYNC, so a payload the
 * CPU wrote stays in its cache and the TPU reads whatever is in RAM (zeros for
 * a fresh anon page). EDGETPU_SYNC_BUFFER is the only call that does
 * dma_sync_sg_for_device; flags = DMA_TO_DEVICE(1) | SYNC_FOR_DEVICE(0). */
static int sync_dev(int fd, unsigned long dev, unsigned size) {
  struct {
    unsigned long dev, size, off;
    unsigned die, flags;
  } s;

  s.dev = dev;
  s.size = size;
  s.off = 0;
  s.die = 0;
  s.flags = 1;
  return (int)syscall(29, fd, 0x4020ed10, &s);
}

static void sleep_ms(long ms) {
  struct {
    long sec;
    long nsec;
  } ts = {0, ms * 1000000};
  syscall(101, &ts, 0);
}

// The ring's own writer index: low 16 bits of the word at +0x40 is how many
// bytes of entries the firmware has written this boot.
static unsigned ring_used(void) { return g_log ? (*(unsigned *)(g_log + 0x40) & 0xffff) : 0; }

// Print the text the firmware wrote into [from, to), one entry per line. The
// ring can wrap; the firmware's entries are 98 bytes and start with "log@",
// so a printable-run scan is enough to read the message and its line number.
static void ring_dump(unsigned from, unsigned to) {
  unsigned i = from;

  if (!g_log || to <= from || to - from > 0x8000) return;
  if (getenv("TSWEEP_HEX")) {
    put("  ring bytes:");
    for (i = from; i < to && i < from + 0x140; i++) {
      if ((i - from) % 16 == 0) { put("\n  "); puthex(i); put(": "); }
      puthex(((unsigned char *)g_log)[i] & 0xff);
      put(" ");
    }
    put("\n");
    i = from;
  }
  while (i < to) {
    unsigned j = i;
    int n = 0;

    if (g_log[i] < 32 || g_log[i] > 126) {
      i++;
      continue;
    }
    for (j = i; j < to && g_log[j] >= 32 && g_log[j] <= 126; j++) n++;
    if (n > 12) {
      put("  ");
      write(1, g_log + i, (size_t)n);
      put("\n");
    }
    i = j + 1;
  }
}

/* The 48-byte VII command element (Coral driver/commands.h layout):
 * u64 seq; u32 code; u32 flags; Buffer input{addr,size,flags};
 * Buffer output{addr,size,flags}. The old builder wrote the "priority" byte
 * at +10, i.e. into bits 16..23 of a u32 code, so every command carried code
 * 0x00000B00 instead of the code asked for. */
static void make_elem(unsigned char *e, unsigned code, unsigned prio,
                      unsigned long dma, unsigned long size) {
  int k;

  (void)prio;
  for (k = 0; k < 48; k++) e[k] = 0;
  *(unsigned long *)(e + 0) = g_idx + 1;
  *(unsigned *)(e + 8) = code;
  *(unsigned long *)(e + 16) = dma;
  *(unsigned *)(e + 24) = (unsigned)size;
  *(unsigned *)(e + 28) = 0;
  /* The element has two descriptors. The firmware may parse the second one;
   * pointing both at the payload tests that without guessing. */
  *(unsigned long *)(e + 32) = dma;
  *(unsigned *)(e + 40) = (unsigned)size;
  *(unsigned *)(e + 44) = 0;
}

/* The response to the element just submitted. Read inside submit_elem,
 * before g_idx advances: reading g_rq after the increment returns the NEXT
 * slot, which is stale (or a later element's), and every status printed that
 * way before 2026-11-16 17:05 was not this submission's. */
static unsigned g_last[6];

static void put_rsp(void) {
  int k;

  put(" rsp ");
  for (k = 0; k < 4; k++) {
    puthex(g_last[k]);
    if (k < 3) put(" ");
  }
}

static void submit_elem(const unsigned char *elem) {
  unsigned char *e = g_cq + (g_idx % 512) * 48;
  struct {
    long s, ns;
  } ts = {0, 1000000};
  int k, w;

  for (k = 0; k < 48; k++) e[k] = elem[k];
  /* The firmware's tracker (vii_tracker.h:465) refuses a command whose seq is
   * not one past the last one it accepted, so stamp it here, not in
   * make_elem: a repeat or a sweep resubmits an element built earlier. */
  *(unsigned long *)(e + 0) = g_idx + 1;
  *(volatile unsigned *)(g_csr + 12) = g_idx + 1;
  *(volatile unsigned *)(g_csr + 0) = 1;
  for (w = 0; w < 400; w++) {
    if (*(volatile unsigned *)(g_rq + (g_idx % 512) * 24) == g_idx + 1) break;
    syscall(101, &ts, 0);
  }
  if (w == 400) put(" TIMEOUT");
  {
    volatile unsigned *rq = (volatile unsigned *)(g_rq + (g_idx % 512) * 24);
    int k;

    for (k = 0; k < 6; k++) g_last[k] = rq[k];
  }
  g_idx++;
}

int main(int argc, char **argv) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  unsigned long map[4];
  unsigned char elem[48];
  unsigned char *page;
  const char *file;
  unsigned off, first = 0, last = 255, code, prio, plen = 0;
  unsigned codes;
  unsigned long dev_addr, dev_size;
  int ebyte;
  unsigned w3, w9;
  unsigned prev, v;
  int ev[2] = {0, -1};
  int fd, efd, i;
  long r;

  if (argc < 3) {
    put("usage: tpu-typesweep PAYLOAD BYTE [FIRST] [LAST]\n");
    return 2;
  }
  file = argv[1];
  off = getu(argv[2]);
  if (argc > 3) first = getu(argv[3]);
  if (argc > 4) last = getu(argv[4]);
  code = envu("TSWEEP_CODE", 0);
  prio = envu("TSWEEP_PRIO", 11);
  ebyte = (int)envu("TSWEEP_ELEM", 0xffff);
  codes = envu("TSWEEP_CODES", 0);
  w3 = envu("TSWEEP_W3", 0xffffffff);
  w9 = envu("TSWEEP_W9", 0xffffffff);

  fd = open("/dev/edgetpu", 2);
  put("typesweep: fd ");
  putdec(fd);
  put("\n");
  if (fd < 0) return 1;
  syscall(29, fd, 0xed1a, 0);
  efd = (int)syscall(19, 0, 0);
  ev[1] = efd;
  if (syscall(29, fd, 0x4008ed05, ev) != 0) put("typesweep: event registration failed\n");
  r = syscall(29, fd, 0x4014ed06, attr);
  put("typesweep: create_group -> ");
  putdec(r);
  put("\n");
  if (r) return 1;
  r = syscall(29, fd, 0xed08, 0);
  put("typesweep: finalize -> ");
  putdec(r);
  put("\n");
  if (r) return 1;

  page = mmap(0, 0x1000, 3, 0x22, -1, 0);
  if ((long)page < 0) return 1;
  for (i = 0; i < 0x1000; i++) page[i] = 0;
  {
    int ffd = open(file, 0);
    long n;

    if (ffd < 0) {
      put("typesweep: cannot open the payload\n");
      return 1;
    }
    n = syscall(63, ffd, page, 0x1000);
    close(ffd);
    if (n <= 0) {
      put("typesweep: cannot read the payload\n");
      return 1;
    }
    plen = (unsigned)n;
  }
  {
    unsigned fill = envu("TSWEEP_FILL", 0x1000);
    if (fill <= 0xff) {
      unsigned k;
      for (k = 0; k < 0x1000; k++) page[k] = (unsigned char)fill;
      plen = 0x1000;
      put("typesweep: filled page with ");
      puthex(fill);
      put("\n");
    }
  }
  put("typesweep: payload bytes ");
  putdec(plen);
  put(", sweeping byte ");
  putdec(off);
  put(" = ");
  putdec(first);
  put("..");
  putdec(last);
  put("\n");

  /* Map a dummy page first: the driver allocates iovas downward from the top
   * of the 32-bit space, so the payload would otherwise land at 0xfffff000,
   * whose page end wraps to 0x100000000 and fails the firmware's overflow
   * check in its buffer validator (0x10004212-0x10004248). */
  {
    unsigned char *dummy = mmap(0, 0x1000, 3, 0x22, -1, 0);
    unsigned long dmap[4];

    if ((long)dummy >= 0) {
      dmap[0] = (unsigned long)dummy;
      dmap[1] = 0x1000;
      dmap[2] = 0;
      dmap[3] = 0;
      if (syscall(29, fd, 0xc020ed00, dmap) == 0) {
        put("typesweep: dummy dev ");
        puthex(dmap[2]);
        put("\n");
      }
    }
  }

  {
    unsigned nd = envu("TSWEEP_DUMMY", 1);
    unsigned i2;
    for (i2 = 1; i2 < nd; i2++) {
      unsigned char *d = mmap(0, 0x1000, 3, 0x22, -1, 0);
      unsigned long dm[4];
      if ((long)d < 0) break;
      dm[0] = (unsigned long)d;
      dm[1] = 0x1000;
      dm[2] = 0;
      dm[3] = 0;
      if (syscall(29, fd, 0xc020ed00, dm) != 0) break;
    }
  }

  /* The setup command's field 2 names global scratches as TPU iovas, not
   * physical addresses: an entry at a physical low-DRAM address is filtered
   * out and the firmware logs "No global scratches". Map the HAL's own 1 MiB
   * scratch (its template carries {0xfff00000, 0x100000}) so the vector entry
   * names a real mapping. Map it after the 4 KiB dummy (which takes
   * 0xfffff000) and before the payload page, so the driver's downward iova
   * allocator gives this mapping 0xfff00000. */
  {
    unsigned long ssz = envhex("TSWEEP_SCRATCH", 0);
    if (ssz) {
      unsigned char *sp = mmap(0, ssz, 3, 0x22, -1, 0);
      unsigned long sm[4];
      unsigned long want = envhex("TSWEEP_SCADDR", 0);

      if ((long)sp < 0) { put("typesweep: scratch mmap failed\n"); return 1; }
      sm[0] = (unsigned long)sp;
      sm[1] = ssz;
      sm[2] = 0;
      sm[3] = 0;
      r = syscall(29, fd, 0xc020ed00, sm);
      put("typesweep: scratch map -> ");
      putdec(r);
      put(" dev ");
      puthex(sm[2]);
      put(" size ");
      putdec(ssz);
      put("\n");
      if (r || !sm[2]) return 1;
      if (want && sm[2] != want) {
        put("typesweep: scratch dev differs from TSWEEP_SCADDR\n");
        return 1;
      }
    }
  }

  if (envu("TSWEEP_DEV", 0)) {
    unsigned long dsz = envu("TSWEEP_DEVSZ", 0x1000);
    int dfd = syscall(29, fd, 0x4008ed13, dsz);
    unsigned char *dp;
    struct { unsigned long off, size, addr; int dbfd; unsigned flags, die; } dm;
    unsigned long n;

    put("typesweep: allocate_device_buffer -> ");
    putdec(dfd);
    put(" size ");
    putdec(dsz);
    put("\n");
    if (dfd < 0) return 1;
    dp = mmap(0, dsz, 3, 1, dfd, 0);
    if ((long)dp < 0) { put("typesweep: device buffer mmap failed\n"); return 1; }
    n = dsz < 0x1000 ? dsz : 0x1000;
    { unsigned long k; for (k = 0; k < n; k++) dp[k] = page[k]; }
    dm.off = 0; dm.size = 0; dm.addr = 0; dm.dbfd = dfd;
    dm.flags = envu("TSWEEP_MAPFLAGS", 0); dm.die = 0;
    r = syscall(29, fd, 0xc028ed11, &dm);
    put("typesweep: map_dmabuf -> ");
    putdec(r);
    put(" dev ");
    puthex(dm.addr);
    put("\n");
    if (r || !dm.addr) return 1;
    map[1] = dsz;
    map[2] = dm.addr;
  } else {
    map[0] = (unsigned long)page;
    map[1] = 0x1000;
    map[2] = 0;
    map[3] = envu("TSWEEP_MAPFLAGS", 0);
    r = syscall(29, fd, 0xc020ed00, map);
    put("typesweep: map_buffer -> ");
    putdec(r);
    put(" dev ");
    puthex(map[2]);
    put("\n");
    if (r || !map[2]) return 1;
    r = sync_dev(fd, map[2], 0x1000);
    put("typesweep: sync -> ");
    putdec(r);
    put("\n");
    if (r) return 1;
  }

  dev_addr = envhex("TSWEEP_ADDR", 0);
  dev_size = envu("TSWEEP_SIZE", 0);
  if (!dev_addr) dev_addr = map[2];
  if (!dev_size) dev_size = plen;
  put("typesweep: element buffer ");
  puthex(dev_addr);
  put(" size ");
  putdec(dev_size);
  put("\n");

  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0 || (long)g_log < 0) return 1;

  if (codes && off < plen)
    page[off] = (unsigned char)envu("TSWEEP_TYPE", 5);
  prev = ring_used();
  for (v = first; v <= last; v++) {
    unsigned now;
    unsigned nrep = envu("TSWEEP_REPEAT", 1), rr;

    if (codes)
      code = v << envu("TSWEEP_CSHIFT", 0);
    make_elem(elem, code, prio, dev_addr, dev_size);
    if (w3 != 0xffffffff) { elem[12] = w3; elem[13] = w3 >> 8; elem[14] = w3 >> 16; elem[15] = w3 >> 24; }
    if (w9 != 0xffffffff) { elem[36] = w9; elem[37] = w9 >> 8; elem[38] = w9 >> 16; elem[39] = w9 >> 24; }
    if (!codes) {
      if (ebyte >= 0 && ebyte < 48)
        elem[ebyte] = (unsigned char)v;
      else if (off < plen)
        page[off] = (unsigned char)v;
    }
    sync_dev(fd, map[2], 0x1000);
    for (rr = 0; rr < nrep; rr++) {
      put("v=");
      putdec(v);
      if (nrep > 1) { put(" r="); putdec(rr); }
      submit_elem(elem);
      put_rsp();
      now = ring_used();
      put("  used ");
      puthex(prev);
      put("->");
      puthex(now);
      put("\n");
      if (now != prev) {
        if (now > prev) ring_dump(prev, now < prev + 0x62 ? prev + 0x62 : now);
        else {
          ring_dump(prev, 0x10000);
          ring_dump(0, now);
        }
        prev = now;
      }
      sleep_ms(2);
    }
  }
  if (envu("TSWEEP_PADDR", 0)) {
    /* A userspace page only helps if it lands in the firmware's low window
     * ([0x11000000, 0x93000000) here); the kci pages land at 0x82-0x83xxxxxx,
     * so scan as much as TSWEEP_SCAN allows before giving up. */
    unsigned long scan = envhex("TSWEEP_SCAN", 0x40000);
    unsigned long reg = (unsigned long)mmap(0, scan, 3, 0x22, -1, 0);
    int pm = syscall(56, -100, "/proc/self/pagemap", 0, 0);
    unsigned long pa = 0, k;

    put("typesweep: pagemap fd ");
    putdec(pm);
    put("\n");
    if ((long)reg != -1 && pm >= 0) {
      syscall(228, reg, scan);
      for (k = 0; k < scan; k += 0x1000) {
        unsigned long ent = 0;
        unsigned long vo = reg + k;
        ((volatile unsigned char *)vo)[0] = 0;   /* fault the page in */
        if (syscall(67, pm, &ent, 8, (vo / 0x1000) * 8) != 8) continue;
        pa = (ent & 0x7fffffffffffffUL) * 0x1000 + (vo & 0xfff);
        if (pa >= 0x11000000UL && pa < 0x93000000UL) {
          unsigned long j;
          for (j = 0; j < plen && j < 0x1000; j++) ((unsigned char *)vo)[j] = page[j];
          put("typesweep: page phys ");
          puthex(pa);
          put("\n");
          {
            unsigned vv = first, nrep2 = envu("TSWEEP_REPEAT", 1), rep2;
            unsigned sweep2 = envu("TSWEEP_PADDR_SWEEP", 0);

            for (;;) {
              if (sweep2 && off < 0x1000) ((unsigned char *)vo)[off] = (unsigned char)vv;
              for (rep2 = 0; rep2 < nrep2; rep2++) {
                make_elem(elem, code, prio, pa, dev_size);
                put("pa=");
                puthex(pa);
                if (sweep2) { put(" v="); putdec(vv); }
                if (nrep2 > 1) { put(" r="); putdec(rep2); }
                submit_elem(elem);
                put_rsp();
                {
                  unsigned now2 = ring_used();
                  put("  used ");
                  puthex(prev);
                  put("->");
                  puthex(now2);
                  put("\n");
                  if (now2 != prev) {
                    if (now2 > prev) ring_dump(prev, now2 < prev + 0x62 ? prev + 0x62 : now2);
                    else { ring_dump(prev, 0x10000); ring_dump(0, now2); }
                    prev = now2;
                  }
                }
                sleep_ms(2);
              }
              if (!sweep2 || vv >= last) break;
              vv++;
            }
          }
          break;
        }
      }
      if (!pa) {
        put("typesweep: no page in the 32-bit window (scanned ");
        puthex(scan);
        put(")\n");
      }
    }
  }
  put("typesweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  return 0;
}
