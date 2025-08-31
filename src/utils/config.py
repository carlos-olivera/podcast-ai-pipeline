"""
Secure configuration management for the AI Podcast RAG Pipeline.

This module provides centralized configuration loading with validation,
environment variable support, and secure defaults.
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from dotenv import load_dotenv


class ConfigurationError(Exception):
    """Raised when configuration is invalid or missing."""
    
    def __init__(self, message: str, suggestions: List[str] = None):
        self.message = message
        self.suggestions = suggestions or []
        super().__init__(self.message)


@dataclass
class OpenAIConfig:
    """OpenAI API configuration."""
    api_key: str
    transcription_model: str = "whisper-1"
    chat_model: str = "gpt-4o-mini"
    timeout: float = 600.0
    temperature: float = 0.2
    max_tokens: int = 1000
    max_retries: int = 5
    backoff_start: float = 1.0
    backoff_factor: float = 2.0
    price_per_minute: float = 0.006


@dataclass
class ChromaDBConfig:
    """ChromaDB configuration."""
    host: str = "localhost"
    port: int = 8000
    collection_name: str = "podcast_transcripts"
    embedding_model: str = "paraphrase-multilingual-MiniLM-L12-v2"


@dataclass
class DirectoryConfig:
    """Directory paths configuration."""
    input_audio: Path = Path("input_audio")
    output_text: Path = Path("output_text")
    chunked_text: Path = Path("chunked_text")
    logs: Path = Path("logs")
    temp: Path = Path(".tmp_chunks")
    
    def __post_init__(self):
        """Convert string paths to Path objects."""
        for field_name in ['input_audio', 'output_text', 'chunked_text', 'logs', 'temp']:
            value = getattr(self, field_name)
            if isinstance(value, str):
                setattr(self, field_name, Path(value))


@dataclass
class ProcessingConfig:
    """Text processing configuration."""
    chunk_size: int = 1000
    chunk_overlap: int = 150
    target_size_mb: float = 22.0
    min_bitrate: int = 48000
    max_bitrate: int = 128000
    fallback_bitrate: int = 64000
    default_language: Optional[str] = None
    default_response_format: str = "text"
    skip_existing: bool = True
    overwrite_existing: bool = False


@dataclass
class RAGConfig:
    """RAG extraction configuration."""
    output_csv_file: str = "hallazgos_entrevistas.csv"
    request_delay: float = 1.0
    retrieval_count: int = 3


@dataclass
class SecurityConfig:
    """Security and validation configuration."""
    max_file_size_mb: float = 100.0
    allowed_audio_extensions: List[str] = field(default_factory=lambda: ['.m4a', '.mp3', '.wav'])
    enable_input_validation: bool = True


@dataclass
class PipelineConfig:
    """Complete pipeline configuration."""
    openai: OpenAIConfig
    chromadb: ChromaDBConfig
    directories: DirectoryConfig
    processing: ProcessingConfig
    rag: RAGConfig
    security: SecurityConfig
    log_level: str = "INFO"
    debug_mode: bool = False


class ConfigManager:
    """Manages configuration loading and validation."""
    
    def __init__(self, env_file: Optional[str] = None):
        """
        Initialize configuration manager.
        
        Args:
            env_file: Path to .env file. If None, looks for .env in current directory.
        """
        self.env_file = env_file or ".env"
        self.logger = logging.getLogger(__name__)
        
    def load_config(self) -> PipelineConfig:
        """
        Load and validate complete pipeline configuration.
        
        Returns:
            PipelineConfig: Validated configuration object.
            
        Raises:
            ConfigurationError: If configuration is invalid or missing required values.
        """
        # Load environment variables
        if Path(self.env_file).exists():
            load_dotenv(self.env_file)
            self.logger.info(f"Loaded environment variables from {self.env_file}")
        else:
            self.logger.warning(f"Environment file {self.env_file} not found. Using system environment variables only.")
        
        try:
            # Load each configuration section
            openai_config = self._load_openai_config()
            chromadb_config = self._load_chromadb_config()
            directories_config = self._load_directories_config()
            processing_config = self._load_processing_config()
            rag_config = self._load_rag_config()
            security_config = self._load_security_config()
            
            # Load general settings
            log_level = os.getenv("LOG_LEVEL", "INFO").upper()
            debug_mode = os.getenv("DEBUG_MODE", "false").lower() == "true"
            
            config = PipelineConfig(
                openai=openai_config,
                chromadb=chromadb_config,
                directories=directories_config,
                processing=processing_config,
                rag=rag_config,
                security=security_config,
                log_level=log_level,
                debug_mode=debug_mode
            )
            
            # Validate configuration
            self._validate_config(config)
            
            return config
            
        except Exception as e:
            if isinstance(e, ConfigurationError):
                raise
            else:
                raise ConfigurationError(
                    f"Failed to load configuration: {str(e)}",
                    ["Check your .env file format", "Ensure all required variables are set"]
                )
    
    def _load_openai_config(self) -> OpenAIConfig:
        """Load OpenAI configuration."""
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ConfigurationError(
                "OPENAI_API_KEY is required but not set.",
                [
                    "Set OPENAI_API_KEY in your .env file",
                    "Get your API key from https://platform.openai.com/api-keys",
                    "Make sure your .env file is in the project root directory"
                ]
            )
        
        if api_key == "your_openai_api_key_here":
            raise ConfigurationError(
                "OPENAI_API_KEY appears to be a placeholder value.",
                [
                    "Replace 'your_openai_api_key_here' with your actual OpenAI API key",
                    "Get your API key from https://platform.openai.com/api-keys"
                ]
            )
        
        return OpenAIConfig(
            api_key=api_key,
            transcription_model=os.getenv("OPENAI_TRANSCRIPTION_MODEL", "whisper-1"),
            chat_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            timeout=float(os.getenv("OPENAI_TIMEOUT", "600.0")),
            temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.2")),
            max_tokens=int(os.getenv("OPENAI_MAX_TOKENS", "1000")),
            max_retries=int(os.getenv("MAX_RETRIES", "5")),
            backoff_start=float(os.getenv("BACKOFF_START", "1.0")),
            backoff_factor=float(os.getenv("BACKOFF_FACTOR", "2.0")),
            price_per_minute=float(os.getenv("PRICE_PER_MINUTE", "0.006"))
        )
    
    def _load_chromadb_config(self) -> ChromaDBConfig:
        """Load ChromaDB configuration."""
        host = os.getenv("CHROMA_HOST", "localhost")
        
        # Security check for hardcoded IP addresses
        if host in ["192.168.50.139", "127.0.0.1"] and os.getenv("CHROMA_HOST") == host:
            self.logger.warning(
                f"ChromaDB host is set to {host}. Consider using 'localhost' for local development."
            )
        
        return ChromaDBConfig(
            host=host,
            port=int(os.getenv("CHROMA_PORT", "8000")),
            collection_name=os.getenv("COLLECTION_NAME", "podcast_transcripts"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
        )
    
    def _load_directories_config(self) -> DirectoryConfig:
        """Load directory configuration."""
        return DirectoryConfig(
            input_audio=Path(os.getenv("INPUT_AUDIO_DIR", "input_audio")),
            output_text=Path(os.getenv("OUTPUT_TEXT_DIR", "output_text")),
            chunked_text=Path(os.getenv("CHUNKED_TEXT_DIR", "chunked_text")),
            logs=Path(os.getenv("LOGS_DIR", "logs")),
            temp=Path(os.getenv("TEMP_DIR", ".tmp_chunks"))
        )
    
    def _load_processing_config(self) -> ProcessingConfig:
        """Load processing configuration."""
        default_language = os.getenv("DEFAULT_TRANSCRIPT_LANGUAGE")
        if default_language == "":
            default_language = None
            
        return ProcessingConfig(
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "150")),
            target_size_mb=float(os.getenv("TARGET_SIZE_MB", "22.0")),
            min_bitrate=int(os.getenv("MIN_BITRATE", "48000")),
            max_bitrate=int(os.getenv("MAX_BITRATE", "128000")),
            fallback_bitrate=int(os.getenv("FALLBACK_BITRATE", "64000")),
            default_language=default_language,
            default_response_format=os.getenv("DEFAULT_RESPONSE_FORMAT", "text"),
            skip_existing=os.getenv("SKIP_EXISTING", "true").lower() == "true",
            overwrite_existing=os.getenv("OVERWRITE_EXISTING", "false").lower() == "true"
        )
    
    def _load_rag_config(self) -> RAGConfig:
        """Load RAG configuration."""
        return RAGConfig(
            output_csv_file=os.getenv("OUTPUT_CSV_FILE", "hallazgos_entrevistas.csv"),
            request_delay=float(os.getenv("REQUEST_DELAY", "1.0")),
            retrieval_count=int(os.getenv("RAG_RETRIEVAL_COUNT", "3"))
        )
    
    def _load_security_config(self) -> SecurityConfig:
        """Load security configuration."""
        extensions_str = os.getenv("ALLOWED_AUDIO_EXTENSIONS", ".m4a,.mp3,.wav")
        allowed_extensions = [ext.strip() for ext in extensions_str.split(",")]
        
        return SecurityConfig(
            max_file_size_mb=float(os.getenv("MAX_FILE_SIZE_MB", "100.0")),
            allowed_audio_extensions=allowed_extensions,
            enable_input_validation=os.getenv("ENABLE_INPUT_VALIDATION", "true").lower() == "true"
        )
    
    def _validate_config(self, config: PipelineConfig) -> None:
        """
        Validate the loaded configuration.
        
        Args:
            config: Configuration to validate.
            
        Raises:
            ConfigurationError: If configuration is invalid.
        """
        errors = []
        suggestions = []
        
        # Validate OpenAI configuration
        if not config.openai.api_key.startswith("sk-"):
            errors.append("OpenAI API key format appears invalid (should start with 'sk-')")
            suggestions.append("Verify your OpenAI API key is correct")
        
        # Validate ChromaDB configuration
        if config.chromadb.port < 1 or config.chromadb.port > 65535:
            errors.append(f"ChromaDB port {config.chromadb.port} is invalid")
            suggestions.append("Use a valid port number (1-65535)")
        
        # Validate processing configuration
        if config.processing.chunk_size <= 0:
            errors.append("Chunk size must be positive")
            suggestions.append("Set CHUNK_SIZE to a positive integer")
        
        if config.processing.chunk_overlap >= config.processing.chunk_size:
            errors.append("Chunk overlap must be less than chunk size")
            suggestions.append("Ensure CHUNK_OVERLAP < CHUNK_SIZE")
        
        # Validate security configuration
        if config.security.max_file_size_mb <= 0:
            errors.append("Maximum file size must be positive")
            suggestions.append("Set MAX_FILE_SIZE_MB to a positive number")
        
        if not config.security.allowed_audio_extensions:
            errors.append("No allowed audio extensions specified")
            suggestions.append("Set ALLOWED_AUDIO_EXTENSIONS to a comma-separated list")
        
        if errors:
            raise ConfigurationError(
                f"Configuration validation failed: {'; '.join(errors)}",
                suggestions
            )
    
    def create_directories(self, config: PipelineConfig) -> None:
        """
        Create necessary directories if they don't exist.
        
        Args:
            config: Pipeline configuration containing directory paths.
        """
        directories = [
            config.directories.input_audio,
            config.directories.output_text,
            config.directories.chunked_text,
            config.directories.logs,
            config.directories.temp
        ]
        
        for directory in directories:
            try:
                directory.mkdir(parents=True, exist_ok=True)
                self.logger.debug(f"Ensured directory exists: {directory}")
            except Exception as e:
                self.logger.error(f"Failed to create directory {directory}: {e}")
                raise ConfigurationError(
                    f"Cannot create required directory: {directory}",
                    ["Check file permissions", "Ensure parent directories are writable"]
                )


def load_config(env_file: Optional[str] = None) -> PipelineConfig:
    """
    Convenience function to load pipeline configuration.
    
    Args:
        env_file: Path to .env file. If None, uses .env in current directory.
        
    Returns:
        PipelineConfig: Loaded and validated configuration.
        
    Raises:
        ConfigurationError: If configuration is invalid.
    """
    manager = ConfigManager(env_file)
    config = manager.load_config()
    manager.create_directories(config)
    return config


def print_config_help():
    """Print helpful information about configuration."""
    help_text = """
