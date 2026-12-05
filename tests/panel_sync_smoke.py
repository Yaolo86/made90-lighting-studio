"""Run manually on Windows with WebView2. Uses an isolated settings file."""
import sys
import time
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import made90_settings as settings
import made90_startup as startup
from made90_panel import Panel, page, webview


def wait_until(check):
    deadline = time.monotonic() + 7
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError('Timed out waiting for ' + check.__name__)
        time.sleep(.1)


def run():
    panel = Panel()
    window = webview.create_window('MADE90 panel test', html=page(), js_api=panel)
    failures = []

    def check():
        js = window.evaluate_js
        try:
            wait_until(lambda: js("!!document.querySelector('#storeProfile')"))
            wait_until(lambda: js("document.querySelector('#startupText').textContent")=='已关闭')
            js("document.querySelector('#startupToggle').click()")
            wait_until(lambda: js("document.querySelector('#startupToggle').getAttribute('aria-checked')")=='true')
            js("document.querySelector('#startupToggle').click()")
            wait_until(lambda: js("document.querySelector('#startupText').textContent")=='已关闭')
            # The AI writes a new value while the panel still has the old one.
            settings.save_settings({'ambient_brightness': 37})
            js("document.querySelector('#profileName').value='Smoke';document.querySelector('#storeProfile').click()")
            wait_until(lambda: settings.profiles() == ['Smoke'])
            assert settings.read_settings()['ambient_brightness'] == 37
            assert settings.profiles('apply', 'Smoke')['ambient_brightness'] == 37
            js("document.querySelector('#ambient_brightness').focus()")
            settings.save_settings({'ambient_brightness': 31})
            wait_until(lambda: js("document.querySelector('#ambient_brightness').value") == '31')
            js("document.querySelector('[data-page=mouse]').click();document.querySelector('#demo').click()")
            js("document.querySelector('[data-option=mouse_side][data-value=left]').click();"
               "document.querySelector('[data-option=mouse_color_mode][data-value=custom]').click()")
            js("const e=document.querySelector('#mouse_speed'); e.value=150; e.dispatchEvent(new Event('input'))")
            wait_until(lambda: settings.read_settings()['mouse_speed']==150)
            assert settings.read_settings()['mouse_side']=='left'
            assert js("document.querySelector('#mouseColors').hidden") is False
            # The first key is Esc on the far left; the last is keypad Enter on the right.
            wait_until(lambda: js("document.querySelector('.key').style.backgroundColor") not in
                       ('', 'rgb(37, 42, 52)') and
                       js("document.querySelector('.key:last-child').style.backgroundColor")=='rgb(37, 42, 52)')
            js("document.querySelector('#sample').click()")
            wait_until(lambda: js("document.querySelector('.key').style.backgroundColor")=='rgb(37, 42, 52)')
            js("document.querySelector('#live').click()")
        except Exception:
            failures.append(traceback.format_exc())
        finally:
            window.destroy()

    webview.start(check, gui='edgechromium')
    if failures:
        raise AssertionError(failures[0])


if __name__ == '__main__':
    with TemporaryDirectory() as temp, patch.object(settings, 'SETTINGS_FILE', Path(temp) / 'settings.json'):
        def isolated_startup(enabled=None):
            with startup.shortcut_shell() as shell:
                return startup.startup_entry(shell,Path(temp),Path(sys.executable),enabled)
        with patch('made90_panel.startup_status',isolated_startup), patch.object(startup,'windows_allows_startup',return_value=True):
            run()
