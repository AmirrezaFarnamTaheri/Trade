"""Operating-system budgets for persistent background research workers."""

import os
import uuid
from contextlib import contextmanager

MEMORY_BYTES = 1 << 30
CPU_RATE = 2500  # Windows CPU rate in 1/10,000ths of host capacity.
CPU_SECONDS = 300  # POSIX process CPU time in addition to the supervisor wall deadline.


def limit_posix_worker():
    import resource

    os.nice(10)
    for kind, ceiling in ((resource.RLIMIT_AS, MEMORY_BYTES), (resource.RLIMIT_CPU, CPU_SECONDS)):
        soft, hard = resource.getrlimit(kind)
        limit = min(item for item in (soft, hard, ceiling) if item != resource.RLIM_INFINITY)
        resource.setrlimit(kind, (limit, limit))


@contextmanager
def windows_job(*, limited=True):
    """The supervisor owns the last handle, even when a venv redirector launches Python."""
    import ctypes as c
    from ctypes import wintypes as w

    class BasicLimit(c.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", c.c_longlong), ("PerJobUserTimeLimit", c.c_longlong),
            ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", c.c_size_t),
            ("MaximumWorkingSetSize", c.c_size_t), ("ActiveProcessLimit", w.DWORD),
            ("Affinity", c.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD),
        ]

    class ExtendedLimit(c.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimit), ("IoInfo", c.c_ulonglong * 6),
            ("ProcessMemoryLimit", c.c_size_t), ("JobMemoryLimit", c.c_size_t),
            ("PeakProcessMemoryUsed", c.c_size_t), ("PeakJobMemoryUsed", c.c_size_t),
        ]

    class CpuLimit(c.Structure):
        _fields_ = [("ControlFlags", w.DWORD), ("CpuRate", w.DWORD)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateJobObjectW
    create.argtypes, create.restype = (c.c_void_p, w.LPCWSTR), w.HANDLE
    close = kernel.CloseHandle
    close.argtypes, close.restype = (w.HANDLE,), w.BOOL
    set_info = kernel.SetInformationJobObject
    set_info.argtypes, set_info.restype = (w.HANDLE, c.c_int, c.c_void_p, w.DWORD), w.BOOL
    terminate = kernel.TerminateJobObject
    terminate.argtypes, terminate.restype = (w.HANDLE, w.UINT), w.BOOL
    name = "Local\\TradingGYMResearch-" + uuid.uuid4().hex
    job = create(None, name)
    if not job:
        raise c.WinError(c.get_last_error())
    try:
        extended = ExtendedLimit()
        # Always tie the real Python worker to the supervisor, even through the venv redirector.
        extended.BasicLimitInformation.LimitFlags = 0x2000 | 0x0008
        extended.BasicLimitInformation.ActiveProcessLimit = 1
        if limited:
            extended.BasicLimitInformation.LimitFlags |= 0x0200
            extended.JobMemoryLimit = MEMORY_BYTES
        if not set_info(job, 9, c.byref(extended), c.sizeof(extended)):
            raise c.WinError(c.get_last_error())
        if limited:
            cpu = CpuLimit(0x1 | 0x4, CPU_RATE)
            if not set_info(job, 15, c.byref(cpu), c.sizeof(cpu)):
                raise c.WinError(c.get_last_error())
        yield name
    finally:
        terminate(job, 1)
        close(job)


def join_windows_job(name, *, background=True):
    import ctypes as c
    from ctypes import wintypes as w

    kernel = c.WinDLL("kernel32", use_last_error=True)
    open_job = kernel.OpenJobObjectW
    open_job.argtypes, open_job.restype = (w.DWORD, w.BOOL, w.LPCWSTR), w.HANDLE
    close = kernel.CloseHandle
    close.argtypes, close.restype = (w.HANDLE,), w.BOOL
    assign = kernel.AssignProcessToJobObject
    assign.argtypes, assign.restype = (w.HANDLE, w.HANDLE), w.BOOL
    current = kernel.GetCurrentProcess
    current.argtypes, current.restype = (), w.HANDLE
    priority = kernel.SetPriorityClass
    priority.argtypes, priority.restype = (w.HANDLE, w.DWORD), w.BOOL

    job = open_job(0x0001, False, name)  # JOB_OBJECT_ASSIGN_PROCESS
    if not job:
        raise c.WinError(c.get_last_error())
    try:
        process = current()
        if (background and not priority(process, 0x4000)) or not assign(job, process):
            raise c.WinError(c.get_last_error())
    finally:
        close(job)
