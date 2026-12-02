"""Run one preselected pull on the calibrated 1920x1080 mage HUD."""
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "wow-input"))
import server
from threat_response import Threat, Adds, hold, escape_route
from PIL import ImageGrab

KEYS = {"3": 0x04, "R": 0x13, "Q": 0x10}
server.SCANS.update(KEYS)
server.PROPERTIES["hold_wasd"]["key"]["enum"] = list(server.SCANS)
get_dc = server.api(server.user, "GetDC", wintypes.HDC, wintypes.HWND)
release_dc = server.api(server.user, "ReleaseDC", ctypes.c_int, wintypes.HWND, wintypes.HDC)
pixel = server.api(ctypes.WinDLL("gdi32"), "GetPixel", wintypes.DWORD,
                   wintypes.HDC, ctypes.c_int, ctypes.c_int)


def green(dc, x, y):
    rgb = pixel(dc, x, y)
    red, g, blue = rgb & 255, (rgb >> 8) & 255, (rgb >> 16) & 255
    return g > 30 and g > red * 1.5 and g > blue * 1.5


def action(hp, target_hp, nova_used, took_hit):
    if not hp or not target_hp:
        return "stop"
    if not nova_used and took_hit and target_hp > .18:
        return "nova"
    if hp < .28 and target_hp > .18:
        return "stop"
    return "finish" if target_hp <= .18 else "cast"


def run():
    server.user.SetProcessDPIAware()
    hwnd = server.game_window()
    if (server.user.GetSystemMetrics(0), server.user.GetSystemMetrics(1)) != (1920, 1080):
        raise ValueError("Expected the calibrated 1920x1080 screen")
    dc = get_dc(None)
    def health(x, y):
        check()
        row = ImageGrab.grab((x,y,x+120,y+1)).convert("RGB")
        samples = [row.getpixel((i,0)) for i in range(0,120,4)]
        return sum(g>30 and g>1.5*r and g>1.5*b for r,g,b in samples)/len(samples)
    def poll():
        if server.foreground() != hwnd or server.key_state(27) & 0x8001:
            raise ValueError("Stopped by operator or focus change")
        return threat.read()
    def check():
        if poll() & 2:
            raise Adds()
    def press(key, ms=40):
        hold(ord(key), ms/1000, check)
    try:
        threat = Threat(dc,pixel)
        if poll() & 11:
            raise ValueError("Nearby hostile, active combat or multiple attackers; inspect before pull")
        start_hp = health(703, 760)
        if min(start_hp, health(1121, 770)) < .9:
            raise ValueError("Expected healthy player and full preselected target")
        start = last_progress = time.monotonic()
        last_target = 1
        nova_used = False
        last_finisher = -100
        while time.monotonic() - start < 55:
            check()
            hp, enemy = health(703, 760), health(1121, 770)
            now = time.monotonic()
            if enemy < last_target:
                last_progress = now
                last_target = enemy
            op = action(hp, enemy, nova_used, hp < start_hp - .04)
            if op == "stop" or now - last_progress > 8:
                print("Stopped for observation", hp, enemy)
                return
            if op == "nova":
                press("R")
                press("S", 2600)
                nova_used = True
                if health(1121, 770) and health(703, 760):
                    press("3")
                print("Backstep complete", flush=True)
            elif op == "finish" and now - last_finisher > 8:
                press("Q")
                last_finisher = now
            else:
                press("3")
            for _ in range(15):
                check()
                time.sleep(.02)
    except Adds:
        print("Additional attacker; retreating", flush=True)
        escape_route(poll)
    finally:
        release_dc(None, dc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    if parser.parse_args().live:
        run()
    else:
        assert [action(*s) for s in [(1, 1, False, False), (.9, .8, False, True),
                (.9, .8, True, True), (.5, .15, True, True), (.2, .5, True, True),
                (.8, 0, True, True)]] == ["cast", "nova", "cast", "finish", "stop", "stop"]
        print("Six dry-run decisions passed; no input sent.")
