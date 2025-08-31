#!/usr/bin/env python3
import subprocess
from pathlib import Path
import math

INPUT_DIR = Path("input_audio")
OUTPUT_DIR = INPUT_DIR / "compressed"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Aim to stay under 25MB. We'll target ~22MB to be safe.
TARGET_SIZE_MB = 22.0
FALLBACK_BITRATE = 64_000  # 64 kbps for speech
MIN_BITRATE = 48_000       # don't go below 48 kbps
MAX_BITRATE = 128_000      # cap at 128 kbps

def probe_duration_seconds(path: Path) -> float | None:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1",
            str(path)
        ]).decode().strip()
        return float(out)
    except Exception:
        return None

def compute_target_bitrate(duration_sec: float, target_size_mb: float) -> int:
    """
    Rough CBR target to keep container under target size.
    bitrate (bits/s) ≈ (target_size_bytes * 8) / duration
    Then clamp to [MIN_BITRATE, MAX_BITRATE].
    """
    if duration_sec <= 0:
        return FALLBACK_BITRATE
    target_bits = target_size_mb * 1024 * 1024 * 8
    bps = target_bits / duration_sec
    bps = int(bps)
    return max(MIN_BITRATE, min(MAX_BITRATE, bps))

def compress_file(src: Path) -> bool:
    dur = probe_duration_seconds(src)
    if dur is None:
        print(f"⚠️  Skipping (unreadable / invalid): {src.name}")
        return False

    # Pick a bitrate; for very short clips, clamp to sensible range
    bitrate = compute_target_bitrate(dur, TARGET_SIZE_MB)

    dst = OUTPUT_DIR / f"{src.stem}_compressed.m4a"
    print(f"Compressing {src.name} -> {dst.name}  [~{bitrate//1000} kbps]")

    cmd = [
        "ffmpeg", "-y",
        "-i", str(src),
        "-vn",                 # no video streams
        "-acodec", "aac",
        "-b:a", str(bitrate),  # e.g., '64000'
        "-movflags", "+faststart",
        str(dst),
    ]
    try:
        # capture stderr for nicer error messages if it fails
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        return True
    except subprocess.CalledProcessError:
        print(f"❌ ffmpeg failed on: {src.name}")
        return False

def main():
    files = sorted(INPUT_DIR.glob("*.m4a"))
    if not files:
        print("No .m4a files found in input_audio/")
        return

    ok = 0
    fail = 0
    for f in files:
        if compress_file(f):
            ok += 1
        else:
            fail += 1

    print(f"✅ Done. Compressed: {ok}, Skipped/Failed: {fail}.")
    print(f"Output dir: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()