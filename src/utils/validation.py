"""
Input validation and sanitization utilities for the AI Podcast RAG Pipeline.

This module provides secure input validation, file format checking,
and path sanitization to prevent security issues.
"""

import os
import re
import logging
from pathlib import Path
from typing import List, Optional, Tuple, Union
import mimetypes


class ValidationError(Exception):
    """Raised when input validation fails."""
    
    def __init__(self, message: str, suggestions: List[str] = None):
        self.message = message
        self.suggestions = suggestions or []
        super().__init__(self.message)


class InputValidator:
    """Handles input validation and sanitization."""
    
    def __init__(self, 
                 max_file_size_mb: float = 100.0,
                 allowed_extensions: List[str] = None,
                 enable_validation: bool = True):
        """
        Initialize input validator.
        
        Args:
            max_file_size_mb: Maximum allowed file size in MB.
            allowed_extensions: List of allowed file extensions (e.g., ['.m4a', '.mp3']).
            enable_validation: Whether to enable validation (for testing/debugging).
        """
        self.max_file_size_bytes = int(max_file_size_mb * 1024 * 1024)
        self.allowed_extensions = allowed_extensions or ['.m4a', '.mp3', '.wav']
        self.enable_validation = enable_validation
        self.logger = logging.getLogger(__name__)
        
        # Normalize extensions to lowercase
        self.allowed_extensions = [ext.lower() for ext in self.allowed_extensions]
    
    def validate_audio_file(self, file_path: Union[str, Path]) -> Tuple[bool, Optional[str]]:
        """
        Validate an audio file for processing.
        
        Args:
            file_path: Path to the audio file.
            
        Returns:
            Tuple[bool, Optional[str]]: (is_valid, error_message)
        """
        if not self.enable_validation:
            return True, None
        
        try:
            file_path = Path(file_path)
            
            # Check if file exists
            if not file_path.exists():
                return False, f"File does not exist: {file_path}"
            
            # Check if it's actually a file (not a directory)
            if not file_path.is_file():
                return False, f"Path is not a file: {file_path}"
            
            # Validate file extension
            if not self._validate_extension(file_path):
                return False, f"File extension '{file_path.suffix}' not allowed. Allowed: {self.allowed_extensions}"
            
            # Validate file size
            if not self._validate_file_size(file_path):
                size_mb = file_path.stat().st_size / (1024 * 1024)
                max_mb = self.max_file_size_bytes / (1024 * 1024)
                return False, f"File too large: {size_mb:.1f}MB (max: {max_mb:.1f}MB)"
            
            # Validate MIME type
            if not self._validate_mime_type(file_path):
                return False, f"File does not appear to be a valid audio file: {file_path}"
            
            # Check file permissions
            if not os.access(file_path, os.R_OK):
                return False, f"File is not readable: {file_path}"
            
            return True, None
            
        except Exception as e:
            self.logger.error(f"Error validating file {file_path}: {e}")
            return False, f"Validation error: {str(e)}"
    
    def _validate_extension(self, file_path: Path) -> bool:
        """Check if file extension is allowed."""
        return file_path.suffix.lower() in self.allowed_extensions
    
    def _validate_file_size(self, file_path: Path) -> bool:
        """Check if file size is within limits."""
        try:
            return file_path.stat().st_size <= self.max_file_size_bytes
        except OSError:
            return False
    
    def _validate_mime_type(self, file_path: Path) -> bool:
        """Check if file MIME type indicates it's an audio file."""
        try:
            mime_type, _ = mimetypes.guess_type(str(file_path))
            if mime_type and mime_type.startswith('audio/'):
                return True
            
            # Some audio files might not have proper MIME detection
            # Check by extension as fallback
            audio_extensions = {'.m4a', '.mp3', '.wav', '.flac', '.aac', '.ogg'}
            return file_path.suffix.lower() in audio_extensions
            
        except Exception:
            return False
    
    def validate_directory(self, dir_path: Union[str, Path]) -> Tuple[bool, Optional[str]]:
        """
        Validate a directory for processing.
        
        Args:
            dir_path: Path to the directory.
            
        Returns:
            Tuple[bool, Optional[str]]: (is_valid, error_message)
        """
        if not self.enable_validation:
            return True, None
        
        try:
            dir_path = Path(dir_path)
            
            # Check if directory exists
            if not dir_path.exists():
                return False, f"Directory does not exist: {dir_path}"
            
            # Check if it's actually a directory
            if not dir_path.is_dir():
                return False, f"Path is not a directory: {dir_path}"
            
            # Check permissions
            if not os.access(dir_path, os.R_OK):
                return False, f"Directory is not readable: {dir_path}"
            
            return True, None
            
        except Exception as e:
            self.logger.error(f"Error validating directory {dir_path}: {e}")
            return False, f"Directory validation error: {str(e)}"
    
    def sanitize_filename(self, filename: str) -> str:
        """
        Sanitize a filename to prevent path traversal and other issues.
        
        Args:
            filename: Original filename.
            
        Returns:
            str: Sanitized filename.
        """
        # Remove path separators and other dangerous characters
        sanitized = re.sub(r'[<>:"/\\|?*]', '_', filename)
        
        # Remove path traversal attempts
        sanitized = re.sub(r'\.\.', '_', sanitized)
        
        # Remove leading/trailing dots and spaces
        sanitized = sanitized.strip('. ')
        
        # Ensure filename is not empty
        if not sanitized:
            sanitized = "unnamed_file"
        
        # Limit length
        if len(sanitized) > 255:
            name, ext = os.path.splitext(sanitized)
            max_name_len = 255 - len(ext)
            sanitized = name[:max_name_len] + ext
        
        return sanitized
    
    def validate_config_value(self, key: str, value: any, expected_type: type) -> Tuple[bool, Optional[str]]:
        """
        Validate a configuration value.
        
        Args:
            key: Configuration key name.
            value: Value to validate.
            expected_type: Expected type of the value.
            
        Returns:
            Tuple[bool, Optional[str]]: (is_valid, error_message)
        """
        if not self.enable_validation:
            return True, None
        
        try:
            # Check type
            if not isinstance(value, expected_type):
                return False, f"Config '{key}' must be {expected_type.__name__}, got {type(value).__name__}"
            
            # Specific validations based on key
            if key.lower().endswith('_port'):
                if not (1 <= value <= 65535):
                    return False, f"Port '{key}' must be between 1 and 65535, got {value}"
            
            elif key.lower().endswith('_size') or key.lower().endswith('_mb'):
                if value <= 0:
                    return False, f"Size '{key}' must be positive, got {value}"
            
            elif key.lower().endswith('_timeout') or key.lower().endswith('_delay'):
                if value < 0:
                    return False, f"Time value '{key}' cannot be negative, got {value}"
            
            elif key.lower() == 'chunk_overlap' and hasattr(self, '_chunk_size'):
                if value >= self._chunk_size:
                    return False, f"Chunk overlap must be less than chunk size"
            
            return True, None
            
        except Exception as e:
            return False, f"Error validating config '{key}': {str(e)}"


