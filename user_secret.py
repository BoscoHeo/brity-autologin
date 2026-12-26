"""Current-user Windows DPAPI. Never fall back to a portable key for writes."""
import base64
import ctypes as c
import json
import os
import tempfile

PREFIX = 'dpapi-v1:'


class Blob(c.Structure):
    _fields_ = [('size', c.c_uint32), ('data', c.c_void_p)]


def _transform(raw, protect):
    if os.name != 'nt':
        raise OSError('Windows 사용자 보호 기능이 필요합니다.')
    api = c.WinDLL('crypt32', use_last_error=True)
    call = api.CryptProtectData if protect else api.CryptUnprotectData
    call.argtypes = [c.POINTER(Blob), c.c_void_p, c.c_void_p, c.c_void_p,
                     c.c_void_p, c.c_uint32, c.POINTER(Blob)]
    call.restype = c.c_int
    free = c.WinDLL('kernel32').LocalFree
    free.argtypes = [c.c_void_p]
    free.restype = c.c_void_p
    buf = c.create_string_buffer(raw)
    src = Blob(len(raw), c.addressof(buf))
    dst = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only. Never set LOCAL_MACHINE.
        if not call(c.byref(src), None, None, None, None, 1, c.byref(dst)):
            raise c.WinError(c.get_last_error())
        return c.string_at(dst.data, dst.size)
    finally:
        c.memset(src.data, 0, src.size)
        if dst.data:
            c.memset(dst.data, 0, dst.size)
            free(dst.data)


def reveal(token):
    if not token.startswith(PREFIX):
        raise ValueError('Unknown credential format')
    return _transform(base64.b64decode(token[len(PREFIX):], validate=True), False).decode()


def seal(value):
    token = PREFIX + base64.b64encode(_transform(value.encode(), True)).decode()
    if reveal(token) != value:
        raise ValueError('Credential verification failed')
    return token


def save_json(path, data):
    with tempfile.NamedTemporaryFile(mode='w', dir=os.path.dirname(path),
                                     encoding='utf-8', delete=False) as out:
        name = out.name
        try:
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            os.unlink(name)
            raise
    try:
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
