# SPDX-License-Identifier: MIT
"""Start a bionic binary inside the vendor chroot with fd 3/4 as its pipes.

Run by TpuDetectionBackend as a fresh process: stdin is the request pipe and
stdout the reply pipe; they become fd 3 and 4, fd 0 is /dev/null and fd 1/2
go to the log. Only the exec'd binary gets the --env variables, so glibc
processes never load bionic's LD_PRELOAD.
"""
import argparse
import os
import sys


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--env", action="append", default=[])
    parser.add_argument("command", nargs="+")
    args = parser.parse_args(argv)
    env = {}
    for item in args.env:
        key, _, value = item.partition("=")
        env[key] = value
    req = os.dup(0)
    rsp = os.dup(1)
    os.dup2(req, 3)
    os.dup2(rsp, 4)
    for fd in (req, rsp):
        if fd not in (3, 4):
            os.close(fd)
    os.set_inheritable(3, True)
    os.set_inheritable(4, True)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    log = os.open(args.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    os.dup2(log, 1)
    os.dup2(log, 2)
    for fd in (null, log):
        if fd > 4:
            os.close(fd)
    os.chroot(args.root)
    os.chdir("/")
    os.execve(args.command[0], args.command, env)


if __name__ == "__main__":
    sys.exit(main())