def validate_api_key(api_key: str, service: str = "OpenAI") -> Tuple[bool, Optional[str]]:
    """
    Validate an API key format.
    
    Args:
        api_key: API key to validate.
        service: Service name for error messages.
        
    Returns:
        Tuple[bool, Optional[str]]: (is_valid, error_message)
    """
    if not api_key:
        return False, f"{service} API key is empty"
    
    if api_key.strip() != api_key:
        return False, f"{service} API key contains leading/trailing whitespace"
    
    # Check for placeholder values
    placeholder_patterns = [
        'your_api_key_here',
        'your_openai_api_key',
        'replace_with_your_key',
        'api_key_placeholder'
    ]
    
    if api_key.lower() in placeholder_patterns:
        return False, f"{service} API key appears to be a placeholder value"
    
    # Service-specific validations
    if service.lower() == "openai":
        if not api_key.startswith("sk-"):
            return False, "OpenAI API key should start with 'sk-'"
        
        if len(api_key) < 20:
            return False, "OpenAI API key appears too short"
    
    return True, None


def validate_file_list(file_paths: List[Union[str, Path]], 
                      validator: InputValidator) -> Tuple[List[Path], List[str]]:
    """
    Validate a list of files and return valid files and error messages.
    
    Args:
        file_paths: List of file paths to validate.
        validator: InputValidator instance to use.
        
    Returns:
        Tuple[List[Path], List[str]]: (valid_files, error_messages)
    """
    valid_files = []
    errors = []
    
    for file_path in file_paths:
        is_valid, error = validator.validate_audio_file(file_path)
        if is_valid:
            valid_files.append(Path(file_path))
        else:
            errors.append(f"{file_path}: {error}")
    
    return valid_files, errors


def create_safe_path(base_dir: Path, filename: str) -> Path:
    """
    Create a safe file path within a base directory.
    
    Args:
        base_dir: Base directory for the file.
        filename: Filename to create path for.
        
    Returns:
        Path: Safe path within the base directory.
        
    Raises:
        ValidationError: If the path would escape the base directory.
    """
    # Sanitize filename
    validator = InputValidator()
    safe_filename = validator.sanitize_filename(filename)
    
    # Create path
    safe_path = base_dir / safe_filename
    
    # Resolve to absolute path to check for traversal
    try:
        resolved_path = safe_path.resolve()
        resolved_base = base_dir.resolve()
        
        # Check if the resolved path is within the base directory
        if not str(resolved_path).startswith(str(resolved_base)):
            raise ValidationError(
                f"Path traversal detected: {filename}",
                ["Use a filename without path separators", "Check for '..' in filename"]
            )
        
        return safe_path
        
    except Exception as e:
        raise ValidationError(
            f"Error creating safe path for {filename}: {str(e)}",
            ["Check filename for invalid characters", "Ensure base directory exists"]
        )


# Example usage and testing
if __name__ == "__main__":
    # Test input validation
    validator = InputValidator(max_file_size_mb=25.0, allowed_extensions=['.m4a', '.mp3'])
    
    # Test API key validation
    valid, error = validate_api_key("sk-1234567890abcdef", "OpenAI")
    print(f"API key validation: {valid}, {error}")
    
    # Test filename sanitization
    dangerous_filename = "../../../etc/passwd"
    safe_filename = validator.sanitize_filename(dangerous_filename)
    print(f"Sanitized filename: {dangerous_filename} -> {safe_filename}")
    
    # Test safe path creation
    try:
        safe_path = create_safe_path(Path("/tmp"), "test_file.txt")
        print(f"Safe path: {safe_path}")
    except ValidationError as e:
        print(f"Path validation error: {e.message}")
    
    print("✓ Validation test completed.")