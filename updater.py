import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

logger = logging.getLogger(__name__)

REPO_OWNER = "BoscoHeo"
REPO_NAME = "brity-autologin"
GITHUB_API_URL = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"


def _parse_version(v_str: str) -> tuple:
    """'v3.8' -> (3, 8) 형태의 튜플로 변환"""
    try:
        clean = v_str.lstrip("vV").strip()
        return tuple(map(int, clean.split(".")))
    except Exception:
        return (0, 0)


def check_for_update(current_version: str, timeout_sec: float = 2.0) -> tuple[bool, str, str]:
    """
    최신 릴리스가 있는지 확인.
    반환값: (업데이트_있음_여부, 최신_버전_문자열, 다운로드_URL)
    """
    try:
        req = urllib.request.Request(
            GITHUB_API_URL,
            headers={
                "User-Agent": "BrityAutoLogin-Updater",
                "Accept": "application/vnd.github.v3+json",
            }
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as res:
            if res.status != 200:
                return False, "", ""
            data = json.loads(res.read().decode("utf-8"))
            
        latest_tag = data.get("tag_name", "")
        if not latest_tag:
            return False, "", ""
            
        if _parse_version(latest_tag) > _parse_version(current_version):
            # EXE 파일 다운로드 URL 찾기
            for asset in data.get("assets", []):
                if asset.get("name") == "BrityAutoLogin.exe":
                    return True, latest_tag, asset.get("browser_download_url", "")
                    
        return False, latest_tag, ""
    except Exception as e:
        logger.debug(f"업데이트 확인 중 예외(네트워크/타임아웃 등): {e}")
        return False, "", ""


def apply_update(download_url: str, status_callback=None) -> bool:
    return False
