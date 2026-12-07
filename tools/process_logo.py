"""Convert the TEKA EYE logo JPG into an alpha-channel PNG.

The bundled logo is a JPEG with a near-black (but not pure black)
background; composited on the splash's pure black canvas it shows as a
visible dark box. This tool converts near-black pixels to transparency
with a smooth luminance ramp so the gold eye floats on the splash.

Run from the repository root:

    python tools/process_logo.py [--src assets/teka_eye_logo.jpg]
                                 [--dst assets/teka_eye_logo.png]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

LOW_THRESHOLD = 6    # luminance <= this becomes fully transparent
HIGH_THRESHOLD = 28  # luminance >= this stays fully opaque


def convert(src: Path, dst: Path) -> None:
    image = Image.open(src).convert("RGB")
    gray = image.convert("L")
    span = HIGH_THRESHOLD - LOW_THRESHOLD

    def ramp(v: int) -> int:
        if v <= LOW_THRESHOLD:
            return 0
        if v >= HIGH_THRESHOLD:
            return 255
        return int((v - LOW_THRESHOLD) * 255 / span)

    alpha = gray.point(ramp)
    rgba = image.convert("RGBA")
    rgba.putalpha(alpha)
    dst.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(dst, format="PNG", optimize=True)
    print(f"wrote {dst}  ({dst.stat().st_size / 1024:.0f} KiB)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Logo JPG -> alpha PNG")
    parser.add_argument("--src", default="assets/teka_eye_logo.jpg")
    parser.add_argument("--dst", default="assets/teka_eye_logo.png")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    convert(root / args.src, root / args.dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
