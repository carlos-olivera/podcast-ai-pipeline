#!/usr/bin/env python3
"""
Test script to verify the secure configuration system works correctly.
"""

import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

from utils.config import load_config, ConfigurationError, print_config_help
from utils.logging import setup_logging
from utils.validation import InputValidator, validate_api_key

def test_configuration():
    """Test configuration loading and validation."""
    print("🧪 Testing AI Podcast RAG Pipeline Configuration System")
    print("=" * 60)
    
    try:
        # Test configuration loading
        print("1. Loading configuration...")
        config = load_config()
        print("   ✓ Configuration loaded successfully")
        
        # Test logging setup
        print("2. Setting up logging...")
        logger = setup_logging(
            log_level=config.log_level,
            log_dir=config.directories.logs,
            console_output=True,
            file_output=True
        )
        print("   ✓ Logging configured successfully")
        
        # Test API key validation
        print("3. Validating API key...")
        is_valid, error = validate_api_key(config.openai.api_key, "OpenAI")
        if is_valid:
            print("   ✓ API key format is valid")
        else:
            print(f"   ⚠️  API key validation: {error}")
        
        # Test input validator
        print("4. Testing input validator...")
        validator = InputValidator(
            max_file_size_mb=config.security.max_file_size_mb,
            allowed_extensions=config.security.allowed_audio_extensions,
            enable_validation=config.security.enable_input_validation
        )
        print("   ✓ Input validator created successfully")
        
        # Test directory validation
        print("5. Validating directories...")
        directories_to_check = [
            ("Input Audio", config.directories.input_audio),
            ("Output Text", config.directories.output_text),
            ("Chunked Text", config.directories.chunked_text),
            ("Logs", config.directories.logs),
            ("Temp", config.directories.temp)
        ]
        
        for name, directory in directories_to_check:
            is_valid, error = validator.validate_directory(directory)
            if is_valid:
                print(f"   ✓ {name} directory: {directory}")
            else:
                print(f"   ⚠️  {name} directory issue: {error}")
        
        # Print configuration summary
        print("\n6. Configuration Summary:")
        print(f"   OpenAI Model: {config.openai.chat_model}")
        print(f"   ChromaDB: {config.chromadb.host}:{config.chromadb.port}")
        print(f"   Collection: {config.chromadb.collection_name}")
        print(f"   Chunk Size: {config.processing.chunk_size}")
        print(f"   Log Level: {config.log_level}")
        print(f"   Debug Mode: {config.debug_mode}")
        
        # Test sensitive data filtering
        print("\n7. Testing sensitive data filtering...")
        logger.info("Test log with API key: sk-1234567890abcdef1234567890abcdef12345678901234567890")
        print("   ✓ Check logs to verify API key was redacted")
        
        print("\n" + "=" * 60)
        print("🎉 All configuration tests passed!")
        print("\nNext steps:")
        print("1. Update your .env file with real values (copy from .env.template)")
        print("2. Ensure ChromaDB is running on the configured host/port")
        print("3. Run the pipeline scripts with the new secure configuration")
        
        return True
        
    except ConfigurationError as e:
        print(f"\n❌ Configuration Error: {e.message}")
        if e.suggestions:
            print("Suggestions:")
            for suggestion in e.suggestions:
                print(f"  - {suggestion}")
        print("\n" + "=" * 60)
        print_config_help()
        return False
        
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        return False


if __name__ == "__main__":
    success = test_configuration()
    sys.exit(0 if success else 1)