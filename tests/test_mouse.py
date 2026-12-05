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
    def test_custom_mouse_controls_are_independent(self):
        _, lamps = read_geometry()
        keys = {l['input_Binding']:l['lamp_id'] for l in lamps if l['lamp_purposes']==1}
        effect = Effect(lamps)
        options = dict(DEFAULTS, mouse_clicks=True, mouse_shape='spot', mouse_side='left',
                       mouse_color_mode='custom', mouse_core='#00FF00', mouse_edge='#00FF00',
                       mouse_buttons='right', mouse_brightness=50, mouse_strip=False,
                       mouse_speed=200, music_brightness=0)
        effect.configure(options)
        effect.click('left', 0)
        self.assertFalse(any(map(any, effect.frame(0,.2))))
        effect.click('right', 0)
        frame = effect.frame(0, .2)
        self.assertGreater(frame[keys[57]][1], frame[keys[41]][1])
        self.assertFalse(any(frame[keys[87]]))
        self.assertTrue(all(r==b==0 and g<=128 for r,g,b in frame))
        self.assertFalse(any(any(frame[l['lamp_id']]) for l in lamps if l['lamp_purposes']!=1))
        effect.press(10, 0)
        self.assertTrue(any(effect.frame(.5,.2)[keys[10]]))
        self.assertFalse(effect.clicks)
        effect.configure(dict(options, touch_brightness=0))
        self.assertFalse(any(map(any, effect.frame(.51,.2))))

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
        strip = [l for l in lamps if l['lamp_purposes'] != 1]
        near = min(strip, key=lambda l: abs(l['x'] - lamps[ids[87]]['x']))['lamp_id']
        far = min(strip, key=lambda l: l['x'])['lamp_id']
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
                if tick == 25:
                    self.assertGreater(sum(frame[near]), sum(frame[far]))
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

    def test_mouse_strip_brightness_is_independent(self):
        _, lamps = read_geometry()
        effect = Effect(lamps)
        frames = {}
        for brightness in (100, 50, 0):
            effect.configure(dict(DEFAULTS, mouse_clicks=True, ambient_brightness=brightness))
            if brightness == 100:
                effect.click('left', 0)
            frames[brightness] = effect.frame(.1, 0)
        self.assertTrue(any(any(c) for c,a in zip(frames[100],effect.ambient) if a))
        for i,ambient in enumerate(effect.ambient):
            if ambient:
                self.assertEqual(frames[0][i], (0,0,0))
                for half,full in zip(frames[50][i],frames[100][i]):
                    self.assertLessEqual(abs(2*half-full), 1)
            else:
                self.assertEqual(frames[0][i], frames[100][i])

    def test_mouse_gradient_is_uniform_by_column_and_linear_across_keypad(self):
        _, lamps = read_geometry()
        effect = Effect(lamps)
        white = [[0, '#FFFFFF'], [100, '#FFFFFF']]
        effect.configure(dict(DEFAULTS, mouse_clicks=True, mouse_range=45, gradient_stops=white))
        ids = {l['input_Binding']: l['lamp_id'] for l in lamps if l['lamp_purposes']==1}
        effect.click('left', 0)
        for t in (0, .15, .5):
            frame = effect.frame(t, 0)
            for column in ((86,87,88), (85,97,94,91), (84,96,93,90), (83,95,92,89)):
                self.assertEqual(len({frame[ids[u]] for u in column}), 1)
            row = [frame[ids[u]][0] for u in (87,94,93,92)]
            steps = [a-b for a,b in zip(row,row[1:])]
            self.assertGreater(min(steps), 0)
            self.assertLessEqual(max(steps)-min(steps), 1)

    def test_mouse_range_reduces_both_zones_without_changing_typing(self):
        _, lamps = read_geometry()
        frames, typed = {}, {}
        for radius in (45, 100):
            effect = Effect(lamps)
            effect.configure(dict(DEFAULTS, mouse_clicks=True, mouse_range=radius))
            effect.click('left', 0)
            frames[radius] = effect.frame(.25, 0)
            effect.press(10, 2)
            typed[radius] = effect.frame(2.25, 0)
        self.assertEqual(typed[45], typed[100])
        for ambient in (True, False):
            def count(radius):
                return sum(max(c)>15 for c,a in zip(frames[radius], effect.ambient) if a==ambient)
            self.assertGreater(count(45), 0)
            self.assertLess(count(45), count(100))
