"""v4.0: 화면 요소의 준비 상태를 기다리고 기능을 직접 호출하는 로그인 엔진."""
import ctypes
from ctypes import wintypes
import logging
import os
import subprocess
import time
import win32gui
import win32api
import win32process
from uia_login import UiaLogin

logger = logging.getLogger(__name__)
BRITY_EXE_DEFAULT = r'C:\BrityWorks\BrityMessenger\BrityMessenger.exe'


def get_system_uptime():
    tick = ctypes.windll.kernel32.GetTickCount64
    tick.restype = ctypes.c_ulonglong
    tick.argtypes = ()
    return tick() / 1000


def find_brity_exe():
    for path in (BRITY_EXE_DEFAULT, r'C:\Program Files\BrityWorks\BrityMessenger\BrityMessenger.exe',
                 r'C:\Program Files (x86)\BrityWorks\BrityMessenger\BrityMessenger.exe'):
        if os.path.isfile(path):
            return path
    return BRITY_EXE_DEFAULT


def _launch_brity(app_path):
    path = app_path if app_path and os.path.exists(app_path) else find_brity_exe()
    if path.lower().endswith('.lnk'):
        from win32com.client import Dispatch
        path = Dispatch('WScript.Shell').CreateShortcut(path).TargetPath
    if not path.lower().endswith('.exe') or not os.path.isfile(path):
        raise RuntimeError('브리티 실행파일 경로를 확인해 주세요.')
    # 접근성 요소를 노출한다. 디버그 연결은 열지 않는다.
    subprocess.Popen([path, '--force-renderer-accessibility'])


def _find_top_window(titles):
    windows = []
    expected = {title.lower() for title in titles}
    def enum(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd).strip().lower() in expected:
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                process = win32api.OpenProcess(0x1000, False, pid)
                try:
                    query = ctypes.WinDLL('kernel32', use_last_error=True).QueryFullProcessImageNameW
                    query.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
                    query.restype = wintypes.BOOL
                    size = wintypes.DWORD(32768)
                    buffer = ctypes.create_unicode_buffer(size.value)
                    if not query(int(process), 0, buffer, ctypes.byref(size)):
                        return
                    executable = buffer.value
                finally:
                    process.Close()
                if os.path.basename(executable).lower() == 'britymessenger.exe':
                    windows.append(hwnd)
            except Exception:
                return
    win32gui.EnumWindows(enum, None)
    if len(windows) > 1:
        raise RuntimeError('같은 이름의 로그인 창이 여러 개입니다. 하나만 남겨 주세요.')
    return windows[0] if windows else None


def _wait_top_window(titles, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = _find_top_window(titles)
        if result:
            return result
        time.sleep(.25)
    raise TimeoutError('로그인 창이 준비되지 않았습니다. 다음 단계로 진행하지 않았습니다.')


def run_login(cert_username, cert_password, status_callback=None,
              app_path=BRITY_EXE_DEFAULT, cert_index=1):
    def status(message):
        logger.info(message)
        if status_callback:
            status_callback(message)
    try:
        driver = UiaLogin()
        auth = _find_top_window(('Log in',))
        if auth is None:
            existing_main = _find_top_window(('Brity Messenger',))
            if existing_main and driver.is_authenticated_main(existing_main):
                status('이미 메신저에 로그인되어 있습니다.')
                return True
            uptime = get_system_uptime()
            if uptime < 60:
                status('부팅 직후 브리티 실행 준비 대기 중...')
                time.sleep(60-uptime)
            status('브리티 실행 및 첫 로그인 버튼 준비 대기 중...')
            _launch_brity(app_path)
            main = _wait_top_window(('Brity Messenger',))
            if driver.start_login(main) is False:
                status('메신저 본화면을 복원했습니다. 이미 로그인되어 있습니다.')
                return True
            status('첫 로그인 실행 완료. 인증 화면 준비 대기 중...')
            auth = _wait_top_window(('Log in',))
        status('인증서 로그인 버튼 또는 선택창 준비 대기 중...')
        driver.open_certificate(auth)
        status('인증서 선택창 확인 완료. 지정한 인증서 선택 중...')
        driver.submit_certificate(auth, int(cert_index), cert_password)
        status('확인 실행 완료. 인증 결과 대기 중...')
        driver.wait_certificate_closed(auth)
        main = _find_top_window(('Brity Messenger',))
        if main and driver.wait_authenticated_main(main):
            status('메신저 본화면을 확인했습니다. 로그인 완료!')
            return True
        status('인증 요청 완료. 메신저 화면을 확인해 주세요.')
        # 인증서 창 닫힘만으로 메신저 로그인 성공을 단정하지 않는다.
        return False
    finally:
        cert_password = None
