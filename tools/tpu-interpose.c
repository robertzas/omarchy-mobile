// SPDX-License-Identifier: MIT
// Physical VII setup support for the stock DBA service. Build as a shared
// library and LD_PRELOAD only into dba-service; no binder/service shims here.
typedef unsigned long size_t;

extern void *dlsym(void *, const char *);
extern long syscall(long, ...);

static int (*real_open)(const char *, int, ...);
static int (*real_ioctl)(int, unsigned long, ...);
static void *(*real_mmap)(void *, size_t, int, int, int, long);
static void *(*real_dlopen)(const char *, int);

typedef unsigned long Elf64_Addr;
typedef unsigned long Elf64_Xword;
typedef signed long Elf64_Sxword;
typedef unsigned int Elf64_Word;
typedef unsigned char Elf64_Byte;
typedef struct {
	Elf64_Word st_name;
	Elf64_Byte st_info, st_other;
	unsigned short st_shndx;
	Elf64_Addr st_value;
	Elf64_Xword st_size;
} Elf64_Sym;
typedef struct {
	Elf64_Addr r_offset, r_info;
	Elf64_Sxword r_addend;
} Elf64_Rela;
typedef struct {
	Elf64_Sxword d_tag;
	Elf64_Xword d_val;
} Elf64_Dyn;
typedef struct {
	Elf64_Word p_type, p_flags;
	Elf64_Addr p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align;
} Elf64_Phdr;
struct dl_phdr_info {
	Elf64_Addr dlpi_addr;
	const char *dlpi_name;
	const Elf64_Phdr *dlpi_phdr;
	unsigned short dlpi_phnum;
};

extern int dladdr(const void *, void *);
extern int mprotect(void *, size_t, int);
static int patch_ready;
static int enable_graph;
extern char *getenv(const char *);
static void *setup_user;
static int setup_fd = -1;
static int setup_seen_fd = -1;
static int setup_patched;
static unsigned long scratch_iova;
static void *scratch;
static unsigned long low_phys;
static unsigned long setup_iova;
static unsigned long graph_phys;
static unsigned long graph_iova;
static int map_fds[16];
static unsigned long map_phys[16], map_iova[16];
static int map_count;
static int model_fd = -1;
static unsigned long model_size;

static void put(const char *s)
{
	size_t n = 0;
	while (s[n])
		n++;
	syscall(64, 1, s, n);
}

static void puthex(unsigned long v)
{
	char b[17];
	int i = 16;
	static const char d[] = "0123456789abcdef";
	b[i] = 0;
	do {
		b[--i] = d[v & 15];
		v >>= 4;
	} while (v);
	put("0x");
	put(b + i);
}

static int contains(const char *s, const char *needle)
{
	size_t i, j;
	for (i = 0; s && s[i]; i++) {
		for (j = 0; needle[j] && s[i + j] == needle[j]; j++)
			;
		if (!needle[j])
			return 1;
	}
	return 0;
}

int open(const char *, int, ...);
int ioctl(int, unsigned long, ...);
void *mmap(void *, size_t, int, int, int, long);

