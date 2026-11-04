"""좌표나 마우스 없이 접근성 요소의 기능을 직접 호출한다."""
import time
import logging

logger = logging.getLogger(__name__)


class ControlUnavailable(RuntimeError):
    pass


def normalize(text):
    return ''.join(str(text or '').replace('\u200b', '').split())


def unique(controls, names=(), types=(), password=False, ids=()):
    expected = {normalize(name) for name in names}
    found = [c for c in controls if c.enabled and not c.offscreen
             and (not types or c.kind in types)
             and (not expected and not ids or normalize(c.name) in expected or getattr(c, 'automation_id', '') in ids)
             and (not password or c.password)]
    if len(found) > 1:
        raise ControlUnavailable('같은 기능의 요소가 여러 개여서 중단했습니다.')
    return found[0] if found else None


class Control:
    def __init__(self, element, automation):
        self.element = element
        self.automation = automation
        self.name = element.CurrentName
        self.kind = element.CurrentControlType
        self.enabled = bool(element.CurrentIsEnabled)
        self.offscreen = bool(element.CurrentIsOffscreen)
        self.password = bool(element.CurrentIsPassword)
        self.automation_id = element.CurrentAutomationId

    def pattern(self, pattern_id, interface):
        return self.element.GetCurrentPattern(pattern_id).QueryInterface(getattr(self.automation.UIA_dll, interface))

    def invoke(self):
        try:
            self.element.SetFocus()
        except Exception:
            logger.info('버튼 초점 설정을 제공하지 않아 직접 실행 결과를 확인합니다.')
        try:
            pattern = self.pattern(10000, 'IUIAutomationInvokePattern')
        except Exception:
            try:
                pattern = self.pattern(10018, 'IUIAutomationLegacyIAccessiblePattern')
                if not pattern.CurrentDefaultAction:
                    raise ControlUnavailable('버튼 직접 실행 기능이 없습니다.')
            except Exception:
                raise ControlUnavailable('버튼 직접 실행 기능이 없습니다. 마우스 클릭으로 대체하지 않았습니다.') from None
            pattern.DoDefaultAction()
        else:
            pattern.Invoke()

    def invoke_legacy(self):
        """첫 실행에 화면 변화가 없을 때만 사용한다. 좌표 클릭은 하지 않는다."""
        try:
            self.element.SetFocus()
        except Exception:
            pass
        try:
            pattern = self.pattern(10018, 'IUIAutomationLegacyIAccessiblePattern')
            if not pattern.CurrentDefaultAction:
                raise ControlUnavailable('대체 직접 실행 기능이 없습니다.')
        except Exception:
            raise ControlUnavailable('버튼의 대체 직접 실행 기능을 사용할 수 없습니다.') from None
        pattern.DoDefaultAction()

    def select(self):
        if self.is_selected():
            return
        try:
            pattern = self.pattern(10010, 'IUIAutomationSelectionItemPattern')
        except Exception:
            try:
                legacy = self.pattern(10018, 'IUIAutomationLegacyIAccessiblePattern')
                if self.kind == 50013:
                    if not (legacy.CurrentState & 0x10):
                        legacy.DoDefaultAction()
                    selected = bool(legacy.CurrentState & 0x10)
                else:
                    if not legacy.CurrentDefaultAction:
                        raise ControlUnavailable('항목 직접 선택 기능이 없습니다.')
                    self.invoke()
                    deadline = time.monotonic()+2
                    while time.monotonic() < deadline and not self.is_selected():
                        time.sleep(.05)
                    selected = self.is_selected()
                if not selected:
                    raise ControlUnavailable('항목의 선택 결과를 확인하지 못했습니다.')
                return
            except Exception:
                raise ControlUnavailable('이 항목은 직접 선택 기능을 제공하지 않습니다.') from None
        pattern.Select()
        if not pattern.CurrentIsSelected:
            raise ControlUnavailable('항목의 선택 결과를 확인하지 못했습니다.')

    def is_selected(self):
        try:
            if self.pattern(10010,'IUIAutomationSelectionItemPattern').CurrentIsSelected:
                return True
        except Exception:
            pass
        try:
            state = self.pattern(10018,'IUIAutomationLegacyIAccessiblePattern').CurrentState
            if state & (0x10 if self.kind == 50013 else 2):
                return True
        except Exception:
            pass
        # 이 인증서 표는 선택 상태를 행의 접근성 이름으로도 알린다.
        return self.kind == 50029 and normalize(self.element.CurrentName).startswith('선택됨')

    def certificate_rows(self):
        """인증서 표 안의 행만 세어 메뉴 항목이나 표 머리글과 혼동하지 않는다."""
        try:
            grid = self.pattern(10006, 'IUIAutomationGridPattern')
            column = min(1, grid.CurrentColumnCount-1)
            result = []
            for index in range(grid.CurrentRowCount):
                cell = Control(grid.GetItem(index, column), self.automation)
                parent = self.automation.iuia.ControlViewWalker.GetParentElement(cell.element)
                row = Control(parent,self.automation) if parent else cell
                # Chromium은 머리글도 DataItem으로 반환하므로 표의 알려진 머리글을 제외한다.
                headings = tuple(map(normalize,('구분','사용자','만료일','발급자')))
                if normalize(cell.name) in headings and normalize(row.name) == normalize('구분 사용자 만료일 발급자'):
                    continue
                if cell.kind == 50035:
                    continue
                try:
                    role = cell.pattern(10018, 'IUIAutomationLegacyIAccessiblePattern').CurrentRole
                    if role in (0x19, 0x1a):
                        continue
                except Exception:
                    pass
                if cell.enabled and not cell.offscreen:
                    result.append(row if row.kind == 50029 else cell)
            return result
        except Exception:
            raise ControlUnavailable('인증서 표의 행 구조를 읽지 못했습니다. 암호는 입력하지 않았습니다.') from None

    def set_password(self, password):
        if not self.password or self.offscreen or not self.enabled:
            raise ControlUnavailable('암호 입력 요소가 준비되지 않았습니다.')
        try:
            self.pattern(10002, 'IUIAutomationValuePattern').SetValue(password)
        except Exception:
            raise ControlUnavailable('이 인증 화면은 암호 칸 직접 입력 기능을 제공하지 않습니다.') from None


