import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from cryptography.fernet import Fernet
import encryptor
import user_secret
import update_engine
import gui


class Safety(unittest.TestCase):
    def test_setup(self):
        with TemporaryDirectory() as tmp, patch.object(user_secret, '_transform', lambda b, _: b[::-1]), patch.object(gui, 'messagebox'), patch.object(gui, '_set_windows_autostart'), patch.object(gui, '_run_macro_window') as run:
            window = Mock(base_dir=tmp)
            window.var_name.get.return_value = 'example'
            window.var_pw.get.return_value = ' synthetic '
            window.var_app_path.get.return_value = ''
            window.var_cert_index.get.return_value = 1
            window.auto_start.get.return_value = False
            gui.SetupWindow._save(window)
            data = json.loads((Path(tmp)/'config.json').read_text(encoding='utf8'))
            self.assertEqual(encryptor.decrypt(data['cert_password_encrypted']), ' synthetic ')
            self.assertFalse((Path(tmp)/'key.bin').exists())
            run.assert_called_once()

    def test_migration(self):
        with TemporaryDirectory() as tmp, patch.dict(sys.modules, version=Mock(VERSION='test')), patch.object(sys, 'argv', ['app', '--migrate-password']):
            import main
            path = Path(tmp)/'config.json'
            key = Fernet.generate_key()
            (Path(tmp)/'key.bin').write_bytes(key)
            original = json.dumps(dict(cert_password_encrypted=Fernet(key).encrypt(b'synthetic').decode()))
            path.write_text(original)
            with patch.object(main, 'CONFIG_PATH', str(path)), patch.object(main, '_setup_logging'), patch.object(main, 'messagebox') as box, patch.object(encryptor, '_get_base_dir', return_value=tmp):
                box.askyesno.return_value = False
                main.main()
                self.assertEqual(path.read_text(), original)
                box.askyesno.return_value = True
                with patch.object(user_secret, '_transform', return_value=b'wrong'):
                    main.main()
                    self.assertEqual(path.read_text(), original)
                with patch.object(user_secret, '_transform', lambda b, _: b[::-1]):
                    main.main()
                    token = json.loads(path.read_text())['cert_password_encrypted']
                    self.assertTrue(token.startswith(user_secret.PREFIX))
                    self.assertEqual(encryptor.decrypt(token), 'synthetic')
                self.assertEqual((Path(tmp)/'key.bin').read_bytes(), key)

    def test_auto_install_off(self):
        with patch.object(sys, 'frozen', True, create=True), patch.object(update_engine, 'check') as check:
            self.assertFalse(update_engine.maybe_update('1.0'))
            check.assert_not_called()
            self.assertEqual(update_engine.helper_main('unused'), 1)
