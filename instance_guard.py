"""같은 사용자 세션에서 자동 로그인 두 개가 동시에 실행되지 않도록 한다."""
import ctypes
from contextlib import contextmanager
from ctypes import wintypes


class AlreadyRunning(RuntimeError):
    pass


@contextmanager
def single_instance():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, 'Local\\BrityAutoLogin.SingleInstance')
    if not handle:
        raise OSError(ctypes.get_last_error(), '중복 실행 잠금을 만들 수 없습니다.')
    existed = ctypes.get_last_error() == 183
    try:
        if existed:
            raise AlreadyRunning('이미 자동 로그인이 진행 중입니다. 기존 창에서 결과를 기다려 주세요.')
        yield
    finally:
        kernel.CloseHandle(handle)
