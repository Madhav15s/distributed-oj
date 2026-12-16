#!/usr/bin/env python3
"""Run one untrusted program under resource limits and report what it used.

This file is self-contained (standard library only) because it runs in two
places: inside the Docker sandbox image, and directly on the judge host when
JUDGE_EXECUTOR=subprocess.

The program's stdin is read from this process's stdin. A single JSON object is
printed to stdout:

    {"exit_code", "signal", "cpu_ms", "wall_ms", "max_rss_kb", "timed_out",
     "output_limit_exceeded", "stdout", "stderr", "isolation"}

CPU time (user + sys) is what the verdict uses: it excludes container start-up
and is much less sensitive to other workers sharing the machine than wall time.
Wall time is still capped so that sleeping or blocked programs are killed.
"""

import argparse
import ctypes
import json
import math
import os
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time

OUTPUT_LIMIT_BYTES = 16 * 1024 * 1024
STDERR_RETURN_BYTES = 8 * 1024

# --- Landlock (Linux >= 5.13), used only in subprocess mode -----------------
_SYS_CREATE_RULESET = 444
_SYS_ADD_RULE = 445
_SYS_RESTRICT_SELF = 446
_PR_SET_NO_NEW_PRIVS = 38
_RULE_PATH_BENEATH = 1
_FS_EXECUTE = 1 << 0
_FS_WRITE_FILE = 1 << 1
_FS_READ_FILE = 1 << 2
_FS_READ_DIR = 1 << 3
_FS_REMOVE_DIR = 1 << 4
_FS_REMOVE_FILE = 1 << 5
_FS_MAKE_CHAR = 1 << 6
_FS_MAKE_DIR = 1 << 7
_FS_MAKE_REG = 1 << 8
_FS_MAKE_SOCK = 1 << 9
_FS_MAKE_FIFO = 1 << 10
_FS_MAKE_BLOCK = 1 << 11
_FS_MAKE_SYM = 1 << 12
_FS_REFER = 1 << 13
_FS_TRUNCATE = 1 << 14
_FS_IOCTL_DEV = 1 << 15
_NET_BIND_TCP = 1 << 0
_NET_CONNECT_TCP = 1 << 1
_SCOPE_ABSTRACT_UNIX = 1 << 0
_SCOPE_SIGNAL = 1 << 1

READ_ONLY_PATHS = ("/usr", "/lib", "/lib32", "/lib64", "/bin", "/sbin", "/etc", "/opt", "/proc", "/sys")
DEVICE_FILES = ("/dev/null", "/dev/zero", "/dev/urandom", "/dev/random")

_libc = ctypes.CDLL(None, use_errno=True)
_libc.syscall.restype = ctypes.c_long


def landlock_abi() -> int:
    if not sys.platform.startswith("linux"):
        return 0
    abi = _libc.syscall(_SYS_CREATE_RULESET, None, ctypes.c_size_t(0), ctypes.c_uint32(1))
    return max(int(abi), 0)


def _fs_mask(abi: int) -> int:
    mask = (1 << 13) - 1  # ABI 1: bits 0..12
    if abi >= 2:
        mask |= _FS_REFER
    if abi >= 3:
        mask |= _FS_TRUNCATE
    if abi >= 5:
        mask |= _FS_IOCTL_DEV
    return mask