AI Podcast RAG Pipeline Configuration Help
==========================================

Required Configuration:
- OPENAI_API_KEY: Your OpenAI API key (get from https://platform.openai.com/api-keys)

Optional Configuration:
- CHROMA_HOST: ChromaDB server host (default: localhost)
- CHROMA_PORT: ChromaDB server port (default: 8000)
- COLLECTION_NAME: ChromaDB collection name (default: podcast_transcripts)

For a complete list of configuration options, see .env.template

Common Issues:
1. "OPENAI_API_KEY is required" - Set your OpenAI API key in .env
2. "ChromaDB connection failed" - Ensure ChromaDB is running on the specified host/port
3. "Permission denied" - Check file permissions for input/output directories

For more help, see the documentation or create an issue on GitHub.
"""
    print(help_text)


if __name__ == "__main__":
    # For testing configuration loading
    try:
        config = load_config()
        print("✓ Configuration loaded successfully")
        print(f"  OpenAI Model: {config.openai.chat_model}")
        print(f"  ChromaDB: {config.chromadb.host}:{config.chromadb.port}")
        print(f"  Collection: {config.chromadb.collection_name}")
    except ConfigurationError as e:
        print(f"❌ Configuration Error: {e.message}")
        if e.suggestions:
            print("Suggestions:")
            for suggestion in e.suggestions:
                print(f"  - {suggestion}")
        print_config_help()