import ctypes
import os
import sys

_PR_SET_DUMPABLE = 4


def harden_process() -> None:
    """When OJ_NONDUMPABLE=1, make this process non-dumpable.

    In the single-container deployment, submitted programs run under the same
    uid as the services. A non-dumpable process's /proc/<pid>/environ (which
    holds the database password) becomes unreadable to other processes, and it
    cannot be ptrace-attached."""
    if os.getenv("OJ_NONDUMPABLE") != "1" or not sys.platform.startswith("linux"):
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(_PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_DUMPABLE) failed")
