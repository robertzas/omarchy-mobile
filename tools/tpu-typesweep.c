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

static void make_elem(unsigned char *e, unsigned code, unsigned prio,
                      unsigned long dma, unsigned long size) {
  int k;

  for (k = 0; k < 48; k++) e[k] = 0;
  *(unsigned long *)(e + 0) = g_idx + 1;
  *(unsigned short *)(e + 8) = (unsigned short)code;
  e[10] = (unsigned char)prio;
  *(unsigned long *)(e + 16) = dma;
  *(unsigned *)(e + 24) = (unsigned)size;
  *(unsigned *)(e + 28) = 0;
}

static void submit_elem(const unsigned char *elem) {
  unsigned char *e = g_cq + (g_idx % 512) * 48;
  struct {
    long s, ns;
  } ts = {0, 1000000};
  int k, w;

  for (k = 0; k < 48; k++) e[k] = elem[k];
  *(volatile unsigned *)(g_csr + 12) = g_idx + 1;
  *(volatile unsigned *)(g_csr + 0) = 1;
  for (w = 0; w < 400; w++) {
    if (*(volatile unsigned *)(g_rq + (g_idx % 512) * 24) == g_idx + 1) break;
    syscall(101, &ts, 0);
  }
  if (w == 400) put(" TIMEOUT");
  g_idx++;
}

int main(int argc, char **argv) {
  unsigned attr[5] = {24, 12, 48, 24, 0x58};
  unsigned long map[4];
  unsigned char elem[48];
  unsigned char *page;
  const char *file;
  unsigned off, first = 0, last = 255, code = 0, prio = 11, plen = 0;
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
  put("typesweep: payload bytes ");
  putdec(plen);
  put(", sweeping byte ");
  putdec(off);
  put(" = ");
  putdec(first);
  put("..");
  putdec(last);
  put("\n");

  map[0] = (unsigned long)page;
  map[1] = 0x1000;
  map[2] = 0;
  map[3] = 0;
  r = syscall(29, fd, 0xc020ed00, map);
  put("typesweep: map_buffer -> ");
  putdec(r);
  put(" dev ");
  puthex(map[2]);
  put("\n");
  if (r || !map[2]) return 1;

  g_csr = mmap(0, 0x1000, 3, 1, fd, 0x1800000);
  g_cq = mmap(0, 24 * 1024, 3, 1, fd, 0x1900000);
  g_rq = mmap(0, 12 * 1024, 3, 1, fd, 0x1a00000);
  g_log = mmap(0, 0x10000, 3, 1, fd, 0x1B00000);
  if ((long)g_csr < 0 || (long)g_cq < 0 || (long)g_rq < 0 || (long)g_log < 0) return 1;

  prev = ring_used();
  for (v = first; v <= last; v++) {
    unsigned now;

    if (off < plen) page[off] = (unsigned char)v;
    put("v=");
    putdec(v);
    make_elem(elem, code, prio, map[2], plen);
    submit_elem(elem);
    now = ring_used();
    put("  used ");
    puthex(prev);
    put("->");
    puthex(now);
    put("\n");
    if (now != prev) {
      if (now > prev) ring_dump(prev, now);
      else {
        ring_dump(prev, 0x10000);
        ring_dump(0, now);
      }
      prev = now;
    }
    sleep_ms(2);
  }
  put("typesweep: done, submissions ");
  putdec(g_idx);
  put("\n");
  return 0;
}
