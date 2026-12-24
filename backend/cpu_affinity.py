"""CPU scheduling for isolated model workers on Windows hybrid processors."""

import os
import struct
import sys

from agy_timing import event, perf_counter


def cpu_efficiency_classes(data):
    """Decode CPU Set records for a single Windows processor group."""
    classes = {}
    offset = 0
    while offset + 8 <= len(data):
        size, kind = struct.unpack_from("<II", data, offset)
        if size < 8 or offset + size > len(data):
            return {}
        if kind == 0:  # CpuSetInformation
            if size < 19:
                return {}
            group, logical, _, _, _, efficiency = struct.unpack_from("<HBBBBB", data, offset + 12)
            if group != 0:
                return {}
            classes[logical] = efficiency
        offset += size
    return classes if offset == len(data) else {}


def read_cpu_efficiency_classes():
    import ctypes

    query = ctypes.WinDLL("kernel32", use_last_error=True).GetSystemCpuSetInformation
    query.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                      ctypes.c_void_p, ctypes.c_ulong]
    query.restype = ctypes.c_int
    size = ctypes.c_ulong()
    query(None, 0, ctypes.byref(size), None, 0)
    if not size.value:
        return {}
    data = ctypes.create_string_buffer(size.value)
    if not query(data, len(data), ctypes.byref(size), None, 0):
        return {}
    return cpu_efficiency_classes(data.raw[:size.value])


def prefer_performance_cores(stage):
    """Prefer the high-performance class for a dedicated Windows model worker."""
    if sys.platform != "win32" or os.environ.get("DUB_PREFER_PERFORMANCE_CORES") == "0":
        return
    try:
        import psutil
    except ImportError:
        return

    started = perf_counter()
    try:
        classes = read_cpu_efficiency_classes()
        if len(set(classes.values())) < 2:
            return
        process = psutil.Process()
        allowed = set(process.cpu_affinity())
        if allowed != classes.keys():
            return  # Respect an affinity restriction inherited from the caller.
        best_class = max(classes.values())
        preferred = sorted(cpu for cpu in allowed if classes[cpu] == best_class)
        if len(preferred) < 4 or len(preferred) * 2 < len(allowed):
            return
        process.cpu_affinity(preferred)
    except (AttributeError, OSError, ValueError, psutil.Error):
        return
    event(f"{stage}_cpu_affinity", started, cores=preferred, ok=True)
