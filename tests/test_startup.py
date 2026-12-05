from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import made90_startup as startup


class StartupTests(TestCase):
    def test_real_shortcut_roundtrip_in_isolated_directory(self):
        target = Path(sys.executable)
        with TemporaryDirectory() as temp, startup.shortcut_shell() as shell:
            folder=Path(temp)
            def state(enabled=None):
                return startup.startup_entry(shell, folder, target, enabled)
            with patch.object(startup,'windows_allows_startup',return_value=True):
                self.assertEqual(state(),'off')
                self.assertEqual(state(True),'on')
                link=shell.CreateShortcut(str(folder/startup.LINK_NAME))
                self.assertEqual(Path(link.TargetPath), target)
                self.assertEqual(link.Arguments,'')
                link.Arguments='--stop'
                link.Save()
                self.assertEqual(state(),'repair')
                self.assertEqual(state(True),'on')
            with patch.object(startup,'windows_allows_startup',return_value=False):
                self.assertEqual(state(),'blocked')
            self.assertEqual(state(False),'off')
            self.assertFalse((folder/startup.LINK_NAME).exists())
