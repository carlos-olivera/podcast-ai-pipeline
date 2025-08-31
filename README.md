# 🎙️ AI Podcast RAG Pipeline

A comprehensive, production-ready pipeline for processing podcast audio files into a searchable knowledge base using AI transcription, text chunking, vector embeddings, and RAG (Retrieval-Augmented Generation) extraction.

## 📋 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Pipeline Components](#pipeline-components)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## 🎯 Overview

This pipeline transforms podcast audio files into actionable insights by:

1. **Transcribing** audio files using OpenAI Whisper API
2. **Chunking** transcripts into manageable segments
3. **Vectorizing** text chunks using sentence transformers
4. **Storing** embeddings in ChromaDB vector database
5. **Extracting** insights using RAG with OpenAI GPT models

Perfect for content creators, researchers, and businesses who want to extract valuable insights from podcast content at scale.

## ✨ Features

### 🔊 Audio Processing
- **Multi-format support**: .m4a, .mp3, .wav files
- **Automatic file splitting**: Handles files >25MB by splitting with overlaps
- **Batch processing**: Process entire directories of audio files
- **Cost estimation**: Pre-flight cost calculation before processing
- **Resume capability**: Skip already processed files

### 🤖 AI-Powered Transcription
- **OpenAI Whisper integration**: State-of-the-art speech recognition
- **Multiple output formats**: text, SRT, VTT, JSON
- **Language detection**: Automatic or manual language specification
- **Custom prompts**: Improve accuracy with context-specific prompts
- **Retry logic**: Robust error handling with exponential backoff

### 📚 Text Processing
- **Intelligent chunking**: Context-aware text segmentation
- **Configurable parameters**: Customizable chunk size and overlap
- **Metadata preservation**: Track source files and chunk relationships

### 🔍 Vector Search & RAG
- **ChromaDB integration**: High-performance vector database
- **Semantic search**: Find relevant content using embeddings
- **RAG extraction**: Generate insights using retrieved context
- **Batch insight generation**: Process multiple search topics
- **CSV export**: Structured output for further analysis

### 🛡️ Security & Configuration
- **Secure configuration management**: Environment-based settings
- **Input validation**: File format and size validation
- **Sensitive data filtering**: Automatic redaction in logs
- **Path sanitization**: Protection against traversal attacks
- **API key validation**: Format checking and placeholder detection

## 🏗️ Architecture

```mermaid
graph TD
    A[Audio Files] --> B[Transcription]
    B --> C[Text Chunking]
    C --> D[Vectorization]
    D --> E[ChromaDB Storage]
    E --> F[RAG Extraction]
    F --> G[Insights CSV]
    
    H[Configuration] --> B
    H --> C
    H --> D
    H --> F
    
    I[Security Layer] --> H
    I --> B
    I --> C
    I --> D
    I --> F
```

### Core Components

1. **transcribe.py**: Audio-to-text conversion using OpenAI Whisper
2. **chunker.py**: Text segmentation and preprocessing
3. **vectorizer.py**: Embedding generation and ChromaDB storage
4. **ragExtractor.py**: Insight extraction using RAG
5. **compress_all.py**: Audio file compression utility

### Support Modules

- **src/utils/config.py**: Secure configuration management
- **src/utils/logging.py**: Secure logging with data filtering
- **src/utils/validation.py**: Input validation and sanitization

## 🚀 Installation

### Prerequisites

- Python 3.8+
- FFmpeg (for audio processing)
- ChromaDB server (local or remote)
- OpenAI API key

### System Dependencies

#### macOS
```bash
# Install FFmpeg
brew install ffmpeg

# Install ChromaDB (optional, for local server)
pip install chromadb
```

#### Ubuntu/Debian
```bash
# Install FFmpeg
sudo apt update
sudo apt install ffmpeg

# Install ChromaDB dependencies
sudo apt install build-essential
```

### Python Environment

1. **Clone the repository**
```bash
git clone <repository-url>
cd ai-podcast-rag-pipeline
```

2. **Create virtual environment**
```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Set up ChromaDB server** (if running locally)
```bash
# Option 1: Run ChromaDB server
chroma run --host localhost --port 8000

