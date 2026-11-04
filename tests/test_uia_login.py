import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from uia_login import UiaLogin, Control, ControlUnavailable, unique


def control(name, kind=50000, enabled=True, offscreen=False, password=False):
    return SimpleNamespace(name=name, kind=kind, enabled=enabled, offscreen=offscreen,
                           password=password, invoke=MagicMock(), invoke_legacy=MagicMock(), select=MagicMock(), set_password=MagicMock())


class UiaStageTests(unittest.TestCase):
    def driver(self, frames):
        instance = UiaLogin.__new__(UiaLogin)
        instance.clock = MagicMock(side_effect=range(10000))
        instance.sleep = MagicMock()
        instance.controls = MagicMock(side_effect=frames)
        instance.prepare_window = MagicMock()
        return instance

    def test_waits_until_named_button_is_visible_and_enabled(self):
        label = '교육행정 전자서명 인증서 로그인'
        ready = control(label)
        password = control('', kind=50004, password=True)
        instance = self.driver([[], [], [control(label,enabled=False)], [control(label,offscreen=True)], [ready], [password]])
        instance.open_certificate(100)
        ready.invoke.assert_called_once_with()
        self.assertEqual(instance.controls.call_count, 6)

    def test_does_not_advance_if_button_never_appears(self):
        instance = self.driver([[]] * 60)
        with self.assertRaises(ControlUnavailable):
            instance.open_certificate(100)

    def test_waits_for_password_after_invoking_button(self):
        ready = control('교육행정 전자서명 인증서 로그인')
        password = control('',kind=50004,password=True)
        instance = self.driver([[], [ready], [ready], [ready], [password]])
        instance.open_certificate(100)
        ready.invoke.assert_called_once_with()
        self.assertEqual(instance.controls.call_count, 5)

    def test_duplicate_named_buttons_are_not_invoked(self):
        ready = control('교육행정 전자서명 인증서 로그인')
        instance = self.driver([[], [ready, control(ready.name)]])
        with self.assertRaises(ControlUnavailable):
            instance.open_certificate(100)
        ready.invoke.assert_not_called()

    def test_unsupported_invoke_never_falls_back_to_mouse(self):
        ready = control('교육행정 전자서명 인증서 로그인')
        ready.invoke.side_effect = ControlUnavailable('직접 실행 미지원')
        instance = self.driver([[], [ready]])
        with self.assertRaises(ControlUnavailable):
            instance.open_certificate(100)
        self.assertEqual(instance.controls.call_count,2)

    def test_already_open_form_does_not_invoke_login_again(self):
        password = control('',kind=50004,password=True)
        instance = self.driver([[password]])
        instance.open_certificate(100)
        self.assertEqual(instance.controls.call_count,1)

    def test_first_login_uses_radio_selection_and_named_button(self):
        radio = control('인증서 로그인',kind=50013)
        button = control('로그인')
        instance = self.driver([[radio], [button]])
        instance.start_login(100)
        radio.select.assert_called_once_with()
        button.invoke.assert_called_once_with()

    def certificate_fixture(self):
        old_password = control('',kind=50004,password=True)
        new_password = control('',kind=50004,password=True)
        row = control('테스트 인증서',kind=50029)
        grid = control('인증서 선택 리스트',kind=50028)
        grid.certificate_rows = MagicMock(return_value=[row])
        confirm = control('확인')
        instance = self.driver([[old_password], [grid], [new_password], [confirm]])
        return instance, old_password, new_password, row, confirm

    def test_selection_refreshes_password_element_before_setting_value(self):
        instance, old, new, row, confirm = self.certificate_fixture()
        instance.submit_certificate(100,1,'DUMMY-TEST')
        row.select.assert_called_once_with()
        old.set_password.assert_not_called()
        new.set_password.assert_called_once_with('DUMMY-TEST')
        confirm.invoke.assert_called_once_with()

    def test_selection_failure_prevents_password(self):
        instance, old, new, row, confirm = self.certificate_fixture()
        row.select.side_effect = ControlUnavailable('선택 미지원')
        with self.assertRaises(ControlUnavailable):
            instance.submit_certificate(100,1,'DUMMY-TEST')
        old.set_password.assert_not_called()
        new.set_password.assert_not_called()
        confirm.invoke.assert_not_called()

    def test_password_failure_prevents_confirmation(self):
        instance, old, new, row, confirm = self.certificate_fixture()
        new.set_password.side_effect = ControlUnavailable('값 설정 미지원')
        with self.assertRaises(ControlUnavailable):
            instance.submit_certificate(100,1,'DUMMY-TEST')
        confirm.invoke.assert_not_called()

    def test_invalid_certificate_index_prevents_password(self):
        instance, old, new, row, confirm = self.certificate_fixture()
        with self.assertRaises(ControlUnavailable):
            instance.submit_certificate(100,2,'DUMMY-TEST')
        row.select.assert_not_called()
        new.set_password.assert_not_called()
        confirm.invoke.assert_not_called()

    def test_retries_alternative_once_only_when_button_remains(self):
        button = control('교육행정 전자서명 인증서 로그인')
        instance = self.driver([[],[button],[button]])
        instance.wait_certificate_ready = MagicMock(side_effect=[False,True])
        instance.open_certificate(100)
        button.invoke.assert_called_once_with()
        button.invoke_legacy.assert_called_once_with()
        self.assertEqual(instance.wait_certificate_ready.call_count,2)

    def test_changed_page_never_reinvokes_button(self):
        button = control('교육행정 전자서명 인증서 로그인')
        instance = self.driver([[],[button],[]])
        instance.wait_certificate_ready = MagicMock(return_value=False)
        with self.assertRaises(ControlUnavailable):
            instance.open_certificate(100)
        button.invoke_legacy.assert_not_called()

    def test_partial_form_is_waited_for_without_pressing_login(self):
        grid = control('인증서 선택 리스트',kind=50028)
        password = control('',kind=50004,password=True)
        instance = self.driver([[grid],[grid],[password]])
        instance.open_certificate(100)
        self.assertEqual(instance.controls.call_count,3)
        instance.prepare_window.assert_not_called()

    def test_non_secure_named_field_does_not_receive_password(self):
        field = control('인증서 암호 입력필드',kind=50004,password=False)
        instance = self.driver([[field]]*30)
        with self.assertRaisesRegex(ControlUnavailable,'보호된 암호'):
            instance.open_certificate(100)
        field.set_password.assert_not_called()

    def test_chromium_dataitem_header_is_excluded_from_certificates(self):
        header_cell = control('사용자',kind=50029)
        header_row = control('구분 사용자 만료일 발급자',kind=50029)
        data_cell = control('가명인증서',kind=50029)
        data_row = control('선택됨 가명인증서',kind=50029)
        data_cell.element = object()
        header_cell.element = object()
        data_cell.pattern = MagicMock(return_value=SimpleNamespace(CurrentRole=34))
        grid = Control.__new__(Control)
        grid.pattern = MagicMock(return_value=SimpleNamespace(CurrentColumnCount=4,CurrentRowCount=2,GetItem=MagicMock()))
        grid.automation = MagicMock()
        with patch('uia_login.Control',side_effect=[header_cell,header_row,data_cell,data_row]):
            self.assertEqual(grid.certificate_rows(),[data_row])

    def test_already_selected_row_is_not_selected_again(self):
        row = Control.__new__(Control)
        row.is_selected = MagicMock(return_value=True)
        row.pattern = MagicMock()
        row.select()
        row.pattern.assert_not_called()

    def test_accessible_selected_row_name_is_recognized(self):
        row = Control.__new__(Control)
        row.kind = 50029
        row.element = SimpleNamespace(CurrentName='선택됨 정상인증서 가명')
        row.pattern = MagicMock(side_effect=RuntimeError('선택 패턴 없음'))
        self.assertTrue(row.is_selected())

    def test_authenticated_main_requires_multiple_navigation_markers(self):
        instance = self.driver([[control('대화'),control('전체'),control('안 읽음')]])
        self.assertTrue(instance.is_authenticated_main(100))

    def test_login_screen_is_never_treated_as_authenticated(self):
        instance = self.driver([[control('대화'),control('전체'),control('안 읽음'),control('로그인')]])
        self.assertFalse(instance.is_authenticated_main(100))

    def test_restored_logged_in_window_does_not_wait_for_login_radio(self):
        instance = self.driver([[control('대화'),control('전체'),control('안 읽음')]])
        self.assertFalse(instance.start_login(100))
        instance.prepare_window.assert_called_once_with(100)

    def test_empty_initial_tree_can_become_logged_in_window(self):
        instance = self.driver([[],[],[control('대화'),control('전체'),control('즐겨찾기')]])
        self.assertFalse(instance.start_login(100))
        self.assertEqual(instance.controls.call_count,3)

    def test_success_waits_for_main_navigation_to_finish_loading(self):
        instance = self.driver([[],[],[control('대화'),control('전체'),control('즐겨찾기')]])
        self.assertTrue(instance.wait_authenticated_main(100))
        self.assertEqual(instance.controls.call_count,3)


if __name__ == '__main__':
    unittest.main()
