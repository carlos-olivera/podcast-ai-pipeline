import os
import csv
import json
import logging
import time
import sys
from pathlib import Path
from typing import List, Dict, Optional, Set, Tuple
import openai
import chromadb
from chromadb.utils import embedding_functions

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

from utils.config import load_config, ConfigurationError
from utils.logging import setup_logging
from utils.validation import InputValidator, validate_api_key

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
        logger.info("RAG Extractor initialized with secure configuration")
        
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

# --- Configuración de ChromaDB y el Modelo de Embedding ---
CHROMA_HOST = config.chromadb.host
CHROMA_PORT = config.chromadb.port
COLLECTION_NAME = config.chromadb.collection_name
EMBEDDING_MODEL = config.chromadb.embedding_model

# --- Configuración de OpenAI ---
OPENAI_API_KEY = config.openai.api_key
OPENAI_MODEL = config.openai.chat_model

# --- Configuración de Salida ---
OUTPUT_CSV_FILE = config.rag.output_csv_file

# --- Configuración de Rate Limiting ---
REQUEST_DELAY = config.rag.request_delay
MAX_RETRIES = config.openai.max_retries


# --- 2. EL PROMPT MAESTRO (MEJORADO) ---

SYSTEM_PROMPT = """
Eres un analista experto en comunicación y storytelling para el mundo de startups, emprendimiento y liderazgo tecnológico.
Tu tarea es analizar la transcripción de una entrevista y extraer cualquier idea poderosa, insight innovador, anécdota inspiradora o frase memorable que pueda ser utilizada como cita o contenido citable.
Pon especial énfasis en detectar aprendizajes de liderazgo, visión de CTO, estrategias de innovación, mentalidad emprendedora y reflexiones que puedan impactar a una audiencia de fundadores, inversionistas y líderes tech.

IMPORTANTE: Debes devolver TUS HALLAZGOS EN UN FORMATO JSON VÁLIDO que sea una LISTA de objetos.
Cada objeto debe tener exactamente estas tres claves:
1. "tipo": Clasifica como "Anécdota", "Dato Interesante" o "Frase Memorable"
2. "contenido": El texto exacto, resumido de manera impactante (máximo 200 caracteres)
3. "fuente": El nombre del archivo proporcionado

Ejemplo de formato correcto:
[
  {
    "tipo": "Anécdota",
    "contenido": "Los inversores nos dijeron que estábamos verdes, pero nosotros teníamos claro que los formularios podían ser más humanos.",
    "relevancia": "Visión emprendedora frente al escepticismo de inversores.",
    "fuente": "entrevista_typeform.txt"
  },
  {
    "tipo": "Frase Memorable", 
    "contenido": "El software ya no está comiendo al mundo, se está comiendo a sí mismo.",
    "relevancia": "Reflexión potente sobre el estado de la innovación tecnológica.",
    "fuente": "entrevista_typeform.txt"
  },
  {
    "tipo": "Insight de Liderazgo",
    "contenido": "Como CTO entendí que liderar no era solo escribir código, sino construir equipos que escalen.",
    "relevancia": "Lección clave de liderazgo tecnológico.",
    "fuente": "entrevista_startup.txt"
  }
]

Si no encuentras nada relevante, devuelve una lista vacía: []
CRÍTICO: Tu respuesta debe ser SOLO JSON válido, sin texto adicional.
"""


def validate_configuration() -> bool:
    """
    Valida que todas las configuraciones necesarias estén presentes.
    """
    logger.info("Validando configuración...")
    
    # Validate API key format
    is_valid, error = validate_api_key(OPENAI_API_KEY, "OpenAI")
    if not is_valid:
        logger.error(f"❌ {error}")
        logger.error("Por favor, configura una clave API válida en tu archivo .env")
        return False
    
    logger.info("✓ Variables de entorno validadas correctamente.")
    logger.info(f"  - ChromaDB: {CHROMA_HOST}:{CHROMA_PORT}")
    logger.info(f"  - Colección: {COLLECTION_NAME}")
    logger.info(f"  - Modelo OpenAI: {OPENAI_MODEL}")
    logger.info(f"  - Archivo de salida: {OUTPUT_CSV_FILE}")
    
    return True