# Option 2: Use Docker
docker run -p 8000:8000 chromadb/chroma
```

## ⚙️ Configuration

### 1. Environment Setup

Copy the configuration template and customize:

```bash
cp .env.template .env
nano .env  # Edit with your settings
```

### 2. Required Configuration

**OpenAI API Key** (Required)
```bash
OPENAI_API_KEY=sk-your-actual-api-key-here
```

**ChromaDB Connection**
```bash
CHROMA_HOST=localhost
CHROMA_PORT=8000
```

### 3. Optional Configuration

The pipeline supports 40+ configuration options organized into categories:

- **OpenAI Settings**: Models, timeouts, rate limiting
- **Transcription**: Language, format, quality settings
- **Processing**: Chunk sizes, compression parameters
- **Directories**: Input/output paths
- **Security**: File size limits, allowed extensions
- **Logging**: Levels, rotation, filtering

See `.env.template` for complete documentation.

### 4. Test Configuration

Verify your setup:

```bash
python test_config.py
```

## 📖 Usage

### Quick Start

1. **Place audio files** in the `input_audio/` directory
2. **Run the complete pipeline**:

```bash
# Step 1: Transcribe audio files
python transcribe.py

# Step 2: Chunk the transcripts
python chunker.py

# Step 3: Create vector embeddings
python vectorizer.py

# Step 4: Extract insights
python ragExtractor.py
```

### Advanced Usage

#### Transcription Options

```bash
# Estimate costs before processing
python transcribe.py --estimate-only

# Specify language and format
python transcribe.py --language es --format srt

# Use custom prompt for better accuracy
python transcribe.py --prompt-file custom_prompt.txt

# Overwrite existing transcripts
python transcribe.py --overwrite

# Process recursively with custom pattern
python transcribe.py --recursive --glob "*.mp3"
```

#### Compression (for large files)

```bash
# Compress audio files before transcription
python compress_all.py
```

#### Custom Configuration

```bash
# Use different environment file
DOTENV_PATH=.env.production python transcribe.py

# Override specific settings
CHUNK_SIZE=2000 CHUNK_OVERLAP=200 python chunker.py
```

## 🔧 Pipeline Components

### 1. Audio Transcription (`transcribe.py`)

**Purpose**: Convert audio files to text using OpenAI Whisper

**Features**:
- Automatic file splitting for large files (>25MB)
- Multiple output formats (text, SRT, VTT, JSON)
- Cost estimation and progress tracking
- Robust error handling and retries
- Language detection and custom prompts

**Input**: Audio files (.m4a, .mp3, .wav)
**Output**: Text transcripts in `output_text/`

### 2. Text Chunking (`chunker.py`)

**Purpose**: Split transcripts into manageable, searchable segments

**Features**:
- Intelligent text splitting with context preservation
- Configurable chunk size and overlap
- Metadata tracking for source attribution
- Batch processing of transcript files

**Input**: Text files from `output_text/`
**Output**: Chunked text files in `chunked_text/`

### 3. Vectorization (`vectorizer.py`)

**Purpose**: Convert text chunks to vector embeddings and store in ChromaDB

**Features**:
- Sentence transformer embeddings
- ChromaDB integration with metadata
- Batch processing with progress tracking
- Duplicate detection and handling
- Connection retry logic

**Input**: Chunked text files from `chunked_text/`
**Output**: Vector embeddings in ChromaDB collection

### 4. RAG Extraction (`ragExtractor.py`)

**Purpose**: Extract insights using Retrieval-Augmented Generation

**Features**:
- Semantic search across vector database
- GPT-powered insight generation
- Multiple search topics for comprehensive analysis
- Structured JSON output with validation
- Rate limiting and error handling
- CSV export for analysis

**Input**: Vector database queries
**Output**: Insights CSV file

### 5. Audio Compression (`compress_all.py`)

**Purpose**: Compress large audio files for efficient processing

**Features**:
- Intelligent bitrate calculation
- Batch processing with validation
- FFmpeg integration
- Size optimization for API limits

**Input**: Large audio files
**Output**: Compressed audio files

## 🛡️ Security

### Secure Configuration Management

- **Environment variables**: All sensitive data in `.env` files
- **Placeholder detection**: Prevents accidental use of dummy values
- **Validation**: Type checking and range validation for all settings
- **Error handling**: Helpful messages with actionable suggestions

### Input Validation

- **File format validation**: MIME type and extension checking
- **Size limits**: Configurable maximum file sizes
- **Path sanitization**: Prevention of directory traversal attacks
- **Filename sanitization**: Safe handling of user-provided filenames

### Secure Logging

- **Sensitive data filtering**: Automatic redaction of API keys, tokens
- **Pattern-based filtering**: Regex patterns for comprehensive coverage
- **Log rotation**: Automatic cleanup of old log files
- **Component isolation**: Separate logs for different pipeline stages

### API Security

- **Key validation**: Format checking for OpenAI API keys
- **Rate limiting**: Configurable delays between API calls
- **Retry logic**: Exponential backoff for failed requests
- **Timeout handling**: Configurable request timeouts

## 🔍 Troubleshooting

### Common Issues

#### Configuration Errors

**Problem**: `OPENAI_API_KEY is required but not set`
**Solution**: 
1. Copy `.env.template` to `.env`
2. Add your OpenAI API key
3. Run `python test_config.py` to verify

**Problem**: `ChromaDB connection failed`
**Solution**:
1. Start ChromaDB server: `chroma run --host localhost --port 8000`
2. Check firewall settings
3. Verify `CHROMA_HOST` and `CHROMA_PORT` in `.env`

#### Processing Issues

**Problem**: `File too large` errors
**Solution**:
1. Use `python compress_all.py` to compress files
2. Increase `MAX_FILE_SIZE_MB` in configuration
3. Check available disk space

**Problem**: `FFmpeg not found`
**Solution**:
1. Install FFmpeg: `brew install ffmpeg` (macOS) or `sudo apt install ffmpeg` (Ubuntu)
2. Ensure FFmpeg is in your PATH
3. Restart terminal after installation

#### Memory Issues

**Problem**: Out of memory during processing
**Solution**:
1. Reduce `CHUNK_SIZE` in configuration
2. Process files in smaller batches
3. Increase system memory or use cloud processing

### Debug Mode

Enable detailed logging:

```bash
# Set debug mode in .env
DEBUG_MODE=true
LOG_LEVEL=DEBUG

