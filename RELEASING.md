# 자동 업데이트 배포

작업본은 이 OneDrive 폴더이다. 이전 로컬 사본을 수정하지 않는다.

## 클라이언트

- `version.py`가 현재 버전의 단일 기준이다.
- 실행할 때 `BoscoHeo/brity-autologin`의 최신 GitHub 정식 릴리스를 확인한다.
- 정식 릴리스의 `BrityAutoLogin.exe`만 받는다. GitHub API가 제공하는 SHA-256과 크기를 검증한다.
- 더 낮거나 같은 버전, 초안, 사전 공개 버전은 설치하지 않는다.
- `update_engine.py`가 현재 구현이다. 과거 `updater.py`의 배치 파일 교체 방식은 사용하지 않는다.
- `.updates/backups`에 이전 실행파일을 고유 이름으로 보존한다.
- `config.json`과 `key.bin`은 업데이트하지 않는다.

## 다음 버전을 배포할 때

1. 이 폴더에서 수정하고 `version.py` 버전을 올린다. 이미 공개한 버전의 파일을 바꿔 끼우지 않는다.
2. `test_uia_login.py`, `test_login_guards.py`, `test_update_engine.py`를 실행한다.
3. `BrityAutoLogin_UIA.spec`로 Windows 실행파일을 만든다. 새 작업 폴더에서 빌드하고 소스 일치 여부를 검사한다.
4. 실제 도우미 교체/재실행 검사와 로그인 기능에 필요한 검증을 수행한다.
5. 공개 배포가 허용된 경우 GitHub에 `v버전` 정식 릴리스를 게시한다. 첨부 실행파일 이름은 반드시 `BrityAutoLogin.exe`로 한다.
6. 별도 수정 소스 ZIP에는 소스·테스트·서식만 넣는다. 개인 설정·키·로그·인증서 파일을 올리지 않는다.
7. GitHub API에서 최신 태그, 파일 크기, digest가 실제 파일과 일치하는지 확인한다.

GitHub에 새 정식 릴리스를 게시해야 다른 PC가 업데이트를 받을 수 있다.
로컬 소스 수정이나 OneDrive 저장만으로 모든 사용자에게 새 버전이 배포되지는 않는다.

기존 v4.2에는 이 기능이 없으므로 v4.3.0으로 한 번 교체해야 한다. 이후부터 실행 시 자동 업데이트가 가능하다.
