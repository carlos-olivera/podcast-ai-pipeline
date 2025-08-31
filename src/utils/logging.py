"""
Secure logging utilities for the AI Podcast RAG Pipeline.

This module provides centralized logging configuration with security considerations,
ensuring sensitive data is not logged and providing appropriate log levels.
"""

import logging
import logging.handlers
import sys
import re
from pathlib import Path
from typing import Optional, Dict, Any


class SensitiveDataFilter(logging.Filter):
    """Filter to remove sensitive data from log messages."""
    
    # Patterns for sensitive data
    SENSITIVE_PATTERNS = [
        (re.compile(r'sk-[a-zA-Z0-9]{48}'), 'sk-***REDACTED***'),  # OpenAI API keys
        (re.compile(r'Bearer [a-zA-Z0-9_\-\.]+'), 'Bearer ***REDACTED***'),  # Bearer tokens
        (re.compile(r'"api_key":\s*"[^"]*"'), '"api_key": "***REDACTED***"'),  # JSON API keys
        (re.compile(r'password["\']?\s*[:=]\s*["\']?[^"\'\s]+'), 'password=***REDACTED***'),  # Passwords
        (re.compile(r'token["\']?\s*[:=]\s*["\']?[^"\'\s]+'), 'token=***REDACTED***'),  # Tokens
    ]
    
    def filter(self, record: logging.LogRecord) -> bool:
        """
        Filter log record to remove sensitive data.
        
        Args:
            record: Log record to filter.
            
        Returns:
            bool: Always True (we modify the record but don't filter it out).
        """
        if hasattr(record, 'msg') and record.msg:
            message = str(record.msg)
            for pattern, replacement in self.SENSITIVE_PATTERNS:
                message = pattern.sub(replacement, message)
            record.msg = message
        
        # Also filter args if present
        if hasattr(record, 'args') and record.args:
            filtered_args = []
            for arg in record.args:
                if isinstance(arg, str):
                    for pattern, replacement in self.SENSITIVE_PATTERNS:
                        arg = pattern.sub(replacement, arg)
                filtered_args.append(arg)
            record.args = tuple(filtered_args)
        
        return True


def setup_logging(
    log_level: str = "INFO",
    log_dir: Optional[Path] = None,
    console_output: bool = True,
    file_output: bool = True,
    max_file_size: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5
) -> logging.Logger:
    """
    Set up secure logging configuration.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_dir: Directory for log files. If None, uses 'logs' directory.
        console_output: Whether to output logs to console.
        file_output: Whether to output logs to file.
        max_file_size: Maximum size of log file before rotation.
        backup_count: Number of backup log files to keep.
        
    Returns:
        logging.Logger: Configured root logger.
    """
    # Convert log level string to logging constant
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    
    # Create log directory if needed
    if log_dir is None:
        log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Clear any existing handlers
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Set root logger level
    root_logger.setLevel(numeric_level)
    
    # Create sensitive data filter
    sensitive_filter = SensitiveDataFilter()
    
    # Console handler
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_formatter = logging.Formatter(
            '[%(asctime)s] %(levelname)s: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        console_handler.addFilter(sensitive_filter)
        root_logger.addHandler(console_handler)
    
    # File handler with rotation
    if file_output:
        log_file = log_dir / "pipeline.log"
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=max_file_size,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)  # Always capture DEBUG in files
        file_formatter = logging.Formatter(
            '[%(asctime)s] %(levelname)s %(name)s %(filename)s:%(lineno)d :: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        file_handler.addFilter(sensitive_filter)
        root_logger.addHandler(file_handler)
    
    # Create component-specific loggers
    _setup_component_loggers(log_dir, sensitive_filter)
    
    return root_logger


def _setup_component_loggers(log_dir: Path, sensitive_filter: SensitiveDataFilter) -> None:
    """Set up component-specific log files."""
    components = {
        'transcribe': 'transcription.log',
        'vectorizer': 'vectorization.log',
        'chunker': 'chunking.log',
        'extractor': 'extraction.log',
        'compress': 'compression.log'
    }
    
    for component, filename in components.items():
        logger = logging.getLogger(component)
        
        # Create rotating file handler for this component
        handler = logging.handlers.RotatingFileHandler(
            log_dir / filename,
            maxBytes=5 * 1024 * 1024,  # 5MB per component
            backupCount=3,
            encoding='utf-8'
        )
        handler.setLevel(logging.DEBUG)
        
        formatter = logging.Formatter(
            '[%(asctime)s] %(levelname)s %(funcName)s:%(lineno)d :: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        handler.addFilter(sensitive_filter)
        
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger with the specified name.
    
    Args:
        name: Logger name (typically __name__ of the calling module).
        
    Returns:
        logging.Logger: Configured logger instance.
    """
    return logging.getLogger(name)


def log_config_summary(config: Dict[str, Any], logger: Optional[logging.Logger] = None) -> None:
    """
    Log a summary of configuration (with sensitive data redacted).
    
    Args:
        config: Configuration dictionary to log.
        logger: Logger to use. If None, uses root logger.
    """
    if logger is None:
        logger = logging.getLogger()
    
    logger.info("Configuration Summary:")
    
    # Safe keys that can be logged
    safe_keys = {
        'openai_model', 'chroma_host', 'chroma_port', 'collection_name',
        'chunk_size', 'chunk_overlap', 'log_level', 'debug_mode',
        'input_dir', 'output_dir', 'temp_dir'
    }
    
    for key, value in config.items():
        if key.lower() in safe_keys:
            logger.info(f"  {key}: {value}")
        elif 'key' in key.lower() or 'token' in key.lower() or 'password' in key.lower():
            logger.info(f"  {key}: ***REDACTED***")
        else:
            # For other keys, show type but not value to be safe
            logger.info(f"  {key}: <{type(value).__name__}>")


def log_system_info(logger: Optional[logging.Logger] = None) -> None:
    """
    Log system information for debugging.
    
    Args:
        logger: Logger to use. If None, uses root logger.
    """
    if logger is None:
        logger = logging.getLogger()
    
    import platform
    import sys
    
    logger.info("System Information:")
    logger.info(f"  Platform: {platform.platform()}")
    logger.info(f"  Python: {sys.version}")
    logger.info(f"  Working Directory: {Path.cwd()}")


class LogContext:
    """Context manager for temporary log level changes."""
    
    def __init__(self, logger: logging.Logger, level: str):
        """
        Initialize log context.
        
        Args:
            logger: Logger to modify.
            level: Temporary log level.
        """
        self.logger = logger
        self.new_level = getattr(logging, level.upper())
        self.old_level = logger.level
    
    def __enter__(self):
        """Enter context and set new log level."""
        self.logger.setLevel(self.new_level)
        return self.logger
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit context and restore original log level."""
        self.logger.setLevel(self.old_level)


# Example usage and testing
if __name__ == "__main__":
    # Test logging setup
    logger = setup_logging("DEBUG")
    
    # Test sensitive data filtering
    logger.info("Testing sensitive data filtering...")
    logger.info("API Key: sk-1234567890abcdef1234567890abcdef12345678901234567890")
    logger.info("Bearer token: Bearer abc123def456")
    logger.info('JSON with key: {"api_key": "secret123", "data": "safe"}')
    
    # Test component loggers
    transcribe_logger = get_logger("transcribe")
    transcribe_logger.info("This goes to transcription.log")
    
    vectorizer_logger = get_logger("vectorizer")
    vectorizer_logger.debug("This goes to vectorization.log")
    
    print("✓ Logging test completed. Check logs directory for output files.")