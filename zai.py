import sys
import io
import subprocess
import re
import logging
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.theme import Theme
from openai import OpenAI

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Forzar stdout a UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from config import API_KEY

# Configurar Rich con tema personalizado
custom_theme = Theme({
    "system": "bold yellow",
    "user": "bold blue",
    "assistant": "bold green",
    "command": "bold magenta",
    "error": "bold red",
    "success": "bold green",
    "info": "bold cyan"
})
console = Console(theme=custom_theme)

client = OpenAI(
    api_key=API_KEY,
    base_url="https://api.z.ai/api/paas/v4/"
)

SYSTEM_PROMPT = (
    "Eres un asistente CLI experto y conciso. Responde siempre en español. "
    "Si te dan un código o texto, analízalo según la instrucción del usuario."
)

def sanitize_content(text):
    """
    Sanitiza el texto para evitar inyecciones y caracteres no deseados.
    
    Args:
        text (str): El texto a sanitizar.
        
    Returns:
        str: El texto sanitizado.
    """
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = text.replace('<', '&lt;').replace('>', '&gt;')
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    return text

def check_ddgs():
    """
    Verifica si ddgs está instalado.
    
    Returns:
        bool: True si ddgs está instalado, False en caso contrario.
    """
    try:
        subprocess.run(["ddgs", "--version"], capture_output=True, timeout=2)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False

def web_search(query, max_results=10, search_type="text", region=None, site=None):
    """
    Realiza una búsqueda web usando ddgs con opciones personalizadas.
    
    Args:
        query (str): La consulta de búsqueda.
        max_results (int): Número máximo de resultados (por defecto 10).
        search_type (str): Tipo de búsqueda: "text" o "news".
        region (str, optional): Región para la búsqueda.
        site (str, optional): Sitio específico para buscar.
        
    Returns:
        str: Los resultados de la búsqueda o None si hay error.
    """
    if not check_ddgs():
        console.print("[error]ddgs no está instalado. Instala con: pip install ddgs[/error]")
        return None
        
    # Construir el comando base
    if search_type == "news":
        cmd = ["ddgs", "news"]
    else:
        cmd = ["ddgs", "text"]
    
    # Agregar parámetros
    cmd.extend(["-k", query, "-m", str(max_results)])
    
    if region:
        cmd.extend(["-r", region])
    if site:
        cmd.extend(["-s", site])
    
    try:
        console.print(f"[info]Realizando búsqueda {search_type}...[/info]")
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=15
        )
        if result.returncode != 0:
            console.print(f"[error]Error en ddgs: {result.stderr}[/error]")
            return None
        return result.stdout
    except subprocess.TimeoutExpired:
        console.print("[error]La búsqueda tardó demasiado.[/error]")
        return None
    except Exception as e:
        console.print(f"[error]Error inesperado: {e}[/error]")
        return None

def is_valid_url(url):
    """
    Valida si una URL tiene un formato válido.
    
    Args:
        url (str): La URL a validar.
        
    Returns:
        bool: True si la URL es válida, False en caso contrario.
    """
    url_pattern = re.compile(
        r'^(?:http|ftp)s?://'  # http:// or https://
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,6}\.?|[A-Z0-9-]{2,}\.?)|'  # domain...
        r'localhost|'  # localhost...
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}|'  # ...or ipv4
        r'\[?[A-F0-9]*:[A-F0-9:]+\]?)'  # ...or ipv6
        r'(?::\d+)?'  # optional port
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    return re.match(url_pattern, url) is not None

def fetch_webpage(url):
    """
    Extrae el contenido de una página web usando curl y html2text.
    
    Args:
        url (str): La URL de la página web.
        
    Returns:
        str: El contenido de la página o None si hay error.
    """
    url = url.strip().strip('<>')
    
    # Validar URL
    if not is_valid_url(url):
        console.print(f"[error]URL inválida: {url}[/error]")
        return None
        
    try:
        console.print("[info]Extrayendo contenido de la página...[/info]")
        # Usar curl para obtener el HTML y html2text para convertirlo a texto plano
        result = subprocess.run(
            ["curl", "-sL", "--compressed", url],
            capture_output=True,
            text=True,
            timeout=15
        )
        
        if result.returncode != 0:
            console.print(f"[error]Error al obtener la página: {result.stderr}[/error]")
            return None
        
        # Convertir HTML a texto
        html2text_result = subprocess.run(
            ["html2text", "-width", "0", "-style", "pretty"],
            input=result.stdout,
            capture_output=True,
            text=True,
            timeout=15
        )
        
        if html2text_result.returncode != 0:
            console.print(f"[error]Error al convertir HTML a texto: {html2text_result.stderr}[/error]")
            return None
        
        # Si no hay salida, algo falló
        content = html2text_result.stdout
        if not content.strip():
            console.print("[error]No se obtuvo contenido de la página.[/error]")
            return None
            
        return content
    except subprocess.TimeoutExpired:
        console.print("[error]La lectura de la página tardó demasiado.[/error]")
        return None
    except Exception as e:
        console.print(f"[error]Error inesperado: {e}[/error]")
        return None

