"""Audio helpers and the voice table.

Copied from retro_comic/render.py and retro_comic/cast.py (retro_comic_pipeline repo, 2026-12-09)
so this repo stands alone.
"""
import wave

import numpy as np

FPS = 24
SR = 16000

# Polly voices that speak hi-IN: Arjun is the only male voice; Kajal, Kiara are female.
# Pitch factor > 1 is higher (and slightly faster), < 1 is deeper.
VOICE_TABLE = {
    ("male", "child"): ["Arjun", "generative", 1.22],
    ("male", "young"): ["Arjun", "generative", 1.10],
    ("male", "adult"): ["Arjun", "generative", 1.00],
    ("male", "old"): ["Arjun", "generative", 0.86],
    ("female", "child"): ["Kiara", "generative", 1.14],
    ("female", "young"): ["Kiara", "generative", 1.04],
    ("female", "adult"): ["Kajal", "generative", 1.00],
    ("female", "old"): ["Kajal", "generative", 0.92],
}
PITCH_STEPS = [1.0, 1.08, 0.93, 1.15, 0.87, 1.22]  # multiplied with the bucket's base pitch


def read_wav(p):
    with wave.open(str(p)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def pitch(x, f):
    """Resample to change pitch (and length) by factor f. Small factors sound natural enough."""
    if abs(f - 1) < 1e-3:
        return x
    n = int(len(x) / f)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def _t(d):
    return np.arange(int(d * SR)) / SR


BHUPALI = [0, 2, 4, 7, 9]  # S R G P D, semitones above Sa


def _pluck(freq, dur, amp):
    t = _t(dur)
    x = sum((1 / k) * np.sin(2 * np.pi * k * freq * t) * np.exp(-t * (2.5 + 1.8 * k)) for k in range(1, 6))
    attack = np.minimum(1, t / 0.004)
    return (amp * x * attack).astype(np.float32)


def music(total, speech_mask):
    """Tanpura-like drone plus a slow Bhupali melody, ducked under speech."""
    n = int(total * SR)
    out = np.zeros(n + SR * 3, np.float32)
    sa = 130.81  # C3
    # tanpura-like drone: Pa, Sa', Sa', Sa plucked in a 2.4 s cycle
    cycle = [sa * 1.5, sa * 2, sa * 2, sa]
    t, k = 0.0, 0
    while t < total:
        p = _pluck(cycle[k % 4], 2.4, 0.22)
        i = int(t * SR)
        out[i:i + len(p)] += p[: len(out) - i]
        t += 0.6
        k += 1
    # melody: slow random walk on the Bhupali scale, two octaves up, with rests
    rng = np.random.default_rng(7)
    deg, t = 0, 1.2
    while t < total - 1:
        if rng.random() < 0.72:
            deg = int(np.clip(deg + rng.choice([-2, -1, -1, 1, 1, 2]), -3, 7))
            octave, step = divmod(deg, 5)
            f = sa * 2 * 2 ** ((BHUPALI[step] + 12 * octave) / 12)
            p = _pluck(f, 1.2, 0.13)
            i = int(t * SR)
            out[i:i + len(p)] += p[: len(out) - i]
        t += rng.choice([0.5, 0.5, 1.0])
    out = out[:n]
    out /= np.abs(out).max() + 1e-6
    # duck under speech (smoothed mask), fade in and out
    k = int(0.25 * SR)
    duck = np.convolve(speech_mask[:n], np.ones(k) / k, "same")
    gain = 0.10 * (1 - 0.7 * np.clip(duck * 3, 0, 1))
    fade = np.minimum(1, np.minimum(np.arange(n) / (2 * SR), (n - np.arange(n)) / (2 * SR)))
    return (out * gain * fade).astype(np.float32)
