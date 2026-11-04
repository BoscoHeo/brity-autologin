from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest

from startup_manager import StartupManager, StartupError, DEFAULT_DELAY, LEGACY_NAME, missing_task


class Collection:
    def __init__(self): self.items=[]
    @property
    def Count(self): return len(self.items)
    def Item(self,index): return self.items[index-1]
    def Create(self,kind):
        item=NS(Type=kind,Delay='',Enabled=True,Path='',WorkingDirectory='')
        self.items.append(item)
        return item


def definition(sid):
    return NS(Principal=NS(UserId=sid),Settings=NS(Enabled=True),RegistrationInfo=NS(),Actions=Collection(),Triggers=Collection())


class Task:
    def __init__(self,data): self.data=deepcopy(data)
    @property
    def Definition(self): return deepcopy(self.data)
    @property
    def Enabled(self): return self.data.Settings.Enabled
    @Enabled.setter
    def Enabled(self,value): self.data.Settings.Enabled=value


class Folder:
    def __init__(self): self.tasks={}; self.registrations=[]; self.fail=False
    def GetTask(self,name):
        if name not in self.tasks: raise FileNotFoundError(name)
        return self.tasks[name]
    def RegisterTaskDefinition(self,name,data,flags,user,password,logon):
        if self.fail: raise PermissionError('정책상 등록 불가')
        self.registrations.append((name,deepcopy(data),flags,user,password,logon))
        self.tasks[name]=Task(data)
        return self.tasks[name]


class Service:
    def __init__(self): self.folder=Folder()
    def GetFolder(self,name): return self.folder
    def NewTask(self,flags): return definition('')


class Registry:
    def __init__(self,present=False): self.present=present; self.removals=0
    def exists(self): return self.present
    def remove(self): self.present=False; self.removals+=1


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.exe=Path(self.temp.name)/'BrityAutoLogin.exe'
        self.exe.write_bytes(b'fixture')
        self.service=Service()
        self.registry=Registry()
        self.sid='S-1-5-21-TEST-1001'
        self.manager=StartupManager(self.service,self.sid,self.registry)

    def existing(self,delay='PT2M',enabled=True,name=None):
        data=definition(self.sid)
        data.Settings.Enabled=enabled
        data.Actions.Create(0).Path=str(self.exe)
        data.Triggers.Create(9).Delay=delay
        task=Task(data)
        self.service.folder.tasks[name or self.manager.name]=task
        return task

    def test_first_install_uses_fixed_two_minute_logon_delay(self):
        result=self.manager.configure(self.exe)
        task=self.service.folder.GetTask(result['task_name'])
        self.assertEqual(result['delay'],'PT2M')
        self.assertEqual(task.Definition.Triggers.Item(1).Type,9)
        self.assertEqual(task.Definition.Triggers.Item(1).UserId,self.sid)
        self.assertEqual(task.Definition.Principal.LogonType,3)
        self.assertEqual(task.Definition.Principal.RunLevel,0)
        self.assertFalse(self.registry.present)
        self.assertTrue(self.service.folder.registrations[0][2]&32)

    def test_old_immediate_registration_is_migrated(self):
        self.registry.present=True
        result=self.manager.configure(self.exe,enable=None,only_existing=True)
        self.assertEqual(result['delay'],DEFAULT_DELAY)
        self.assertFalse(self.registry.present)

    def test_registration_failure_preserves_old_registration(self):
        self.registry.present=True
        self.service.folder.fail=True
        with self.assertRaises(PermissionError): self.manager.configure(self.exe)
        self.assertTrue(self.registry.present)
        self.assertEqual(self.registry.removals,0)

    def test_automatic_refresh_preserves_custom_delay_and_disabled_state(self):
        self.existing(delay='PT5M',enabled=False)
        result=self.manager.configure(self.exe,enable=None,only_existing=True)
        self.assertEqual(result['delay'],'PT5M')
        self.assertFalse(result['enabled'])

    def test_explicit_two_minute_setting_updates_existing_delay(self):
        self.existing(delay='PT5M')
        self.assertEqual(self.manager.configure(self.exe,enable=True)['delay'],'PT2M')

    def test_existing_legacy_task_is_reused(self):
        self.existing(name=LEGACY_NAME)
        self.assertEqual(self.manager.configure(self.exe)['task_name'],LEGACY_NAME)
        self.assertEqual(len(self.service.folder.tasks),1)

    def test_different_users_receive_different_task_names(self):
        other=StartupManager(self.service,'S-1-5-21-TEST-1002',Registry())
        first=self.manager.configure(self.exe)
        second=other.configure(self.exe)
        self.assertNotEqual(first['task_name'],second['task_name'])

    def test_refresh_does_not_enable_unconfigured_autostart(self):
        self.assertIsNone(self.manager.configure(self.exe,enable=None,only_existing=True))
        self.assertEqual(self.service.folder.registrations,[])

    def test_disable_keeps_task_but_disables_execution(self):
        self.existing()
        self.registry.present=True
        self.manager.configure(self.exe,enable=False)
        self.assertFalse(self.service.folder.GetTask(self.manager.name).Enabled)
        self.assertFalse(self.registry.present)

    def test_other_program_task_is_not_changed(self):
        self.existing()
        self.service.folder.tasks[self.manager.name].data.Actions.Item(1).Path='Other.exe'
        self.registry.present=True
        with self.assertRaises(StartupError): self.manager.configure(self.exe)
        self.assertTrue(self.registry.present)

    def test_only_missing_task_errors_are_ignored(self):
        error=RuntimeError('COM')
        error.hresult=-2147352567
        error.excepinfo=(None,None,None,None,None,-2147024894)
        self.assertTrue(missing_task(error))
        self.assertFalse(missing_task(PermissionError()))


if __name__=='__main__': unittest.main()
