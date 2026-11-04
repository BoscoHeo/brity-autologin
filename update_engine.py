"""공식 GitHub 릴리스만 확인하고 검증한 실행파일을 별도 도우미로 교체한다."""
from dataclasses import dataclass
from pathlib import Path
import ctypes
from ctypes import wintypes
import hashlib
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

logger = logging.getLogger(__name__)
REPOSITORY = 'BoscoHeo/brity-autologin'
API_URL = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
DOWNLOAD_PREFIX = f'https://github.com/{REPOSITORY}/releases/download/'
EXE_NAME = 'BrityAutoLogin.exe'
MAX_SIZE = 200 * 1024 * 1024


class UpdateError(RuntimeError):
    pass


@dataclass(frozen=True)
class Update:
    version: str
    url: str
    size: int
    sha256: str


def parse_version(value):
    match = re.fullmatch(r'[vV]?(\d{1,5})(?:\.(\d{1,5}))?(?:\.(\d{1,5}))?', value.strip())
    if not match:
        raise UpdateError('정식 버전 번호가 아닙니다.')
    return tuple(int(part or 0) for part in match.groups())


def release_update(data, current_version):
    if data.get('draft') or data.get('prerelease'):
        return None
    tag = data.get('tag_name', '')
    if parse_version(tag) <= parse_version(current_version):
        return None
    assets = [item for item in data.get('assets', []) if item.get('name') == EXE_NAME]
    if len(assets) != 1:
        raise UpdateError('업데이트 실행파일이 하나가 아닙니다.')
    asset = assets[0]
    expected_url = f'{DOWNLOAD_PREFIX}{tag}/{EXE_NAME}'
    if asset.get('browser_download_url') != expected_url:
        raise UpdateError('공식 저장소의 다운로드 주소가 아닙니다.')
    digest = asset.get('digest') or ''
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest):
        raise UpdateError('업데이트 파일의 검증값이 없습니다.')
    size = asset.get('size')
    if type(size) is not int or not 512 <= size <= MAX_SIZE:
        raise UpdateError('업데이트 파일 크기가 올바르지 않습니다.')
    return Update(tag, expected_url, size, digest.split(':')[1].lower())


def check(current_version, timeout=1.5):
    try:
        request = Request(API_URL, headers={'User-Agent':'BrityAutoLogin-Updater', 'Accept':'application/vnd.github+json'})
        with urlopen(request,timeout=timeout) as response:
            raw = response.read(1024*1024+1)
        if len(raw) > 1024*1024:
            raise UpdateError('업데이트 정보가 너무 큽니다.')
        return release_update(json.loads(raw),current_version)
    except Exception as exc:
        logger.info('업데이트 확인을 건너뛰고 로그인을 계속합니다. (%s)',type(exc).__name__)
        return None


