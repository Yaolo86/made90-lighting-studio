"""Windows desktop settings for the MADE90 light renderer."""
import ctypes
import base64
import os
from ctypes import wintypes
from pathlib import Path
import subprocess
import sys
from made90_ipc import FrameBus

import webview
from made90_effect import Effect, read_geometry
from made90_startup import startup_status
from made90_settings import DEFAULTS, LIMITS, profiles, read_settings, restore_snapshot, save_settings


TITLE = 'MADE90 灯效面板'
ASSETS = Path(__file__).with_name('panel')
EVENT = r'Local\MelGeekReactiveRGB.MADE90.Stop'
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel.OpenEventW.restype = wintypes.HANDLE
kernel.CloseHandle.argtypes = [wintypes.HANDLE]


class Panel:
    def __init__(self):
        self._frames = FrameBus()

    def running(self):
        handle = kernel.OpenEventW(0x100000, False, EVENT)
        if handle:
            kernel.CloseHandle(handle)
        return bool(handle)

    def start_renderer(self):
        if self.running():
            return True
        if getattr(sys, 'frozen', False):
            cmd = [str(Path(sys.executable).with_name('MADE90-Lighting.exe'))]
        else:
            cmd = [sys.executable, str(Path(__file__).with_name('made90_live.py'))]
        subprocess.Popen(cmd, creationflags=subprocess.CREATE_NO_WINDOW)
        return True

    def state(self):
        return dict(values=read_settings(), defaults=DEFAULTS, limits=LIMITS, running=self.running())

    def startup(self):
        return startup_status()

    def set_startup(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('启动开关必须为布尔值')
        return startup_status(enabled)

    def open_startup_settings(self):
        os.startfile('ms-settings:startupapps')

    def save(self, changes):
        save_settings(changes)
        return True

    def profile(self, action, name=''):
        return profiles(action,name)

    def frame(self, after=''):
        return self._frames.read(after)

    def preview_mouse(self, settings):
        config = restore_snapshot(settings)
        config['mouse_clicks'] = True
        _, lamps = read_geometry()
        effect = Effect(lamps)
        effect.configure(config)
        effect.click('left' if config['mouse_buttons']=='both' else config['mouse_buttons'], 0.)
        frames = []
        for tick in range(56):  # Covers the slowest envelope at 28 fps.
            colors = effect.frame(tick/28, 0.)
            frames.append(base64.b64encode(b''.join(map(bytes,colors))).decode('ascii'))
            if not effect.clicks:
                break
        return frames

    def window_action(self, action):
        win = webview.windows[0]
        if action == 'minimize':
            win.minimize()
        elif action == 'maximize':
            hwnd = win.native.Handle.ToInt64()
            if ctypes.windll.user32.IsZoomed(wintypes.HWND(hwnd)):
                win.restore()
            else:
                win.maximize()
        elif action == 'close':
            win.destroy()
        elif action in ('left','right','top','top-left','top-right','bottom','bottom-left','bottom-right'):
            sides = ('left','right','top','top-left','top-right','bottom','bottom-left','bottom-right')
            hwnd = wintypes.HWND(win.native.Handle.ToInt64())
            if not ctypes.windll.user32.IsZoomed(hwnd):
                ctypes.windll.user32.PostMessageW(hwnd, 0x0112, 0xF001+sides.index(action), 0)
        else:
            raise ValueError('未知窗口操作')



def page():
    html = (ASSETS/'index.html').read_text(encoding='utf-8-sig')
    for tag, name in [('PANEL_STYLE','panel.css'), ('PANEL_LAYOUT','layout.json'), ('PANEL_LAMPS','lamps.json'), ('PANEL_SCRIPT','panel.js')]:
        html = html.replace('<!--'+tag+'-->', (ASSETS/name).read_text(encoding='utf-8-sig'))
    return html


if __name__ == '__main__':
    api = Panel()
    ctypes.windll.user32.SetProcessDPIAware()
    width, height = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    if not api.running():
        try:
            api.start_renderer()
        except OSError:
            pass  # The panel offers a retry if the renderer is unavailable.
    webview.create_window(TITLE, html=page(), js_api=api, width=min(1160,width-60), height=min(830,height-85),
                          frameless=True, easy_drag=False, min_size=(640,440), background_color='#121215', text_select=True)
    webview.start(gui='edgechromium', icon=str(ASSETS/'panel.ico'))
