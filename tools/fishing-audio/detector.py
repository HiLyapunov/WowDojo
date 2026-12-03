"""Match short game-audio transients against local splash examples (NumPy only)."""
import argparse
from collections import deque
from dataclasses import dataclass
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import wave

import numpy as np


HISTORY = 12                 # 120 ms immediately before onset
SIGNAL = 16                  # 160 ms after onset
BANDS = 20
MIN_SCORE = 0.80


def read_wav(path):
    with wave.open(str(path), 'rb') as source:
        if source.getsampwidth() != 2 or source.getcomptype() != 'NONE':
            raise ValueError(f'{path}: expected 16-bit PCM WAV')
        rate, channels = source.getframerate(), source.getnchannels()
        data = np.frombuffer(source.readframes(source.getnframes()), dtype='<i2')
    return rate, data.reshape(-1, channels).mean(axis=1).astype('f') / 32768


class Features:
    def __init__(self, rate):
        if rate < 16000:
            raise ValueError('Audio sample rate must be at least 16000 Hz')
        self.hop = round(rate * .01)
        self.width = self.hop * 2
        self.step = self.hop / rate
        self.window = np.hanning(self.width)
        # Use matching physical frequency bands even if recording devices differ.
        edges = np.geomspace(150, 7200, BANDS + 1)
        self.edges = np.rint(edges * self.width / rate).astype(int)
        self.edges = np.maximum.accumulate(self.edges - np.arange(BANDS + 1)) + np.arange(BANDS + 1)
        self.pending = np.empty(0, dtype='f')

    def push(self, mono):
        mono = np.asarray(mono)
        if mono.ndim != 1:
            raise ValueError('Expected a mono sample array')
        if mono.dtype.kind in 'iu':
            if mono.dtype.kind != 'i' or mono.dtype.itemsize != 2:
                raise ValueError('Expected int16 PCM or normalized float samples')
            mono = mono.astype('f') / 32768
        block = np.concatenate([self.pending, mono])
        count = max(0, (len(block) - self.width) // self.hop + 1)
        self.pending = block[count * self.hop:].copy()
        if not count:
            return np.empty((0, BANDS), dtype='f')
        frames = np.lib.stride_tricks.sliding_window_view(block, self.width)[::self.hop]
        power = np.abs(np.fft.rfft(frames * self.window, axis=1)) ** 2
        summed = np.add.reduceat(power, self.edges, axis=1)[:, :-1]
        return (np.sqrt(summed) / self.width).astype('f')


def signature(history):
    floor = np.median(history[:HISTORY], axis=0)
    energy = history[HISTORY:]
    # Require an audible rise above recent background. Preserve the frequency
    # balance: equalizing each band independently would overemphasize silence.
    excess = np.maximum(energy - floor, 0)
    loudness = np.linalg.norm(excess, axis=1).max()
    if loudness < max(.00006, .30 * np.linalg.norm(floor)):
        return None
    # Compress dynamic range, then average adjacent time frames to tolerate jitter.
    grid = np.sqrt(excess / loudness).reshape(SIGNAL // 2, 2, BANDS).mean(axis=1)
    grid -= grid.mean()   # reduce similarity between unrelated broadband noises
    norm = np.linalg.norm(grid)
    if norm < 1e-6:
        return None
    return (grid / norm).ravel()


class SplashDetector:
    def __init__(self, templates, threshold, rate):
        self.templates = np.asarray(templates, dtype='f')
        if (self.templates.ndim != 2 or self.templates.shape[1] != BANDS * SIGNAL // 2
                or not len(self.templates) or not np.isfinite(self.templates).all()):
            raise ValueError('Invalid splash templates')
        self.threshold = float(threshold)
        if not 0 < self.threshold <= 1:
            raise ValueError('Invalid score threshold')
        self.features = Features(rate)
        self.history = deque(maxlen=SIGNAL + HISTORY)

    @classmethod
    def load(cls, path, rate):
        with np.load(path, allow_pickle=False) as model:
            if int(model['version']) != 1:
                raise ValueError('Unknown splash model version')
            return cls(model['templates'], model['threshold'], rate)

    def feed(self, mono):
        score = 0.
        self.match_loudness = 0.
        for frame in self.features.push(mono):
            self.history.append(frame)
            if len(self.history) == self.history.maxlen:
                history = np.asarray(self.history)
                vector = signature(history)
                if vector is not None:
                    candidate = float(np.max(self.templates @ vector))
                    if candidate > score:
                        score = candidate
                        floor = np.median(history[:HISTORY], axis=0)
                        self.match_loudness = float(np.linalg.norm(
                            np.maximum(history[HISTORY:] - floor, 0), axis=1).max())
        return score


@dataclass
class Peak:
    time: float
    strength: float
    vector: np.ndarray


def candidates(path, start, stop, limit):
    rate, mono = read_wav(path)
    extractor = Features(rate)
    if len(mono) < (HISTORY + SIGNAL + 1) * extractor.hop:
        return []
    # Bound FFT scratch memory on longer recordings.
    frames = np.concatenate([extractor.push(mono[i:i + rate]) for i in range(0, len(mono), rate)])
    energy = np.linalg.norm(frames, axis=1)
    # Peak-pick an onset using short-term growth in spectral energy.
    choices = []
    first = max(HISTORY, int(start / extractor.step))
    last = min(len(frames) - SIGNAL, int(stop / extractor.step))
    if last <= first:
        return []
    for i in range(first, last):
        baseline = np.median(energy[i-HISTORY:i-1])
        rise = np.mean(energy[i:i+3]) - baseline
        if rise > .00004:
            choices.append((rise / np.sqrt(baseline + .00015), i))
    peaks = []
    for strength, i in sorted(choices, reverse=True):
        # Move from energy maximum toward its initial attack.
        onset = i
        cutoff = np.median(energy[i-HISTORY:i-1]) + .22 * max(0, energy[i] - np.median(energy[i-HISTORY:i-1]))
        while onset > max(first, i-6) and energy[onset-1] > cutoff:
            onset -= 1
        time = onset * extractor.step
        if any(abs(time - p.time) < .30 for p in peaks):
            continue
        vec = signature(frames[onset-HISTORY:onset+SIGNAL])
        if vec is not None:
            peaks.append(Peak(time, strength, vec))
            if len(peaks) == limit:
                break
    return peaks


def reference_templates(paths):
    templates = []
    for path in paths:
        rate, samples = read_wav(path)
        if not len(samples):
            raise ValueError(f'{path} is empty')
        # Match the 16 kHz stream format used by the game capture helper.
        pcm = np.interp(np.arange(0, len(samples), rate / 16000), np.arange(len(samples)), samples)
        features = Features(16000).push(np.r_[np.zeros(3200), pcm])
        energy = np.linalg.norm(features, axis=1)
        if max(energy) < .00006:
            raise ValueError(f'{path} is silent')
        onset = int(np.where(energy > .12 * energy.max())[0][0])
        saved = len(templates)
        # A clean effect begins gently. If background masks the first attack,
        # allow its next few distinctive sounds to confirm the same splash.
        for delay in [-2, 0, 4, 10, 18, 30]:
            index = onset + delay
            if HISTORY <= index <= len(features) - SIGNAL:
                vector = signature(features[index-HISTORY:index+SIGNAL])
                if vector is not None:
                    templates.append(vector)
        if len(templates) == saved:
            raise ValueError(f'No usable splash signature in {path}')
        print(f'{path}\t{max(0., (onset - 20) * .01):.3f} s')
    return np.stack(templates)


def recording_templates(args):
    if args.marked:
        examples = []
        for spec in args.marked:
            path, seconds = spec.rsplit('@', 1)
            mark = float(seconds)
            peaks = candidates(path, max(0, mark - .65), mark + .10, 1)
            if not peaks:
                raise ValueError(f'No transient near {spec}')
            examples.append((path, peaks[0]))
    else:
        if len(args.casts) < 3:
            raise ValueError('Use three or more independently recorded casts for inference')
        groups = [candidates(p, args.start, args.stop, 10) for p in args.casts]
        if any(not g for g in groups):
            missing = [p for p, g in zip(args.casts, groups) if not g]
            raise ValueError(f'No candidate in requested time range for {missing}')
        matrices = [np.stack([p.vector for p in g]) for g in groups]
        best = None
        for group_id, group in enumerate(groups):
            for peak in group:
                scores = [mat @ peak.vector for mat in matrices]
                others = [max(s) for j, s in enumerate(scores) if j != group_id]
                support = float(np.median(others))
                if best is None or support > best[0]:
                    best = (support, [int(np.argmax(s)) for s in scores], [float(max(s)) for s in scores])
        support, indices, scores = best
        if support < MIN_SCORE or sum(s >= MIN_SCORE for s in scores) < 3:
            raise ValueError(f'No consistent three-cast sound (best median similarity {support:.3f}); use marked examples')
        examples = [(p, g[i]) for p, g, i, s in zip(args.casts, groups, indices, scores) if s >= MIN_SCORE]
        print('Inferred recurring sound; listen at each printed time to confirm it is the splash.')
    for path, peak in examples:
        print(f'{path}\t{peak.time:.3f} s')
    return np.stack([p.vector for _, p in examples])


def train(args):
    templates = reference_templates(args.references) if args.references else recording_templates(args)
    if not 0 < args.threshold <= 1:
        raise ValueError('threshold must be > 0 and <= 1')
    path = Path(args.model)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix='.npz', delete=False) as dest:
            temporary = Path(dest.name)
            np.savez(dest, version=1, templates=templates, threshold=args.threshold)
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def scan(args):
    rate, samples = read_wav(args.wav)
    detector = SplashDetector.load(args.model, rate)
    block = detector.features.hop
    recent = -1.
    best = 0.
    for start in range(0, len(samples), block):
        score = detector.feed(samples[start:start+block])
        time = (start + block) / rate
        best = max(score, best)
        if score >= detector.threshold and time - recent >= .5:
            print(f'{time:.3f} s\t{score:.3f}\tloudness {detector.match_loudness:.6f}')
            recent = time
    print(f'peak score {best:.3f}, threshold {detector.threshold:.3f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='cmd', required=True)
    fit = subs.add_parser('train')
    fit.add_argument('model')
    sources = fit.add_mutually_exclusive_group(required=True)
    sources.add_argument('--marked', nargs='+', metavar='FILE@SEC')
    sources.add_argument('--casts', nargs='+', metavar='FILE')
    sources.add_argument('--references', nargs='+', metavar='FILE', help='isolated splash effects, one per WAV')
    fit.add_argument('--start', type=float, default=4.)
    fit.add_argument('--stop', type=float, default=29.)
    fit.add_argument('--threshold', type=float, default=.85)
    peek = subs.add_parser('inspect')
    peek.add_argument('wav')
    peek.add_argument('--start', type=float, default=0.)
    peek.add_argument('--stop', type=float, default=float('inf'))
    check = subs.add_parser('scan')
    check.add_argument('model')
    check.add_argument('wav')
    args = parser.parse_args()
    if args.cmd == 'train':
        train(args)
    elif args.cmd == 'scan':
        scan(args)
    else:
        for p in candidates(args.wav, args.start, min(args.stop, 86400.), 12):
            print(f'{p.time:.3f} s\t{p.strength:.4f}')


if __name__ == '__main__':
    main()