static void patch_dynamic(Elf64_Addr base, const char *name, Elf64_Dyn *dyn)
{
	Elf64_Sym *syms = 0;
	Elf64_Rela *rela = 0;
	const char *strs = 0;
	unsigned long relasz = 0, i;
	if (!contains(name, "edgetpu") && !contains(name, "darwinn"))
		return;
	for (; dyn->d_tag; dyn++) {
		if (dyn->d_tag == 5)
			strs = (const char *)(dyn->d_val < base ? base + dyn->d_val
			                                         : dyn->d_val);
		else if (dyn->d_tag == 6)
			syms = (Elf64_Sym *)(dyn->d_val < base ? base + dyn->d_val
			                                               : dyn->d_val);
		else if (dyn->d_tag == 23)
			rela = (Elf64_Rela *)(dyn->d_val < base ? base + dyn->d_val
			                                                : dyn->d_val);
		else if (dyn->d_tag == 2)
			relasz = dyn->d_val;
	}
	if (!strs || !syms || !rela || !relasz)
		return;
	for (i = 0; i < relasz / sizeof(*rela); i++) {
		Elf64_Sym *sym = &syms[rela[i].r_info >> 32];
		const char *name = strs + sym->st_name;
		void *fn = 0;
		Elf64_Addr *got;
		if (!name[0])
			continue;
		if (name[0] == 'o' && name[1] == 'p' && name[2] == 'e' &&
		    name[3] == 'n' && !name[4])
			fn = open;
		else if (name[0] == 'i' && name[1] == 'o' && name[2] == 'c' &&
		         name[3] == 't' && name[4] == 'l' && !name[5])
			fn = ioctl;
		else if (name[0] == 'm' && name[1] == 'm' && name[2] == 'a' &&
		         name[3] == 'p' && !name[4])
			fn = mmap;
		if (!fn)
			continue;
		if (fn == ioctl)
			put("I");
		else if (fn == open)
			put("O");
		else if (fn == mmap)
			put("M");
		got = (Elf64_Addr *)(base + rela[i].r_offset);
		mprotect((void *)((unsigned long)got & ~4095UL), 4096, 3);
		*got = (Elf64_Addr)fn;
		mprotect((void *)((unsigned long)got & ~4095UL), 4096, 1);
		if (fn == ioctl) {
			put(" ioctl got ");
			puthex((unsigned long)got);
			put(" target ");
			puthex(*got);
			put(" expected ");
			puthex((unsigned long)ioctl);
			put("\n");
		}
	}
	patch_ready = 1;
	put("patched device syscalls: ");
	put(name);
	put("\n");
}


static void patch_handle(void *handle)
{
	void *symbol;
	struct {
		const char *fname;
		void *fbase;
		const char *sname;
		void *saddr;
	} info;
	const Elf64_Phdr *phdr;
	unsigned long base, phoff;
	unsigned short phentsize, phnum, i;
	if (!handle)
		return;
	symbol = dlsym(handle, "GetDarwinnHalFunctions");
	if (!symbol)
		symbol = dlsym(handle, "DarwinnApi2_VirtualDevice_RegisterGraph");
	if (!symbol || !dladdr(symbol, &info) || !info.fbase)
		return;
	base = (unsigned long)info.fbase;
	phoff = *(unsigned long *)(base + 32);
	phentsize = *(unsigned short *)(base + 54);
	phnum = *(unsigned short *)(base + 56);
	phdr = (const Elf64_Phdr *)(base + phoff);
	for (i = 0; i < phnum; i++) {
		const Elf64_Phdr *ph = (const Elf64_Phdr *)
		    ((const unsigned char *)phdr + i * phentsize);
		if (ph->p_type == 2)
			patch_dynamic(base, info.fname,
			              (Elf64_Dyn *)(base + ph->p_vaddr));
	}
}

void *dlopen(const char *path, int flags)
{
	void *handle, *util;
	if (!real_dlopen)
		real_dlopen = dlsym((void *)-1, "dlopen");
	handle = real_dlopen(path, flags);
	patch_handle(handle);
	util = real_dlopen("libedgetpu_util.so", 2 | 4);
	if (util)
		patch_handle(util);
	return handle;
}

__attribute__((constructor)) static void init_patch(void)
{
	void *handle;
	enable_graph = getenv("TPU_GRAPH_LOW") != 0;
	if (!real_dlopen)
		real_dlopen = dlsym((void *)-1, "dlopen");
	handle = real_dlopen("libdarwinn_dba_hal_runtime.so", 2 | 4);
	if (handle)
		patch_handle(handle);
	handle = real_dlopen("libedgetpu_util.so", 2 | 4);
	if (handle)
		patch_handle(handle);
}

