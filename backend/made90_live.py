"""Sound and fingertip lighting for MADE90. Run again with --stop to return to Hive."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import sys
import time

from made90_audio import Playback
from made90_inputs import Keyboard
from made90_ipc import FrameBus
from made90_effect import Effect, MusicStyle, read_geometry
from made90_settings import read_settings
from made90_wireless import WirelessLights

K = ct.WinDLL('kernel32', use_last_error=True)
K.CreateEventW.argtypes = [ct.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
K.CreateEventW.restype = wt.HANDLE
K.OpenEventW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
K.OpenEventW.restype = wt.HANDLE
K.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
K.SetEvent.argtypes = K.CloseHandle.argtypes = [wt.HANDLE]
EVENT = r'Local\MelGeekReactiveRGB.MADE90.Stop'
# While the renderer owns the two lighting zones, refresh even a still frame.
# New input continues to render at the normal animation rate.
STILL_FRAME_INTERVAL = 1.0


def hive_sync_active(chip):
    state = Path(os.environ['APPDATA']) / 'MelGeek/mghive/default/syncLight/syncLightType.json'
    try:
        return json.loads(state.read_text(encoding='utf-8-sig')).get(chip,{}).get('type',-1) >= 0
    except (OSError, ValueError, TypeError):
        return False


def run(args):
    if args.stop:
        event = K.OpenEventW(2, False, EVENT)
        if event:
            K.SetEvent(event)
            K.CloseHandle(event)
        return
    event = K.CreateEventW(None, True, False, EVENT)
    if not event:
        raise ct.WinError(ct.get_last_error())
    if ct.get_last_error() == 183:
        K.CloseHandle(event)
        return
    keyboard = lights = playback = None
    touch_count = audio_frames = overlap = writes = refreshes = failures = 0
    music_hits = 0
    try:
        bus = FrameBus()
        last_state = None
        chip, lamps = read_geometry()
        keyboard, playback, effect = Keyboard(), Playback(), Effect(lamps, MusicStyle.from_hive(chip))
        settings = read_settings()
        effect.configure(settings)
        start = time.monotonic()
        next_geometry = 0
        next_connect = next_check = next_status = next_refresh = next_settings = 0
        last_activity = start
        active = False
        next_mouse_check = 0
        previous = None
        def press(usage):
            nonlocal touch_count, last_activity
            last_activity = time.monotonic()
            effect.press(usage, last_activity)
            touch_count += 1
        def click(button):
            if not active:
                effect.click(button, time.monotonic())
        while K.WaitForSingleObject(event,0) != 0:
            now = time.monotonic()
            if args.seconds and now-start>=args.seconds:
                break
            if now >= next_settings:
                latest = read_settings()
                if latest != settings:
                    effect.configure(latest)
                    settings = latest
                next_settings = now + .20
            if now >= next_check:
                if chip is None and now >= next_geometry:
                    chip, _ = read_geometry()
                    next_geometry = now + 10
                active = hive_sync_active(chip)
                next_check = now + .8
            if keyboard.mouse_enabled != effect.mouse_enabled and now >= next_mouse_check:
                try:
                    keyboard.enable_mouse(effect.mouse_enabled)
                except OSError:
                    next_mouse_check = now + 2
            keyboard.poll(press, click)
            if active:
                if lights:
                    # Hive has already selected its own output. Leave its mode intact.
                    lights.handle.close()
                    lights = previous = None
            else:
                now = time.monotonic()  # Never render a key pulse before its start time.
                level, hits, detail, spectrum = playback.poll(now, settings['music_sensitivity'])
                now = time.monotonic()
                if level > .0015:
                    last_activity = now
                frame = effect.frame(now, level, hits, detail, spectrum)
                music_hits += len(hits)
                audio_frames += int(level > .0015)
                overlap += int(bool((effect.beats or effect.energy) and effect.touch))
                try:
                    if lights is None and now >= next_connect:
                        lights = WirelessLights(3).__enter__()
                        previous = None
                    if lights and (frame != previous or now >= next_refresh):
                        lights.display(frame)
                        bus.publish('live', frame)
                        last_state = 'live'
                        if frame == previous:
                            refreshes += 1
                        previous = frame
                        next_refresh = time.monotonic() + STILL_FRAME_INTERVAL
                        writes += 1
                except (OSError, TimeoutError):
                    failures += 1
                    if lights:
                        try:
                            lights.__exit__(None,None,None)
                        except OSError:
                            pass
                    lights = previous = None
                    next_connect = now+2
            state = 'hive' if active else 'live' if lights else 'disconnected'
            if state != 'live' and (last_state != state or time.monotonic_ns()-bus.last > 950_000_000):
                bus.publish(state)
                last_state = state
            if args.status and now >= next_status:
                Path(args.status).write_text(json.dumps(dict(touches=touch_count, audio_frames=audio_frames,
                    music_hits=music_hits, music_energy=round(effect.energy, 3), music_extent=round(effect.extent, 3),
                    playback_connected=playback.device is not None,
                    settings=settings,
                    overlap_frames=overlap, frames_written=writes, still_refreshes=refreshes, failures=failures,
                    quiet_seconds=int(now-last_activity), connected=lights is not None)),encoding='utf-8')
                next_status = now + 1
            K.WaitForSingleObject(event, max(1,round(1000*(1/28 - (time.monotonic()-now)))))
    finally:
        try:
            if 'bus' in locals():
                bus.publish('offline')
                bus.close()
            if lights:
                lights.__exit__(None,None,None)
        finally:
            if playback:
                playback.close()
            if keyboard:
                keyboard.close()
            K.CloseHandle(event)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stop', action='store_true')
    parser.add_argument('--seconds', type=float)
    parser.add_argument('--status', help=argparse.SUPPRESS)
    run(parser.parse_args())
