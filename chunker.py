import os
import re
import logging
import sys
from pathlib import Path
from langchain.text_splitter import RecursiveCharacterTextSplitter

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

from utils.config import load_config, ConfigurationError
from utils.logging import setup_logging
from utils.validation import InputValidator

# --- 1. CONFIGURACIÓN DE LOGGING Y DIRECTORIOS ---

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
        logger.info("Chunker initialized with secure configuration")
        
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

# Define los directorios de entrada y salida.
INPUT_DIR = str(config.directories.output_text)
OUTPUT_DIR = str(config.directories.chunked_text)
CHUNK_SIZE = config.processing.chunk_size
CHUNK_OVERLAP = config.processing.chunk_overlap


# --- 2. FUNCIÓN PRINCIPAL DE FRAGMENTACIÓN ---

def process_text_to_chunks(text_content, chunk_size=None, chunk_overlap=None):
    """
    Toma el contenido de texto, lo limpia y lo divide en chunks.

    Args:
        text_content (str): El contenido del archivo a procesar.
        chunk_size (int): El tamaño máximo de cada chunk en caracteres.
        chunk_overlap (int): La superposición de caracteres entre chunks.

    Returns:
        list: Una lista de strings, donde cada string es un chunk de texto.
    """
    if not text_content:
        return []

    # Use configured values if not provided
    if chunk_size is None:
        chunk_size = CHUNK_SIZE
    if chunk_overlap is None:
        chunk_overlap = CHUNK_OVERLAP

    # Limpia el texto: elimina etiquetas y normaliza saltos de línea.
    cleaned_text = re.sub(r'\\', '', text_content)
    cleaned_text = re.sub(r'\n+', '\n', cleaned_text).strip()

    # Inicializa el divisor de texto recursivo.
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""] # Prioriza separadores lógicos
    )

    # Divide el texto y devuelve los chunks.
    return text_splitter.split_text(cleaned_text)


# --- 3. SCRIPT PRINCIPAL DE EJECUCIÓN ---

def main():
    """
    Función principal que orquesta el proceso de lectura, fragmentación y escritura.
    """
    logger.info("--- Iniciando el script de fragmentación de transcripciones ---")

    # --- Control de Errores: Verifica el directorio de entrada ---
    validator = InputValidator(enable_validation=True)
    is_valid, error = validator.validate_directory(INPUT_DIR)
    
    if not is_valid:
        logger.error(f"Error validating input directory: {error}")
        return

    # --- Creación del directorio de salida ---
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        logger.info(f"Directorio de salida '{OUTPUT_DIR}' asegurado.")
    except OSError as e:
        logger.error(f"No se pudo crear el directorio de salida '{OUTPUT_DIR}': {e}")
        return

    # Obtiene la lista de archivos de texto en el directorio de entrada.
    files_to_process = [f for f in os.listdir(INPUT_DIR) if f.endswith('.txt')]

    if not files_to_process:
        logger.warning(f"No se encontraron archivos .txt en el directorio '{INPUT_DIR}'.")
        return

    logger.info(f"Se encontraron {len(files_to_process)} archivos para procesar.")

    # --- Bucle de Procesamiento ---
    for filename in files_to_process:
        # Sanitize filename for security
        safe_filename = validator.sanitize_filename(filename)
        input_path = os.path.join(INPUT_DIR, filename)
        output_path = os.path.join(OUTPUT_DIR, safe_filename)

        logger.info(f"Procesando archivo: '{input_path}'")

        try:
            # Lee el contenido del archivo de entrada.
            with open(input_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Procesa el contenido para obtener los chunks.
            chunks = process_text_to_chunks(content)

            if not chunks:
                logger.warning(f"El archivo '{filename}' está vacío o no generó chunks. Se omitirá.")
                continue

            # Escribe los chunks en el archivo de salida, separados por una línea.
            with open(output_path, 'w', encoding='utf-8') as f:
                # Usamos un separador claro para poder distinguir los chunks después.
                separator = "\n\n" + "="*80 + "\n\n"
                f.write(separator.join(chunks))

            logger.info(f"✓ Éxito: Se guardaron {len(chunks)} chunks en '{output_path}'")

        except Exception as e:
            # Captura cualquier otro error durante el procesamiento del archivo.
            logger.error(f"Ocurrió un error al procesar el archivo '{filename}': {e}")
            # El 'continue' asegura que el script no se detenga y pase al siguiente archivo.
            continue
            
    logger.info("--- Script de fragmentación completado ---")


if __name__ == "__main__":
    main()