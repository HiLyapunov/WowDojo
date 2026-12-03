"""Record, monitor, or reel one Forever Fishing cast using process-scoped sound."""
import argparse
from contextlib import ExitStack
import ctypes
from ctypes import wintypes
from datetime import datetime
import importlib.util
import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
import threading
import time
import wave

sys.dont_write_bytecode = True
import numpy as np
from detector import SplashDetector

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
RATE = 16_000
CHUNK = RATE // 50                  # 20 ms per detection step
spec = importlib.util.spec_from_file_location('wow_input', HERE.parent / 'wow-input' / 'server.py')
wow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wow)


def report(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)


def wait_for_game(seconds):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return wow.game_window()
        except ValueError:
            if time.monotonic() >= deadline:
                raise
            if wow.key_state(27) & 0x8000:
                raise InterruptedError('Escape pressed before capture')
            time.sleep(.05)


def guard(hwnd):
    if wow.key_state(27) & 0x8001:
        raise InterruptedError('Escape pressed')
    if wow.foreground() != hwnd:
        raise ConnectionAbortedError('WoW lost focus')


def space(hwnd):
    guard(hwnd)
    if any(wow.key_state(vk) & 0x8000 for vk in (16, 17, 18, 32)):
        raise InterruptedError('Space or a modifier is already held')
    def event(up):
        return wow.Input(1, wow.Payload(keyboard=wow.Keyboard(scan=0x39, flags=8 | (2 if up else 0))))
    wow.send(event(False))
    try:
        time.sleep(.025)
    finally:
        wow.send(event(True))


def read_pipe(pipe, events):
    try:
        for block in iter(lambda: pipe.read(CHUNK * 2), b''):
            events.put((time.monotonic(), block))
    finally:
        events.put((time.monotonic(), None))


def stop_capture(proc):
    if proc.poll() is None:
        proc.terminate()
    proc.wait(timeout=5)


