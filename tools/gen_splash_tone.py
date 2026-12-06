"""Generate the TEKA EYE INIT SEQUENCE sound assets (pure stdlib).

Synthesizes three small WAV files into ``assets/``:

* ``splash_tone.wav``     ~9 s dark ambient hum with a slow rise sweep.
                          Loops for the whole splash when sound is on.
* ``splash_confirm.wav``  ~0.9 s two-note gold chime played when the
                          initialization completes.
* ``splash_blip.wav``     ~0.09 s soft terminal tick played (quietly)
                          when an init step finishes.

Run from the repository root:

    python tools/gen_splash_tone.py

No third-party dependencies. Sample rate is kept low (22050 Hz) to
keep the files small for the USB distribution layout.
"""
from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 22050
ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"


def _clamp(v: float) -> int:
    """Clamp a float sample to the signed 16-bit range."""
    return max(-32767, min(32767, int(v * 32767.0)))


def _write_wav(path: Path, samples: list[float]) -> None:
    """Write mono 16-bit PCM samples to a WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = b"".join(
            struct.pack("<h", _clamp(s)) for s in samples
        )
        wf.writeframes(frames)
    print(f"wrote {path.name}  ({len(samples) / SAMPLE_RATE:.2f}s)")


def _fade_edges(samples: list[float], fade_s: float) -> None:
    """Apply equal-power-ish linear fade in/out to avoid loop clicks."""
    n = int(fade_s * SAMPLE_RATE)
    for i in range(min(n, len(samples))):
        samples[i] *= i / max(1, n)
        samples[-1 - i] *= i / max(1, n)


def gen_ambient() -> list[float]:
    """Dark layered hum: 55/110/165 Hz sines, slow tremolo, shimmer."""
    duration = 9.0
    total = int(duration * SAMPLE_RATE)
    rnd = random.Random(20240419)
    out: list[float] = []
    lp = 0.0  # one-pole low-pass state for the shimmer noise
    for i in range(total):
        t = i / SAMPLE_RATE
        # slow amplitude LFO keeps the loop from feeling static
        lfo = 0.72 + 0.28 * math.sin(2 * math.pi * 0.11 * t)
        # opening rise sweep over the first 1.6 s
        rise = min(1.0, t / 1.6)
        base = (
            0.50 * math.sin(2 * math.pi * 55.0 * t)
            + 0.26 * math.sin(2 * math.pi * 110.0 * t + 0.7)
            + 0.12 * math.sin(2 * math.pi * 164.8 * t + 1.3)
        )
        sweep = 0.10 * rise * math.sin(
            2 * math.pi * (120.0 + 130.0 * rise) * t
        )
        # faint airy shimmer (low-passed noise, -26 dB)
        noise = rnd.uniform(-1.0, 1.0)
        lp += 0.06 * (noise - lp)
        shimmer = 0.05 * lp * (0.5 + 0.5 * math.sin(2 * math.pi * 0.23 * t))
        out.append((base + sweep + shimmer) * lfo * 0.62)
    _fade_edges(out, 0.35)
    return out


def gen_confirm() -> list[float]:
    """Two-note chime (E5 then B5) with shimmering detune and decay."""
    total = int(0.9 * SAMPLE_RATE)
    out: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        s = 0.0
        # first note at t=0, second at t=0.18
        for start, freq, amp in ((0.0, 659.25, 0.55), (0.18, 987.77, 0.45)):
            lt = t - start
            if lt < 0:
                continue
            env = math.exp(-3.1 * lt) * min(1.0, lt / 0.012)
            detune = 1.003
            s += amp * env * (
                math.sin(2 * math.pi * freq * lt)
                + 0.35 * math.sin(2 * math.pi * freq * detune * lt)
                + 0.18 * math.sin(2 * math.pi * freq * 2.0 * lt)
            )
        out.append(s * 0.55)
    _fade_edges(out, 0.02)
    return out


def gen_blip() -> list[float]:
    """Short soft terminal tick: fast-decaying 1320 Hz sine."""
    total = int(0.09 * SAMPLE_RATE)
    out: list[float] = []
    for i in range(total):
        t = i / SAMPLE_RATE
        env = math.exp(-26.0 * t) * min(1.0, t / 0.004)
        s = env * (
            math.sin(2 * math.pi * 1320.0 * t)
            + 0.3 * math.sin(2 * math.pi * 2640.0 * t)
        )
        out.append(s * 0.6)
    _fade_edges(out, 0.005)
    return out


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    _write_wav(ASSETS_DIR / "splash_tone.wav", gen_ambient())
    _write_wav(ASSETS_DIR / "splash_confirm.wav", gen_confirm())
    _write_wav(ASSETS_DIR / "splash_blip.wav", gen_blip())


if __name__ == "__main__":
    main()