class UiaLogin:
    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self.clock = clock
        self.sleep = sleep
        import comtypes.client
        comtypes.client.gen_dir = None
        from pywinauto.uia_defines import IUIA
        self.automation = IUIA()

    def controls(self, hwnd):
        try:
            root = self.automation.iuia.ElementFromHandle(hwnd)
            elements = root.FindAll(4, self.automation.true_condition)
            controls = []
            for index in range(min(elements.Length, 4000)):
                try:
                    controls.append(Control(elements.GetElement(index), self.automation))
                except Exception:
                    continue
            return controls
        except Exception:
            return []

    def wait(self, hwnd, names=(), types=(), password=False, timeout=45, ids=()):
        deadline = self.clock() + timeout
        while self.clock() < deadline:
            result = unique(self.controls(hwnd), names, types, password, ids)
            if result is not None:
                return result
            self.sleep(.25)
        label = '암호 입력칸' if password else ' / '.join(names)
        raise ControlUnavailable(f'{label} 요소가 준비되지 않았습니다. 다음 단계로 넘어가지 않았습니다.')

    def start_login(self, hwnd):
        self.prepare_window(hwnd)
        # 최소화된 본화면은 복원하기 전에는 로그인 상태를 읽지 못할 수 있다.
        # 복원 후 로그인 화면과 이미 로그인된 본화면을 함께 기다린다.
        deadline = self.clock()+45
        while self.clock() < deadline:
            controls = self.controls(hwnd)
            if self.authenticated_controls(controls):
                return False
            radio = unique(controls, ('인증서 로그인',), (50013,))
            if radio is not None:
                radio.select()
                self.wait(hwnd, ('로그인', 'Log in', 'Login'), (50000, 50005)).invoke()
                return True
            self.sleep(.25)
        raise ControlUnavailable('메신저 로그인 화면이나 본화면이 준비되지 않았습니다. 인증을 시작하지 않았습니다.')

    def is_authenticated_main(self, hwnd):
        return self.authenticated_controls(self.controls(hwnd))

    def wait_authenticated_main(self, hwnd, timeout=10):
        deadline = self.clock()+timeout
        while self.clock() < deadline:
            if self.is_authenticated_main(hwnd):
                return True
            self.sleep(.25)
        return False

    def authenticated_controls(self, controls):
        names = {normalize(c.name) for c in controls if c.enabled and not c.offscreen}
        if any(c.kind in (50000,50013) and normalize(c.name) in ('로그인','인증서로그인') for c in controls):
            return False
        markers = {normalize(s) for s in ('대화','전체','안 읽음','즐겨찾기')}
        return len(names & markers) >= 3

    def open_certificate(self, hwnd):
        # 사용자가 이미 인증서 창을 열어 놓았다면 다시 버튼을 실행하지 않는다.
        initial = self.controls(hwnd)
        if unique(initial, password=True) is not None:
            return
        if self.has_certificate_form(initial):
            if self.wait_certificate_ready(hwnd, timeout=20):
                return
            raise ControlUnavailable('인증서 창의 암호 요소가 준비되지 않았습니다. 버튼을 다시 실행하지 않았습니다.')
        self.prepare_window(hwnd)
        button = self.wait(hwnd, ('교육행정 전자서명 인증서 로그인',), (50000, 50005), ids=('btnLgn',))
        logger.info('인증서 로그인 버튼 식별 완료. 초점 설정 및 직접 실행 요청.')
        button.invoke()
        if self.wait_certificate_ready(hwnd, timeout=8):
            logger.info('인증서 암호 요소 준비 완료.')
            return
        # 인증서 양식이 없는 상태이며 버튼이 그대로 있을 때만 한 번 재실행한다.
        current = self.controls(hwnd)
        if self.certificate_ready(current):
            return
        if self.has_certificate_form(current):
            raise ControlUnavailable('인증서 창이 로딩 중이어서 로그인 버튼을 다시 실행하지 않았습니다. 암호는 입력하지 않았습니다.')
        button = unique(current, ('교육행정 전자서명 인증서 로그인',), (50000,50005), ids=('btnLgn',))
        if button is None:
            raise ControlUnavailable('버튼 실행 후 화면이 변경됐지만 인증서 창은 확인되지 않았습니다. 다시 실행하지 않았습니다.')
        logger.info('인증서 창 응답 없음. 대체 직접 실행을 한 번 요청합니다.')
        button.invoke_legacy()
        if not self.wait_certificate_ready(hwnd, timeout=20):
            raise ControlUnavailable('버튼 실행 요청 뒤 인증서 창이 나타나지 않았습니다. 암호는 입력하지 않았습니다.')

    def prepare_window(self, hwnd):
        import win32gui
        import win32con
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            logger.info('창 전환 요청이 제한되어 버튼 초점 설정으로 진행합니다.')

    def certificate_ready(self, controls):
        return unique(controls, password=True) is not None

    def has_certificate_form(self, controls):
        named = unique(controls, ('인증서 암호 입력필드',), (50004,))
        grid = unique(controls, ('인증서 선택 리스트',), (50028,50036))
        return named is not None or grid is not None

    def wait_certificate_ready(self, hwnd, timeout):
        deadline = self.clock()+timeout
        last = None
        while self.clock() < deadline:
            controls = self.controls(hwnd)
            state = (
                unique(controls, ('교육행정 전자서명 인증서 로그인',), (50000,50005), ids=('btnLgn',)) is not None,
                unique(controls, ('인증서 선택 리스트',), (50028,50036)) is not None,
                unique(controls, ('인증서 암호 입력필드',), (50004,)) is not None,
                unique(controls, password=True) is not None)
            if state != last:
                logger.info('인증 화면 상태: 로그인버튼=%s 인증서표=%s 이름으로찾은암호칸=%s 보호된암호칸=%s', *state)
                last = state
            if self.certificate_ready(controls):
                return True
            self.sleep(.4)
        if last and (last[1] or last[2]):
            raise ControlUnavailable('인증서 창은 표시됐지만 보호된 암호 입력 요소를 확인하지 못했습니다. 암호는 입력하지 않았습니다.')
        return False

    def submit_certificate(self, hwnd, index, password):
        self.wait(hwnd, password=True)
        grid = self.wait(hwnd, ('인증서 선택 리스트',), (50028, 50036))
        rows = grid.certificate_rows()
        if not 1 <= index <= len(rows):
            raise ControlUnavailable('인증서 목록의 선택 항목을 확인하지 못했습니다. 암호는 입력하지 않았습니다.')
        rows[index-1].select()
        # 선택 이후 이전 암호 요소를 재사용하지 않고 새로 찾는다.
        self.wait(hwnd, password=True).set_password(password)
        self.wait(hwnd, ('확인',), (50000,)).invoke()

    def wait_certificate_closed(self, hwnd, timeout=30):
        deadline = self.clock() + timeout
        absent = 0
        while self.clock() < deadline:
            import win32gui
            if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
                return
            controls = self.controls(hwnd)
            # 일시적인 접근성 트리 공백을 화면 닫힘으로 단정하지 않는다.
            if controls and unique(controls, password=True) is None:
                absent += 1
                if absent >= 3:
                    return
            else:
                absent = 0
            self.sleep(.4)
        raise ControlUnavailable('인증 완료 여부를 확인하지 못했습니다. 암호를 다시 전송하지 않았습니다.')