def apply_landlock(workdir: str) -> str:
    """Confine this process (and its children) to read-only system paths plus
    read/write in ``workdir``; on ABI >= 4 also forbid all TCP, on ABI >= 6
    forbid signalling processes outside the sandbox. Returns a description."""
    abi = landlock_abi()
    if abi <= 0:
        return "none"
    handled_fs = _fs_mask(abi)
    handled_net = (_NET_BIND_TCP | _NET_CONNECT_TCP) if abi >= 4 else 0
    scoped = (_SCOPE_ABSTRACT_UNIX | _SCOPE_SIGNAL) if abi >= 6 else 0
    if abi >= 6:
        attr = (ctypes.c_uint64 * 3)(handled_fs, handled_net, scoped)
    elif abi >= 4:
        attr = (ctypes.c_uint64 * 2)(handled_fs, handled_net)
    else:
        attr = (ctypes.c_uint64 * 1)(handled_fs)
    ruleset_fd = _libc.syscall(_SYS_CREATE_RULESET, ctypes.byref(attr), ctypes.c_size_t(ctypes.sizeof(attr)), ctypes.c_uint32(0))
    if ruleset_fd < 0:
        raise OSError(ctypes.get_errno(), "landlock_create_ruleset failed")

    class PathBeneath(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]

    def allow(path: str, access: int) -> None:
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except OSError:
            return
        try:
            if not os.path.isdir(path):
                # Directory-only rights are invalid on files.
                access &= _FS_EXECUTE | _FS_WRITE_FILE | _FS_READ_FILE | _FS_TRUNCATE | _FS_IOCTL_DEV
            rule = PathBeneath(access & handled_fs, fd)
            if _libc.syscall(_SYS_ADD_RULE, ctypes.c_int(ruleset_fd), ctypes.c_int(_RULE_PATH_BENEATH), ctypes.byref(rule), ctypes.c_uint32(0)) < 0:
                raise OSError(ctypes.get_errno(), f"landlock_add_rule failed for {path}")
        finally:
            os.close(fd)

    read_exec = _FS_EXECUTE | _FS_READ_FILE | _FS_READ_DIR
    for path in READ_ONLY_PATHS:
        allow(path, read_exec)
    for path in DEVICE_FILES:
        allow(path, _FS_READ_FILE | _FS_WRITE_FILE | _FS_IOCTL_DEV)
    allow(workdir, handled_fs)

    if _libc.prctl(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "PR_SET_NO_NEW_PRIVS failed")
    if _libc.syscall(_SYS_RESTRICT_SELF, ctypes.c_int(ruleset_fd), ctypes.c_uint32(0)) != 0:
        raise OSError(ctypes.get_errno(), "landlock_restrict_self failed")
    os.close(ruleset_fd)
    parts = [f"landlock-abi{abi}", "fs"]
    if handled_net:
        parts.append("net")
    if scoped:
        parts.append("signals")
    return "+".join(parts)


def _uid_task_count(uid: int) -> int:
    """Number of tasks (threads) owned by ``uid``; RLIMIT_NPROC counts these."""
    count = 0
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid == uid:
                count += len(os.listdir(f"/proc/{entry}/task"))
        except OSError:
            continue
    return count


def _can_fork_with_nproc(limit: int) -> bool:
    """Whether a process with RLIMIT_NPROC=limit can still fork."""
    pid = os.fork()
    if pid == 0:
        try:
            resource.setrlimit(resource.RLIMIT_NPROC, (limit, limit))
            child = os.fork()
        except OSError:
            os._exit(1)
        if child == 0:
            os._exit(0)
        os.waitpid(child, 0)
        os._exit(0)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status) == 0