void AHardwareBuffer_describe(const void *buffer, void *out_desc)
{
	static void (*real_describe)(const void *, void *);
	if (!real_describe)
		real_describe = dlsym((void *)-1, "AHardwareBuffer_describe");
	real_describe(buffer, out_desc);
	model_size = (unsigned long)*(unsigned int *)out_desc *
	             (unsigned long)*((unsigned int *)out_desc + 1);
	put("dba model bytes ");
	puthex(model_size);
	put("\n");
}

const void *AHardwareBuffer_getNativeHandle(const void *buffer)
{
	static const void *(*real_get)(const void *);
	const int *handle;
	if (!real_get)
		real_get = dlsym((void *)-1, "AHardwareBuffer_getNativeHandle");
	handle = real_get(buffer);
	if (handle && handle[1] > 0)
		model_fd = handle[3];
	return handle;
}

int open(const char *path, int flags, ...)
{
	__builtin_va_list ap;
	int mode = 0;
	if (!real_open)
		real_open = dlsym((void *)-1, "open");
	if (flags & 0100) {
		__builtin_va_start(ap, flags);
		mode = __builtin_va_arg(ap, int);
		__builtin_va_end(ap);
	}
	return real_open(path, flags, mode);
}

void *mmap(void *addr, size_t len, int prot, int flags, int fd, long off)
{
	void *r;
	if (!real_mmap)
		real_mmap = dlsym((void *)-1, "mmap");
	r = real_mmap ? real_mmap(addr, len, prot, flags, fd, off)
	              : (void *)syscall(222, addr, len, prot, flags, fd, off);
	if (fd > 0 && len == 0x1000 && off == 0 && r && (long)r != -1) {
		put("U");
		setup_fd = fd;
		setup_user = r;
	}
	return r;
}

static int low_alloc(const void *buf, unsigned long n, unsigned long *phys)
{
	char b[32], digits[24];
	unsigned long v = 0, left = n;
	long w, r;
	int fd, i, nd = 0;

	fd = open("/sys/kernel/debug/edgetpu/janeiro/kci_payload", 1);
	if (fd < 0)
		return -1;
	w = syscall(64, fd, buf, n);
	syscall(57, fd);
	if (w != (long)n)
		return -2;
	do {
		digits[nd++] = (char)('0' + left % 10);
		left /= 10;
	} while (left);
	for (i = 0; i < nd; i++)
		b[i] = digits[nd - 1 - i];
	b[nd] = '\n';
	fd = open("/sys/kernel/debug/edgetpu/janeiro/kci_lowmem", 1);
	if (fd < 0)
		return -3;
	w = syscall(64, fd, b, nd + 1);
	syscall(57, fd);
	if (w != nd + 1)
		return -4;
	fd = open("/sys/kernel/debug/edgetpu/janeiro/kci_lowmem", 0);
	if (fd < 0)
		return -5;
	r = syscall(63, fd, b, 31);
	syscall(57, fd);
	if (r < 0)
		return -6;
	for (i = 0; i < r; i++) {
		char c = b[i];
		unsigned int x;
		if (c >= '0' && c <= '9')
			x = (unsigned int)(c - '0');
		else if (c >= 'a' && c <= 'f')
			x = (unsigned int)(c - 'a' + 10);
		else if (c >= 'A' && c <= 'F')
			x = (unsigned int)(c - 'A' + 10);
		else
			break;
		v = (v << 4) | x;
	}
	if (!v)
		return -7;
	*phys = v;
	return 0;
}

static void remember_map(int fd, unsigned long phys, unsigned long iova)
{
	int i = map_count < 16 ? map_count++ : 15;
	map_fds[i] = fd;
	map_phys[i] = phys;
	map_iova[i] = iova;
}

static int map_original(int fd, unsigned long phys, unsigned long *iova)
{
	int i;
	for (i = map_count - 1; i >= 0; i--) {
		if (map_fds[i] == fd && map_phys[i] == phys) {
			*iova = map_iova[i];
			return 1;
		}
	}
	return 0;
}

