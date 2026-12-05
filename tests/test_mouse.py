import ctypes
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import made90_inputs as inputs
from made90_live import Effect, read_geometry
from made90_settings import DEFAULTS


class MouseLightingTests(unittest.TestCase):
    def test_raw_buttons_and_keyboard_share_receiver(self):
        receiver = inputs.Keyboard.__new__(inputs.Keyboard)
        receiver.packet = inputs.Packet()
        receiver.held = set()
        receiver.mouse_enabled = True
        packet = inputs.Packet()
        clicks, keys = [], []

        def read(_ref, _cmd, buf, _size, _header_size):
            size = ctypes.sizeof(inputs.Header) + ctypes.sizeof(
                inputs.Mouse if packet.header.type == 0 else inputs.Key)
            ctypes.memmove(buf, ctypes.byref(packet), size)
            return size

        self.assertEqual((inputs.Mouse.buttons.offset, ctypes.sizeof(inputs.Mouse)), (4, 24))
        with patch.object(inputs.u, 'GetRawInputData', read), patch.object(receiver, '_is_made90', return_value=True):
            for flags in [0, 1, 2, 4, 8, 0x00780100, 1 | 4]:
                packet.data.mouse.buttons = flags
                receiver._read(1, keys.append, clicks.append)
            receiver.mouse_enabled = False
            receiver._read(1, keys.append, clicks.append)
            packet.header.type = 1
            packet.data.key.scan = 0x22  # G
            for flags in [0, 0, 1, 0]:
                packet.data.key.flags = flags
                receiver._read(1, keys.append, clicks.append)
        self.assertEqual(clicks, ['left', 'right', 'left', 'right'])
        self.assertEqual(keys, [10, 10])

    def test_mouse_heat_stays_anchored_and_layers_with_other_inputs(self):
        _, lamps = read_geometry()
        effect = Effect(lamps)
        ids = {l['input_Binding']: l['lamp_id'] for l in lamps if l['lamp_purposes'] == 1}
        key_ids = {l['lamp_id'] for l in lamps if l['lamp_purposes'] == 1}
        for button in ('left', 'right'):
            effect.configure(dict(DEFAULTS, mouse_clicks=True))
            effect.click(button, 0)
            frame = effect.frame(0, 0)
            self.assertTrue(all(any(frame[ids[u]]) for u in (87, 94, 92, 82)))
            fingertip = Effect(lamps)
            fingertip.press(87, 0)
            for tick in range(101):
                frame = effect.frame(tick/100, 0)
                self.assertEqual(frame[ids[87]], fingertip.frame(tick/100, 0)[ids[87]])
                self.assertEqual(sum(frame[ids[87]]), max(map(sum, frame)))
                self.assertTrue(all(i in key_ids for i,c in enumerate(frame) if any(c)))
                if tick == 25:
                    row = [sum(frame[ids[u]]) for u in (87, 94, 92, 13, 4)]
                    self.assertTrue(all(a > b for a,b in zip(row, row[1:])))
                    self.assertGreater(row[-1], 0)
            self.assertFalse(any(map(any, effect.frame(2, 0))))
        effect.click('left', 3)
        effect.press(4, 3)
        frame = effect.frame(3, .4, [(3, .7)])
        self.assertTrue(all(any(frame[ids[key]]) for key in (4, 87, 10)))
        effect.configure(dict(DEFAULTS, mouse_clicks=False))
        effect.click('right', 3.1)
        self.assertEqual(effect.clicks, [])
