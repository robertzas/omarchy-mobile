// SPDX-License-Identifier: MIT
// Execute a command with Android's system uid, without an app-uid NNAPI path.

#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static uid_t parse_id(const char *name, uid_t fallback) {
    const char *value = getenv(name);
    return value && *value ? (uid_t)strtoul(value, NULL, 10) : fallback;
}

int main(int argc, char **argv) {
    uid_t uid = parse_id("TPU_UID", 1000);
    gid_t gid = parse_id("TPU_GID", 1000);
    if (argc < 2) {
        fputs("usage: tpu-system-exec COMMAND [ARG...]\n", stderr);
        return 64;
    }
    if (setgroups(0, NULL) < 0) {
        perror("setgroups");
        return 126;
    }
    if (setgid(gid) < 0) {
        perror("setgid");
        return 126;
    }
    if (setuid(uid) < 0) {
        perror("setuid");
        return 126;
    }
    {
        const char *stop = getenv("TPU_CP3A_STOP_BEFORE_EXEC");
        if (stop && stop[0] == '1' && stop[1] == '\0') {
            if (unsetenv("TPU_CP3A_STOP_BEFORE_EXEC") < 0) {
                perror("unsetenv(TPU_CP3A_STOP_BEFORE_EXEC)");
                return 125;
            }
            if (kill(getpid(), SIGSTOP) < 0) {
                perror("kill(SIGSTOP)");
                return 125;
            }
        }
    }
    execv(argv[1], &argv[1]);
    perror("execv");
    return 127;
}