def connect_to_chromadb() -> Optional[chromadb.Collection]:
    """
    Establece conexión con ChromaDB y retorna la colección.
    """
    try:
        logger.info(f"Conectando a ChromaDB en {CHROMA_HOST}:{CHROMA_PORT}...")
        client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
        
        # Test connection
        client.heartbeat()
        logger.info("✓ Conexión con ChromaDB establecida.")
        
        # Load embedding function
        sentence_transformer_ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL
        )
        
        # Get collection
        collection = client.get_collection(
            name=COLLECTION_NAME, 
            embedding_function=sentence_transformer_ef
        )
        
        doc_count = collection.count()
        logger.info(f"✓ Colección '{COLLECTION_NAME}' cargada con {doc_count} documentos.")
        
        if doc_count == 0:
            logger.warning("⚠️  La colección está vacía. Asegúrate de haber ejecutado el vectorizador primero.")
        
        return collection
        
    except Exception as e:
        logger.error(f"❌ Error al conectar con ChromaDB: {e}")
        logger.error("Asegúrate de que ChromaDB esté corriendo y que la colección exista.")
        return None


def initialize_openai_client() -> Optional[openai.OpenAI]:
    """
    Inicializa y prueba el cliente de OpenAI.
    """
    try:
        logger.info("Inicializando cliente de OpenAI...")
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        
        # Test with a simple request
        test_response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": "Test"}],
            max_tokens=1,
            temperature=0
        )
        
        logger.info("✓ Cliente de OpenAI inicializado y probado correctamente.")
        return client
        
    except Exception as e:
        logger.error(f"❌ Error al inicializar cliente de OpenAI: {e}")
        logger.error("Verifica tu API key y que tengas créditos disponibles.")
        return None


def get_llm_extraction(client: openai.OpenAI, context: str, source_file: str) -> Optional[List[Dict]]:
    """
    Envía el contexto a OpenAI para extraer información con reintentos.
    """
    for attempt in range(MAX_RETRIES):
        try:
            logger.debug(f"Enviando contexto a OpenAI (intento {attempt + 1}/{MAX_RETRIES})...")
            
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user", 
                        "content": f"Contexto del archivo '{source_file}':\n\n---\n\n{context}"
                    }
                ],
                temperature=0.2,
                max_tokens=1000,
                response_format={"type": "json_object"}
            )
            
            # Parse JSON response
            content = response.choices[0].message.content.strip()
            logger.debug(f"Respuesta recibida: {content[:100]}...")
            
            # Try to parse as JSON
            try:
                parsed_content = json.loads(content)
                # If it's a dict with a list inside, extract the list
                if isinstance(parsed_content, dict):
                    # Look for list values in the dict
                    for key, value in parsed_content.items():
                        if isinstance(value, list):
                            return value
                    # If no list found, wrap the dict in a list if it has the right structure
                    if all(key in parsed_content for key in ['tipo', 'contenido', 'fuente']):
                        return [parsed_content]
                elif isinstance(parsed_content, list):
                    return parsed_content
                else:
                    logger.warning(f"Formato inesperado de respuesta JSON: {type(parsed_content)}")
                    return []
            except json.JSONDecodeError as e:
                logger.warning(f"Error al parsear JSON: {e}")
                logger.warning(f"Contenido problemático: {content}")
                return []
            
            # Add delay between requests
            time.sleep(REQUEST_DELAY)
            return []
            
        except Exception as e:
            logger.warning(f"Error en intento {attempt + 1}: {e}")
            if attempt < MAX_RETRIES - 1:
                delay = (attempt + 1) * 2  # Exponential backoff
                logger.info(f"Reintentando en {delay} segundos...")
                time.sleep(delay)
            else:
                logger.error(f"Se agotaron los reintentos para el contexto del archivo {source_file}")
    
    return None


def setup_csv_output() -> csv.writer:
    """
    Configura el archivo CSV de salida y retorna el writer.
    """
    try:
        csvfile = open(OUTPUT_CSV_FILE, 'w', newline='', encoding='utf-8')
        writer = csv.writer(csvfile)
        writer.writerow(["Tipo", "Contenido", "Fuente", "Timestamp"])
        logger.info(f"✓ Archivo CSV '{OUTPUT_CSV_FILE}' preparado para escritura.")
        return writer, csvfile
    except Exception as e:
        logger.error(f"❌ Error al crear archivo CSV: {e}")
        raise


def get_search_topics() -> List[str]:
    """
    Define los temas de búsqueda para guiar la extracción.
    """
    return [
        "anécdotas sobre los inicios o momentos difíciles de la empresa",
        "consejos prácticos para emprendedores y fundadores",
        "datos sorprendentes o estadísticas sobre el mercado o industria",
        "frases memorables sobre diseño, producto o estrategia de negocio",
        "lecciones aprendidas sobre fracasos, pivotes o cambios de dirección",
        "opiniones y predicciones sobre el futuro de la tecnología",
        "reflexiones sobre liderazgo, cultura de equipo y gestión de personas",
        "estrategias de crecimiento, marketing y ventas que funcionaron",
        "desafíos técnicos interesantes y cómo se resolvieron",
        "anécdotas sobre inversores, financiación y decisiones de negocio"
    ]


