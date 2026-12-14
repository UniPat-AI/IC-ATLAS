/* Private stdio transport for the unchanged cached native model.
 *
 * The model's original "%d %d %h\n" scan waits for another record when its
 * input is a pipe. End only that record's whitespace scan after its newline,
 * without setting the FILE EOF flag or inserting/consuming any event byte.
 * Its next scan blocks normally for the next record on the same open pipe.
 * Also flush each original output write. No HDL, signal, time, or settle
 * operation is added. Only the two exact private pipe paths are affected.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef getc
#undef fgetc
#undef ungetc

static FILE *input_stream;
static int after_newline;
static FILE *(*next_fopen)(const char *, const char *);
static FILE *(*next_fopen64)(const char *, const char *);
static int (*next_fgetc)(FILE *);
static int (*next_ungetc)(int, FILE *);
static int (*next_fclose)(FILE *);

__attribute__((constructor)) static void initialize(void) {
    next_fopen = dlsym(RTLD_NEXT, "fopen");
    next_fopen64 = dlsym(RTLD_NEXT, "fopen64");
    next_fgetc = dlsym(RTLD_NEXT, "fgetc");
    next_ungetc = dlsym(RTLD_NEXT, "ungetc");
    next_fclose = dlsym(RTLD_NEXT, "fclose");
}

static FILE *prepare(FILE *stream, const char *path) {
    const char *input = getenv("CHIP_NATIVE_SESSION_INPUT");
    const char *output = getenv("CHIP_NATIVE_SESSION_OUTPUT");
    if (stream && input && !strcmp(path, input)) {
        input_stream = stream;
        after_newline = 0;
    }
    if (stream && output && !strcmp(path, output) && setvbuf(stream, NULL, _IONBF, 0)) {
        next_fclose(stream);
        errno = EIO;
        return NULL;
    }
    return stream;
}

FILE *fopen(const char *path, const char *mode) {
    return prepare(next_fopen(path, mode), path);
}
FILE *fopen64(const char *path, const char *mode) {
    return prepare(next_fopen64(path, mode), path);
}
int fgetc(FILE *stream) {
    if (stream == input_stream && after_newline) {
        after_newline = 0;
        return EOF; /* record boundary only: no feof bit, no event data */
    }
    int value = next_fgetc(stream);
    if (stream == input_stream && value == '\n')
        after_newline = 1;
    return value;
}
int getc(FILE *stream) { return fgetc(stream); }
int _IO_getc(FILE *stream) { return fgetc(stream); }
int ungetc(int value, FILE *stream) {
    if (stream == input_stream && value == '\n')
        after_newline = 0;
    return next_ungetc(value, stream);
}
int fclose(FILE *stream) {
    if (stream == input_stream) {
        input_stream = NULL;
        after_newline = 0;
    }
    return next_fclose(stream);
}