def get_response(messages):
    """
    Obtiene una respuesta del modelo de Z.AI.
    
    Args:
        messages (list): Lista de mensajes para el chat.
        
    Returns:
        str: La respuesta del modelo.
        
    Raises:
        Exception: Si hay un error en la API.
    """
    try:
        response = client.chat.completions.create(
            model="glm-4.5-flash",
            messages=messages,
            temperature=0.7
        )
        content = response.choices[0].message.content
        return content.encode('utf-8', errors='replace').decode('utf-8')
    except Exception as e:
        if hasattr(e, 'response') and e.response is not None:
            try:
                error_detail = e.response.json()
                console.print(f"[error]Error de API: {error_detail}[/error]")
            except:
                console.print(f"[error]Error de API: {e.response.text}[/error]")
        else:
            console.print(f"[error]Error: {e}[/error]")
        raise

def get_user_input(prompt="> "):
    """
    Obtiene la entrada del usuario.
    
    Args:
        prompt (str): El prompt a mostrar.
        
    Returns:
        str: La entrada del usuario.
    """
    if sys.stdin.isatty():
        return input(prompt)
    else:
        try:
            with open('/dev/tty', 'r') as tty:
                print(prompt, end='', file=sys.stderr, flush=True)
                return tty.readline().rstrip('\n')
        except Exception:
            return input(prompt)

def ask_confirm(prompt="¿Enviar al modelo? (s/N): "):
    """
    Pide confirmación al usuario.
    
    Args:
        prompt (str): El prompt de confirmación.
        
    Returns:
        bool: True si el usuario confirma, False en caso contrario.
    """
    while True:
        respuesta = input(prompt).strip().lower()
        if respuesta in ('s', 'si', 'sí', 'y', 'yes'):
            return True
        elif respuesta in ('n', 'no', 'nope', ''):
            return False
        else:
            console.print("[error]Responde 's' o 'n'[/error]")

