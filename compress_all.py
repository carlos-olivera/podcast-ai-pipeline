#!/usr/bin/env python3
import subprocess
import sys
import logging
from pathlib import Path
import math

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

from utils.config import load_config, ConfigurationError
from utils.logging import setup_logging
from utils.validation import InputValidator, validate_file_list

def initialize_logging_and_config():
    """Initialize logging and load configuration."""
    try:
        # Load configuration
        config = load_config()
        
        # Setup logging
        setup_logging(
            log_level=config.log_level,
            log_dir=config.directories.logs,
            console_output=True,
            file_output=True
        )
        
        logger = logging.getLogger(__name__)
        logger.info("Compressor initialized with secure configuration")
        
        return config, logger
        
    except ConfigurationError as e:
        print(f"❌ Configuration Error: {e.message}")
        if e.suggestions:
            print("Suggestions:")
            for suggestion in e.suggestions:
                print(f"  - {suggestion}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Failed to initialize: {e}")
        sys.exit(1)

# Initialize configuration and logging
config, logger = initialize_logging_and_config()

INPUT_DIR = config.directories.input_audio
OUTPUT_DIR = INPUT_DIR / "compressed"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Use configuration values
TARGET_SIZE_MB = config.processing.target_size_mb
FALLBACK_BITRATE = config.processing.fallback_bitrate
MIN_BITRATE = config.processing.min_bitrate
MAX_BITRATE = config.processing.max_bitrate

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
    # Validate input file
    validator = InputValidator(
        max_file_size_mb=config.security.max_file_size_mb,
        allowed_extensions=config.security.allowed_audio_extensions,
        enable_validation=config.security.enable_input_validation
    )
    
    is_valid, error = validator.validate_audio_file(src)
    if not is_valid:
        logger.warning(f"Skipping invalid file {src.name}: {error}")
        return False
    
    dur = probe_duration_seconds(src)
    if dur is None:
        logger.warning(f"⚠️  Skipping (unreadable / invalid): {src.name}")
        return False

    # Pick a bitrate; for very short clips, clamp to sensible range
    bitrate = compute_target_bitrate(dur, TARGET_SIZE_MB)

    # Sanitize output filename
    safe_stem = validator.sanitize_filename(src.stem)
    dst = OUTPUT_DIR / f"{safe_stem}_compressed.m4a"
    logger.info(f"Compressing {src.name} -> {dst.name}  [~{bitrate//1000} kbps]")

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
        logger.info(f"✓ Successfully compressed: {src.name}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"❌ ffmpeg failed on: {src.name} - {e}")
        return False

def main():
    logger.info("--- Iniciando compresión de archivos de audio ---")
    
    # Find audio files with validation
    validator = InputValidator(
        max_file_size_mb=config.security.max_file_size_mb,
        allowed_extensions=config.security.allowed_audio_extensions,
        enable_validation=config.security.enable_input_validation
    )
    
    # Get all audio files
    all_files = []
    for ext in config.security.allowed_audio_extensions:
        all_files.extend(INPUT_DIR.glob(f"*{ext}"))
    
    if not all_files:
        logger.warning(f"No audio files found in {INPUT_DIR}")
        return

    # Validate files
    valid_files, errors = validate_file_list(all_files, validator)
    
    if errors:
        logger.warning("Some files failed validation:")
        for error in errors:
            logger.warning(f"  {error}")
    
    if not valid_files:
        logger.error("No valid files to process")
        return

    logger.info(f"Processing {len(valid_files)} valid audio files")

    ok = 0
    fail = 0
    for f in sorted(valid_files):
        if compress_file(f):
            ok += 1
        else:
            fail += 1

    logger.info(f"✅ Done. Compressed: {ok}, Skipped/Failed: {fail}.")
    logger.info(f"Output dir: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()