"""Sound and fingertip lighting for MADE90. Run again with --stop to return to Hive."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import json
import math
import os
from pathlib import Path
import sys
import time

from made90_audio import Playback
from made90_inputs import Keyboard
from made90_ipc import FrameBus
from made90_settings import DEFAULTS, gradient, read_settings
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


def read_geometry():
    path = Path(os.environ['APPDATA']) / 'MelGeek/mghive/default/lampInfoCache'
    for filename in path.glob('*.json'):
        try:
            data = json.loads(filename.read_text(encoding='utf-8-sig'))
            lamps = sorted(data['lamps'], key=lambda l: l['lamp_id'])
            if ([l['lamp_id'] for l in lamps] == list(range(298))
                    and lamps[55]['input_Binding'] == 10
                    and sum(l['lamp_purposes'] == 1 for l in lamps) == 97):
                return data['chipId'], lamps
        except (OSError, ValueError, KeyError, TypeError):
            continue
    layout = json.loads((Path(__file__).with_name('panel')/'lamps.json').read_text(encoding='utf-8'))
    return None, [dict(lamp_id=l['id'], input_Binding=l['usage'], lamp_purposes=1 if l['zone']=='key' else 0,
                       x=round(l['x_mm']*1000), y=round(l['y_mm']*1000)) for l in layout]


class MusicStyle:
    def __init__(self, config):
        def percent(key, default):
            try:
                return max(0., min(1., float(config.get(key, default)) / 100))
            except (ValueError, TypeError):
                return default / 100
        self.brightness = percent('centerBrightnessValue', 100)

    @classmethod
    def from_hive(cls, chip):
        state = Path(os.environ['APPDATA']) / 'MelGeek/mghive/default/syncLight/rhythmSyncLight.json'
        try:
            config = json.loads(state.read_text(encoding='utf-8-sig'))[chip]
        except (OSError, ValueError, KeyError, TypeError):
            config = {}
        return cls(config if isinstance(config, dict) else {})


MOUSE_TRAVEL_SECONDS = 1.28


class Effect:
    def __init__(self, lamps, style=None):
        keys = [l for l in lamps if l['lamp_purposes'] == 1]
        center = [(min(l[k] for l in keys) + max(l[k] for l in keys))/2 for k in ('x','y')]
        def distances(x, y):
            return [math.hypot((l['x'] - x)/1000, (l['y'] - y)/1000 if l['lamp_purposes']==1 else 0)
                    for l in lamps]
        self.center = distances(*center)
        self.style = style or MusicStyle({})
        self.full_span = max(self.center)
        self.core_radius = min(d for d,lamp in zip(self.center, lamps) if lamp['lamp_purposes']==1)
        self.from_key = {l['input_Binding']:distances(l['x'], l['y']) for l in keys if l['input_Binding']}
        self.ambient = [l['lamp_purposes']!=1 for l in lamps]
        xmin,xmax=min(l['x'] for l in keys),max(l['x'] for l in keys)
        self.mouse_columns = {}
        for lamp in keys:
            distance = (xmax - lamp['x']) / (xmax - xmin)
            self.mouse_columns.setdefault(distance, []).append(lamp['lamp_id'])
        ymin,ymax=min(l['y'] for l in keys),max(l['y'] for l in keys)
        self.spectrum_map = [(min(2.,max(0.,2*(l['x']-xmin)/(xmax-xmin))),
                              (ymax-l['y'])/(ymax-ymin)) for l in lamps]
        self.band_energy = [0.,0.,0.]
        self.touch = []
        self.clicks = []
        self.beats = []
        self.last_sound = -10.
        self.energy = 0.
        self.extent = 0.
        self.previous_time = None
        self.configure(DEFAULTS)

    def configure(self, settings):
        self.palette = gradient(settings)
        self.brightness = settings['brightness'] / 100
        self.touch_speed = settings['touch_speed'] / 100
        self.music_speed = settings['music_speed'] / 100
        self.touch_range = settings['touch_range'] / 100
        self.span = self.full_span * settings['music_range'] / 100
        self.sensitivity = settings['music_sensitivity'] / 100
        self.warm_touch = settings['warm_touch']
        self.mouse_enabled = settings['mouse_clicks']
        if not self.mouse_enabled:
            self.clicks.clear()
        self.music_mode = settings['music_mode']
        self.gain = [settings['ambient_brightness']/100 if ambient else 1. for ambient in self.ambient]

    def press(self, usage, now):
        if usage in self.from_key:
            self.touch = self.touch[-24:] + [(now, self.from_key[usage])]

    def click(self, button, now):
        if self.mouse_enabled and button in ('left', 'right'):
            self.clicks = self.clicks[-15:] + [now]

    def mouse_heat(self, now):
        fade = .46 * self.touch_range
        ages = [(now-t)*self.touch_speed for t in self.clicks]
        levels = {}
        for distance, lamps in self.mouse_columns.items():
            strength = 0.
            for age in ages:
                local = age - MOUSE_TRAVEL_SECONDS*distance
                if 0 <= local < fade:
                    attack = 1. if distance == 0 else min(1., local / min(.08, fade/3))
                    strength += attack * (1.-local/fade)**1.4
            if strength:
                levels.update(dict.fromkeys(lamps, min(1., strength) * (1.-.76*distance)))
        return levels

    def frame(self, now, level, hits=(), detail=(0., 0., 0.), spectrum=(0., 0., 0.)):
        dt = .035 if self.previous_time is None else max(0., now - self.previous_time)
        self.previous_time = now
        audible = max(0., level - .0015)
        low, mid, high = detail
        base = (audible * (.7 + 3.2*self.sensitivity)) ** .55
        loudness = min(1., base)
        target = min(1., loudness * (1. + .42*low + .16*mid))
        # Quiet passages can be visible at the center without lighting the wings.
        reach = min(1., loudness**2.35 * (1. + .28*low + .10*mid))
        extent_target = .05 + .95*reach if audible else 0.
        extent_smoothing = .055 if extent_target > self.extent else .14
        self.extent += (extent_target-self.extent) * -math.expm1(-dt*self.music_speed/extent_smoothing)
        smoothing = .045 if target > self.energy else .12
        self.energy += (target - self.energy) * -math.expm1(-dt*self.music_speed/smoothing)
        if self.energy < .003:
            self.energy = 0.
        if level > .0015 or hits:
            self.last_sound = now
        # Remember each attack's maximum reach, including for short drum hits.
        self.beats.extend((t, v, self.span * extent_target) for t, v in hits)
        self.touch = [(t, d) for t,d in self.touch if (now-t)*self.touch_speed < .95]
        self.clicks = [t for t in self.clicks if (now-t)*self.touch_speed < MOUSE_TRAVEL_SECONDS + .46*self.touch_range]
        self.beats = [beat for beat in self.beats if (now-beat[0])*self.music_speed < .95]
        tail = max(0., 1 - max(0., now-self.last_sound-.08)/.35)
        if not tail:
            self.beats.clear()
        if self.music_mode == 'spectrum':
            for j,amp in enumerate(spectrum):
                strength=min(1.,(max(0.,amp-.0015)*(.7+3.2*self.sensitivity))**.65)
                k=.045 if strength>self.band_energy[j] else .15
                self.band_energy[j]+=(strength-self.band_energy[j])*-math.expm1(-dt*self.music_speed/k)
                if self.band_energy[j]<.003:
                    self.band_energy[j]=0.
        else:
            self.band_energy=[0.,0.,0.]
        if not self.touch and not self.clicks and not self.beats and not self.energy and not any(self.band_energy):
            return [(0,0,0)] * len(self.center)
        result = []
        # Each spot has a filled core and a soft edge. Nearby taps add their heat.
        spots = []
        for t, distances in self.touch:
            age = max(0., now-t)*self.touch_speed
            radius = (46. + 57. * -math.expm1(-age/.105)) * self.touch_range
            spots.append((distances, 1./radius, (1.-age/.95)**1.2))
        radius = self.span * self.extent
        color_width = max(12., radius-self.core_radius)
        mouse_levels = self.mouse_heat(now) if self.clicks else {}
        for i,d in enumerate(self.center):
            heat = mouse_levels.get(i, 0.)
            for distances, inverse_radius, intensity in spots:
                u = distances[i] * inverse_radius
                if u < 1.:
                    heat += intensity * (1.-u)**2 * (1.+2.*u)
            heat = min(1., heat)
            if self.music_mode == 'spectrum':
                x,height = self.spectrum_map[i]
                j=min(1,int(x))
                amp=self.band_energy[j]+(self.band_energy[j+1]-self.band_energy[j])*(x-j)
                extent=amp*self.span/self.full_span
                fill=min(1.,max(0.,(extent-height)*6.+.45))
                music=amp*self.style.brightness*(extent if self.ambient[i] else fill) if self.span else 0.
                edge_mix=1.-amp
            else:
                fill = max(0., min(1., (radius+12.-d)/23.))
                position = min(2., 2.*d/max(19., radius))
                if position < 1.:
                    accent = low + position*(mid-low)
                else:
                    accent = mid + (position-1.)*(high-mid)
                music = min(1., self.energy * fill * (.58 + .42 * max(0., 1.-abs(d-radius)/25.))
                            * (1. + .85*accent))
                for t,v,limit in self.beats:
                    age = max(0., now-t)*self.music_speed
                    delta = abs(d - (120 + 155*v)*age)/(16 + 12*v)
                    if delta < 1 and d < limit+10.:
                        edge = min(1., (limit+10.-d)/12.)
                        music = max(music, (1-delta)**1.5 * v * (1-age/.95) * tail * edge)
                music *= self.style.brightness * max(0., min(1., (self.span+10.-d)/10.))
                if self.span == 0:
                    music = 0.
                edge_mix = min(1., max(0., d-self.core_radius)/color_width)
            hot = ((1., .12+.8*heat**1.6, .04+.42*heat**4) if self.warm_touch
                   else self.palette[round(255*heat)])
            music_color = self.palette[round(255*(1.-edge_mix))]
            gain = 255*self.gain[i]*self.brightness
            result.append(tuple(round(gain*(m*music*(1-heat) + c*heat))
                                for m,c in zip(music_color,hot)))
        return result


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
