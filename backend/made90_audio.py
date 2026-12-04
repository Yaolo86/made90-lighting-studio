"""Detect musical attacks on the Windows default playback device."""
from collections import deque
from contextlib import suppress
import time

import numpy as np
import pyaudiowpatch as pa
from comtypes import COMError
from pycaw.pycaw import AudioUtilities


class Attacks:
    def __init__(self, rate, block):
        self.window = np.hanning(block).astype(np.float32)
        hz = np.fft.rfftfreq(block, 1 / rate)
        self.bands = [(hz >= low) & (hz < high) for low, high in
                      [(35, 240), (240, 2400), (2400, 11000)]]
        edges = (35, 140, 280, 550, 1100, 2200, 4500, 12000)
        self.detail_bands = [(hz >= low) & (hz < high) for low, high in zip(edges, edges[1:])]
        self.band_reference = None
        self.band_response = np.zeros(len(self.detail_bands))
        seconds = block / rate
        self.follow = -np.expm1(-seconds / .075)
        self.adapt = -np.expm1(-seconds / 1.6)
        self.detail = (0., 0., 0.)
        self.spectrum = (0., 0., 0.)
        self.previous = np.zeros(len(hz))
        self.floor = 0.
        self.candidate = None
        self.before = 0.
        self.last = -10.

    def sample(self, samples, stamp, sensitivity=80):
        # Combine channel energies so opposite stereo phases do not cancel a drum.
        spectrum = np.fft.rfft(samples * self.window[:, None], axis=0)
        mag = np.sqrt(np.mean(np.abs(spectrum) ** 2, axis=1)) * (4 / len(samples))
        rise = np.maximum(mag - self.previous, 0.)
        self.previous = mag
        flux = sum(weight * np.linalg.norm(rise[band])
                   for weight, band in zip((1.5, .8, .45), self.bands))
        level = float(np.sqrt(np.mean(samples ** 2)))
        if level <= .0015:
            self.spectrum = (0., 0., 0.)
            self.band_reference = None
            self.band_response.fill(0)
            self.detail = (0., 0., 0.)
        else:
            # A rolling reference in each band exposes small changes in a dense mix.
            # The absolute floor keeps barely audible frequencies from dominating.
            powers = np.array([np.linalg.norm(mag[b]) for b in self.detail_bands])
            self.spectrum = tuple(float(np.linalg.norm(group)) for group in (powers[:2], powers[2:5], powers[5:]))
            log_bands = np.log(powers + .0015 + .035 * level)
            if self.band_reference is None:
                self.band_reference = log_bands.copy()
            contrast = np.clip((log_bands - self.band_reference) * 2.1, -1., 1.)
            self.band_response += self.follow * (contrast - self.band_response)
            self.band_reference += self.adapt * (log_bands - self.band_reference)
            # Retain the largest signed change so nearby notes do not average away.
            self.detail = tuple(float(group[np.argmax(np.abs(group))])
                                for group in (self.band_response[:2], self.band_response[2:5],
                                              self.band_response[5:]))
        threshold = (.0025 + self.floor * 1.65) * 2**((80-sensitivity)/50)
        self.floor += .09 * (flux - self.floor)
        hit = None
        if self.candidate:
            when, prior, gate, loudness = self.candidate
            if (prior >= gate and prior > self.before and prior >= flux
                    and max(loudness, level) > .0015 and when - self.last >= .115):
                strength = min(1., (2.6 * prior + 1.3 * max(loudness, level)) ** .55)
                hit = (when, strength)
                self.last = when
            self.before = prior
        self.candidate = (stamp, flux, threshold, level)
        return level, hit


class Playback:
    def __init__(self):
        self.audio = self.stream = self.device = None
        self.blocks = deque(maxlen=32)
        self.next_check = self.latest = self.level = 0.

    def close(self):
        if self.stream:
            with suppress(OSError, ValueError):
                self.stream.close()
        if self.audio:
            with suppress(OSError, ValueError):
                self.audio.terminate()
        self.stream = self.audio = self.device = None
        self.blocks.clear()
        self.latest = self.level = 0.

    def _connect(self, device):
        self.close()
        self.audio = pa.PyAudio()
        info = self.audio.get_default_wasapi_loopback()
        rate, self.channels = int(info['defaultSampleRate']), info['maxInputChannels']
        self.block = max(128, round(rate * .02133))
        self.detector = Attacks(rate, self.block)
        def collect(data, count, timing, flags):
            if count == self.block:
                self.blocks.append((time.monotonic(), data))
            return None, pa.paContinue
        self.stream = self.audio.open(format=pa.paFloat32, rate=rate, channels=self.channels,
                                      input=True, input_device_index=info['index'],
                                      frames_per_buffer=self.block, stream_callback=collect)
        self.device = device

    def poll(self, now, sensitivity=80):
        if now >= self.next_check:
            self.next_check = now + 2.
            try:
                device = AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(0, 1).GetId()
                if device != self.device or not self.stream or not self.stream.is_active():
                    self._connect(device)
            except (OSError, ValueError, LookupError, COMError):
                self.close()
        hits = []
        for _ in range(len(self.blocks)):
            stamp, data = self.blocks.popleft()
            samples = np.frombuffer(data, dtype=np.float32).reshape(-1, self.channels)
            self.level, hit = self.detector.sample(samples, stamp, sensitivity)
            self.latest = stamp
            if hit and now - hit[0] < .18:
                hits.append(hit)
        if self.device is not None and now - self.latest < .12:
            return self.level, hits, self.detector.detail, self.detector.spectrum
        return 0., hits, (0., 0., 0.), (0., 0., 0.)
