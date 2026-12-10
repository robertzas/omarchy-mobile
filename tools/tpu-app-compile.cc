// SPDX-License-Identifier: MIT
// Compile a TFLite model through the stock App/compiler API and save the
// returned CompilerServiceOutput FD. This never registers or executes a graph.

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

extern "C" int CompileSubgraphFlatbuffer(int model_fd, uint64_t model_size,
                                         const void *options,
                                         uint64_t options_size, int *out_fd,
                                         int64_t *out_size, char **error_message);

namespace {

constexpr uint64_t kMaxIoSize = 64 * 1024 * 1024;

int FileError(const char *what, const char *path) {
    fprintf(stderr, "%s %s: %s\n", what, path, strerror(errno));
    return 1;
}

int WriteExact(int fd, const void *buffer, uint64_t size) {
    const uint8_t *in = static_cast<const uint8_t *>(buffer);
    uint64_t done = 0;
    while (done < size) {
        ssize_t put = write(fd, in + done, size - done);
        if (put <= 0)
            return -1;
        done += static_cast<uint64_t>(put);
    }
    return 0;
}

} // namespace

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "usage: %s MODEL.tflite OUTPUT.bin\n", argv[0]);
        return 64;
    }
    const char *model_path = argv[1];
    const char *output_path = argv[2];
    int model_fd = open(model_path, O_RDONLY);
    if (model_fd < 0)
        return FileError("open", model_path);
    struct stat st;
    if (fstat(model_fd, &st) < 0)
        return FileError("fstat", model_path);
    if (st.st_size <= 0 || static_cast<uint64_t>(st.st_size) > kMaxIoSize) {
        fprintf(stderr, "invalid model size: %jd\n", static_cast<intmax_t>(st.st_size));
        close(model_fd);
        return 65;
    }
    uint64_t model_size = static_cast<uint64_t>(st.st_size);
    const uint8_t options = 0;
    int out_fd = -1;
    int64_t out_size = -1;
    char *error = nullptr;
    int rc = CompileSubgraphFlatbuffer(model_fd, model_size, &options, 0,
                                       &out_fd, &out_size, &error);
    printf("CompileSubgraphFlatbuffer rc=%d out_fd=%d out_size=%jd%s%s\n", rc,
           out_fd, static_cast<intmax_t>(out_size), error ? " error=" : "",
           error ? error : "");
    close(model_fd);
    if (rc != 0 || out_fd < 0 || out_size < 0 ||
        static_cast<uint64_t>(out_size) > kMaxIoSize) {
        free(error);
        if (out_fd >= 0)
            close(out_fd);
        return 1;
    }

    if (lseek(out_fd, 0, SEEK_SET) < 0) {
        rc = FileError("lseek compiler output", "fd");
        free(error);
        close(out_fd);
        return rc;
    }
    int output_fd = open(output_path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (output_fd < 0) {
        rc = FileError("open", output_path);
        free(error);
        close(out_fd);
        return rc;
    }
    uint8_t buffer[65536];
    uint64_t remaining = static_cast<uint64_t>(out_size);
    while (remaining > 0) {
        uint64_t chunk = remaining < sizeof(buffer) ? remaining : sizeof(buffer);
        ssize_t got = read(out_fd, buffer, chunk);
        if (got <= 0 || WriteExact(output_fd, buffer, static_cast<uint64_t>(got)) < 0) {
            rc = FileError("copy compiler output", output_path);
            break;
        }
        remaining -= static_cast<uint64_t>(got);
    }
    close(output_fd);
    close(out_fd);
    free(error);
    if (rc == 0 && remaining == 0)
        printf("saved compiler output: %s (%jd bytes)\n", output_path,
               static_cast<intmax_t>(out_size));
    return rc == 0 && remaining == 0 ? 0 : 1;
}
