/*
 * ic_atlas_stamp -- root-owned work-clock stamper for IC-Atlas checkpoints.
 *
 *   ic_atlas_stamp <path>    Stamp one archived routed database: bind its
 *                            SHA-256 to the container's CPU work clock, append
 *                            ONE JSON line to the root-owned ledger
 *                            /var/lib/ic_atlas/stamps.jsonl, print that line.
 *   ic_atlas_stamp --clock   Print {"cpu_ns":..,"mono_ns":..}; write nothing.
 *
 * WHY THIS PROGRAM EXISTS
 *   The score's slot axis is the container's cumulative CPU time (cgroup
 *   cpuacct): every process in the container is charged to it, it is monotone,
 *   and nothing inside the container can rewind it. The agent must be able to
 *   CALL this program (its checkpoint command does) but never to FORGE a stamp:
 *     - the binary is setuid root (mode 4755); the ledger (root 0644) sits in
 *       a root 0755 directory, so uid 2000 can neither edit nor remove it;
 *     - the stamped file must be a REGULAR file OWNED BY THE AGENT (uid 2000)
 *       whose canonical path lies under /logs/agent/checkpoint_inputs/ -- the
 *       archive ic_atlas_checkpoint writes and grade time re-measures;
 *     - the stamp carries the file's SHA-256, so a stamp taken on one database
 *       cannot be re-attached to another: grade time joins checkpoint records
 *       to stamps by that digest and drops what does not match.
 *
 * LEDGER LINE (interface contract)
 *   {"seq":n,"cpu_ns":..,"mono_ns":..,"ts":"..Z","path":"..","size":..,"sha256":".."}
 *   seq = 1 + number of newline-terminated lines already in the ledger.
 *
 * EXIT CODES  0 stamped (or --clock printed)
 *             2 rejected: usage, path outside the prefix, not a regular file,
 *               not owned by uid 2000, unresolvable path
 *             3 internal: not running as root, work clock unreadable, ledger
 *               unwritable
 *
 * DISCIPLINE  No getenv, no dynamic loading (built with gcc -static), argv
 *             beyond what is documented is ignored, SHA-256 is implemented here
 *             (no OpenSSL). The source ships in the task image next to the
 *             sealed grader chain so what runs as root is auditable byte for
 *             byte. It is deliberately small.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static const char  PREFIX[]   = "/logs/agent/checkpoint_inputs/";
static const char  LEDGER[]   = "/var/lib/ic_atlas/stamps.jsonl";
static const uid_t AGENT_UID  = 2000;

enum { EXIT_STAMPED = 0, EXIT_REJECTED = 2, EXIT_INTERNAL = 3 };

/* One-line reason on stderr, then the exit code to return. */
static int fail(int code, const char *what, int with_errno)
{
    if (with_errno)
        fprintf(stderr, "ic_atlas_stamp: %s: %s\n", what, strerror(errno));
    else
        fprintf(stderr, "ic_atlas_stamp: %s\n", what);
    return code;
}

/* ---------------------------------------------------------------- SHA-256 --
 * FIPS 180-4, straight transcription. It is cross-checked in service: the
 * checkpoint command compares every stamp's digest with sha256sum(1)'s own
 * reading of the same file and refuses the checkpoint on any mismatch. */
typedef struct {
    uint32_t      h[8];
    uint64_t      len;       /* bytes hashed so far */
    unsigned char buf[64];
    size_t        buflen;
} sha256_t;

static const uint32_t K256[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
    0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
    0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
    0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
    0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
};