static int low_alloc_model(unsigned long size, unsigned long *phys)
{
	void *p;
	int ret;
	if (model_fd < 0 || !model_size)
		return -1;
	p = mmap(0, size, 1, 1, model_fd, 0);
	if (!p || (long)p == -1)
		return -2;
	ret = low_alloc(p, size, phys);
	syscall(221, p, size);
	return ret;
}

int ioctl(int fd, unsigned long req, ...)
{
	__builtin_va_list ap;
	void *arg;
	long r;
	int restore_setup = 0;

	if (!real_ioctl)
		real_ioctl = dlsym((void *)-1, "ioctl");
	__builtin_va_start(ap, req);
	arg = __builtin_va_arg(ap, void *);
	__builtin_va_end(ap);
	if (req == 0xc028ed11 || req == 0xc020ed00)
		put("N");
	else if (req == 0x40086200 || req == 0x4020ed10)
		put("Q");

	if ((req == 0x40086200 || req == 0x4020ed10) && fd == setup_fd &&
	    setup_user && scratch_iova &&
	    !setup_patched) {
		unsigned long *u = setup_user;
		unsigned long phys = 0;
		int i;
		if (scratch)
			for (i = 0; i < 0x100000; i++)
				((volatile unsigned char *)scratch)[i] = 0;
		u[7] = scratch_iova;
		if (low_alloc(u, 0x80, &phys) == 0 && (!low_phys || phys == low_phys)) {
			put("dba setup payload phys ");
			puthex(phys);
			put(" scratch ");
			puthex(scratch_iova);
			put("\n");
			setup_patched = 1;
		} else {
			put("dba setup payload allocation failed\n");
		}
	}
	if ((req == 0x40086200 || req == 0x4020ed10) && arg) {
		unsigned long *sync = arg;
		unsigned long original;
		if (map_original(fd, sync[0], &original))
			sync[0] = original;
	}
	if ((req == 0x4020ed04 || req == 0x4020ed01) && arg) {
		unsigned long *um = arg;
		unsigned long original;
		if (map_original(fd, um[2], &original)) {
			um[2] = original;
			restore_setup = 1;
		}
	}
	r = real_ioctl ? real_ioctl(fd, req, arg) : syscall(29, fd, req, arg);
	if ((req == 0x4020ed04 || req == 0x4020ed01) && r == 0 && restore_setup)
		setup_iova = 0;
	if ((req == 0xc028ed11 || req == 0xc020ed00) && r == 0 && arg) {
		unsigned long *m = arg;
		if (enable_graph && (m[1] == model_size ||
		                     m[1] == model_size + 0x1000) &&
		    model_size >= 0x1000 && model_fd >= 0) {
			unsigned long phys = 0;
			graph_iova = m[2];
			if (low_alloc_model(m[1], &phys) == 0) {
				graph_phys = phys;
				remember_map(fd, phys, graph_iova);
				m[2] = phys;
				put("dba graph map phys ");
				puthex(phys);
				put("\n");
			} else {
				put("dba graph map lowmem failed\n");
			}
		} else if (m[1] == 0x100000 && !scratch_iova) {
			scratch_iova = m[2];
			scratch = mmap(0, m[1], 3, 1, fd, 0);
			if ((long)scratch == -1) {
				/* Some dmabufs have no CPU mapping. The IOVA is still valid;
				 * do not zero 1 MiB at MAP_FAILED before the setup sync. */
				scratch = 0;
				put("dba scratch mmap unavailable\n");
			}
			put("dba scratch iova ");
			puthex(scratch_iova);
			put("\n");
		} else if (m[1] == 0x1000 && fd != setup_seen_fd) {
			static const unsigned char zero[4096];
			unsigned long phys = 0;
			setup_iova = m[2];
			if (low_alloc(zero, sizeof(zero), &phys) == 0) {
				setup_seen_fd = fd;
				low_phys = phys;
				remember_map(fd, phys, setup_iova);
				m[2] = phys;
				setup_patched = 0;
				put("dba setup map phys ");
				puthex(phys);
				put("\n");
			} else {
				put("dba setup map lowmem failed\n");
			}
		}
	}
	return r;
}
