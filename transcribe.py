#!/usr/bin/env python3
"""
Production-ready folder transcriber for podcast .m4a files using OpenAI Whisper API.

Features:
- Scans input directory for .m4a
- Skips already-transcribed outputs (unless --overwrite)
- Solid logging (console INFO, file DEBUG) with rotating logs
- Resilient retries with exponential backoff
- Progress bar via tqdm
- Pre-flight cost estimation with mutagen
- Prompt & language controls for accuracy
- **Automatically splits files >25 MB into chunks with small overlaps and transcribes them**
  - For response_format='text', chunks are concatenated into a single final transcript.
  - For other formats (srt/vtt/json/verbose_json), chunk outputs are written individually.

Usage examples:
  python transcribe.py --estimate-only
  python transcribe.py --language en --prompt-file prompt.txt
  python transcribe.py --format vtt --language en
  python transcribe.py --overwrite
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import shutil
import sys
import time
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterable, Optional

import openai  # for exceptions
from openai import OpenAI
from dotenv import load_dotenv
from mutagen import File as MutagenFile
from tqdm import tqdm
import subprocess

# -------------------- Constants --------------------

AUDIO_EXTS = {".m4a"}
BYTES_MB = 1024 * 1024
OPENAI_MAX_BYTES = 25 * BYTES_MB   # official 25 MB limit
SPLIT_TARGET_MB = 24               # we aim under this per chunk
SPLIT_OVERLAP_SEC = 2.0            # overlap between chunks to avoid sentence cut

# -------------------- Data classes --------------------

@dataclass
class Settings:
    input_dir: Path
    output_dir: Path
    logs_dir: Path
    temp_dir: Path
    model: str
    response_format: str
    language: Optional[str]
    prompt: Optional[str]
    prompt_file: Optional[Path]
    skip_existing: bool
    overwrite: bool
    recursive: bool
    glob_pattern: str
    max_retries: int
    backoff_start: float
    backoff_factor: float
    timeout: float
    price_per_minute: float
    estimate_only: bool

# -------------------- Logging --------------------

def setup_logging(logs_dir: Path, console_level=logging.INFO, file_level=logging.DEBUG) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "transcribe.log"

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(console_level)
    ch.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
    root.addHandler(ch)

    fh = RotatingFileHandler(log_file, maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    fh.setLevel(file_level)
    fh.setFormatter(logging.Formatter(
        "[%(asctime)s] %(levelname)s %(name)s %(filename)s:%(lineno)d :: %(message)s",
        "%Y-%m-%d %H:%M:%S",
    ))
    root.addHandler(fh)

# -------------------- Helpers & utilities --------------------

def ensure_dirs(*dirs: Path) -> None:
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

def find_audio_files(root: Path, pattern: str, recursive: bool) -> list[Path]:
    globber = root.rglob if recursive else root.glob
    files = [p for p in globber(pattern) if p.is_file() and p.suffix.lower() in AUDIO_EXTS]
    return sorted(files, key=lambda p: p.name.lower())

def extension_for_format(fmt: str) -> str:
    return {
        "text": ".txt",
        "srt": ".srt",
        "vtt": ".vtt",
        "json": ".json",
        "verbose_json": ".json",
    }.get(fmt, ".txt")

def output_filename_for_audio(audio_path: Path, response_format: str) -> str:
    """Return an output filename (no directory) for the final transcript of an audio file."""
    return f"{audio_path.stem}{extension_for_format(response_format)}"

def chunk_output_filename(audio_path: Path, chunk_idx: int, total: int, response_format: str) -> str:
    return f"{audio_path.stem}.part{chunk_idx:02d}-of-{total:02d}{extension_for_format(response_format)}"

def read_duration_seconds_with_mutagen(file: Path) -> Optional[float]:
    try:
        mf = MutagenFile(file)
        if mf is None or not getattr(mf, "info", None):
            return None
        return float(mf.info.length)
    except Exception:
        return None

def ffmpeg_available() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        subprocess.run(["ffprobe", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except Exception:
        return False

def ffprobe_duration_seconds(path: Path) -> Optional[float]:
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

def load_prompt_text(prompt: Optional[str], prompt_file: Optional[Path]) -> Optional[str]:
    if prompt_file:
        try:
            return prompt_file.read_text(encoding="utf-8").strip()
        except Exception as e:
            logging.warning(f"Could not read prompt file '{prompt_file}': {e}")
    if prompt:
        return prompt.strip()
    return None

def size_bytes(path: Path) -> int:
    try:
        return path.stat().st_size
    except Exception:
        return 0

# -------------------- Splitting logic --------------------

def compute_num_chunks(file_size_bytes: int, target_mb: int) -> int:
    parts = int(math.ceil(file_size_bytes / (target_mb * BYTES_MB)))
    return max(1, parts)

def split_audio_into_chunks(
    src: Path,
    work_dir: Path,
    target_mb: int = SPLIT_TARGET_MB,
    overlap_sec: float = SPLIT_OVERLAP_SEC
) -> list[Path]:
    """
    Split src into multiple .m4a chunks using ffmpeg stream copy.
    Returns list of chunk paths in work_dir. Overlap applied between adjacent chunks.
    """
    ensure_dirs(work_dir)
    dur = ffprobe_duration_seconds(src)
    if dur is None or dur <= 0:
        # Try mutagen as fallback
        dur = read_duration_seconds_with_mutagen(src)
    if dur is None or dur <= 0:
        raise RuntimeError(f"Unable to read duration for {src.name}; cannot split.")

    total_size = size_bytes(src)
    num_parts = compute_num_chunks(total_size, target_mb)
    if num_parts == 1:
        return [src]

    segment_len = dur / num_parts
    chunks: list[Path] = []

    logging.info(f"Splitting '{src.name}' into {num_parts} parts (~{segment_len:.2f}s each) with {overlap_sec:.1f}s overlap")

    for i in range(num_parts):
        # Start with a slight negative offset to create overlap with previous (except first)
        start = max(0.0, i * segment_len - (overlap_sec if i > 0 else 0.0))
        # Extend a bit to create trailing overlap (except last)
        end = dur if i == num_parts - 1 else min(dur, (i + 1) * segment_len + overlap_sec)
        length = max(0.1, end - start)

        out = work_dir / f"{src.stem}.chunk{i+1:02d}-of-{num_parts:02d}.m4a"
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{start:.3f}",
            "-i", str(src),
            "-t", f"{length:.3f}",
            "-c", "copy",
            "-movflags", "+faststart",
            str(out),
        ]
        # For some containers, copy around cut points can fail; if so, reencode just that chunk.
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError:
            logging.warning(f"Stream-copy split failed for chunk {i+1}; retrying with AAC reencode")
            cmd = [
                "ffmpeg", "-y",
                "-ss", f"{start:.3f}",
                "-i", str(src),
                "-t", f"{length:.3f}",
                "-vn", "-acodec", "aac", "-b:a", "96k",
                "-movflags", "+faststart",
                str(out),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

        chunks.append(out)

    return chunks

# -------------------- OpenAI transcription (with retries) --------------------

def transcribe_file(
    client: OpenAI,
    audio_path: Path,
    out_path: Path,
    model: str,
    response_format: str,
    language: Optional[str],
    prompt: Optional[str],
    max_retries: int,
    backoff_start: float,
    backoff_factor: float,
    timeout: float,
) -> bool:
    """
    Returns True on success, False otherwise (error logged).
    """
    logger = logging.getLogger("transcribe")
    attempt = 0
    delay = backoff_start
    req_client = client.with_options(timeout=timeout)

    while True:
        attempt += 1
        try:
            logger.debug(f"Opening audio file: {audio_path}")
            with open(audio_path, "rb") as f:
                params = {
                    "model": model,
                    "file": f,
                    "response_format": response_format,
                }
                if language:
                    params["language"] = language
                if prompt:
                    params["prompt"] = prompt

                logger.debug(f"Calling Whisper API for '{audio_path.name}' (attempt {attempt})")
                result = req_client.audio.transcriptions.create(**params)

            # result may be a string (for text/srt/vtt) or an object (json/verbose_json)
            if isinstance(result, str):
                text = result
            else:
                if response_format in {"json", "verbose_json"}:
                    text = json.dumps(result.model_dump(), ensure_ascii=False, indent=2)
                else:
                    text = getattr(result, "text", "")

            out_path.write_text(text, encoding="utf-8")
            logger.info(f"✓ Transcribed: {audio_path.name} -> {out_path.name}")
            return True

        except openai.RateLimitError as e:
            logging.warning(f"Rate limited '{audio_path.name}' (attempt {attempt}/{max_retries}): {e}")
            if attempt >= max_retries:
                logging.error(f"Giving up (rate limit): '{audio_path.name}'")
                return False
            time.sleep(delay); delay *= backoff_factor

        except openai.APIConnectionError as e:
            logging.warning(f"Connection issue '{audio_path.name}' (attempt {attempt}/{max_retries}): {e}")
            if attempt >= max_retries:
                logging.error(f"Giving up (connection): '{audio_path.name}'")
                return False
            time.sleep(delay); delay *= backoff_factor

        except openai.APITimeoutError as e:
            logging.warning(f"Timeout '{audio_path.name}' (attempt {attempt}/{max_retries}): {e}")
            if attempt >= max_retries:
                logging.error(f"Giving up (timeout): '{audio_path.name}'")
                return False
            time.sleep(delay); delay *= backoff_factor

        except openai.APIStatusError as e:
            # non-200 status; 4xx are usually permanent
            logging.error(f"API status error for '{audio_path.name}': {e.status_code} {e}")
            return False

        except Exception as e:
            logging.exception(f"Unexpected error for '{audio_path.name}': {e}")
            return False

# -------------------- Cost estimation --------------------

def estimate_cost(files: list[Path], price_per_minute: float) -> tuple[float, int]:
    total_seconds = 0.0
    for f in files:
        dur = read_duration_seconds_with_mutagen(f)
        if dur is not None:
            total_seconds += dur
        else:
            # try ffprobe as fallback
            dd = ffprobe_duration_seconds(f)
            if dd is not None:
                total_seconds += dd
            else:
                logging.info(f"  Duration unknown: {f.name}")

    minutes = total_seconds / 60.0 if total_seconds > 0 else 0.0
    estimated_cost = minutes * price_per_minute
    logging.info(f"Estimated total duration: {total_seconds:.2f} sec (~{minutes:.2f} min)")
    logging.info(f"Est. cost @ ${price_per_minute:.3f}/min: ${estimated_cost:.2f}")
    return estimated_cost, int(round(total_seconds))

# -------------------- Main processing --------------------

def process_single_audio(
    client: OpenAI,
    audio: Path,
    settings: Settings,
    prompt_text: Optional[str],
) -> bool:
    """
    Transcribe a single audio file, with automatic split if >25 MB.
    Returns True if the final (or per-chunk) outputs were successfully written.
    """
    # Final output path (for non-split or stitched)
    final_out_name = output_filename_for_audio(audio, settings.response_format)
    final_out_path = settings.output_dir / final_out_name

    # Idempotency: skip if exists and not overwriting
    if settings.overwrite is False and settings.skip_existing and final_out_path.exists() and final_out_path.stat().st_size > 0:
        logging.info(f"↷ Skipping (already exists): {audio.name}")
        return True

    # Check file integrity & size
    file_size = size_bytes(audio)
    needs_split = file_size > OPENAI_MAX_BYTES

    # If the file is small enough, try normal transcription first
    if not needs_split:
        # Optionally skip existing if exact output exists
        ok = transcribe_file(
            client=client,
            audio_path=audio,
            out_path=final_out_path,
            model=settings.model,
            response_format=settings.response_format,
            language=settings.language,
            prompt=prompt_text,
            max_retries=settings.max_retries,
            backoff_start=settings.backoff_start,
            backoff_factor=settings.backoff_factor,
            timeout=settings.timeout,
        )
        return ok

    # --- Split path ---
    if not ffmpeg_available():
        logging.error(f"'{audio.name}' exceeds 25 MB and ffmpeg isn't available. Install ffmpeg to auto-split, or compress manually.")
        return False

    logging.info(f"{audio.name} is {file_size / BYTES_MB:.2f} MB (>25 MB). Splitting before transcription...")
    chunk_dir = settings.temp_dir / f"{audio.stem}_chunks"
    try:
        chunks = split_audio_into_chunks(audio, chunk_dir, target_mb=SPLIT_TARGET_MB, overlap_sec=SPLIT_OVERLAP_SEC)
    except Exception as e:
        logging.exception(f"Failed to split '{audio.name}': {e}")
        return False

    if len(chunks) == 1:
        # unexpected but handle gracefully
        return transcribe_file(
            client=client,
            audio_path=chunks[0],
            out_path=final_out_path,
            model=settings.model,
            response_format=settings.response_format,
            language=settings.language,
            prompt=prompt_text,
            max_retries=settings.max_retries,
            backoff_start=settings.backoff_start,
            backoff_factor=settings.backoff_factor,
            timeout=settings.timeout,
        )

    # Transcribe each chunk
    per_chunk_outputs: list[Path] = []
    success = True
    for idx, ch in enumerate(chunks, start=1):
        out_name = chunk_output_filename(audio, idx, len(chunks), settings.response_format)
        out_path = settings.output_dir / out_name
        ok = transcribe_file(
            client=client,
            audio_path=ch,
            out_path=out_path,
            model=settings.model,
            response_format=settings.response_format,
            language=settings.language,
            prompt=prompt_text,
            max_retries=settings.max_retries,
            backoff_start=settings.backoff_start,
            backoff_factor=settings.backoff_factor,
            timeout=settings.timeout,
        )
        if ok:
            per_chunk_outputs.append(out_path)
        else:
            success = False
            logging.error(f"Chunk {idx}/{len(chunks)} failed for '{audio.name}'")
            # keep going to attempt remaining chunks

    if not success:
        logging.error(f"At least one chunk failed for '{audio.name}'. See logs above.")
        return False

    # Stitch only for text format (clean, readable transcript)
    if settings.response_format == "text":
        try:
            with open(final_out_path, "w", encoding="utf-8") as w:
                for i, p in enumerate(per_chunk_outputs, start=1):
                    txt = p.read_text(encoding="utf-8")
                    # Write a soft boundary marker between chunks
                    if i > 1:
                        w.write("\n\n--- [chunk boundary] ---\n\n")
                    w.write(txt.strip() + "\n")
            logging.info(f"✓ Stitched {len(per_chunk_outputs)} chunks into {final_out_path.name}")
            # Optional: cleanup per-chunk text files after stitching
            # for p in per_chunk_outputs:
            #     p.unlink(missing_ok=True)
        except Exception as e:
            logging.exception(f"Failed to stitch chunks for '{audio.name}': {e}")
            return False
    else:
        logging.info(
            f"Note: response_format='{settings.response_format}' → wrote per-chunk outputs. "
            f"Stitching is only implemented for 'text'."
        )

    return True

# -------------------- CLI / main --------------------

def parse_args() -> Settings:
    p = argparse.ArgumentParser(
        description="Transcribe a directory of .m4a podcast files with OpenAI Whisper API. "
                    "Automatically splits files >25 MB."
    )
    p.add_argument("--input", dest="input_dir", default="input_audio", type=Path)
    p.add_argument("--output", dest="output_dir", default="output_text", type=Path)
    p.add_argument("--logs", dest="logs_dir", default="logs", type=Path)
    p.add_argument("--temp", dest="temp_dir", default=".tmp_chunks", type=Path)

    p.add_argument("--model", default="whisper-1")
    p.add_argument("--format", dest="response_format",
                   choices=["text", "srt", "vtt", "verbose_json", "json"],
                   default=os.getenv("DEFAULT_RESPONSE_FORMAT", "text"))
    p.add_argument("--language", default=os.getenv("DEFAULT_TRANSCRIPT_LANGUAGE", None))

    p.add_argument("--prompt", help="Inline priming prompt text.", default=None)
    p.add_argument("--prompt-file", type=Path, help="Path to a text file with the priming prompt.", default=None)

    p.add_argument("--skip-existing", action="store_true", default=True)
    p.add_argument("--no-skip-existing", dest="skip_existing", action="store_false")
    p.add_argument("--overwrite", action="store_true", default=False)

    p.add_argument("--recursive", action="store_true", default=False)
    p.add_argument("--glob", dest="glob_pattern", default="*.m4a")

    p.add_argument("--max-retries", type=int, default=5)
    p.add_argument("--backoff-start", type=float, default=1.0)
    p.add_argument("--backoff-factor", type=float, default=2.0)
    p.add_argument("--timeout", type=float, default=600.0)

    p.add_argument("--price-per-minute", type=float, default=0.006)
    p.add_argument("--estimate-only", action="store_true", default=False)

    args = p.parse_args()

    return Settings(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        logs_dir=args.logs_dir,
        temp_dir=args.temp_dir,
        model=args.model,
        response_format=args.response_format,
        language=(args.language if args.language else None),
        prompt=args.prompt,
        prompt_file=args.prompt_file,
        skip_existing=args.skip_existing,
        overwrite=args.overwrite,
        recursive=args.recursive,
        glob_pattern=args.glob_pattern,
        max_retries=args.max_retries,
        backoff_start=args.backoff_start,
        backoff_factor=args.backoff_factor,
        timeout=args.timeout,
        price_per_minute=args.price_per_minute,
        estimate_only=args.estimate_only,
    )

def main() -> int:
    load_dotenv()
    settings = parse_args()
    setup_logging(settings.logs_dir)

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logging.error("OPENAI_API_KEY is not set. Put it in your environment or .env file.")
        return 2

    client = OpenAI()  # uses env OPENAI_API_KEY

    ensure_dirs(settings.input_dir, settings.output_dir, settings.logs_dir, settings.temp_dir)

    audio_files = find_audio_files(settings.input_dir, settings.glob_pattern, settings.recursive)
    if not audio_files:
        logging.warning(f"No audio files found in '{settings.input_dir}' matching '{settings.glob_pattern}'.")
        return 0

    # Estimate run cost before transcription
    estimate_cost(audio_files, settings.price_per_minute)
    if settings.estimate_only:
        logging.info("--estimate-only set; exiting before transcription.")
        return 0

    prompt_text = load_prompt_text(settings.prompt, settings.prompt_file)
    if prompt_text:
        logging.info("Using priming prompt (keep concise; Whisper supports a short biasing prompt).")

    processed = 0
    skipped = 0
    failed = 0

    with tqdm(total=len(audio_files), desc="Transcribing", unit="file") as bar:
        for audio in audio_files:
            # If final output exists and skip_existing, skip early
            final_out = settings.output_dir / output_filename_for_audio(audio, settings.response_format)
            if (not settings.overwrite) and settings.skip_existing and final_out.exists() and final_out.stat().st_size > 0:
                logging.info(f"↷ Skipping (already exists): {audio.name}")
                skipped += 1
                bar.update(1)
                continue

            ok = process_single_audio(client, audio, settings, prompt_text)

            if ok:
                processed += 1
            else:
                failed += 1
            bar.update(1)

    logging.info(f"Done. Processed={processed}, Skipped={skipped}, Failed={failed}.")
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    sys.exit(main())