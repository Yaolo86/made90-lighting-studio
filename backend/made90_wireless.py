"""MelGeek MADE90 lighting backend for its paired 2.4 GHz receiver."""
import argparse
import binascii
import struct
import time

import hid
from melgeek68_direct_hid import CHUNK_SIZE, make_control_packet

LAMP_COUNT = 298
BACKLIGHT_COUNT = 97


def report(command, payload):
    packet = bytearray(make_control_packet(command, payload))
    # HIDAPI's byte zero is the report ID; the paired device is byte four on the wire.
    packet[5] = 1
    return bytes(packet)


def color_reports(colors):
    if not 1 <= len(colors) <= LAMP_COUNT:
        raise ValueError('Unexpected MADE90 lamp count')
    for start in range(0, len(colors), CHUNK_SIZE):
        chunk = colors[start:start + CHUNK_SIZE]
        final = start + len(chunk) == len(colors)
        body = struct.pack('<BHH', final, len(chunk), start)
        yield report(0x86, body + b''.join(bytes(c) for c in chunk))


class WirelessLights:
    def __init__(self, zones):
        self.zones = zones
        self.handle = None

    def _write(self, packet):
        if self.handle.write(packet) != len(packet):
            raise OSError('Incomplete MADE90 lighting write')

    def _ack(self, command):
        until = time.monotonic() + 0.6
        while time.monotonic() < until:
            b = bytes(self.handle.read(64, 80))
            if len(b) < 12 or b[:2] != bytes([15, command & 127]) or b[4] != 1:
                continue
            size = int.from_bytes(b[2:4], 'little')
            body = b[8:8 + size]
            if len(body) != size or len(body) < 4 or binascii.crc_hqx(body, 65535) != int.from_bytes(b[6:8], 'little'):
                continue
            if body[:4] != bytes(4):
                raise OSError('MADE90 lighting status ' + body[:4].hex())
            return
        raise TimeoutError('No matching MADE90 lighting acknowledgement')

    def _control(self, command, value):
        self._write(report(command, bytes([value])))
        self._ack(command)

    def __enter__(self):
        devices = [d for d in hid.enumerate(0x3854, 0x0303)
                   if (d['product_string'], d['usage_page'], d['usage']) == ('MADE90 PW-2.4G', 0xff60, 0x61)]
        if len(devices) != 1:
            raise OSError('Expected one MADE90 PW-2.4G receiver')
        self.handle = hid.device()
        self.handle.open_path(devices[0]['path'])
        try:
            self._control(0x85, 1)
            self._control(0x83, self.zones)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def display(self, colors):
        for packet in color_reports(colors):
            self._write(packet)
        self._ack(0x86)

    def __exit__(self, *_):
        try:
            self._control(0x85, 0)
        finally:
            self.handle.close()


def test_g(duration):
    start = time.monotonic()
    colors = [(0, 0, 0)] * BACKLIGHT_COUNT
    with WirelessLights(1) as lights:
        first = True
        while time.monotonic() - start < duration:
            colors[55] = ((0, 104, 235), (235, 64, 0))[int((time.monotonic() - start) / 2) % 2]
            lights.display(colors)
            if first:
                print('First G frame acknowledged by paired keyboard', flush=True)
                first = False
            time.sleep(0.09)
    print('Test ended and native lighting released', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--test-g', type=float, required=True)
    test_g(parser.parse_args().test_g)
