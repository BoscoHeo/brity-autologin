"""현재 사용자 로그인 2분 뒤 실행되는 예약 작업을 등록한다. 즉시 실행 Run은 사용하지 않는다."""
from pathlib import Path
import os
import winreg

DEFAULT_DELAY = 'PT2M'
LEGACY_NAME = 'BrityAutoLogin_Delayed'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'


class StartupError(RuntimeError):
    pass


class RunRegistry:
    def exists(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_READ) as key:
                winreg.QueryValueEx(key,'BrityAutoLogin')
            return True
        except FileNotFoundError:
            return False

    def remove(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key,'BrityAutoLogin')
        except FileNotFoundError:
            pass


def current_sid():
    import win32api
    import win32con
    import win32security
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(),win32con.TOKEN_QUERY)
    try:
        sid,_ = win32security.GetTokenInformation(token,win32security.TokenUser)
        return win32security.ConvertSidToStringSid(sid)
    finally:
        token.Close()


def missing_task(error):
    if isinstance(error,FileNotFoundError):
        return True
    codes = [getattr(error,'hresult',0),getattr(error,'winerror',0)]
    details = getattr(error,'excepinfo',None)
    if details and len(details)>5:
        codes.append(details[5])
    return any(code is not None and int(code)&0xffffffff in (2,3,0x80070002,0x80070003) for code in codes)


class StartupManager:
    def __init__(self, service=None, sid=None, registry=None):
        if service is None:
            from win32com.client.dynamic import Dispatch
            service = Dispatch('Schedule.Service')
            service.Connect()
        self.service = service
        self.folder = service.GetFolder('\\')
        self.sid = sid or current_sid()
        self.registry = registry or RunRegistry()
        self.name = LEGACY_NAME+'_'+self.sid

    def owned(self, task):
        owner = task.Definition.Principal.UserId
        if owner == self.sid:
            return True
        try:
            import win32security
            return win32security.ConvertSidToStringSid(win32security.LookupAccountName(None,owner)[0]) == self.sid
        except Exception:
            return False

    def existing(self):
        for name in (self.name,LEGACY_NAME):
            try:
                task = self.folder.GetTask(name)
            except Exception as error:
                if missing_task(error):
                    continue
                raise StartupError('예약 작업을 읽지 못했습니다.') from error
            if self.owned(task):
                return name,task
            if name == self.name:
                raise StartupError('같은 이름의 다른 사용자 예약 작업은 변경하지 않습니다.')
        return self.name,None

    def configure(self, exe, enable=True, only_existing=False):
        exe = str(Path(exe).resolve(strict=True))
        if Path(exe).suffix.lower() != '.exe':
            raise StartupError('자동 실행 대상이 실행파일이 아닙니다.')
        name,old = self.existing()
        legacy_run = self.registry.exists()
        if only_existing and old is None and not legacy_run:
            return None
        if enable is False:
            if old is not None:
                old.Enabled = False
            self.registry.remove()
            return {'enabled':False,'task_name':name}

        if old is None:
            definition = self.service.NewTask(0)
            definition.RegistrationInfo.Description = 'Windows 로그인 2분 후 Brity 자동 로그인을 실행합니다.'
            definition.Principal.UserId = self.sid
            definition.Principal.LogonType = 3
            definition.Principal.RunLevel = 0
            definition.Settings.Enabled = True
            definition.Settings.StartWhenAvailable = True
            definition.Settings.DisallowStartIfOnBatteries = False
            definition.Settings.StopIfGoingOnBatteries = False
            definition.Settings.MultipleInstances = 2
            definition.Settings.ExecutionTimeLimit = 'PT0S'
            trigger = definition.Triggers.Create(9)
            trigger.UserId = self.sid
            trigger.Delay = DEFAULT_DELAY
            trigger.Enabled = True
            action = definition.Actions.Create(0)
        else:
            definition = old.Definition
            if definition.Actions.Count != 1:
                raise StartupError('실행 동작이 여러 개인 기존 작업은 변경하지 않습니다.')
            action = definition.Actions.Item(1)
            if Path(action.Path).name.lower() != 'brityautologin.exe':
                raise StartupError('다른 프로그램의 예약 작업은 변경하지 않습니다.')
            logon = [definition.Triggers.Item(i) for i in range(1,definition.Triggers.Count+1) if definition.Triggers.Item(i).Type == 9]
            if not logon:
                raise StartupError('로그인 시점이 아닌 기존 예약 작업은 변경하지 않습니다.')
            for trigger in logon:
                if enable is True or not trigger.Delay or trigger.Delay in ('PT0S','PT0M'):
                    trigger.Delay = DEFAULT_DELAY
            definition.Settings.Enabled = bool(old.Enabled) if enable is None else True

        action.Path = exe
        action.WorkingDirectory = str(Path(exe).parent)
        # 등록 자체가 실행을 유발하는 트리거는 무시한다. 작업을 지금 시작하지 않는다.
        task = self.folder.RegisterTaskDefinition(name,definition,6|32,self.sid,None,3)
        actual = task.Definition
        if os.path.normcase(actual.Actions.Item(1).Path) != os.path.normcase(exe):
            raise StartupError('등록된 실행 경로를 확인하지 못했습니다.')
        delays = [actual.Triggers.Item(i).Delay for i in range(1,actual.Triggers.Count+1) if actual.Triggers.Item(i).Type == 9]
        if not delays or any(not value or value in ('PT0S','PT0M') for value in delays):
            raise StartupError('지연 실행 등록을 확인하지 못했습니다.')
        # 예약 작업의 검증이 끝난 뒤에만 이전 즉시 실행 항목을 제거한다.
        self.registry.remove()
        return {'enabled':bool(task.Enabled),'task_name':name,'delay':delays[0],'execute':exe}


def configure_autostart(exe,enable=True):
    return StartupManager().configure(exe,enable)


def refresh_autostart(exe):
    return StartupManager().configure(exe,enable=None,only_existing=True)
