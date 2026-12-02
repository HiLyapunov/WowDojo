"""From a standstill, run a short bend using WoW's BUTTON4 autorun binding."""
import argparse
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "wow-input"))
import server


def run_bend(dx, duration):
    hwnd = server.game_window()

    def check():
        if server.foreground() != hwnd or server.key_state(27) & 0x8000:
            raise RuntimeError("Focus changed or Escape pressed")

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            check()
            time.sleep(.01)

    def side_button(flag):
        event = server.mouse(flag)
        event.payload.mouse.data = 1
        server.send(event)

    check()
    if any(server.key_state(vk) & 0x8000 for vk in [1, 2, 5, 16, 17, 18, *map(ord, "WASD")]):
        raise RuntimeError("Release controls before starting")
    side_button(0x80)
    try:
        try:
            wait(.06)
        finally:
            side_button(0x100)
        wait(.45)
        server.gesture("right_drag", {"dx": dx, "dy": 0, "duration_ms": 350})
        wait(duration)
    finally:
        if server.foreground() == hwnd and not server.key_state(ord("W")) & 0x8000:
            server.send(server.key("W", False))
            try:
                time.sleep(.06)
            finally:
                server.send(server.key("W", True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dx", type=int, choices=range(-200, 201), metavar="DX")
    parser.add_argument("duration", type=float, help="seconds after turning (0–3)")
    args = parser.parse_args()
    if not 0 <= args.duration <= 3:
        parser.error("duration must be 0–3 seconds")
    run_bend(args.dx, args.duration)
