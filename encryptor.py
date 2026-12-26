from user_secret import PREFIX, seal, reveal
import os
import sys
from cryptography.fernet import Fernet


def _get_base_dir() -> str:
    """실행 파일 기준 디렉토리 반환 (PyInstaller exe 지원)"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _get_key_path() -> str:
    return os.path.join(_get_base_dir(), "key.bin")


def encrypt(plaintext: str) -> str:
    return seal(plaintext)


def decrypt(token: str) -> str:
    if token.startswith(PREFIX):
        return reveal(token)
    with open(_get_key_path(), 'rb') as key:
        return Fernet(key.read()).decrypt(token.encode()).decode()