def chat_loop(initial_messages=None):
    """
    Bucle principal del chat.
    
    Args:
        initial_messages (list, optional): Mensajes iniciales.
    """
    if initial_messages is None:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    else:
        if not initial_messages or initial_messages[0]["role"] != "system":
            messages = [{"role": "system", "content": SYSTEM_PROMPT}] + list(initial_messages)
        else:
            messages = list(initial_messages)

    console.print(Panel("Iniciando chat con Z.AI", title="Bienvenido", style="system"))
    console.print("[command]Comandos disponibles:[/command]")
    console.print("  [command]/buscar <consulta>[/command]  - búsqueda web (te muestra resultados antes de enviar)")
    console.print("  [command]/noticias <consulta>[/command] - búsqueda de noticias (te muestra resultados antes de enviar)")
    console.print("  [command]/leer <url>[/command]         - extraer contenido de una URL (te lo muestra antes de enviar)")
    console.print("  [command]/exit[/command]               - salir")

    while True:
        try:
            user_input = get_user_input("[user]> [/user]")
            if user_input is None:
                console.print("\n[info]Saliendo del chat...[/info]")
                break
            user_input = user_input.strip()

            if user_input.lower() in ("/exit", "/quit"):
                console.print("[info]Saliendo del chat...[/info]")
                break

            # --- BÚSQUEDA ---
            if user_input.startswith("/buscar "):
                query = user_input[8:].strip()
                if not query:
                    console.print("[error]Uso: /buscar <palabras clave>[/error]")
                    continue

                console.print("[info]Buscando...[/info]")
                search_results = web_search(query)
                if not search_results:
                    console.print("[error]No se encontraron resultados o error en búsqueda.[/error]")
                    continue

                console.print(Panel(search_results, title="📋 Resultados de Búsqueda", border_style="yellow"))

                if not ask_confirm():
                    console.print("[info]No se envió al modelo. Continuando...[/info]")
                    continue

                # Pedir comentario adicional
                comment = get_user_input("[user]Escribe tu comentario o pregunta adicional: [/user]")
                comment = comment.strip()

                # Sanitizar
                safe_query = sanitize_content(query)
                safe_results = sanitize_content(search_results)
                safe_comment = sanitize_content(comment)
                
                messages.append({
                    "role": "user",
                    "content": f"Realiza una búsqueda web sobre: {safe_query}\n\nResultados de búsqueda:\n{safe_results}\n\nComentario adicional: {safe_comment}\n\nBasado en estos resultados y el comentario, responde mi consulta original."
                })
                response = get_response(messages)
                console.print(Panel(Markdown(response), title="Asistente", border_style="green"))
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                continue

            # --- BÚSQUEDA DE NOTICIAS ---
            if user_input.startswith("/noticias "):
                query = user_input[10:].strip()
                if not query:
                    console.print("[error]Uso: /noticias <palabras clave>[/error]")
                    continue

                console.print("[info]Buscando noticias...[/info]")
                search_results = web_search(query, search_type="news")
                if not search_results:
                    console.print("[error]No se encontraron resultados o error en búsqueda.[/error]")
                    continue

                console.print(Panel(search_results, title="📰 Resultados de Noticias", border_style="yellow"))

                if not ask_confirm():
                    console.print("[info]No se envió al modelo. Continuando...[/info]")
                    continue

                # Pedir comentario adicional
                comment = get_user_input("[user]Escribe tu comentario o pregunta adicional: [/user]")
                comment = comment.strip()

                # Sanitizar
                safe_query = sanitize_content(query)
                safe_results = sanitize_content(search_results)
                safe_comment = sanitize_content(comment)
                
                messages.append({
                    "role": "user",
                    "content": f"Realiza una búsqueda de noticias sobre: {safe_query}\n\nResultados de noticias:\n{safe_results}\n\nComentario adicional: {safe_comment}\n\nBasado en estos resultados y el comentario, responde mi consulta original."
                })
                response = get_response(messages)
                console.print(Panel(Markdown(response), title="Asistente", border_style="green"))
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                continue

            # --- LEER URL ---
            if user_input.startswith("/leer "):
                url = user_input[6:].strip().strip('<>')
                if not url:
                    console.print("[error]Uso: /leer <URL>[/error]")
                    continue

                console.print("[info]Extrayendo contenido de la página...[/info]")
                page_content = fetch_webpage(url)
                if not page_content:
                    console.print("[error]No se pudo obtener el contenido de la página.[/error]")
                    continue

                console.print(Panel(page_content, title=f"📄 Contenido Extraído de {url}", border_style="yellow"))

                if not ask_confirm():
                    console.print("[info]No se envió al modelo. Continuando...[/info]")
                    continue

                # Pedir comentario adicional
                comment = get_user_input("[user]Escribe tu comentario o pregunta adicional: [/user]")
                comment = comment.strip()

                # Sanitizar
                safe_url = sanitize_content(url)
                safe_content = sanitize_content(page_content)
                safe_comment = sanitize_content(comment)
                
                messages.append({
                    "role": "user",
                    "content": f"Contenido de la página {safe_url}:\n\n{safe_content}\n\nComentario adicional: {safe_comment}\n\nResponde o analiza según lo que te pregunte."
                })
                response = get_response(messages)
                console.print(Panel(Markdown(response), title="Asistente", border_style="green"))
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                continue

            # --- MENSAJE NORMAL ---
            safe_input = sanitize_content(user_input)
            if not safe_input:
                console.print("[error]Mensaje vacío. Escribe algo.[/error]")
                continue
            messages.append({"role": "user", "content": safe_input})
            response = get_response(messages)
            console.print(Panel(Markdown(response), title="Asistente", border_style="green"))
            messages.append({"role": "assistant", "content": sanitize_content(response)})

        except KeyboardInterrupt:
            console.print("\n[info]Saliendo del chat...[/info]")
            break
        except Exception as e:
            console.print(f"[error]Error: {e}[/error]")
            continue

def main():
    """
    Función principal del programa.
    """
    if not sys.stdin.isatty():
        input_text = sys.stdin.read().strip()
        if not input_text:
            chat_loop()
            return
        if len(sys.argv) > 1:
            extra_instruction = " ".join(sys.argv[1:])
            user_message = f"{extra_instruction}\n\n--- INICIO DEL TEXTO ---\n{input_text}\n--- FIN ---"
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": sanitize_content(user_message)}
            ]
            try:
                response = get_response(messages)
                console.print(Panel(Markdown(response), title="Asistente", border_style="green"))
            except Exception as e:
                console.print(f"[error]Error: {e}[/error]")
            sys.exit(0)
        else:
            user_message = f"Analiza esto brevemente.\n\n--- INICIO DEL TEXTO ---\n{input_text}\n--- FIN ---"
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": sanitize_content(user_message)}
            ]
            try:
                response = get_response(messages)
                console.print(Panel(Markdown(response), title="Asistente", border_style="green"))
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                chat_loop(initial_messages=messages)
            except Exception as e:
                console.print(f"[error]Error: {e}[/error]")
                sys.exit(1)
    else:
        chat_loop()

if __name__ == "__main__":
    main()