def sha256(path):
    digest = hashlib.sha256()
    with open(path,'rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            digest.update(block)
    return digest.hexdigest()


def verify_executable(path, expected_digest, expected_size=None):
    path = Path(path)
    size = path.stat().st_size
    if not 512 <= size <= MAX_SIZE or expected_size is not None and size != expected_size:
        raise UpdateError('업데이트 파일 크기가 일치하지 않습니다.')
    if sha256(path) != expected_digest:
        raise UpdateError('업데이트 파일의 검증값이 일치하지 않습니다.')
    with path.open('rb') as stream:
        if stream.read(2) != b'MZ':
            raise UpdateError('Windows 실행파일이 아닙니다.')
        stream.seek(0x3c)
        offset = struct.unpack('<I',stream.read(4))[0]
        if not 64 <= offset <= size-4:
            raise UpdateError('실행파일 머리글이 올바르지 않습니다.')
        stream.seek(offset)
        if stream.read(4) != b'PE\0\0':
            raise UpdateError('Windows 실행파일 형식이 올바르지 않습니다.')


def download(update, stage):
    stage = Path(stage)
    stage.mkdir(parents=True,exist_ok=False)
    candidate = stage/EXE_NAME
    partial = stage/'download.part'
    request = Request(update.url,headers={'User-Agent':'BrityAutoLogin-Updater'})
    try:
        with urlopen(request,timeout=30) as response, partial.open('xb') as stream:
            final = urlsplit(response.geturl())
            if final.scheme != 'https' or final.hostname not in ('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com') or final.username or final.password:
                raise UpdateError('허용되지 않은 다운로드 연결입니다.')
            received = 0
            deadline = time.monotonic()+120
            while True:
                block = response.read(1024*1024)
                if not block:
                    break
                received += len(block)
                if time.monotonic() > deadline:
                    raise UpdateError('다운로드 대기 시간을 초과했습니다.')
                if received > update.size:
                    raise UpdateError('다운로드 파일 크기가 예상보다 큽니다.')
                stream.write(block)
        verify_executable(partial,update.sha256,update.size)
        os.replace(partial,candidate)
        return candidate
    except Exception:
        # 이 작업에서 만든 불완전 다운로드 파일만 지운다.
        partial.unlink(missing_ok=True)
        raise


def schedule(update, current_version):
    if not getattr(sys,'frozen',False):
        return False
    target = Path(sys.executable).resolve()
    if target.name.lower() != EXE_NAME.lower():
        raise UpdateError('실행파일 이름을 BrityAutoLogin.exe로 유지해 주세요.')
    stage = target.parent/'.updates'/'stages'/uuid4().hex
    candidate = download(update,stage)
    helper = stage/'_updater.exe'
    shutil.copy2(target,helper)
    plan = stage/'update-plan.json'
    plan.write_text(json.dumps({'target':str(target),'candidate':str(candidate),
        'sha256':update.sha256,'size':update.size,'parent_pid':os.getpid(),
        'old_version':current_version,'new_version':update.version},ensure_ascii=False),encoding='utf-8')
    subprocess.Popen([str(helper),'--apply-update',str(plan)],cwd=str(stage),
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    logger.info('새 버전 %s 검증 완료. 종료 후 교체를 예약했습니다.',update.version)
    return True


def maybe_update(current_version, status_callback=None):
    if not getattr(sys,'frozen',False) or '--updated-from' in sys.argv:
        return False
    try:
        if status_callback:
            status_callback('새 버전 확인 중...')
        update = check(current_version)
        if update is None:
            return False
        state = Path(sys.executable).resolve().parent/'.updates'/'last-update.json'
        if state.exists():
            try:
                previous = json.loads(state.read_text(encoding='utf-8'))
            except (OSError,ValueError):
                previous = {}
            if previous.get('status') == 'rolled_back' and previous.get('version') == update.version:
                logger.info('실행에 실패한 버전 %s는 다시 설치하지 않습니다.',update.version)
                return False
        if status_callback:
            status_callback(f'새 버전 {update.version} 준비 중...')
        return schedule(update,current_version)
    except Exception as exc:
        logger.warning('업데이트를 적용하지 않고 기존 버전으로 계속합니다. (%s)',type(exc).__name__)
        return False


def wait_parent(pid, timeout=60):
    if not isinstance(pid,int) or pid <= 0:
        raise UpdateError('종료 대기할 프로세스가 올바르지 않습니다.')
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE,wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenProcess(0x100000,False,pid)
    if not handle:
        if ctypes.get_last_error() in (87,0):
            return
        raise UpdateError('기존 프로그램의 종료 상태를 확인하지 못했습니다.')
    try:
        if kernel.WaitForSingleObject(handle,int(timeout*1000)) != 0:
            raise UpdateError('기존 프로그램이 아직 실행 중입니다.')
    finally:
        kernel.CloseHandle(handle)


def validate_plan(plan_path, helper_path):
    plan_path = Path(plan_path).resolve(strict=True)
    data = json.loads(plan_path.read_text(encoding='utf-8'))
    target = Path(data['target']).resolve()
    stage = plan_path.parent
    stages = (target.parent/'.updates'/'stages').resolve()
    if target.name.lower() != EXE_NAME.lower() or stage.parent != stages:
        raise UpdateError('업데이트 대상 경로가 올바르지 않습니다.')
    candidate = Path(data['candidate']).resolve(strict=True)
    if candidate != stage/EXE_NAME or Path(helper_path).resolve() != stage/'_updater.exe':
        raise UpdateError('업데이트 준비 파일의 경로가 올바르지 않습니다.')
    if parse_version(data['new_version']) <= parse_version(data['old_version']):
        raise UpdateError('현재 버전보다 새로운 버전이 아닙니다.')
    verify_executable(candidate,data['sha256'],data['size'])
    return data,target,candidate


def replace_target(target,candidate,digest,old_version):
    """설정 파일은 접근하지 않는다. 기존 실행파일을 고유 이름으로 백업한다."""
    target,candidate = Path(target),Path(candidate)
    verify_executable(candidate,digest)
    backups = target.parent/'.updates'/'backups'
    backups.mkdir(parents=True,exist_ok=True)
    backup = backups/f'{old_version}-{uuid4().hex}-{EXE_NAME}'
    shutil.copy2(target,backup)
    # 기존 실행파일이 종료됐더라도 검사 도구가 잠시 잡고 있을 수 있다.
    deadline = time.monotonic()+15
    while True:
        try:
            os.replace(candidate,target)
            break
        except PermissionError:
            if time.monotonic() >= deadline:
                raise UpdateError('실행파일이 사용 중이라 기존 버전을 유지했습니다.') from None
            time.sleep(.25)
    return backup


def apply_plan(plan_path, helper_path):
    data,target,candidate = validate_plan(plan_path,helper_path)
    wait_parent(data['parent_pid'])
    state = target.parent/'.updates'/'last-update.json'
    backup = None
    try:
        backup = replace_target(target,candidate,data['sha256'],data['old_version'])
        state.write_text(json.dumps({'status':'updated','version':data['new_version'],'backup':str(backup)},ensure_ascii=False),encoding='utf-8')
        subprocess.Popen([str(target),'--updated-from',data['old_version']],cwd=str(target.parent))
        return 0
    except Exception:
        if backup is not None:
            shutil.copy2(backup,target)
        state.write_text(json.dumps({'status':'rolled_back','version':data['new_version']},ensure_ascii=False),encoding='utf-8')
        # 교체 실패 시 기존 버전으로 이번 로그인 작업을 이어간다.
        subprocess.Popen([str(target),'--updated-from',data['old_version']],cwd=str(target.parent))
        return 1


def helper_main(plan_path):
    try:
        return apply_plan(plan_path,sys.executable)
    except Exception as exc:
        # 실패해도 원래 실행파일은 남아 있다. 다음 일반 실행에서 그대로 로그인할 수 있다.
        try:
            error = Path(plan_path).resolve().parent/'update-error.txt'
            error.write_text(type(exc).__name__,encoding='utf-8')
        except Exception:
            pass
        return 1
