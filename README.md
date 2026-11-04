# Brity 자동 로그인

Windows에서 Brity Messenger의 **교육행정 전자서명 인증서 로그인**을 진행하는 도구입니다.
메일 주소 로그인이나 메일 연계를 사용하지 않습니다.

## 다운로드와 실행

[최신 정식 배포](https://github.com/BoscoHeo/brity-autologin/releases/latest)에서
`BrityAutoLogin_v4.3.2.zip`을 내려받아 새 폴더에 압축을 풀고 `BrityAutoLogin.exe`를 실행합니다.

처음 실행할 때 인증서 설정을 입력합니다. 기존 설정을 사용할 때는 이전 폴더의
`config.json`과 `key.bin`을 **둘 다** 새 실행파일 옆에 복사합니다.
두 파일은 개인 설정이므로 다른 사용자에게 전달하는 배포 파일에는 포함하지 않습니다.

## v4.3.2의 동작

- 화면 좌표나 이미지 대신 버튼 이름·ID와 접근성 요소의 기능을 직접 사용합니다.
- 첫 로그인 버튼, 인증서 로그인 버튼, 인증서 선택창의 준비 상태를 차례로 확인합니다.
- 인증서 표의 머리글을 제외하고 지정된 인증서 행을 선택합니다.
- 확인된 보호 암호 요소에만 저장된 암호를 전달합니다. 전역 키보드 타이핑을 하지 않습니다.
- 이미 로그인되어 있거나 창이 최소화된 경우 본화면을 복원해 상태를 다시 확인합니다.
- 메신저 본화면 로딩을 기다린 뒤 완료 여부를 표시합니다.
- 자동 실행을 선택하면 현재 사용자 로그인 **2분 뒤** 실행되는 예약 작업을 등록합니다.
- 직접 실행할 때는 2분을 기다리지 않습니다.
- 예전 즉시 실행 항목은 지연 작업 등록을 확인한 뒤 제거합니다.
- 업데이트 때 기존 지연 시간과 비활성화 상태를 보존하고 실행 경로를 갱신합니다.

## 자동 업데이트

v4.3 계열부터 실행 시 이 저장소의 최신 **정식 릴리스**를 확인합니다.
더 새로운 `BrityAutoLogin.exe`가 있으면 크기·SHA-256·실행파일 형식을 검증하고 교체 후 다시 실행합니다.
개인 설정과 암호화 키는 유지하며 이전 실행파일은 `.updates/backups`에 보관합니다.

업데이트 확인 실패 시 기존 버전으로 로그인 작업을 계속합니다.
초안·사전 공개·같거나 낮은 버전은 설치하지 않습니다.
로컬 소스 수정만으로 업데이트가 배포되지는 않으며, 새 정식 릴리스 게시가 필요합니다.

v3.8·v4.2 사용자는 이번 버전으로 한 번 교체한 뒤 자동 업데이트를 사용할 수 있습니다.

## 확인 범위

- 인증서 로그인 실동작 확인 및 자동 검증 56개 통과.
- 첫 설치의 실제 Windows 2분 지연 작업 등록을 확인했습니다. 재부팅·실제 로그온 대기 시험은 별도로 재현하지 않았습니다.
- 실제 배포 업데이트 도우미의 파일 교체·재실행·백업·설정 보존 시험 통과.
- 기본 선택 인증서가 있는 Windows PC에서 실제 로그인 과정을 확인했습니다.
- 다른 PC의 보안 모듈 구성이나 여러 인증서의 다른 순번 선택은 별도 실환경 검증이 필요합니다.

## 소스와 빌드

Windows와 Python 3.14 환경에서 사용합니다.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p test_uia_login.py
python -m unittest discover -s tests -p test_login_guards.py
python -m unittest discover -s tests -p test_update_engine.py
python -m unittest discover -s tests -p test_startup_manager.py
python -m PyInstaller --noconfirm BrityAutoLogin_UIA.spec
```

현재 업데이트 구현은 `update_engine.py`, 현재 버전 기준은 `version.py`입니다.
과거 `updater.py`의 배치 파일 교체 방식은 사용하지 않습니다.
다음 버전의 게시 절차는 [RELEASING.md](RELEASING.md)를 참고하세요.
