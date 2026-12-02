"""Authenticated loopback server for bounded, supervised WoW travel segments."""
import argparse
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import tempfile
import time
import uuid


MAX_SEGMENT_MS = 12000
BUSY_KEYS = (1, 2, 4, 5, 6, 16, 17, 18, 37, 38, 39, 40, *map(ord, "WASDR3"))


def integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in {minimum}..{maximum}")
    return value


def plan_action(data):
    """Validate the entire request before sending any input."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    action = data.get("action")
    if action == "move":
        if set(data) != {"action", "key", "duration_ms"} or data["key"] not in ("W", "A", "S", "D"):
            raise ValueError("move requires key W/A/S/D and duration_ms")
        return [(data["key"], integer(data["duration_ms"], 20, MAX_SEGMENT_MS, "duration_ms"))]
    if action == "turn":
        if set(data) != {"action", "key", "duration_ms"} or data["key"] not in ("Left", "Right"):
            raise ValueError("turn requires key Left/Right and duration_ms")
        return [(data["key"], integer(data["duration_ms"], 20, 1500, "duration_ms"))]
    if action == "segment":
        if set(data) != {"action", "turn", "turn_ms", "move_ms"} or data["turn"] not in ("Left", "Right"):
            raise ValueError("segment requires turn Left/Right, turn_ms and move_ms")
        turn_ms = integer(data["turn_ms"], 20, 1500, "turn_ms")
        move_ms = integer(data["move_ms"], 20, MAX_SEGMENT_MS, "move_ms")
        if turn_ms + move_ms > MAX_SEGMENT_MS:
            raise ValueError("Total segment duration must not exceed 12000 ms")
        return [(data["turn"], turn_ms), ("W", move_ms)]
    if action == "cast":
        if set(data) != {"action", "duration_ms"}:
            raise ValueError("cast requires only duration_ms")
        return [("3", integer(data["duration_ms"], 500, 6000, "duration_ms"))]
    if action == "nova_backstep":
        if set(data) != {"action"}:
            raise ValueError("nova_backstep accepts no parameters")
        return [("R", 40), ("S", 2600)]
    raise ValueError("Unknown action; use move, turn, segment, cast or nova_backstep")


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

    def key(self, name, release):
        if name in ("Left", "Right"):
            # Arrow keys are extended keys. Virtual-key events avoid mouse acceleration.
            vk = 0x25 if name == "Left" else 0x27
            event = self.server.Input(1, self.server.Payload(keyboard=self.server.Keyboard(
                key=vk, flags=1 | (2 if release else 0))))
        elif name in ("R", "3"):
            scan = 0x13 if name == "R" else 0x04
            event = self.server.Input(1, self.server.Payload(keyboard=self.server.Keyboard(
                scan=scan, flags=8 | (2 if release else 0))))
        else:
            event = self.server.key(name, release)
        self.server.send(event)


class CastBackend:
    """Adapt the existing controller backend to bounded_cast without new input paths."""
    def __init__(self, backend):
        self.backend = backend

    def __getattr__(self, name):
        return getattr(self.backend, name)

    def key3(self, release):
        self.backend.key("3", release)


class Controller:
    def __init__(self, backend, clock=time.monotonic, sleep=time.sleep):
        self.backend, self.clock, self.sleep = backend, clock, sleep

    def execute(self, data):
        plan = plan_action(data)
        hwnd = self.backend.game_window()

        def check():
            if self.backend.foreground() != hwnd or self.backend.pressed(27):
                raise RuntimeError("Interrupted by Escape or focus change")

        check()
        if any(self.backend.pressed(vk) for vk in BUSY_KEYS):
            raise RuntimeError("Release mouse, movement and modifier keys first")
        if data["action"] == "cast":
            from bounded_cast import cast_burst
            result = cast_burst(plan[0][1] / 1000, CastBackend(self.backend), self.clock, self.sleep)
            if result["status"] != "completed":
                raise RuntimeError(result.get("reason", "Cast interrupted"))
            return {"ok": True, **result, "steps": result["presses"]}
        started = self.clock()
        for name, duration_ms in plan:
            check()
            try:
                self.backend.key(name, False)
                deadline = self.clock() + duration_ms / 1000
                while True:
                    remaining = deadline - self.clock()
                    if remaining <= 0:
                        break
                    self.sleep(min(.01, remaining))
                    check()
            finally:
                self.backend.key(name, True)
        return {"ok": True, "elapsed_ms": round((self.clock() - started) * 1000),
                "released": True, "steps": len(plan)}


def serve(port, token):
    controller = Controller(NativeBackend())

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *_args):
            pass  # Never log the authorization header.

        def reply(self, code, body):
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def authorized(self):
            supplied = self.headers.get("X-WowDojo-Token", "")
            if self.headers.get("Origin") or not hmac.compare_digest(supplied.encode(), token.encode()):
                self.reply(403, {"ok": False, "error": "Unauthorized"})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path != "/health":
                self.reply(404, {"ok": False, "error": "Unknown endpoint"})
                return
            self.reply(200, {"ok": True, "service": "wowdojo-travel", "max_segment_ms": MAX_SEGMENT_MS})

        def do_POST(self):
            if not self.authorized():
                return
            if self.path != "/action":
                self.reply(404, {"ok": False, "error": "Unknown endpoint"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048 or self.headers.get("Transfer-Encoding"):
                    raise ValueError("Expected a JSON body of at most 2048 bytes")
                data = json.loads(self.rfile.read(length))
                plan_action(data)
            except (ValueError, UnicodeError) as exc:
                self.reply(400, {"ok": False, "error": str(exc)})
                return
            try:
                result = controller.execute(data)
            except Exception as exc:
                self.reply(409, {"ok": False, "error": str(exc)})
                return
            self.reply(200, result)

    # A synchronous server prevents overlapping actions and holds no key between requests.
    with HTTPServer(("127.0.0.1", port), Handler) as service:
        print(json.dumps({"ready": True, "host": "127.0.0.1", "port": service.server_port}), flush=True)
        service.serve_forever()


class MailboxDispatcher:
    """Consume each valid UUID once, including requests that fail validation or input."""
    def __init__(self, controller, token):
        self.controller, self.token, self.seen = controller, token, set()

    def handle(self, request):
        request_id = request.get("id") if isinstance(request, dict) else None
        try:
            if not isinstance(request_id, str) or str(uuid.UUID(request_id)) != request_id:
                raise ValueError("id must be a canonical lowercase UUID")
        except (ValueError, AttributeError):
            return {"id": None, "ok": False, "error": "id must be a canonical lowercase UUID"}
        if request_id in self.seen:
            return None
        self.seen.add(request_id)  # Mark before validation/input; failures are never retried.
        try:
            if set(request) != {"id", "token", "action"}:
                raise ValueError("Expected exactly id, token and action")
            supplied = request["token"]
            if not isinstance(supplied, str) or not hmac.compare_digest(supplied.encode(), self.token.encode()):
                raise ValueError("Unauthorized")
            result = self.controller.execute(request["action"])
        except Exception as exc:
            return {"id": request_id, "ok": False, "error": str(exc)}
        return {"id": request_id, "ok": True, "result": result}


def mailbox_directory(value):
    expected = Path(__file__).resolve().parents[2] / "outputs" / "travel" / "ipc"
    if Path(value).resolve() != expected:
        raise ValueError(f"Mailbox must be the fixed workspace directory: {expected}")
    expected.mkdir(parents=True, exist_ok=True)
    if expected.resolve() != expected:
        raise ValueError("Mailbox directory must not redirect through a symlink or junction")
    return expected


def serve_mailbox(folder, token):
    dispatcher = MailboxDispatcher(Controller(NativeBackend()), token)
    request_path, response_path = folder / "request.json", folder / "response.json"

    def signature():
        try:
            stat = request_path.stat()
            return stat.st_mtime_ns, stat.st_size
        except FileNotFoundError:
            return None

    # Do not replay a stale request left by a previous process; write after ready.
    last_signature = signature()
    print(json.dumps({"ready": True, "mailbox": str(folder)}), flush=True)
    while True:
        current = signature()
        if current is not None and current != last_signature:
            last_signature = current
            try:
                if current[1] > 4096:
                    raise ValueError("Request must not exceed 4096 bytes")
                request = json.loads(request_path.read_text(encoding="utf-8"))
                response = dispatcher.handle(request)
            except (OSError, ValueError, UnicodeError) as exc:
                response = {"id": None, "ok": False, "error": str(exc)}
            if response is not None:
                # An exclusive temporary file plus replace prevents partial responses.
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                                                 prefix="response-", suffix=".tmp", delete=False) as output:
                    json.dump(response, output)
                    temporary = output.name
                for attempt in range(100):
                    try:
                        os.replace(temporary, response_path)
                        break
                    except PermissionError:
                        if attempt == 99:
                            raise
                        time.sleep(.02)
        time.sleep(.01)


def self_test():
    import unittest

    class FakeBackend:
        def __init__(self, interrupt=None, busy=False, interrupt_at=.02):
            self.now, self.events = 0., []
            self.interrupt, self.busy = interrupt, busy
            self.interrupt_at = interrupt_at

        def game_window(self):
            return 123

        def foreground(self):
            return 999 if self.interrupt == "focus" and self.now >= self.interrupt_at else 123

        def pressed(self, vk):
            return ((vk == 27 and self.interrupt == "escape" and self.now >= self.interrupt_at)
                    or (self.busy and vk == 16))

        def key(self, name, release):
            self.events.append((name, release))

        def sleep(self, seconds):
            self.now += seconds

    class TravelTests(unittest.TestCase):
        def run_action(self, backend, data):
            return Controller(backend, lambda: backend.now, backend.sleep).execute(data)

        def test_limits_reject_without_input(self):
            invalid = [None, {}, {"action": "move", "key": "W", "duration_ms": True},
                       {"action": "move", "key": "W", "duration_ms": 12001},
                       {"action": "move", "key": "Q", "duration_ms": 20},
                       {"action": "turn", "key": "Left", "duration_ms": 1501},
                       {"action": "segment", "turn": "Right", "turn_ms": 1000, "move_ms": 11500},
                       {"action": "move", "key": "W", "duration_ms": 20, "extra": 1},
                       {"action": "cast", "duration_ms": 499},
                       {"action": "cast", "duration_ms": 6001},
                       {"action": "cast", "duration_ms": True},
                       {"action": "cast", "duration_ms": 1000, "key": "Q"},
                       {"action": "nova_backstep", "duration_ms": 3000}]
            for data in invalid:
                fake = FakeBackend()
                with self.assertRaises(ValueError):
                    self.run_action(fake, data)
                self.assertEqual(fake.events, [])

        def test_long_move_releases(self):
            fake = FakeBackend()
            result = self.run_action(fake, {"action": "move", "key": "W", "duration_ms": 12000})
            self.assertEqual(result["elapsed_ms"], 12000)
            self.assertEqual(fake.events, [("W", False), ("W", True)])

        def test_segment_order(self):
            fake = FakeBackend()
            self.run_action(fake, {"action": "segment", "turn": "Left", "turn_ms": 500, "move_ms": 8000})
            self.assertEqual(fake.events, [("Left", False), ("Left", True), ("W", False), ("W", True)])

        def test_interrupts_release_and_cancel_rest(self):
            for interrupt in ("escape", "focus"):
                fake = FakeBackend(interrupt)
                with self.assertRaises(RuntimeError):
                    self.run_action(fake, {"action": "segment", "turn": "Right", "turn_ms": 500, "move_ms": 8000})
                self.assertEqual(fake.events, [("Right", False), ("Right", True)])
                self.assertLessEqual(fake.now, .03)

        def test_busy_input_rejected(self):
            fake = FakeBackend(busy=True)
            with self.assertRaises(RuntimeError):
                self.run_action(fake, {"action": "move", "key": "W", "duration_ms": 100})
            self.assertEqual(fake.events, [])

        def test_cast_reuses_bounded_pulses(self):
            fake = FakeBackend()
            result = self.run_action(fake, {"action": "cast", "duration_ms": 6000})
            self.assertEqual(result["presses"], 20)
            self.assertEqual(result["elapsed_ms"], 6000)
            self.assertEqual(fake.events, [("3", False), ("3", True)] * 20)

        def test_nova_backstep_order_and_release(self):
            fake = FakeBackend()
            result = self.run_action(fake, {"action": "nova_backstep"})
            self.assertEqual(result["elapsed_ms"], 2640)
            self.assertEqual(fake.events, [("R", False), ("R", True), ("S", False), ("S", True)])

        def test_combat_actions_interrupt_safely(self):
            for interrupt in ("escape", "focus"):
                fake = FakeBackend(interrupt)
                with self.assertRaises(RuntimeError):
                    self.run_action(fake, {"action": "cast", "duration_ms": 6000})
                self.assertEqual(fake.events, [("3", False), ("3", True)])
                for interrupt_at, expected in ((.02, [("R", False), ("R", True)]),
                        (.06, [("R", False), ("R", True), ("S", False), ("S", True)])):
                    fake = FakeBackend(interrupt, interrupt_at=interrupt_at)
                    with self.assertRaises(RuntimeError):
                        self.run_action(fake, {"action": "nova_backstep"})
                    self.assertEqual(fake.events, expected)
                    self.assertLessEqual(fake.now, interrupt_at + .011)

        def test_mailbox_duplicate_id_never_reexecutes(self):
            fake = FakeBackend()
            dispatcher = MailboxDispatcher(Controller(fake, lambda: fake.now, fake.sleep), "a" * 32)
            request = {"id": "00000000-0000-4000-8000-000000000001", "token": "a" * 32,
                       "action": {"action": "move", "key": "W", "duration_ms": 20}}
            self.assertTrue(dispatcher.handle(request)["ok"])
            self.assertIsNone(dispatcher.handle(request))
            self.assertEqual(fake.events, [("W", False), ("W", True)])
            failed = {**request, "id": "00000000-0000-4000-8000-000000000002", "token": "wrong"}
            self.assertFalse(dispatcher.handle(failed)["ok"])
            failed["token"] = "a" * 32
            self.assertIsNone(dispatcher.handle(failed))
            self.assertEqual(len(fake.events), 2)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TravelTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18766)
    parser.add_argument("--token", default=os.environ.get("WOWDOJO_TOKEN", ""))
    parser.add_argument("--mailbox", help="Use the fixed wowdojo/outputs/travel/ipc file queue instead of HTTP")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        raise SystemExit(self_test())
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")
    if len(args.token) < 32 or not args.token.isascii():
        parser.error("provide a randomly generated ASCII token of at least 32 characters")
    if args.mailbox:
        try:
            folder = mailbox_directory(args.mailbox)
        except ValueError as exc:
            parser.error(str(exc))
        serve_mailbox(folder, args.token)
    else:
        serve(args.port, args.token)
