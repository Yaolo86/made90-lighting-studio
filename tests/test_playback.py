from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import made90_audio as audio


class PlaybackTests(unittest.TestCase):
    @patch.object(audio, 'AudioUtilities')
    @patch.object(audio.pa, 'PyAudio')
    def test_missing_loopback_retries_and_reconnects(self, factory, devices):
        devices.GetDeviceEnumerator.return_value.GetDefaultAudioEndpoint.return_value.GetId.return_value = 'speaker'
        missing, working = Mock(), Mock()
        missing.get_default_wasapi_loopback.side_effect = LookupError('no matching loopback')
        working.get_default_wasapi_loopback.return_value = dict(defaultSampleRate=48000, maxInputChannels=2, index=1)
        factory.side_effect = [missing, working]
        player = audio.Playback()
        self.assertEqual(player.poll(10), (0., [], (0.,)*3, (0.,)*3))
        missing.terminate.assert_called_once()
        player.poll(11)
        self.assertEqual(factory.call_count, 1)
        player.poll(12)
        self.assertEqual(player.device, 'speaker')
        working.open.assert_called_once()
        player.close()

    def test_disconnect_releases_audio_even_when_stream_is_gone(self):
        player = audio.Playback()
        player.device = 'unplugged'
        player.stream = Mock()
        player.stream.close.side_effect = OSError('device gone')
        backend = player.audio = Mock()
        player.blocks.append((1., b'old'))
        player.close()
        backend.terminate.assert_called_once()
        self.assertIsNone(player.device)
        self.assertFalse(player.blocks)
        player.close()
