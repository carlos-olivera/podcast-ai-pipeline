import os
import re
import logging
from langchain.text_splitter import RecursiveCharacterTextSplitter

# --- 1. CONFIGURACIÓN DE LOGGING Y DIRECTORIOS ---

# Configura el sistema de logging para que escriba en un archivo y en la consola.
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("chunker.log"), # Guarda los logs en un archivo
        logging.StreamHandler()            # Muestra los logs en la consola
    ]
)

# Define los directorios de entrada y salida.
INPUT_DIR = './output_text'
OUTPUT_DIR = './chunked_text'


# --- 2. FUNCIÓN PRINCIPAL DE FRAGMENTACIÓN ---

def process_text_to_chunks(text_content, chunk_size=1000, chunk_overlap=150):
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
    logging.info("--- Iniciando el script de fragmentación de transcripciones ---")

    # --- Control de Errores: Verifica el directorio de entrada ---
    if not os.path.isdir(INPUT_DIR):
        logging.error(f"El directorio de entrada '{INPUT_DIR}' no existe. Por favor, créalo y añade tus archivos .txt.")
        return # Termina la ejecución si no hay nada que procesar.

    # --- Creación del directorio de salida ---
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        logging.info(f"Directorio de salida '{OUTPUT_DIR}' asegurado.")
    except OSError as e:
        logging.error(f"No se pudo crear el directorio de salida '{OUTPUT_DIR}': {e}")
        return

    # Obtiene la lista de archivos de texto en el directorio de entrada.
    files_to_process = [f for f in os.listdir(INPUT_DIR) if f.endswith('.txt')]

    if not files_to_process:
        logging.warning(f"No se encontraron archivos .txt en el directorio '{INPUT_DIR}'.")
        return

    logging.info(f"Se encontraron {len(files_to_process)} archivos para procesar.")

    # --- Bucle de Procesamiento ---
    for filename in files_to_process:
        input_path = os.path.join(INPUT_DIR, filename)
        output_path = os.path.join(OUTPUT_DIR, filename)

        logging.info(f"Procesando archivo: '{input_path}'")

        try:
            # Lee el contenido del archivo de entrada.
            with open(input_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Procesa el contenido para obtener los chunks.
            chunks = process_text_to_chunks(content)

            if not chunks:
                logging.warning(f"El archivo '{filename}' está vacío o no generó chunks. Se omitirá.")
                continue

            # Escribe los chunks en el archivo de salida, separados por una línea.
            with open(output_path, 'w', encoding='utf-8') as f:
                # Usamos un separador claro para poder distinguir los chunks después.
                separator = "\n\n" + "="*80 + "\n\n"
                f.write(separator.join(chunks))

            logging.info(f"✓ Éxito: Se guardaron {len(chunks)} chunks en '{output_path}'")

        except Exception as e:
            # Captura cualquier otro error durante el procesamiento del archivo.
            logging.error(f"Ocurrió un error al procesar el archivo '{filename}': {e}")
            # El 'continue' asegura que el script no se detenga y pase al siguiente archivo.
            continue
            
    logging.info("--- Script de fragmentación completado ---")


if __name__ == "__main__":
    main()