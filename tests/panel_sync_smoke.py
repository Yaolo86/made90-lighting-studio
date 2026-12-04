"""Run manually on Windows with WebView2. Uses an isolated settings file."""
import sys
import time
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import made90_settings as settings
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
            # The AI writes a new value while the panel still has the old one.
            settings.save_settings({'ambient_brightness': 37})
            js("document.querySelector('#profileName').value='Smoke';document.querySelector('#storeProfile').click()")
            wait_until(lambda: settings.profiles() == ['Smoke'])
            assert settings.read_settings()['ambient_brightness'] == 37
            assert settings.profiles('apply', 'Smoke')['ambient_brightness'] == 37
            js("document.querySelector('#ambient_brightness').focus()")
            settings.save_settings({'ambient_brightness': 31})
            wait_until(lambda: js("document.querySelector('#ambient_brightness').value") == '31')
        except Exception:
            failures.append(traceback.format_exc())
        finally:
            window.destroy()

    webview.start(check, gui='edgechromium')
    if failures:
        raise AssertionError(failures[0])


if __name__ == '__main__':
    with TemporaryDirectory() as temp, patch.object(settings, 'SETTINGS_FILE', Path(temp) / 'settings.json'):
        run()
