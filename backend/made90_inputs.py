"""Windows inputs for lighting. No text translation, audio capture or input history."""
import ctypes as ct
from ctypes import wintypes as wt


u = ct.WinDLL('user32', use_last_error=True)
ptr = ct.c_void_p
u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                              ct.c_int, ct.c_int, ct.c_int, ct.c_int, ptr, ptr, ptr, ptr]
u.CreateWindowExW.restype = ptr
u.RegisterRawInputDevices.argtypes = [ptr, wt.UINT, wt.UINT]
u.GetRawInputData.argtypes = [ptr, wt.UINT, ptr, ct.POINTER(wt.UINT), wt.UINT]
u.GetRawInputDeviceInfoW.argtypes = [ptr, wt.UINT, ptr, ct.POINTER(wt.UINT)]
u.GetRawInputDeviceInfoW.restype = wt.UINT
u.PeekMessageW.argtypes = [ct.POINTER(wt.MSG), ptr, wt.UINT, wt.UINT, wt.UINT]
u.DispatchMessageW.argtypes = [ct.POINTER(wt.MSG)]
u.DispatchMessageW.restype = ct.c_ssize_t
u.DestroyWindow.argtypes = [ptr]


class Subscription(ct.Structure):
    _fields_ = [('page', wt.WORD), ('usage', wt.WORD), ('flags', wt.DWORD), ('window', ptr)]


class Header(ct.Structure):
    _fields_ = [('type', wt.DWORD), ('size', wt.DWORD), ('device', ptr), ('param', ct.c_size_t)]


class Key(ct.Structure):
    _fields_ = [('scan', wt.WORD), ('flags', wt.WORD), ('reserved', wt.WORD),
                ('vkey', wt.WORD), ('message', wt.UINT), ('extra', wt.ULONG)]


class Mouse(ct.Structure):
    # RAWMOUSE's aligned ULONG union contains the button flags in its low word.
    _fields_ = [('flags', wt.WORD), ('buttons', wt.DWORD), ('raw_buttons', wt.DWORD),
                ('dx', wt.LONG), ('dy', wt.LONG), ('extra', wt.DWORD)]


class Payload(ct.Union):
    _fields_ = [('key', Key), ('mouse', Mouse)]


class Packet(ct.Structure):
    _fields_ = [('header', Header), ('data', Payload)]


# Physical PC set-1 scan codes to USB keyboard usages from Hive's geometry.
SCAN = dict(enumerate([
    0,41,30,31,32,33,34,35,36,37,38,39,45,46,42,43,
    20,26,8,21,23,28,24,12,18,19,47,48,40,224,4,22,
    7,9,10,11,13,14,15,51,52,53,225,49,29,27,6,25,
    5,17,16,54,55,56,229,85,226,44,57,58,59,60,61,62,
    63,64,65,66,67,83,71,95,96,97,86,92,93,94,87,89,
    90,91,98,99]))
SCAN.update({0x57:68, 0x58:69})
EXT = {0x1c:88, 0x1d:228, 0x35:84, 0x38:230, 0x47:74, 0x48:82, 0x49:75,
       0x4b:80, 0x4d:79, 0x4f:77, 0x50:81, 0x51:78, 0x52:73, 0x53:76,
       0x5b:227, 0x5c:231, 0x5d:101}


class Keyboard:
    def __init__(self):
        self.window = u.CreateWindowExW(0, 'STATIC', 'MADE90 lighting input', 0, 0, 0, 0, 0,
                                        ptr(-3), None, None, None)
        if not self.window:
            raise ct.WinError(ct.get_last_error())
        sub = Subscription(1, 6, 0x2100, self.window)  # INPUTSINK and DEVNOTIFY
        if not u.RegisterRawInputDevices(ct.byref(sub), 1, ct.sizeof(sub)):
            raise ct.WinError(ct.get_last_error())
        self.sources = {}
        self.held = set()
        self.mouse_enabled = False
        self.packet = Packet()

    def enable_mouse(self, enabled):
        if self.mouse_enabled == enabled:
            return
        sub = Subscription(1, 2, 0x100 if enabled else 1, self.window if enabled else None)
        if not u.RegisterRawInputDevices(ct.byref(sub), 1, ct.sizeof(sub)):
            raise ct.WinError(ct.get_last_error())
        self.mouse_enabled = enabled

    def _is_made90(self, device):
        if device not in self.sources:
            name = ct.create_unicode_buffer(1024)
            size = wt.UINT(len(name))
            n = u.GetRawInputDeviceInfoW(device, 0x20000007, name, ct.byref(size))
            self.sources[device] = n != 0xffffffff and 'VID_3854&PID_0303&' in name.value.upper()
        return self.sources[device]

    def _read(self, ref, press, click):
        packet = self.packet
        size = wt.UINT(ct.sizeof(packet))
        length = u.GetRawInputData(ref, 0x10000003, ct.byref(packet), ct.byref(size), ct.sizeof(Header))
        if length == 0xffffffff or length < ct.sizeof(Header):
            return
        header = packet.header
        if header.type == 0:
            if self.mouse_enabled and length >= Packet.data.offset + ct.sizeof(Mouse):
                buttons = packet.data.mouse.buttons
                if buttons & 1:
                    click('left')
                if buttons & 4:
                    click('right')
            return
        if header.type != 1 or length < Packet.data.offset + ct.sizeof(Key) or not self._is_made90(header.device):
            return
        key = packet.data.key
        usage = (EXT if key.flags & 2 else SCAN).get(key.scan)
        if not usage:
            return
        identity = (header.device, usage)
        if key.flags & 1:
            self.held.discard(identity)
        elif identity not in self.held:
            self.held.add(identity)
            press(usage)

    def poll(self, press, click):
        msg = wt.MSG()
        while u.PeekMessageW(ct.byref(msg), self.window, 0, 0, 1):
            if msg.message == 0xff:
                self._read(msg.lParam, press, click)
            elif msg.message == 0xfe:
                self.sources.clear()
                self.held.clear()
            u.DispatchMessageW(ct.byref(msg))

    def close(self):
        self.enable_mouse(False)
        sub = Subscription(1, 6, 1, None)
        u.RegisterRawInputDevices(ct.byref(sub), 1, ct.sizeof(sub))
        u.DestroyWindow(self.window)
