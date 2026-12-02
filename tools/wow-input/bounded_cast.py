"""Press the existing key-3 cast macro every 300 ms for one supervised burst."""
import argparse
import json
import math
import time


class Interrupted(RuntimeError):
    pass


def validate_duration(duration):
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or not .05 <= duration <= 6:
        raise ValueError("duration must be a finite number in 0.05..6 seconds")


class NativeBackend:
    def __init__(self):
        import server
        self.server = server

    def game_window(self):
        return self.server.game_window()

    def foreground(self):
        return self.server.foreground()

    def pressed(self, vk):
        return bool(self.server.key_state(vk) & 0x8000)

    def key3(self, release):
        # Number-row 3, not the numpad; use the existing server's SendInput structs.
        event = self.server.Input(1, self.server.Payload(keyboard=self.server.Keyboard(
            scan=0x04, flags=8 | (2 if release else 0))))
        self.server.send(event)


def cast_burst(duration, backend, clock=time.monotonic, sleep=time.sleep):
    validate_duration(duration)
    hwnd = backend.game_window()
    started = clock()
    presses, held, status = 0, False, "completed"

    def check():
        if backend.foreground() != hwnd or backend.pressed(27):
            raise Interrupted("Escape or foreground focus changed")

    def wait_until(deadline):
        while clock() < deadline:
            check()
            remaining = deadline - clock()
            if remaining <= 0:
                break
            sleep(min(.01, remaining))
        check()

    try:
        check()
        if any(backend.pressed(vk) for vk in (1, 2, 4, 5, 6, 16, 17, 18, 37, 38, 39, 40, ord("3"), *map(ord, "WASD"))):
            raise Interrupted("Release mouse, movement, modifiers and key 3 first")
        for index in range(math.ceil(duration / .3)):
            wait_until(started + index * .3)
            if clock() >= started + duration:
                break
            held = True
            backend.key3(False)
            presses += 1
            wait_until(min(started + duration, clock() + .02))
            backend.key3(True)
            held = False
        wait_until(started + duration)
    except Interrupted as exc:
        status = "interrupted"
        reason = str(exc)
    finally:
        if held:
            backend.key3(True)
    result = {"status": status, "presses": presses,
              "elapsed_ms": round((clock() - started) * 1000), "released": True}
    if status == "interrupted":
        result["reason"] = reason
    return result


def self_test():
    class Fake:
        def __init__(self, interrupt=None):
            self.now, self.events, self.interrupt = 0., [], interrupt
        def game_window(self):
            return 1
        def foreground(self):
            return 2 if self.interrupt == "focus" and self.now >= .01 else 1
        def pressed(self, vk):
            return vk == 27 and self.interrupt == "escape" and self.now >= .01
        def key3(self, release):
            self.events.append(release)
        def sleep(self, seconds):
            self.now += seconds

    for invalid in (0, -1, 6.01, float("nan"), float("inf"), True):
        try:
            validate_duration(invalid)
        except ValueError:
            continue
        raise AssertionError(f"Accepted invalid duration: {invalid}")
    fake = Fake()
    result = cast_burst(6, fake, lambda: fake.now, fake.sleep)
    assert result["status"] == "completed" and result["presses"] == 20
    assert fake.events == [False, True] * 20 and fake.now == 6
    for interrupt in ("escape", "focus"):
        fake = Fake(interrupt)
        result = cast_burst(6, fake, lambda: fake.now, fake.sleep)
        assert result["status"] == "interrupted" and fake.events == [False, True]
        assert fake.now <= .02
    return {"status": "self-test-passed", "checks": ["duration limits", "20 bounded pulses", "Escape release", "focus release"], "game_input": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=6)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        validate_duration(args.duration)
        result = self_test() if args.self_test else cast_burst(args.duration, NativeBackend())
        print(json.dumps(result), flush=True)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), flush=True)
        raise SystemExit(1)