def kernel_task_count(uid: int) -> int:
    """Tasks the kernel charges to this uid for RLIMIT_NPROC.

    Usually equal to what /proc shows, but on some hosts (e.g. Render) the uid
    is shared with processes outside this container's PID namespace, which
    /proc cannot see. Measured with test forks: fork succeeds iff count < limit.
    """
    visible = _uid_task_count(uid)
    if _can_fork_with_nproc(visible + 2):
        return visible + 1  # + the probe child itself
    low, high = visible + 2, max(visible * 2, 1024)
    while not _can_fork_with_nproc(high):
        low, high = high, high * 2
        if high > 1 << 24:
            raise RuntimeError("could not measure the process count for RLIMIT_NPROC")
    while low < high:  # smallest limit that still allows a fork
        middle = (low + high) // 2
        if _can_fork_with_nproc(middle):
            high = middle
        else:
            low = middle + 1
    return low - 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cwd")
    parser.add_argument("--cpu-ms", type=int, default=0, help="CPU time after which the program is killed")
    parser.add_argument("--wall-ms", type=int, default=0)
    parser.add_argument("--memory-mb", type=int, default=0, help="address-space cap (0 = no cap, e.g. for the JVM)")
    parser.add_argument("--max-processes", type=int, default=64, help="extra tasks the program may create")
    parser.add_argument("--landlock", choices=("off", "auto", "required"), default="off")
    parser.add_argument("--probe", action="store_true", help="print isolation support and exit")
    parser.add_argument("cmd", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    if args.probe:
        uid = os.getuid()
        print(json.dumps({"landlock_abi": landlock_abi(), "visible_tasks": _uid_task_count(uid), "kernel_tasks": kernel_task_count(uid)}))
        return 0

    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd or not args.cwd or args.cpu_ms <= 0 or args.wall_ms <= 0:
        parser.error("--cwd, --cpu-ms, --wall-ms and a command are required")

    workdir = os.path.realpath(args.cwd)
    stdin_path = os.path.join(workdir, ".stdin")
    stdout_path = os.path.join(workdir, ".stdout")
    stderr_path = os.path.join(workdir, ".stderr")
    with open(stdin_path, "wb") as handle:
        handle.write(sys.stdin.buffer.read())

    uid = os.getuid()
    # RLIMIT_NPROC counts every task of this uid, so allow a margin on top of
    # what already runs (other workers, services sharing the uid).
    nproc_limit = kernel_task_count(uid) + args.max_processes
    # Backstop only: the verdict compares measured CPU time with the limit, so
    # the kernel limit sits a second above it to guarantee the overrun is visible.
    cpu_seconds = math.ceil(args.cpu_ms / 1000) + 1
    isolation = {"value": "rlimits"}

    if args.landlock != "off":
        # Probe in the parent so a failure is reported instead of silently
        # running unconfined in the child.
        if landlock_abi() <= 0:
            if args.landlock == "required":
                print(json.dumps({"error": "landlock is required but unavailable"}))
                return 2
        else:
            isolation["value"] = "rlimits+landlock"

    def preexec() -> None:
        os.setpgid(0, 0)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT_LIMIT_BYTES, OUTPUT_LIMIT_BYTES))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        resource.setrlimit(resource.RLIMIT_NPROC, (nproc_limit, nproc_limit))
        if args.memory_mb > 0:
            limit = args.memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
            resource.setrlimit(resource.RLIMIT_STACK, (limit, limit))
        if args.landlock != "off" and landlock_abi() > 0:
            apply_landlock(workdir)

    env = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": workdir,
        "TMPDIR": workdir,
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
    }

    # Without the helper, peak memory includes ~10 MB of this runner's own pages.
    helper = os.environ.get("OJ_EXEC_PATH") or shutil.which("oj-exec")
    if helper and not os.access(helper, os.X_OK):
        helper = None
    stats_read = stats_write = None
    if helper:
        stats_read, stats_write = os.pipe()
        cmd = [helper, str(stats_write), *cmd]

    started = time.monotonic()
    with open(stdin_path, "rb") as stdin, open(stdout_path, "wb") as stdout, open(stderr_path, "wb") as stderr:
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=workdir,
                stdin=stdin,
                stdout=stdout,
                stderr=stderr,
                env=env,
                preexec_fn=preexec,
                close_fds=True,
                pass_fds=(stats_write,) if helper else (),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            print(json.dumps({"error": f"failed to start program: {exc}"}))
            return 2
    if helper:
        os.close(stats_write)

    timed_out = threading.Event()

    def kill_on_deadline() -> None:
        timed_out.set()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    timer = threading.Timer(args.wall_ms / 1000, kill_on_deadline)
    timer.start()
    _, status, usage = os.wait4(proc.pid, 0)
    wall_ms = int((time.monotonic() - started) * 1000)
    timer.cancel()
    try:  # reap anything the program left behind in its process group
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass

    cpu_ms = int((usage.ru_utime + usage.ru_stime) * 1000)
    max_rss_kb = int(usage.ru_maxrss)
    if helper:
        with os.fdopen(stats_read, "r") as handle:
            report = handle.read().split()
        if len(report) == 4:  # the helper saw the program finish
            status = int(report[0])
            cpu_ms = (int(report[1]) + int(report[2])) // 1000
            max_rss_kb = int(report[3])
    exit_code = os.waitstatus_to_exitcode(status)
    sig = -exit_code if exit_code < 0 else None
    # Killed by RLIMIT_CPU (SIGXCPU, then SIGKILL at the hard limit) is a TLE too.
    cpu_exceeded = sig == signal.SIGXCPU or cpu_ms > args.cpu_ms

    output_size = os.path.getsize(stdout_path)
    with open(stdout_path, "rb") as handle:
        out = handle.read(OUTPUT_LIMIT_BYTES)
    with open(stderr_path, "rb") as handle:
        err = handle.read(STDERR_RETURN_BYTES)
    for path in (stdin_path, stdout_path, stderr_path):
        try:
            os.unlink(path)
        except OSError:
            pass

    print(
        json.dumps(
            {
                "exit_code": exit_code if exit_code >= 0 else None,
                "signal": sig,
                "cpu_ms": cpu_ms,
                "wall_ms": wall_ms,
                "max_rss_kb": max_rss_kb,
                "timed_out": timed_out.is_set() or cpu_exceeded,
                "output_limit_exceeded": output_size >= OUTPUT_LIMIT_BYTES or sig == signal.SIGXFSZ,
                "stdout": out.decode("utf-8", errors="replace"),
                "stderr": err.decode("utf-8", errors="replace"),
                "isolation": isolation["value"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
