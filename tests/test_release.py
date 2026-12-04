"""Offline regression checks for portable installs and v1 effects."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import made90_settings as conf
from made90_audio import Attacks
from made90_live import Effect, read_geometry


class ReleaseTests(TestCase):
    def test_no_hive_and_spectrum(self):
        with TemporaryDirectory() as d, mock.patch.dict(os.environ,APPDATA=d):
            chip, lamps=read_geometry()
        self.assertIsNone(chip)
        self.assertEqual(len(lamps),298)
        rate,block=48000,1024
        for zone,freq in enumerate((90,880,6300)):
            signal=.25*np.sin(2*np.pi*freq*np.arange(block)/rate)
            detector=Attacks(rate,block)
            detector.sample(signal[:,None],0)
            self.assertEqual(int(np.argmax(detector.spectrum)),zone)
            effect=Effect(lamps)
            effect.configure(dict(conf.DEFAULTS,music_mode='spectrum',ambient_brightness=0))
            for tick in range(20):
                frame=effect.frame(tick*.04,.18,spectrum=detector.spectrum)
            self.assertTrue(any(map(any,frame[:97])))
            self.assertFalse(any(map(any,frame[97:])))
            brightest=max(range(97),key=lambda i:sum(frame[i]))
            self.assertAlmostEqual(effect.spectrum_map[brightest][0],zone,delta=.35)
            effect.press(10,.82)
            self.assertEqual(effect.frame(.82,.18,spectrum=detector.spectrum)[55],(234,246,255))
            self.assertFalse(any(map(any,effect.frame(4,0))))

    def test_named_profile_roundtrip(self):
        with TemporaryDirectory() as d, mock.patch.object(conf,'SETTINGS_FILE',Path(d)/'settings.json'):
            first=conf.save_settings({'brightness':63,'music_mode':'spectrum','ambient_brightness':30})
            self.assertEqual(conf.profiles('save','夜间'),['夜间'])
            with self.assertRaises(ValueError):
                conf.profiles('save','夜间')
            conf.save_settings({'brightness':100,'music_mode':'radial'})
            self.assertEqual(conf.profiles('apply','夜间'),first)
            self.assertEqual(conf.profiles('delete','夜间'),[])
