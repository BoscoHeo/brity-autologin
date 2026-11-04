import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import update_engine as updates


def pe_file(marker=b'N'):
    data = bytearray(marker*1024)
    data[:2] = b'MZ'
    data[0x3c:0x40] = struct.pack('<I',128)
    data[128:132] = b'PE\0\0'
    return bytes(data)


def release(data=None, tag='v4.4.0'):
    data = pe_file() if data is None else data
    return {'tag_name':tag,'draft':False,'prerelease':False,'assets':[{
        'name':updates.EXE_NAME,'size':len(data),
        'digest':'sha256:'+hashlib.sha256(data).hexdigest(),
        'browser_download_url':updates.DOWNLOAD_PREFIX+tag+'/'+updates.EXE_NAME}]}


class Response(io.BytesIO):
    def geturl(self):
        return 'https://release-assets.githubusercontent.com/github-production-release-asset/test'


class UpdateTests(unittest.TestCase):
    def test_versions_do_not_treat_missing_patch_as_newer(self):
        self.assertEqual(updates.parse_version('v4.3'),updates.parse_version('4.3.0'))
        self.assertIsNone(updates.release_update(release(tag='v3.8'),'4.3.0'))

    def test_future_official_release_is_accepted(self):
        candidate = updates.release_update(release(),'4.3.0')
        self.assertEqual(candidate.version,'v4.4.0')

    def test_draft_and_preview_are_ignored(self):
        for key in ('draft','prerelease'):
            data = release()
            data[key] = True
            self.assertIsNone(updates.release_update(data,'4.3.0'))

    def test_wrong_repository_and_missing_hash_are_rejected(self):
        for mutate in ('url','hash'):
            data = release()
            if mutate == 'url':
                data['assets'][0]['browser_download_url'] = 'https://github.com/other/repo/releases/download/v4.4.0/BrityAutoLogin.exe'
            else:
                data['assets'][0].pop('digest')
            with self.assertRaises(updates.UpdateError):
                updates.release_update(data,'4.3.0')

    def test_network_error_continues_without_updating(self):
        with patch('update_engine.urlopen',side_effect=TimeoutError):
            self.assertIsNone(updates.check('4.3.0'))

    def test_download_validates_content_and_hash(self):
        content = pe_file()
        candidate = updates.release_update(release(content),'4.3.0')
        with tempfile.TemporaryDirectory() as folder, patch('update_engine.urlopen',return_value=Response(content)):
            path = updates.download(candidate,Path(folder)/'stage')
            self.assertEqual(path.read_bytes(),content)

    def test_corrupt_or_partial_download_never_becomes_executable(self):
        for content in (pe_file(b'X'),pe_file()[:700]):
            candidate = updates.release_update(release(),'4.3.0')
            with tempfile.TemporaryDirectory() as folder, patch('update_engine.urlopen',return_value=Response(content)):
                stage = Path(folder)/'stage'
                with self.assertRaises(updates.UpdateError):
                    updates.download(candidate,stage)
                self.assertFalse((stage/updates.EXE_NAME).exists())
                self.assertFalse((stage/'download.part').exists())

    def test_redirect_to_untrusted_host_is_rejected(self):
        response = Response(pe_file())
        response.geturl = lambda:'https://other.invalid/file.exe'
        with tempfile.TemporaryDirectory() as folder, patch('update_engine.urlopen',return_value=response):
            with self.assertRaises(updates.UpdateError):
                updates.download(updates.release_update(release(),'4.3.0'),Path(folder)/'stage')

    def test_html_with_valid_hash_is_not_a_windows_executable(self):
        content = b'<html>'+b'x'*1024
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'file.exe'
            path.write_bytes(content)
            with self.assertRaises(updates.UpdateError):
                updates.verify_executable(path,hashlib.sha256(content).hexdigest())

    def test_replacement_preserves_settings_and_creates_backup(self):
        old,new = pe_file(b'O'),pe_file(b'N')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target,candidate = root/updates.EXE_NAME,root/'candidate.exe'
            target.write_bytes(old)
            candidate.write_bytes(new)
            for name in ('config.json','key.bin'):
                (root/name).write_bytes(b'UNCHANGED-'+name.encode())
            backup = updates.replace_target(target,candidate,hashlib.sha256(new).hexdigest(),'4.3.0')
            self.assertEqual(target.read_bytes(),new)
            self.assertEqual(backup.read_bytes(),old)
            for name in ('config.json','key.bin'):
                self.assertEqual((root/name).read_bytes(),b'UNCHANGED-'+name.encode())

    def test_invalid_candidate_does_not_touch_current_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target,candidate = root/updates.EXE_NAME,root/'candidate.exe'
            target.write_bytes(pe_file(b'O'))
            candidate.write_bytes(pe_file())
            with self.assertRaises(updates.UpdateError):
                updates.replace_target(target,candidate,'0'*64,'4.3.0')
            self.assertEqual(target.read_bytes(),pe_file(b'O'))

    def test_new_process_launch_failure_rolls_back_and_restarts_old(self):
        old,new = pe_file(b'O'),pe_file(b'N')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target,candidate = root/updates.EXE_NAME,root/'candidate.exe'
            target.write_bytes(old)
            candidate.write_bytes(new)
            data = {'parent_pid':123,'sha256':hashlib.sha256(new).hexdigest(),'old_version':'4.3.0','new_version':'v4.4.0'}
            with patch('update_engine.validate_plan',return_value=(data,target,candidate)), patch('update_engine.wait_parent'), patch('update_engine.subprocess.Popen',side_effect=[OSError,MagicMock()]) as launch:
                self.assertEqual(updates.apply_plan('plan','helper'),1)
            self.assertEqual(target.read_bytes(),old)
            self.assertEqual(launch.call_count,2)
            self.assertEqual(json.loads((root/'.updates/last-update.json').read_text())['status'],'rolled_back')

    def test_path_outside_update_stage_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            candidate = root/'candidate.exe'
            candidate.write_bytes(pe_file())
            plan = root/'update-plan.json'
            plan.write_text(json.dumps({'target':str(root/updates.EXE_NAME),'candidate':str(candidate)}))
            with self.assertRaises(updates.UpdateError):
                updates.validate_plan(plan,root/'_updater.exe')

    def test_failed_version_is_not_reinstalled_on_every_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/updates.EXE_NAME
            state = target.parent/'.updates/last-update.json'
            state.parent.mkdir()
            state.write_text(json.dumps({'status':'rolled_back','version':'v4.4.0'}))
            with patch.object(sys,'frozen',True,create=True), patch.object(sys,'executable',str(target)), patch('update_engine.check',return_value=updates.release_update(release(),'4.3.0')), patch('update_engine.schedule') as schedule:
                self.assertFalse(updates.maybe_update('4.3.0'))
                schedule.assert_not_called()

    def test_schedule_failure_does_not_stop_login(self):
        with patch.object(sys,'frozen',True,create=True), patch('update_engine.check',return_value=updates.release_update(release(),'4.3.0')), patch('update_engine.schedule',side_effect=PermissionError):
            self.assertFalse(updates.maybe_update('4.3.0'))


if __name__ == '__main__':
    unittest.main()
