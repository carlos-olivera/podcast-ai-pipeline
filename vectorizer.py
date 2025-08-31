import os
import logging
import chromadb
from chromadb.utils import embedding_functions
import time
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

from utils.config import load_config, ConfigurationError
from utils.logging import setup_logging
from utils.validation import InputValidator

# --- 1. CONFIGURACIÓN ---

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
        logger.info("Vectorizer initialized with secure configuration")
        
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

# Extract configuration values
CHROMA_HOST = config.chromadb.host
CHROMA_PORT = config.chromadb.port
CHUNKED_TEXT_DIR = str(config.directories.chunked_text)
COLLECTION_NAME = config.chromadb.collection_name
EMBEDDING_MODEL = config.chromadb.embedding_model

# Connection retry settings
MAX_RETRIES = config.openai.max_retries
RETRY_DELAY = 2  # seconds


def test_chroma_connection(host, port, max_retries=MAX_RETRIES):
    """
    Test ChromaDB connection with retries
    """
    for attempt in range(max_retries):
        try:
            logger.info(f"Intento de conexión {attempt + 1}/{max_retries} a ChromaDB en {host}:{port}...")
            client = chromadb.HttpClient(host=host, port=port)
            
            # Test the connection
            heartbeat = client.heartbeat()
            logger.info(f"✓ Conexión exitosa. Heartbeat: {heartbeat}")
            
            # Get server version for additional verification
            try:
                version = client.get_version()
                logger.info(f"✓ Versión del servidor ChromaDB: {version}")
            except Exception as e:
                logger.warning(f"No se pudo obtener la versión del servidor: {e}")
            
            return client
            
        except Exception as e:
            logger.error(f"Error en intento {attempt + 1}: {e}")
            if attempt < max_retries - 1:
                logger.info(f"Reintentando en {RETRY_DELAY} segundos...")
                time.sleep(RETRY_DELAY)
            else:
                logger.error("Se agotaron todos los intentos de conexión.")
                raise e


def validate_directory_and_files():
    """
    Validate that the chunked text directory exists and contains files
    """
    # Use input validator for secure directory validation
    validator = InputValidator(enable_validation=True)
    is_valid, error = validator.validate_directory(CHUNKED_TEXT_DIR)
    
    if not is_valid:
        raise FileNotFoundError(f"Error validating directory: {error}")
    
    files_to_process = [f for f in os.listdir(CHUNKED_TEXT_DIR) if f.endswith('.txt')]
    
    if not files_to_process:
        raise ValueError(f"No se encontraron archivos .txt en el directorio '{CHUNKED_TEXT_DIR}'.")
    
    logger.info(f"✓ Directorio validado. Se encontraron {len(files_to_process)} archivos .txt para procesar.")
    return files_to_process


def create_embedding_function():
    """
    Create and test the embedding function
    """
    try:
        logger.info(f"Cargando función de embedding con modelo: '{EMBEDDING_MODEL}'...")
        sentence_transformer_ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL
        )
        
        # Test the embedding function with a simple text
        test_text = "Texto de prueba para validar la función de embedding."
        try:
            # This will download the model if not present
            test_embedding = sentence_transformer_ef([test_text])
            logger.info(f"✓ Función de embedding cargada correctamente. Dimensión del vector: {len(test_embedding[0])}")
        except Exception as e:
            logger.warning(f"Advertencia al probar la función de embedding: {e}")
        
        return sentence_transformer_ef
        
    except Exception as e:
        logger.error(f"Error al crear la función de embedding: {e}")
        raise


