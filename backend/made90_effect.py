"""MADE90 geometry and shared hardware / preview frame renderer."""
import json
import math
import os
from pathlib import Path

from made90_settings import DEFAULTS, gradient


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


class Effect:
    def __init__(self, lamps, style=None):
        keys = [l for l in lamps if l['lamp_purposes'] == 1]
        center = [(min(l[k] for l in keys) + max(l[k] for l in keys))/2 for k in ('x','y')]
        def distances(x, y):
            # Project each spot horizontally onto the ambient strip.
            return [math.hypot((l['x'] - x)/1000., (l['y'] - y)/1000. if l['lamp_purposes']==1 else 0)
                    for l in lamps]
        self.center = distances(*center)
        self.style = style or MusicStyle({})
        self.full_span = max(self.center)
        self.core_radius = min(d for d,lamp in zip(self.center, lamps) if lamp['lamp_purposes']==1)
        self.from_key = {l['input_Binding']:distances(l['x'], l['y']) for l in keys if l['input_Binding']}
        self.ambient = [l['lamp_purposes']!=1 for l in lamps]
        xmin,xmax=min(l['x'] for l in keys),max(l['x'] for l in keys)
        ymin,ymax=min(l['y'] for l in keys),max(l['y'] for l in keys)
        mouse_y = next((l['y'] for l in keys if l['input_Binding']==87), center[1])
        self.mouse_maps = {}
        for side, x, sign in [('right',xmax,-1), ('left',xmin,1)]:
            self.mouse_maps[side,'linear'] = [max(0., sign*(l['x']-x)/1000.) for l in lamps]
            self.mouse_maps[side,'spot'] = distances(x, mouse_y)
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
        self.mouse_range = settings['mouse_range'] / 100
        self.mouse_speed = settings['mouse_speed'] / 100
        self.mouse_shape = settings['mouse_shape']
        self.mouse_distance_mm = self.mouse_maps[settings['mouse_side'], self.mouse_shape]
        self.mouse_strip = settings['mouse_strip']
        self.mouse_buttons = settings['mouse_buttons']
        self.mouse_gain = settings['mouse_brightness']/100
        self.touch_gain = settings['touch_brightness']/100
        self.music_gain = settings['music_brightness']/100
        self.mouse_palette = None
        if settings['mouse_color_mode']=='custom':
            self.mouse_palette = gradient({'gradient_stops':[[0,settings['mouse_core']],[100,settings['mouse_edge']]]})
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
        if self.mouse_enabled and button in ('left', 'right') and self.mouse_buttons in ('both', button):
            self.clicks = self.clicks[-15:] + [now]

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
        self.clicks = [t for t in self.clicks if (now-t)*self.mouse_speed < .95]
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
        def envelope(start, scale, speed):
            age = max(0., now-start)*speed
            reach = (46. + 57. * -math.expm1(-age/.105)) * scale
            return 1./reach, (1.-age/.95)**1.2
        spots = [(distances, *envelope(t, self.touch_range, self.touch_speed)) for t, distances in self.touch if self.touch_gain]
        width = self.mouse_range * (3.8 if self.mouse_shape=='linear' else 1.7)
        mouse_ramps = [envelope(t, width, self.mouse_speed) for t in self.clicks if self.mouse_gain]
        radius = self.span * self.extent
        color_width = max(12., radius-self.core_radius)
        for i,d in enumerate(self.center):
            mouse_heat = touch_heat = 0.
            if self.mouse_strip or not self.ambient[i]:
                for inverse_width, intensity in mouse_ramps:
                    amount = max(0., 1. - self.mouse_distance_mm[i]*inverse_width)
                    if self.mouse_shape=='spot':
                        amount = amount**2 * (3.-2.*amount)
                    mouse_heat += intensity * amount
            for distances, inverse_radius, intensity in spots:
                u = distances[i] * inverse_radius
                if u < 1.:
                    touch_heat += intensity * (1.-u)**2 * (1.+2.*u)
            total = touch_heat + mouse_heat
            heat = min(1., total)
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
            weighted = touch_heat*self.touch_gain + mouse_heat*self.mouse_gain
            if mouse_heat and self.mouse_palette:
                mouse_color = self.mouse_palette[round(255*heat)]
                share = mouse_heat*self.mouse_gain/weighted
                hot = tuple(a+(b-a)*share for a,b in zip(hot,mouse_color))
            opacity = heat*(weighted/total) if total else 0.
            music *= self.music_gain
            music_color = self.palette[round(255*(1.-edge_mix))]
            gain = 255*self.gain[i]*self.brightness
            result.append(tuple(round(gain*(m*music*(1-opacity) + c*opacity))
                                for m,c in zip(music_color,hot)))
        return result
