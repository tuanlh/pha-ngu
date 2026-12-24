"""Optional monotonic AGY profiling, with no prompts, responses or media."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import threading
from time import perf_counter
from uuid import uuid4

_lock = threading.Lock()
_local = threading.local()


def event(name, start, **fields):
    path = os.getenv("DUB_AGY_TIMING")
    if not path:
        return
    row = dict(name=name, start=start, end=perf_counter(), pid=os.getpid(),
               thread=threading.get_ident(), **fields)
    with _lock, Path(path).open("a", encoding="utf8") as handle:
        print(json.dumps(row), file=handle)


def model_device(name, model, backend="pytorch"):
    if not os.getenv("DUB_AGY_TIMING"):
        return
    devices = sorted({str(parameter.device) for parameter in model.parameters()})
    event(name, perf_counter(), backend=backend, devices=devices)


@contextmanager
def span(name, start=None, **fields):
    if start is None:
        start = perf_counter()
    try:
        yield
    except BaseException:
        event(name, start, ok=False, **fields)
        raise
    else:
        event(name, start, ok=True, **fields)


def begin(tag, attempt, request_id):
    _local.record = dict(kind=(tag or {}).get("kind"), block=(tag or {}).get("block"),
                         attempt=attempt, request_id=request_id, start=perf_counter())


def mark(name):
    record = getattr(_local, "record", None)
    if record is not None:
        record[name] = perf_counter()


def finish(ok):
    record = _local.record
    _local.record = None
    event("request", ok=ok, **record)


def exchange_marks(result):
    record = getattr(_local, "record", None)
    if record is not None:
        for name in ("sent", "init", "first_step", "received"):
            if name in result:
                record[name] = result[name]
