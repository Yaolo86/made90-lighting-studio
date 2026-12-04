"""Session-local synchronization and the latest acknowledged RGB frame."""
import base64
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import mmap
import struct
import time

_k = ctypes.WinDLL('kernel32', use_last_error=True)
_k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k.CreateMutexW.restype = wintypes.HANDLE
_k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k.ReleaseMutex.argtypes = _k.CloseHandle.argtypes = [wintypes.HANDLE]
PREFIX = r'Local\MADE90.Lighting.v1.'
HEADER = struct.Struct('<QQB')
FRAME_BYTES = 298 * 3
STATES = ('offline', 'live', 'hive', 'disconnected')


class Mutex:
    def __init__(self, name):
        self.handle = _k.CreateMutexW(None, False, PREFIX+name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())

    @contextmanager
    def locked(self):
        if _k.WaitForSingleObject(self.handle, 1500) not in (0, 128):
            raise TimeoutError('Local lighting state is busy')
        try:
            yield
        finally:
            _k.ReleaseMutex(self.handle)

    def close(self):
        if self.handle:
            _k.CloseHandle(self.handle)
            self.handle = None


class FrameBus:
    def __init__(self):
        self.lock = Mutex('FramesLock')
        self.mem = mmap.mmap(-1, HEADER.size+FRAME_BYTES, tagname=PREFIX+'Frames')
        self.last = 0

    def publish(self, state, colors=None):
        now = time.monotonic_ns()
        rgb = b''.join(map(bytes, colors)) if colors is not None else bytes(FRAME_BYTES)
        if len(rgb) != FRAME_BYTES or (state == 'live') != (colors is not None):
            raise ValueError('Unexpected frame')
        with self.lock.locked():
            self.mem[:] = HEADER.pack(now, time.time_ns()//1000000, STATES.index(state)) + rgb
        self.last = now

    def read(self, after=''):
        with self.lock.locked():
            data = self.mem[:]
        seq, stamp, index = HEADER.unpack_from(data)
        state = STATES[index] if seq and time.monotonic_ns()-seq < 3_500_000_000 else 'offline'
        result = dict(version=1, state=state, seq=str(seq), timestamp_ms=stamp)
        if state == 'live' and str(seq) != str(after):
            result['rgb'] = base64.b64encode(data[HEADER.size:]).decode('ascii')
        return result

    def close(self):
        self.mem.close()
        self.lock.close()