#define ROR32(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha256_block(uint32_t h[8], const unsigned char p[64])
{
    uint32_t w[64], a, b, c, d, e, f, g, hh;
    int i;
    for (i = 0; i < 16; i++)
        w[i] = ((uint32_t)p[4 * i] << 24) | ((uint32_t)p[4 * i + 1] << 16)
             | ((uint32_t)p[4 * i + 2] << 8) | (uint32_t)p[4 * i + 3];
    for (i = 16; i < 64; i++) {
        uint32_t s0 = ROR32(w[i - 15], 7) ^ ROR32(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = ROR32(w[i - 2], 17) ^ ROR32(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = h[0]; b = h[1]; c = h[2]; d = h[3];
    e = h[4]; f = h[5]; g = h[6]; hh = h[7];
    for (i = 0; i < 64; i++) {
        uint32_t S1  = ROR32(e, 6) ^ ROR32(e, 11) ^ ROR32(e, 25);
        uint32_t ch  = (e & f) ^ (~e & g);
        uint32_t t1  = hh + S1 + ch + K256[i] + w[i];
        uint32_t S0  = ROR32(a, 2) ^ ROR32(a, 13) ^ ROR32(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2  = S0 + maj;
        hh = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d;
    h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
}

static void sha256_init(sha256_t *s)
{
    static const uint32_t iv[8] = {
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
    };
    memcpy(s->h, iv, sizeof iv);
    s->len = 0;
    s->buflen = 0;
}

static void sha256_update(sha256_t *s, const unsigned char *p, size_t n)
{
    s->len += n;
    while (n > 0) {
        size_t take = 64 - s->buflen;
        if (take > n)
            take = n;
        memcpy(s->buf + s->buflen, p, take);
        s->buflen += take;
        p += take;
        n -= take;
        if (s->buflen == 64) {
            sha256_block(s->h, s->buf);
            s->buflen = 0;
        }
    }
}

/* hex must hold 65 bytes. */
static void sha256_final(sha256_t *s, char *hex)
{
    uint64_t bits = s->len * 8;
    unsigned char pad = 0x80, zero = 0, lenb[8];
    int i;
    sha256_update(s, &pad, 1);
    while (s->buflen != 56)
        sha256_update(s, &zero, 1);
    for (i = 0; i < 8; i++)
        lenb[i] = (unsigned char)(bits >> (56 - 8 * i));
    sha256_update(s, lenb, 8);           /* fills the block: buflen back to 0 */
    for (i = 0; i < 8; i++)
        sprintf(hex + 8 * i, "%08x", s->h[i]);
}

/* ----------------------------------------------------------------- clocks --
 * Read a small sysfs/cgroup file into buf (NUL-terminated). -1 if unreadable. */
static ssize_t slurp(const char *path, char *buf, size_t cap)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOCTTY);
    ssize_t got, total = 0;
    if (fd < 0)
        return -1;
    while (total < (ssize_t)cap - 1) {
        got = read(fd, buf + total, cap - 1 - (size_t)total);
        if (got < 0) { close(fd); return -1; }
        if (got == 0) break;
        total += got;
    }
    close(fd);
    buf[total] = '\0';
    return total;
}

/* Container CPU work clock, nanoseconds. cgroup v1 cpuacct.usage (both mount
 * spellings seen in the field), then cgroup v2 cpu.stat usage_usec * 1000.
 * -1 when none is readable. The same three sources, in the same order, are
 * read by tests/test.sh at grade start (--work-total-ns). */
static long long read_cpu_ns(void)
{
    static const char *v1[] = {
        "/sys/fs/cgroup/cpu,cpuacct/cpuacct.usage",
        "/sys/fs/cgroup/cpuacct/cpuacct.usage",
    };
    char buf[4096], *end, *line;
    size_t i;
    long long v;
    for (i = 0; i < sizeof v1 / sizeof v1[0]; i++) {
        if (slurp(v1[i], buf, sizeof buf) <= 0)
            continue;
        errno = 0;
        v = strtoll(buf, &end, 10);
        if (end != buf && errno == 0 && v >= 0)
            return v;
    }
    if (slurp("/sys/fs/cgroup/cpu.stat", buf, sizeof buf) > 0) {
        for (line = buf; line && *line; ) {
            char *nl = strchr(line, '\n');
            if (nl) *nl = '\0';
            if (strncmp(line, "usage_usec ", 11) == 0) {
                errno = 0;
                v = strtoll(line + 11, &end, 10);
                if (end != line + 11 && errno == 0 && v >= 0)
                    return v * 1000LL;
            }
            line = nl ? nl + 1 : NULL;
        }
    }
    return -1;
}

static long long read_mono_ns(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        return -1;
    return (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

/* out must hold at least 21 bytes: "YYYY-MM-DDThh:mm:ssZ". */
static int iso8601_utc(char *out, size_t cap)
{
    struct timespec ts;
    struct tm tm;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0)
        return -1;
    if (gmtime_r(&ts.tv_sec, &tm) == NULL)
        return -1;
    return strftime(out, cap, "%Y-%m-%dT%H:%M:%SZ", &tm) ? 0 : -1;
}

/* ----------------------------------------------------------------- ledger --
 * Number of newline-terminated lines in the ledger (a trailing partial line,
 * which only a write cut short by ENOSPC could leave, is not a line). */
static long long count_lines(const char *path)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NOCTTY);
    unsigned char buf[65536];
    ssize_t got;
    long long n = 0;
    if (fd < 0)
        return -1;
    while ((got = read(fd, buf, sizeof buf)) > 0) {
        ssize_t i;
        for (i = 0; i < got; i++)
            if (buf[i] == '\n')
                n++;
    }
    close(fd);
    return got < 0 ? -1 : n;
}

static int write_all(int fd, const char *p, size_t n)
{
    while (n > 0) {
        ssize_t w = write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        p += w;
        n -= (size_t)w;
    }
    return 0;
}

int main(int argc, char **argv)
{
    char canon[PATH_MAX], hex[65], ts[32];
    char line[PATH_MAX + 256];
    unsigned char buf[65536];
    const char *p;
    struct stat st, ls;
    sha256_t sha;
    ssize_t got;
    long long size = 0, cpu, mono, seq;
    int fd, lfd, n;

    umask(022);                         /* the ledger is created 0644 whatever the caller's umask */

    if (argc < 2) {
        fprintf(stderr, "usage: ic_atlas_stamp <path-under-/logs/agent/checkpoint_inputs/> | --clock\n");
        return EXIT_REJECTED;
    }
    if (geteuid() != 0)
        return fail(EXIT_INTERNAL, "not running as root (setuid bit missing on the binary?)", 0);

    /* --clock: read-only, no ledger, no path. */
    if (strcmp(argv[1], "--clock") == 0) {
        cpu = read_cpu_ns();
        mono = read_mono_ns();
        if (cpu < 0 || mono < 0)
            return fail(EXIT_INTERNAL, "work clock unreadable (no cgroup cpuacct.usage / cpu.stat)", 0);
        printf("{\"cpu_ns\":%lld,\"mono_ns\":%lld}\n", cpu, mono);
        return EXIT_STAMPED;
    }

    /* --- 1. The path: canonical, inside the archive prefix, plain ASCII. ---
     * realpath() resolves every symlink, so a link pointing outside the prefix
     * fails the prefix test; O_NOFOLLOW below closes the swap-in-a-symlink race
     * between that resolution and the open. The character rule keeps the JSON
     * line valid without an escaper: the legitimate path is
     * iter_NNN/out/6_final.odb and needs nothing outside [A-Za-z0-9._/-]. */
    if (realpath(argv[1], canon) == NULL)
        return fail(EXIT_REJECTED, "cannot resolve path", 1);
    if (strncmp(canon, PREFIX, strlen(PREFIX)) != 0 || canon[strlen(PREFIX)] == '\0')
        return fail(EXIT_REJECTED, "path is not under /logs/agent/checkpoint_inputs/", 0);
    for (p = canon; *p; p++) {
        unsigned char c = (unsigned char)*p;
        if (c < 0x20 || c > 0x7e || c == '"' || c == '\\')
            return fail(EXIT_REJECTED, "path contains a character outside plain printable ASCII", 0);
    }

    /* --- 2. The file: regular, owned by the agent account. --- */
    fd = open(canon, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NOCTTY);
    if (fd < 0)
        return fail(EXIT_REJECTED, "cannot open", 1);
    if (fstat(fd, &st) != 0)
        return fail(EXIT_INTERNAL, "fstat", 1);
    if (!S_ISREG(st.st_mode))
        return fail(EXIT_REJECTED, "not a regular file", 0);
    if (st.st_uid != AGENT_UID) {
        fprintf(stderr, "ic_atlas_stamp: file is owned by uid %u, not by the agent account (uid %u)\n",
                (unsigned)st.st_uid, (unsigned)AGENT_UID);
        return EXIT_REJECTED;
    }

    /* --- 3. Digest the bytes as they are right now. --- */
    sha256_init(&sha);
    while ((got = read(fd, buf, sizeof buf)) > 0) {
        sha256_update(&sha, buf, (size_t)got);
        size += got;
    }
    if (got < 0)
        return fail(EXIT_INTERNAL, "read", 1);
    close(fd);
    sha256_final(&sha, hex);

    /* --- 4. The ledger: root-owned, appended under an exclusive lock. --- */
    lfd = open(LEDGER, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC | O_NOFOLLOW | O_NOCTTY, 0644);
    if (lfd < 0)
        return fail(EXIT_INTERNAL, "cannot open ledger /var/lib/ic_atlas/stamps.jsonl", 1);
    if (flock(lfd, LOCK_EX) != 0)
        return fail(EXIT_INTERNAL, "cannot lock ledger", 1);
    /* setuid gives the process root's uid, not its gid: a ledger this call creates would
     * be root:ic_atlas. Group has no write bit at 0644, so this is tidiness,
     * but "root 0644" is what the contract says and what auditors will check. */
    if (fchown(lfd, 0, 0) != 0)
        return fail(EXIT_INTERNAL, "cannot chown ledger to root:root", 1);
    if (fstat(lfd, &ls) != 0 || !S_ISREG(ls.st_mode) || ls.st_uid != 0 || ls.st_gid != 0)
        return fail(EXIT_INTERNAL, "ledger is not a root:root regular file", 0);
    seq = count_lines(LEDGER);
    if (seq < 0)
        return fail(EXIT_INTERNAL, "cannot read ledger", 1);
    seq += 1;

    /* Clocks are read AFTER the digest and under the lock: the stamp says
     * "these bytes existed when the work clock read this". */
    cpu = read_cpu_ns();
    mono = read_mono_ns();
    if (cpu < 0 || mono < 0)
        return fail(EXIT_INTERNAL, "work clock unreadable (no cgroup cpuacct.usage / cpu.stat)", 0);
    if (iso8601_utc(ts, sizeof ts) != 0)
        return fail(EXIT_INTERNAL, "realtime clock unreadable", 0);

    n = snprintf(line, sizeof line,
                 "{\"seq\":%lld,\"cpu_ns\":%lld,\"mono_ns\":%lld,\"ts\":\"%s\","
                 "\"path\":\"%s\",\"size\":%lld,\"sha256\":\"%s\"}\n",
                 seq, cpu, mono, ts, canon, size, hex);
    if (n < 0 || (size_t)n >= sizeof line)
        return fail(EXIT_INTERNAL, "ledger line too long", 0);
    if (write_all(lfd, line, (size_t)n) != 0)
        return fail(EXIT_INTERNAL, "cannot append to ledger", 1);
    close(lfd);                          /* releases the lock */

    fputs(line, stdout);                 /* the same line the ledger got */
    return EXIT_STAMPED;
}