def run(args):
    if not 0 < args.seconds <= 120 or not 0 <= args.wait_focus <= 120:
        raise ValueError('Seconds must be in (0, 120] and focus wait in [0, 120]')
    if not 0 <= args.skip < 29:
        raise ValueError('Skip must be in [0, 29)')
    if args.mode != 'record' and not args.model:
        raise ValueError('--model is required for listen and live mode')
    detector = SplashDetector.load(args.model, RATE) if args.mode != 'record' else None
    default_name = f'{args.mode}-{datetime.now():%Y%m%d-%H%M%S-%f}.wav'
    wav_path = Path(args.wav or (PROJECT / 'outputs' / 'fishing-audio' / default_name)).resolve()
    if not wav_path.is_relative_to(PROJECT) or wav_path.drive.upper() != 'E:':
        raise ValueError('--wav must point inside the E: workspace')
    capture = HERE / 'capture.exe'
    if not capture.is_file():
        raise FileNotFoundError('Build capture.exe with build-capture.ps1 first')
    hwnd = wait_for_game(args.wait_focus)
    pid = wintypes.DWORD()
    wow.window_pid(hwnd, ctypes.byref(pid))
    wow.key_state(27)               # discard historical Esc taps before arming
    guard(hwnd)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        file = stack.enter_context(wav_path.open('xb'))
        wav = stack.enter_context(wave.open(file, 'wb'))
        wav.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        proc = stack.enter_context(subprocess.Popen(
            [str(capture), str(pid.value), str(args.seconds + 2)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW))
        stack.callback(stop_capture, proc)
        # The native helper bounds activation to five seconds and exits on failure.
        ready = proc.stderr.readline().decode(errors='replace').strip()
        if not ready.startswith('READY '):
            raise RuntimeError(ready or 'Capture process failed to start')
        events = Queue()
        thread = threading.Thread(target=read_pipe, args=(proc.stdout, events), daemon=True)
        thread.start()
        # Use delivery of the first sample packet as our origin. Warming the
        # capture before sending cast keeps audio time close to cast time.
        startup = time.monotonic()
        origin = None
        frames = 0
        peak = 0.
        triggered = False
        last_match = -1.
        post_reel_end = None
        while True:
            guard(hwnd)
            now = time.monotonic()
            if origin is None and now - startup > 4:
                raise RuntimeError('No PCM packets from the WoW process')
            if origin is not None and now >= (post_reel_end or (origin + args.seconds)):
                break
            try:
                delivered, block = events.get(timeout=.03)
            except Empty:
                continue
            if block is None:
                if origin is None or (now - origin < args.seconds - .2 and not triggered):
                    detail = proc.stderr.read().decode(errors='replace').strip()
                    raise RuntimeError(detail or 'Capture stream ended early')
                break
            if origin is None:
                guard(hwnd)
                origin = time.monotonic()
                if args.cast:
                    space(hwnd)
                report('cast' if args.cast else 'listening', pid=pid.value, wav=str(wav_path))
            wav.writeframesraw(block)
            frames += len(block) // 2
            if not detector or triggered:
                continue
            score = detector.feed(np.frombuffer(block, dtype='<i2'))
            audio_time = frames / RATE
            elapsed = time.monotonic() - origin
            if min(elapsed, audio_time) < args.skip or max(elapsed, audio_time) >= 29:
                continue
            peak = max(peak, score)
            if score < detector.threshold or audio_time - last_match < .5:
                continue
            if detector.match_loudness < args.min_loudness:
                report('quiet_match', score=round(score, 3), audio_s=round(audio_time, 3),
                       loudness=round(detector.match_loudness, 6))
                continue
            last_match = audio_time
            pending_ms = (time.monotonic() - delivered) * 1000
            if pending_ms > 180 or elapsed - audio_time > .45:
                report('stale_match', score=round(score, 3), audio_s=round(audio_time, 3))
                continue
            if args.mode == 'live':
                guard(hwnd)
                space(hwnd)
                triggered = True
                post_reel_end = min(origin + args.seconds, time.monotonic() + (0.4 if args.casts > 1 else 1))
            report('reel' if triggered else 'match', score=round(score, 3),
                   audio_s=round(audio_time, 3), elapsed_s=round(elapsed, 3),
                   packet_age_ms=round(pending_ms, 1), loudness=round(detector.match_loudness, 6))
        report('done', wav=str(wav_path), audio_s=round(frames / RATE, 3),
               elapsed_s=round(time.monotonic() - origin, 3), peak_score=round(peak, 3),
               reel_sent=triggered)
        return triggered


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('record', 'listen', 'live'))
    parser.add_argument('--cast', action='store_true', help='press Space to cast once when capture starts')
    parser.add_argument('--model', type=Path)
    parser.add_argument('--wav', type=Path, help='new output WAV in E: workspace')
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--skip', type=float, default=4, help='seconds to ignore immediately after cast')
    parser.add_argument('--min-loudness', type=float, default=.0025,
                        help='minimum background-subtracted splash strength; calibrate when volume changes')
    parser.add_argument('--wait-focus', type=float, default=0, help='time allowed to bring WoW to foreground')
    parser.add_argument('--casts', type=int, default=1, help='number of casts, including casts with no detected reel')
    try:
        args = parser.parse_args()
        if not 1 <= args.casts <= 100:
            raise ValueError('--casts must be between 1 and 100')
        if args.casts > 1 and (args.mode != 'live' or not args.cast or args.wav):
            raise ValueError('Multiple casts require live --cast and automatically named WAVs')
        for cast in range(1, args.casts + 1):
            report('round', number=cast, total=args.casts)
            while True:
                try:
                    run(args)
                    break
                except ConnectionAbortedError:
                    report('waiting_for_focus')
                    while True:
                        if wow.key_state(27) & 0x8001:
                            raise InterruptedError('Escape pressed')
                        try:
                            wow.game_window()
                            break
                        except ValueError:
                            time.sleep(.1)
                    report('focus_restored')
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        report('stopped', reason=str(exc) or 'Interrupted')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
