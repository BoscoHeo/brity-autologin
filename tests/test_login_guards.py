"""실제 인증 없이 엔진의 단계 전환과 중단 동작을 검증한다."""
import unittest
from unittest.mock import patch
import macro_engine
from uia_login import ControlUnavailable


class LoginGuardTests(unittest.TestCase):
    def test_no_password_until_certificate_form_is_ready(self):
        messages = []
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window', return_value=100), patch('macro_engine._launch_brity') as launch:
            driver = adapter.return_value
            driver.is_authenticated_main.return_value = False
            driver.open_certificate.side_effect = ControlUnavailable('아직 준비되지 않음')
            with self.assertRaises(ControlUnavailable):
                macro_engine.run_login('', 'DUMMY-TEST', messages.append)
            driver.submit_certificate.assert_not_called()
            driver.wait_certificate_closed.assert_not_called()
            launch.assert_not_called()
            self.assertFalse(any('선택창 확인 완료' in item for item in messages))

    def test_resumes_already_open_certificate_window(self):
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window', return_value=100), patch('macro_engine._launch_brity') as launch:
            adapter.return_value.is_authenticated_main.return_value = False
            adapter.return_value.wait_authenticated_main.return_value = False
            result = macro_engine.run_login('', 'DUMMY-TEST', cert_index=2)
            driver = adapter.return_value
            driver.is_authenticated_main.return_value = False
            driver.start_login.assert_not_called()
            driver.open_certificate.assert_called_once_with(100)
            driver.submit_certificate.assert_called_once_with(100, 2, 'DUMMY-TEST')
            driver.wait_certificate_closed.assert_called_once_with(100)
            launch.assert_not_called()
            self.assertFalse(result)

    def test_first_login_failure_does_not_start_certificate_stage(self):
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window', return_value=None), patch('macro_engine._wait_top_window', return_value=200), patch('macro_engine._launch_brity'), patch('macro_engine.get_system_uptime', return_value=1000):
            driver = adapter.return_value
            driver.is_authenticated_main.return_value = False
            driver.start_login.side_effect = ControlUnavailable('버튼 없음')
            with self.assertRaises(ControlUnavailable):
                macro_engine.run_login('', 'DUMMY-TEST')
            driver.open_certificate.assert_not_called()
            driver.submit_certificate.assert_not_called()

    def test_submission_failure_is_not_retried(self):
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window', return_value=100):
            driver = adapter.return_value
            driver.is_authenticated_main.return_value = False
            driver.submit_certificate.side_effect = ControlUnavailable('직접 입력 미지원')
            with self.assertRaises(ControlUnavailable):
                macro_engine.run_login('', 'DUMMY-TEST')
            self.assertEqual(driver.submit_certificate.call_count, 1)
            driver.wait_certificate_closed.assert_not_called()

    def test_authenticated_main_does_not_start_login_again(self):
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window', side_effect=[None,200]), patch('macro_engine._launch_brity') as launch:
            driver = adapter.return_value
            driver.is_authenticated_main.return_value = True
            self.assertTrue(macro_engine.run_login('', 'DUMMY-TEST'))
            launch.assert_not_called()
            driver.start_login.assert_not_called()
            driver.submit_certificate.assert_not_called()

    def test_main_recognized_only_after_restore_does_not_start_certificate(self):
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window',side_effect=[None,200]), patch('macro_engine._wait_top_window',return_value=200), patch('macro_engine._launch_brity'), patch('macro_engine.get_system_uptime',return_value=1000):
            driver = adapter.return_value
            driver.is_authenticated_main.return_value = False
            driver.start_login.return_value = False
            self.assertTrue(macro_engine.run_login('', 'DUMMY-TEST'))
            driver.open_certificate.assert_not_called()
            driver.submit_certificate.assert_not_called()

    def test_manual_start_does_not_apply_boot_wait(self):
        with patch('macro_engine.UiaLogin') as adapter, patch('macro_engine._find_top_window',return_value=None), patch('macro_engine._wait_top_window',return_value=200), patch('macro_engine._launch_brity'), patch('macro_engine.get_system_uptime',return_value=10) as uptime:
            adapter.return_value.start_login.return_value=False
            self.assertTrue(macro_engine.run_login('', 'DUMMY-TEST'))
            uptime.assert_not_called()


if __name__ == '__main__':
    unittest.main()
