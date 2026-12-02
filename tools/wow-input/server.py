"""Bounded Windows input gestures for the foreground WoW client, over MCP stdio."""
import ctypes as c
from ctypes import wintypes as wt
import json
import math
import os
import sys
import time


class Mouse(c.Structure):
    _fields_ = [(k, t) for k, t in [
        ("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD),
        ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", c.c_size_t)]]


class Keyboard(c.Structure):
    _fields_ = [("key", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", c.c_size_t)]


class Payload(c.Union):
    _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]


class Input(c.Structure):
    _fields_ = [("kind", wt.DWORD), ("payload", Payload)]


user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)


def api(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


foreground = api(user, "GetForegroundWindow", wt.HWND)
window_pid = api(user, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, c.POINTER(wt.DWORD))
open_process = api(kernel, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
image_name = api(kernel, "QueryFullProcessImageNameW", wt.BOOL, wt.HANDLE, wt.DWORD,
                 wt.LPWSTR, c.POINTER(wt.DWORD))
close = api(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
key_state = api(user, "GetAsyncKeyState", c.c_short, c.c_int)
send_input = api(user, "SendInput", wt.UINT, wt.UINT, c.POINTER(Input), c.c_int)
CLIENT = os.path.normcase(os.environ.get("WOWDOJO_CLIENT", r"D:\battlenet\World of Warcraft\_forever_\Wow.exe"))
SCANS = {"W": 0x11, "A": 0x1e, "S": 0x1f, "D": 0x20}


def game_window():
    hwnd = foreground()
    pid = wt.DWORD()
    window_pid(hwnd, c.byref(pid))
    handle = open_process(0x1000, False, pid.value)
    if not handle:
        raise ValueError("Cannot identify foreground process")
    try:
        buf = c.create_unicode_buffer(32768)
        size = wt.DWORD(len(buf))
        if not image_name(handle, 0, buf, c.byref(size)) or os.path.normcase(buf.value) != CLIENT:
            raise ValueError("Bring the configured WoW client to the foreground")
    finally:
        close(handle)
    return hwnd


def send(event):
    if send_input(1, c.byref(event), c.sizeof(event)) != 1:
        raise RuntimeError("Windows rejected the input event")


def mouse(flags, dx=0, dy=0):
    return Input(0, Payload(mouse=Mouse(dx=dx, dy=dy, flags=flags)))


def key(letter, release):
    return Input(1, Payload(keyboard=Keyboard(scan=SCANS[letter], flags=8 | (2 if release else 0))))


def number(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}


PROPERTIES = {
    "hold_wasd": {"key": {"type": "string", "enum": list(SCANS)}, "duration_ms": number(20, 3000)},
    "right_drag": {"dx": number(-800, 800), "dy": number(-500, 500), "duration_ms": number(20, 2000)},
}


def gesture(name, values):
    props = PROPERTIES[name]
    if not isinstance(values, dict) or values.keys() != props.keys():
        raise ValueError("Expected: " + ", ".join(props))
    for field, spec in props.items():
        val = values[field]
        if spec["type"] == "integer":
            if type(val) is not int or not spec["minimum"] <= val <= spec["maximum"]:
                raise ValueError("Out of range: " + field)
        elif val not in spec["enum"]:
            raise ValueError("Unsupported key")
    hwnd = game_window()
    def check():
        if foreground() != hwnd or key_state(27) & 0x8000:
            raise ValueError("Interrupted by Escape or focus change")
    check()
    drag = name == "right_drag"
    if any(key_state(vk) & 0x8000 for vk in [1, 2, 16, 17, 18, *map(ord, SCANS)]):
        raise ValueError("Release mouse, movement and modifier keys first")
    duration = values["duration_ms"] / 1000
    count = math.ceil(duration / .01)
    release = mouse(0x10) if drag else key(values["key"], True)
    send(mouse(8) if drag else key(values["key"], False))
    try:
        start = time.monotonic()
        x = y = 0
        for i in range(1, count + 1):
            time.sleep(max(0, start + duration * i / count - time.monotonic()))
            check()
            if drag:
                nx, ny = (round(values[p] * i / count) for p in ("dx", "dy"))
                if (x, y) != (nx, ny):
                    send(mouse(1, nx - x, ny - y))
                x, y = nx, ny
    finally:
        send(release)


def dispatch(method, p):
    if method == "initialize":
        versions = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
        v = p.get("protocolVersion")
        return {"protocolVersion": v if v in versions else versions[0], "capabilities": {"tools": {}},
                "serverInfo": {"name": "wow-input", "version": "1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        descriptions = {"hold_wasd": "Hold one WASD key, then release it.",
                        "right_drag": "Hold right mouse, move by relative dx/dy, then release."}
        return {"tools": [{"name": n, "description": descriptions[n], "inputSchema": {
            "type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}} for n, fields in PROPERTIES.items()]}
    if method == "tools/call":
        try:
            gesture(p["name"], p["arguments"])
            msg, error = "Input sent and released.", False
        except Exception as exc:
            msg, error = str(exc), True
        return {"content": [{"type": "text", "text": msg}], "isError": error}
    raise KeyError(method)


if __name__ == "__main__":
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            response["result"] = dispatch(request["method"], request.get("params", {}))
        except KeyError:
            response["error"] = {"code": -32601, "message": "Unknown method"}
        print(json.dumps(response), flush=True)
