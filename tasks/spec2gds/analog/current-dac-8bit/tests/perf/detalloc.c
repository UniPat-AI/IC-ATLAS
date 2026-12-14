/* detalloc.c: fixed-address malloc, preloaded (LD_PRELOAD) into Magic's wire-R pass only.
 * Magic's extresist orders nodes by heap address, so under address-space randomization the
 * same GDS can give a different wire-R network on every run. Every heap block here comes
 * from one MAP_FIXED_NOREPLACE region at a constant address, with power-of-two size classes
 * and LIFO free lists, so the same sequence of malloc/free calls always returns the same
 * addresses. One spinlock; no libc allocation inside. Build with -fno-builtin (otherwise
 * GCC turns malloc+memset inside calloc into a recursive calloc call). If the region
 * cannot be mapped or is exhausted the process exits with status 70 (a tool failure). */
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <errno.h>

#define REGION_BASE ((char *)0x100000000000ULL)
#define REGION_SIZE (1ULL << 40)
#define HDR 16
#define MAGIC 0x6d616c6cU

typedef struct { uint32_t cls, magic; char *block; } hdr_t; /* 16 bytes, just before the user pointer */

static char *top, *end;
static void *freelist[64];
static volatile int spin;

static void lock(void) { while (__atomic_test_and_set(&spin, __ATOMIC_ACQUIRE)) ; }
static void unlock(void) { __atomic_clear(&spin, __ATOMIC_RELEASE); }

static void die(const char *m) { (void)!write(2, m, strlen(m)); _exit(70); }

static void init(void) {
    void *p = mmap(REGION_BASE, REGION_SIZE, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE | MAP_FIXED_NOREPLACE, -1, 0);
    if (p != (void *)REGION_BASE) die("detalloc: cannot map fixed region\n");
    top = REGION_BASE; end = REGION_BASE + REGION_SIZE;
}

static int class_of(size_t n) {          /* smallest c with 2^c >= n, at least 32 bytes */
    int c = 5;
    while (((size_t)1 << c) < n) c++;
    return c;
}

static char *take(int c) {                /* caller holds the lock */
    char *b = freelist[c];
    if (b) { freelist[c] = *(void **)b; return b; }
    if (!top) init();
    size_t sz = (size_t)1 << c;
    if ((size_t)(end - top) < sz) die("detalloc: region exhausted\n");
    b = top; top += sz;
    return b;
}

static void *alloc_aligned(size_t n, size_t align) {
    if (align < 16) align = 16;
    if (n > (1ULL << 39)) { errno = ENOMEM; return NULL; }
    int c = class_of(n + HDR + align - 16);
    lock();
    char *b = take(c);
    unlock();
    uintptr_t u = ((uintptr_t)b + HDR + align - 1) & ~(uintptr_t)(align - 1);
    hdr_t *h = (hdr_t *)(u - HDR);
    h->cls = (uint32_t)c; h->magic = MAGIC; h->block = b;
    return (void *)u;
}

void *malloc(size_t n) { return alloc_aligned(n ? n : 1, 16); }

void free(void *p) {
    if (!p) return;
    hdr_t *h = (hdr_t *)((char *)p - HDR);
    if (h->magic != MAGIC || (char *)p < REGION_BASE || (char *)p >= end) die("detalloc: bad free\n");
    char *b = h->block; int c = (int)h->cls;
    h->magic = 0;
    lock();
    *(void **)b = freelist[c]; freelist[c] = b;
    unlock();
}

static size_t usable(void *p) {
    hdr_t *h = (hdr_t *)((char *)p - HDR);
    return ((size_t)1 << h->cls) - (size_t)((char *)p - h->block);
}

void *calloc(size_t a, size_t b) {
    size_t n;
    if (__builtin_mul_overflow(a, b, &n)) { errno = ENOMEM; return NULL; }
    void *p = malloc(n);
    if (p) memset(p, 0, n);
    return p;
}

void *realloc(void *p, size_t n) {
    if (!p) return malloc(n);
    if (!n) { free(p); return NULL; }
    size_t have = usable(p);
    if (n <= have) return p;
    void *q = malloc(n);
    if (!q) return NULL;
    memcpy(q, p, have);
    free(p);
    return q;
}

void *reallocarray(void *p, size_t a, size_t b) {
    size_t n;
    if (__builtin_mul_overflow(a, b, &n)) { errno = ENOMEM; return NULL; }
    return realloc(p, n);
}

int posix_memalign(void **out, size_t align, size_t n) {
    if (align & (align - 1) || align % sizeof(void *)) return EINVAL;
    void *p = alloc_aligned(n ? n : 1, align);
    if (!p) return ENOMEM;
    *out = p; return 0;
}
void *memalign(size_t align, size_t n) { return alloc_aligned(n ? n : 1, align); }
void *aligned_alloc(size_t align, size_t n) { return alloc_aligned(n ? n : 1, align); }
void *valloc(size_t n) { return alloc_aligned(n ? n : 1, 4096); }
void *pvalloc(size_t n) { return alloc_aligned((n + 4095) & ~(size_t)4095, 4096); }
size_t malloc_usable_size(void *p) { return p ? usable(p) : 0; }
