import sys
import io
import subprocess
import re
from openai import OpenAI

# Forzar stdout a UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from config import API_KEY

client = OpenAI(
    api_key=API_KEY,
    base_url="https://api.z.ai/api/paas/v4/"
)

SYSTEM_PROMPT = (
    "Eres un asistente CLI experto y conciso. Responde siempre en español. "
    "Si te dan un código o texto, analízalo según la instrucción del usuario."
)

def sanitize_content(text):
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = text.replace('<', '&lt;').replace('>', '&gt;')
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    return text

def check_ddgs():
    try:
        subprocess.run(["ddgs", "--version"], capture_output=True, timeout=2)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False

def web_search(query, max_results=5):
    if not check_ddgs():
        print("⚠️  ddgs no está instalado. Instala con: pip install ddgs", file=sys.stderr)
        return None
    try:
        result = subprocess.run(
            ["ddgs", "text", "-k", query, "-m", str(max_results)],
            capture_output=True,
            text=True,
            timeout=15
        )
        if result.returncode != 0:
            print(f"Error en ddgs: {result.stderr}", file=sys.stderr)
            return None
        return result.stdout
    except subprocess.TimeoutExpired:
        print("La búsqueda tardó demasiado.", file=sys.stderr)
        return None
    except Exception as e:
        print(f"Error inesperado: {e}", file=sys.stderr)
        return None

def fetch_webpage(url):
    """Extrae el contenido de una página web usando curl + html2text."""
    url = url.strip().strip('<>')
    try:
        # Usar curl para obtener el HTML y html2text para convertirlo a texto plano
        result = subprocess.run(
            f"curl -sL --compressed '{url}' | html2text -width 0 -style pretty",
            shell=True,
            capture_output=True,
            text=True,
            timeout=15
        )
        if result.returncode != 0:
            print(f"Error al extraer contenido: {result.stderr}", file=sys.stderr)
            return None
        
        # Si no hay salida, algo falló
        if not result.stdout.strip():
            print("No se obtuvo contenido de la página.", file=sys.stderr)
            return None
            
        return result.stdout
    except subprocess.TimeoutExpired:
        print("La lectura de la página tardó demasiado.", file=sys.stderr)
        return None
    except Exception as e:
        print(f"Error inesperado: {e}", file=sys.stderr)
        return None

def get_response(messages):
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
                print(f"Error de API: {error_detail}", file=sys.stderr)
            except:
                print(f"Error de API: {e.response.text}", file=sys.stderr)
        else:
            print(f"Error: {e}", file=sys.stderr)
        raise

def get_user_input(prompt="> "):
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
    while True:
        respuesta = input(prompt).strip().lower()
        if respuesta in ('s', 'si', 'sí', 'y', 'yes'):
            return True
        elif respuesta in ('n', 'no', 'nope', ''):
            return False
        else:
            print("Responde 's' o 'n'", file=sys.stderr)

def chat_loop(initial_messages=None):
    if initial_messages is None:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    else:
        if not initial_messages or initial_messages[0]["role"] != "system":
            messages = [{"role": "system", "content": SYSTEM_PROMPT}] + list(initial_messages)
        else:
            messages = list(initial_messages)

    print("Iniciando chat con Z.AI.", file=sys.stderr)
    print("Comandos:", file=sys.stderr)
    print("  /buscar <consulta>  - búsqueda web (te muestra resultados antes de enviar)", file=sys.stderr)
    print("  /leer <url>         - extraer contenido de una URL (te lo muestra antes de enviar)", file=sys.stderr)
    print("  /exit               - salir", file=sys.stderr)

    while True:
        try:
            user_input = get_user_input("> ")
            if user_input is None:
                print("\nSaliendo del chat...", file=sys.stderr)
                break
            user_input = user_input.strip()

            if user_input.lower() in ("/exit", "/quit"):
                print("Saliendo del chat...", file=sys.stderr)
                break

            # --- BÚSQUEDA ---
            if user_input.startswith("/buscar "):
                query = user_input[8:].strip()
                if not query:
                    print("Uso: /buscar <palabras clave>", file=sys.stderr)
                    continue

                print("Buscando...", file=sys.stderr)
                search_results = web_search(query)
                if not search_results:
                    print("No se encontraron resultados o error en búsqueda.", file=sys.stderr)
                    continue

                print("\n" + "="*50)
                print("📋 RESULTADOS DE BÚSQUEDA (puedes leerlos antes de enviar)")
                print("="*50)
                print(search_results)
                print("="*50 + "\n")

                if not ask_confirm():
                    print("No se envió al modelo. Continuando...", file=sys.stderr)
                    continue

                safe_query = sanitize_content(query)
                safe_results = sanitize_content(search_results)
                messages.append({
                    "role": "user",
                    "content": f"Realiza una búsqueda web sobre: {safe_query}\n\nResultados de búsqueda:\n{safe_results}\n\nBasado en estos resultados, responde mi consulta original."
                })
                response = get_response(messages)
                print(response)
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                continue

            # --- LEER URL ---
            if user_input.startswith("/leer "):
                url = user_input[6:].strip().strip('<>')
                if not url:
                    print("Uso: /leer <URL>", file=sys.stderr)
                    continue

                print("Extrayendo contenido de la página...", file=sys.stderr)
                page_content = fetch_webpage(url)
                if not page_content:
                    print("No se pudo obtener el contenido de la página.", file=sys.stderr)
                    continue

                print("\n" + "="*50)
                print(f"📄 CONTENIDO EXTRAÍDO (puedes leerlo antes de enviar)")
                print("="*50)
                print(page_content)
                print("="*50 + "\n")

                if not ask_confirm():
                    print("No se envió al modelo. Continuando...", file=sys.stderr)
                    continue

                safe_content = sanitize_content(page_content)
                safe_url = sanitize_content(url)
                messages.append({
                    "role": "user",
                    "content": f"Contenido de la página {safe_url}:\n\n{safe_content}\n\nResponde o analiza según lo que te pregunte."
                })
                response = get_response(messages)
                print(response)
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                continue

            # --- MENSAJE NORMAL ---
            safe_input = sanitize_content(user_input)
            if not safe_input:
                print("Mensaje vacío. Escribe algo.", file=sys.stderr)
                continue
            messages.append({"role": "user", "content": safe_input})
            response = get_response(messages)
            print(response)
            messages.append({"role": "assistant", "content": sanitize_content(response)})

        except KeyboardInterrupt:
            print("\nSaliendo del chat...", file=sys.stderr)
            break
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            continue

def main():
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
                print(get_response(messages))
            except Exception as e:
                print(f"Error: {e}", file=sys.stderr)
            sys.exit(0)
        else:
            user_message = f"Analiza esto brevemente.\n\n--- INICIO DEL TEXTO ---\n{input_text}\n--- FIN ---"
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": sanitize_content(user_message)}
            ]
            try:
                response = get_response(messages)
                print(response)
                messages.append({"role": "assistant", "content": sanitize_content(response)})
                chat_loop(initial_messages=messages)
            except Exception as e:
                print(f"Error: {e}", file=sys.stderr)
                sys.exit(1)
    else:
        chat_loop()

if __name__ == "__main__":
    main()