# Or override for single run
DEBUG_MODE=true python transcribe.py
```

### Log Analysis

Check component-specific logs:

```bash
# View transcription logs
tail -f logs/transcription.log

# View vectorization logs
tail -f logs/vectorization.log

# View extraction logs
tail -f logs/extraction.log
```

## 📊 Performance Optimization

### Processing Speed

- **Batch processing**: Process multiple files simultaneously
- **Chunk size optimization**: Balance between context and speed
- **API rate limiting**: Adjust `REQUEST_DELAY` for your API tier
- **Local ChromaDB**: Use local server for faster vector operations

### Cost Optimization

- **Cost estimation**: Use `--estimate-only` flag before processing
- **File compression**: Compress large files to reduce API costs
- **Selective processing**: Use `--skip-existing` to avoid reprocessing
- **Model selection**: Choose appropriate OpenAI models for your needs

### Storage Optimization

- **Log rotation**: Automatic cleanup of old log files
- **Temporary file cleanup**: Automatic removal of processing artifacts
- **Vector database optimization**: Regular ChromaDB maintenance

## 🤝 Contributing

We welcome contributions! Please see our contributing guidelines:

### Development Setup

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Install development dependencies: `pip install -r requirements-dev.txt`
4. Make your changes
5. Run tests: `python -m pytest`
6. Submit a pull request

### Code Standards

- **Python**: Follow PEP 8 style guidelines
- **Documentation**: Update README and docstrings
- **Testing**: Add tests for new features
- **Security**: Follow secure coding practices

### Reporting Issues

Please use GitHub Issues to report bugs or request features. Include:

- Python version and OS
- Configuration details (without sensitive data)
- Error messages and logs
- Steps to reproduce

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **OpenAI** for Whisper and GPT APIs
- **ChromaDB** for vector database technology
- **LangChain** for text processing utilities
- **Sentence Transformers** for embedding models

## 📞 Support

- **Documentation**: Check this README and `.env.template`
- **Issues**: GitHub Issues for bug reports
- **Discussions**: GitHub Discussions for questions
- **Configuration Help**: Run `python test_config.py` for diagnostics

---

**Made with ❤️ for the podcast and AI community**