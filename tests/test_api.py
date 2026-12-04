from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import made90_settings as settings
from made90_ipc import FrameBus
from unittest.mock import patch
import base64
import uuid

class ApiTests(unittest.TestCase):
    def test_gradient_and_migration(self):
        with TemporaryDirectory() as d, patch.object(settings,'SETTINGS_FILE',Path(d)/'settings.json'):
            settings.SETTINGS_FILE.write_text('{"core":"#FFFFFF","touch_speed":71}')
            orig=settings.read_settings()
            self.assertEqual(orig['gradient_stops'][0],[0,'#FFFFFF'])
            table=settings.gradient(orig)
            self.assertEqual(table[-1],(1,1,1))
            result=settings.save_settings({'gradient_stops':[[10,'#000000'],[50,'#00FF00'],[90,'#FFFFFF']]})
            self.assertEqual(result['touch_speed'],71)
            self.assertEqual(result['edge'],'#FFFFFF')
            self.assertEqual(settings.gradient(result)[0],(1,1,1))
            with self.assertRaises(ValueError):
                settings.save_settings({'brightness':-1})
            self.assertEqual(settings.read_settings(),result)

    def test_frame_contract(self):
        with patch('made90_ipc.PREFIX','Local\\MADE90.Test.'+uuid.uuid4().hex):
            a,b=FrameBus(),FrameBus()
            try:
                self.assertEqual(b.read()['state'],'offline')
                colors=[(1,2,3)]*298
                a.publish('live',colors); f=b.read()
                self.assertEqual(base64.b64decode(f['rgb']),bytes((1,2,3))*298)
                self.assertNotIn('rgb',b.read(f['seq']))
                a.publish('hive')
                self.assertNotIn('rgb',b.read())
            finally:
                a.close();b.close()
