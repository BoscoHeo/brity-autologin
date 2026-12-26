"""
main.py - Brity 자동 로그인 매크로 진입점

실행 흐름:
  1. config.json 없음 → 설정 창(SetupWindow) 표시
  2. config.json 있음 → 복호화 후 자동 로그인 실행
"""
import json
import logging
import os
import sys
import tkinter as tk
from tkinter import messagebox
from version import VERSION

# ── 로그 설정 ──────────────────────────────────────────
LOG_LEVEL = logging.INFO

def _setup_logging(base_dir: str):
    log_path = os.path.join(base_dir, "brity_autologin.log")
    logging.basicConfig(
        level=LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

# ── 기본 경로 ──────────────────────────────────────────
if getattr(sys, "frozen", False):
    # PyInstaller로 빌드된 exe 실행 시
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # 개발 환경 (python main.py)
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


def _load_config() -> dict | None:
    """config.json 로드. 없으면 None 반환."""
    if not os.path.exists(CONFIG_PATH):
        return None
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    _setup_logging(BASE_DIR)
    logger = logging.getLogger(__name__)
    logger.info(f"=== Brity 자동 로그인 v{VERSION} 시작 (BASE_DIR={BASE_DIR}) ===")

    config = _load_config()

    if config is None and '--migrate-password' in sys.argv:
        return
    if config is None:
        # ── 최초 실행: 설정 창 ─────────────────────────
        logger.info("config.json 없음 → 설정 창 표시")
        from gui import SetupWindow
        root = tk.Tk()
        SetupWindow(root, BASE_DIR)
        root.mainloop()

    else:
        # ── 이후 실행: 자동 로그인 ────────────────────
        logger.info("config.json 발견 → 자동 로그인 실행")
        cert_username = config.get("cert_username", "")
        enc_password = config.get("cert_password_encrypted", "")
        app_path     = config.get("app_path", r"C:\BrityWorks\BrityMessenger\BrityMessenger.exe")
        cert_index   = config.get("cert_index", 1)

        try:
            from encryptor import decrypt
            cert_password = decrypt(enc_password)
        except Exception as e:
            logger.error(f"비밀번호 복호화 실패: {e}")
            messagebox.showerror(
                "복호화 오류",
                f"저장된 암호를 읽을 수 없습니다.\n({e})\n\n원본 설정과 키를 보존하고 저장 당시 Windows 계정을 확인하세요."
            )
            return

        if '--migrate-password' in sys.argv:
            from user_secret import PREFIX, save_json, seal
            if enc_password.startswith(PREFIX):
                messagebox.showinfo("설정", "이미 사용자 보호를 적용했습니다.")
            elif messagebox.askyesno("설정", "이전 설정과 키를 안전하게 백업했나요? 현재 Windows 계정 전용으로 바꾸면 구버전에서 새 설정을 읽을 수 없습니다. 계속할까요?"):
                try:
                    save_json(CONFIG_PATH, dict(config, cert_password_encrypted=seal(cert_password)))
                except Exception:
                    messagebox.showerror("설정", "저장 실패. 기존 설정을 유지합니다.")
                else:
                    messagebox.showinfo("설정", "이관 완료. 이전 키는 그대로 유지했습니다.")
            return

        def _worker(status_win):
            def callback(msg):
                status_win.update_status(msg)

            try:
                run_login(
                    cert_username=cert_username,
                    cert_password=cert_password,
                    status_callback=callback,
                    app_path=app_path,
                    cert_index=cert_index,
                )
                time.sleep(1.0)
            except Exception as login_err:
                logger.error(f"자동 로그인 오류: {login_err}", exc_info=True)
                status_win.update_status(f"오류 발생: {login_err}", is_error=True)
                time.sleep(3.0)
            finally:
                status_win.close()

        from gui import _run_macro_window
        _run_macro_window(cert_username, cert_password, app_path, cert_index)


def self_test(report_path):
    """인증이나 실제 화면 입력 없이 배포 파일 안의 필수 구성만 검사한다."""
    import comtypes.client
    comtypes.client.gen_dir = None
    from pywinauto.uia_defines import IUIA
    import gui
    from uia_login import UiaLogin, unique, ControlUnavailable
    from instance_guard import single_instance, AlreadyRunning
    from update_engine import parse_version
    from version import VERSION
    from startup_manager import DEFAULT_DELAY
    results = {}
    try:
        from types import SimpleNamespace
        item = SimpleNamespace(name='교육행정 전자서명 인증서 로그인', kind=50000,
            automation_id='btnLgn', enabled=True, offscreen=False, password=False)
        assert unique([item], ids=('btnLgn',)) is item
        assert unique([], password=True) is None
        results['named_element_lookup'] = 'PASS'
        assert IUIA().iuia is not None
        with single_instance():
            try:
                with single_instance():
                    raise AssertionError('중복 실행 잠금 실패')
            except AlreadyRunning:
                results['single_instance'] = 'PASS'
        results['gui_import'] = 'PASS'
        results['uia_import'] = 'PASS'
        assert parse_version(VERSION) >= (4,3,0)
        results['update_import'] = 'PASS'
        results['version'] = VERSION
        assert DEFAULT_DELAY == 'PT2M'
        results['default_startup_delay'] = DEFAULT_DELAY
        results['no_authentication_performed'] = True
        results['ok'] = True
    except Exception as exc:
        results['ok'] = False
        results['error'] = str(exc)
    with open(report_path, 'w', encoding='utf-8') as stream:
        json.dump(results, stream, ensure_ascii=False, indent=2)
    return 0 if results['ok'] else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == '--configure-startup':
        from pathlib import Path
        from startup_manager import configure_autostart
        try:
            result = configure_autostart(sys.executable)
            result['ok'] = True
        except Exception as error:
            result = {'ok':False,'error':type(error).__name__}
        Path(sys.argv[2]).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        raise SystemExit(0 if result['ok'] else 1)
    if len(sys.argv) == 3 and sys.argv[1] == '--apply-update':
        from update_engine import helper_main
        raise SystemExit(helper_main(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
        raise SystemExit(self_test(sys.argv[2]))
    from instance_guard import single_instance, AlreadyRunning
    try:
        with single_instance():
            main()
    except AlreadyRunning as error:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, str(error), 'Brity 자동 로그인', 0x40)