def process_file(file_path, filename, collection):
    """
    Process a single file and add its chunks to the collection
    """
    logger.info(f"Procesando archivo: '{filename}'")
    
    try:
        # Validate file before processing
        validator = InputValidator(enable_validation=True)
        # Create a temporary path for validation (text files don't need audio validation)
        file_path_obj = Path(file_path)
        if not file_path_obj.exists():
            logger.error(f"El archivo '{filename}' no existe.")
            return 0
        
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        if not content.strip():
            logger.warning(f"El archivo '{filename}' está vacío. Se omitirá.")
            return 0
        
        # El script anterior guardó los chunks separados por "=======".
        # Los volvemos a separar para procesarlos individualmente.
        separator = "\n\n" + "="*80 + "\n\n"
        chunks = content.split(separator)
        chunks = [chunk.strip() for chunk in chunks if chunk.strip()]  # Eliminar chunks vacíos y espacios
        
        if not chunks:
            logger.warning(f"El archivo '{filename}' no contiene chunks válidos. Se omitirá.")
            return 0
        
        logger.info(f"Se encontraron {len(chunks)} chunks en el archivo '{filename}'")
        
        # --- Preparación de datos para ChromaDB ---
        # Preparamos los IDs únicos y metadatos para cada chunk.
        # Using timestamp to ensure uniqueness across runs
        timestamp = int(time.time())
        
        # Sanitize filename for IDs
        validator = InputValidator()
        safe_filename = validator.sanitize_filename(filename)
        
        ids = [f"{safe_filename}-chunk-{i}-{timestamp}" for i in range(len(chunks))]
        metadatas = [
            {
                'source_file': filename,
                'chunk_index': i,
                'total_chunks': len(chunks),
                'timestamp': timestamp
            } for i in range(len(chunks))
        ]
        
        # --- Añadir los datos a la colección ---
        # ChromaDB se encargará de llamar a la función de embedding por nosotros.
        collection.add(
            documents=chunks,
            metadatas=metadatas,
            ids=ids
        )
        
        logger.info(f"✓ Éxito: Se añadieron {len(chunks)} chunks del archivo '{filename}' a la colección.")
        return len(chunks)
        
    except Exception as e:
        logger.error(f"Error al procesar el archivo '{filename}': {e}")
        return 0


def main():
    """
    Función principal que se conecta a ChromaDB, procesa los archivos
    y los convierte en vectores para almacenarlos.
    """
    logger.info("--- Iniciando el script de vectorización ---")
    
    try:
        # --- Validación previa ---
        files_to_process = validate_directory_and_files()
        
        # --- Conexión al cliente de ChromaDB ---
        client = test_chroma_connection(CHROMA_HOST, CHROMA_PORT)
        
        # --- Creación de la función de embedding ---
        sentence_transformer_ef = create_embedding_function()
        
        # --- Obtener o crear la colección en ChromaDB ---
        # Una colección es como una tabla en una base de datos tradicional.
        # Aquí es donde se almacenarán nuestros vectores.
        try:
            collection = client.get_or_create_collection(
                name=COLLECTION_NAME,
                embedding_function=sentence_transformer_ef,
                metadata={"hnsw:space": "cosine"}  # Usamos 'cosine' para la similitud semántica
            )
            logger.info(f"✓ Colección '{COLLECTION_NAME}' asegurada en ChromaDB.")
            
            # Show current collection count
            current_count = collection.count()
            logger.info(f"Documentos actuales en la colección: {current_count}")
            
        except Exception as e:
            logger.error(f"Error al crear/obtener la colección: {e}")
            return
        
        # --- Procesamiento de los archivos fragmentados ---
        total_chunks_processed = 0
        successful_files = 0
        
        for filename in files_to_process:
            file_path = os.path.join(CHUNKED_TEXT_DIR, filename)
            chunks_added = process_file(file_path, filename, collection)
            
            if chunks_added > 0:
                total_chunks_processed += chunks_added
                successful_files += 1
        
        # --- Resumen final ---
        final_count = collection.count()
        logger.info("="*60)
        logger.info("RESUMEN DE VECTORIZACIÓN:")
        logger.info(f"- Archivos procesados exitosamente: {successful_files}/{len(files_to_process)}")
        logger.info(f"- Total de chunks añadidos en esta ejecución: {total_chunks_processed}")
        logger.info(f"- Total de documentos en la colección: {final_count}")
        logger.info("--- Proceso de vectorización completado ---")
        
    except Exception as e:
        logger.error(f"Error crítico en la función principal: {e}")
        logger.error("El proceso se detuvo debido a un error irrecuperable.")
        return


if __name__ == "__main__":
    main()