def process_findings(findings: List[Dict], unique_findings: Set[Tuple], writer: csv.writer) -> int:
    """
    Procesa y guarda los hallazgos, evitando duplicados.
    """
    count = 0
    timestamp = int(time.time())
    
    for finding in findings:
        if not all(key in finding for key in ['tipo', 'contenido', 'fuente']):
            logger.warning("Hallazgo con formato incompleto, omitiendo...")
            continue
        
        # Create identifier for duplicate detection
        identifier = (
            finding.get('tipo', '').strip().lower(),
            finding.get('contenido', '').strip().lower()[:100]  # First 100 chars for similarity
        )
        
        if identifier not in unique_findings:
            unique_findings.add(identifier)
            writer.writerow([
                finding.get('tipo', 'N/A'),
                finding.get('contenido', 'N/A'),
                finding.get('fuente', 'N/A'),
                timestamp
            ])
            
            content_preview = finding.get('contenido', '')[:50]
            logger.info(f"✓ Nuevo hallazgo: [{finding.get('tipo')}] {content_preview}...")
            count += 1
        else:
            logger.debug("Hallazgo duplicado omitido.")
    
    return count


def main():
    """
    Función principal que coordina todo el flujo RAG.
    """
    logger.info("🚀 --- Iniciando el extractor de contenido RAG ---")
    
    # Validaciones iniciales
    if not validate_configuration():
        return
    
    # Conexiones
    collection = connect_to_chromadb()
    if not collection:
        return
    
    openai_client = initialize_openai_client()
    if not openai_client:
        return
    
    # Configurar salida
    try:
        writer, csvfile = setup_csv_output()
    except Exception:
        return
    
    try:
        # Procesar temas de búsqueda
        search_topics = get_search_topics()
        unique_findings: Set[Tuple] = set()
        total_findings = 0
        total_api_calls = 0
        
        logger.info(f"📚 Procesando {len(search_topics)} temas de búsqueda...")
        
        for i, topic in enumerate(search_topics, 1):
            logger.info(f"\n--- [{i}/{len(search_topics)}] Tema: '{topic}' ---")
            
            try:
                # RETRIEVE: Buscar chunks relevantes en ChromaDB
                results = collection.query(
                    query_texts=[topic],
                    n_results=3  # Reduced to avoid too many API calls
                )
                
                documents = results.get('documents', [[]])[0]
                metadatas = results.get('metadatas', [[]])[0]
                
                if not documents:
                    logger.warning(f"No se encontró contexto para: '{topic}'")
                    continue
                
                logger.info(f"✓ Encontrados {len(documents)} documentos relevantes")
                
                # Procesar cada documento
                for j, (doc, meta) in enumerate(zip(documents, metadatas)):
                    source_file = meta.get('source_file', 'desconocido') if meta else 'desconocido'
                    
                    logger.info(f"  📄 Procesando documento {j+1}/{len(documents)} de '{source_file}'...")
                    
                    # GENERATE: Enviar a OpenAI
                    findings = get_llm_extraction(openai_client, doc, source_file)
                    total_api_calls += 1
                    
                    if findings:
                        new_findings = process_findings(findings, unique_findings, writer)
                        total_findings += new_findings
                        if new_findings > 0:
                            logger.info(f"    ✅ {new_findings} nuevos hallazgos guardados")
                    else:
                        logger.info("    ℹ️  No se encontraron hallazgos relevantes")
            
            except Exception as e:
                logger.error(f"Error procesando tema '{topic}': {e}")
                continue
        
        # Resumen final
        logger.info("\n" + "="*60)
        logger.info("📊 RESUMEN FINAL:")
        logger.info(f"  • Temas procesados: {len(search_topics)}")
        logger.info(f"  • Llamadas API realizadas: {total_api_calls}")
        logger.info(f"  • Hallazgos únicos extraídos: {total_findings}")
        logger.info(f"  • Archivo generado: {OUTPUT_CSV_FILE}")
        logger.info("🎉 --- Proceso de extracción RAG completado ---")
    
    except KeyboardInterrupt:
        logger.info("\n⚠️  Proceso interrumpido por el usuario.")
    except Exception as e:
        logger.error(f"❌ Error crítico: {e}")
    finally:
        # Cerrar archivo CSV
        csvfile.close()


if __name__ == "__main__":
    main()