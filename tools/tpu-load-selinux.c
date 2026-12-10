// SPDX-License-Identifier: MIT
// Load the chroot's stock SELinux policy before starting Android services.

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

int main(void) {
    int input = open("/sepolicy", O_RDONLY);
    if (input < 0) {
        fprintf(stderr, "open /sepolicy: %s\n", strerror(errno));
        return 1;
    }
    struct stat st;
    if (fstat(input, &st) < 0 || st.st_size <= 0) {
        fprintf(stderr, "stat /sepolicy: %s\n", strerror(errno));
        return 1;
    }
    size_t size = (size_t)st.st_size;
    unsigned char *policy = malloc(size);
    if (!policy)
        return 1;
    size_t done = 0;
    while (done < size) {
        ssize_t got = read(input, policy + done, size - done);
        if (got <= 0) {
            fprintf(stderr, "read /sepolicy: %s\n", strerror(errno));
            return 1;
        }
        done += (size_t)got;
    }
    close(input);
    int output = open("/sys/fs/selinux/load", O_WRONLY);
    if (output < 0) {
        fprintf(stderr, "open /sys/fs/selinux/load: %s\n", strerror(errno));
        return 1;
    }
    ssize_t written = write(output, policy, size);
    if (written != (ssize_t)size) {
        fprintf(stderr, "write selinux policy: %s (written %zd of %zu)\n",
                written < 0 ? strerror(errno) : "short write", written, size);
        return 1;
    }
    close(output);
    free(policy);
    printf("loaded SELinux policy: %zu bytes\n", size);
    return 0;
}
