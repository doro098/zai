# Z.AI CLI Assistant

Un asistente de línea de comandos que utiliza la API de Z.AI para proporcionar respuestas inteligentes en español.

## ¿Qué es este programa?

El Z.AI CLI Assistant es una herramienta que te permite interactuar con un modelo de lenguaje avanzado directamente desde tu terminal. Puedes hacer preguntas, obtener información, buscar en la web y analizar contenido de páginas web de manera sencilla y rápida.

## Características

- Chat interactivo con Z.AI
- Búsqueda web integrada (`/buscar`)
- Búsqueda de noticias (`/noticias`)
- Extracción de contenido de páginas web (`/leer`)
- Soporte para entrada estándar (stdin)
- Interfaz de usuario en español con colores
- Manejo de errores robusto

## Requisitos

- Python 3.7 o superior
- Conexión a internet
- Una clave de API de Z.AI

## Instalación

1. **Clona el repositorio**:
   ```bash
   git clone <URL_DEL_REPOSITORIO>
   cd <NOMBRE_DEL_DIRECTORIO>
   ```

2. **Obtén tu clave de API**:
   - Visita [https://z.ai/manage-apikey/apikey-list](https://z.ai/manage-apikey/apikey-list)
   - Regístrate o inicia sesión si es necesario
   - Genera una nueva clave de API
   - Copia la clave generada

3. **Configura la API key**:
   Crea un archivo llamado `config.py` en el directorio del proyecto con el siguiente contenido:
   ```python
   API_KEY = "tu_clave_aqui"
   ```

4. **Instala las dependencias**:
   ```bash
   pip install -r requirements.txt
   ```

5. **Instala herramientas adicionales** (opcional pero recomendado):
   ```bash
   pip install ddgs
   ```

## Uso básico

### Modo interactivo
Ejecuta el programa sin argumentos para iniciar el chat:
