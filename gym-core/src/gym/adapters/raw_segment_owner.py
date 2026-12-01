"""Identify raw segments whose writers hold a per-file operating-system lock."""

import errno
import os

_MARK = b"tradinggym-raw-writer/1\n"


def owner_path(segment):
    return segment.with_name(f".{segment.name}.owner")


def try_lock(stream):
    try:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        if error.errno not in (errno.EACCES, errno.EAGAIN):
            raise
        return False
    return True


def mark_owned(stream):
    stream.seek(1)
    stream.write(_MARK)
    stream.flush()
    os.fsync(stream.fileno())


def is_marked(stream):
    stream.seek(1)
    return stream.read(len(_MARK) + 1) == _MARK
