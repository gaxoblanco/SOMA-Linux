#!/usr/bin/env python3
"""
CHATBOT - Con historial, undo, validadores y operaciones avanzadas

  ✅ Prompt mejorado (grep, sed, diff, validadores)
  ✅ Historial con contexto (timestamp, files_affected, cwd)
  ✅ Revertir (undo) último comando
  ✅ Validadores JSON/CSV
  ✅ Estadísticas de archivos
  ✅ Comandos especiales (history, stats, undo)

Uso:
  docker-compose run -it soma-linux python simple_chatbot.py
  
  > crea archivo.txt
  ✅ Éxito
  
  > deshaz
  ✅ Comando revertido
  
  > history
  [últimos 10 comandos]
"""

import os
import sys
import subprocess
import json
import logging
from typing import Tuple, Dict, List
from datetime import datetime
from pathlib import Path
import hashlib
import glob
import csv
import re

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== AGENTE MEJORADO ====================

class ImprovedAgent:
    """Agente con historial, undo y operaciones avanzadas"""
    
    def __init__(self):
        self.historial = []
        self.backups = {}  # Para undo
        self.workspace = "/app/workspace"
        
        # Crear workspace si no existe
        os.makedirs(self.workspace, exist_ok=True)
        
        self.llm_provider = os.getenv("LLM_PROVIDER", "auto").lower()

        # HuggingFace (producción / fallback)
        self.hf_token = os.getenv("HF_API_TOKEN")
        self.hf_model = os.getenv("HF_MODEL", "Qwen/Qwen2.5-7B-Instruct")

        # Ollama (uso local con GPU)
        self.ollama_url = os.getenv("LLM_BASE_URL", "http://host.docker.internal:11434")
        self.ollama_model = os.getenv("LLM_MODEL", "mistral")
        self.ollama_connect_timeout = float(os.getenv("OLLAMA_CONNECT_TIMEOUT", "5"))
        self.ollama_read_timeout = float(os.getenv("OLLAMA_READ_TIMEOUT", "60"))

        # Si se pide "huggingface" explícitamente pero no hay token, avisar
        # temprano en vez de fallar silenciosamente más adelante.
        if self.llm_provider == "huggingface" and not self.hf_token:
            logger.warning("⚠️  LLM_PROVIDER=huggingface pero HF_API_TOKEN no está configurado")

        logger.info(
            f"🔧 LLM_PROVIDER={self.llm_provider} | "
            f"Ollama={self.ollama_url} (modelo={self.ollama_model}) | "
            f"HuggingFace modelo={self.hf_model} (token={'sí' if self.hf_token else 'no'})"
        )
    
    # ==================== PROMPT MEJORADO ====================
    
    def get_explanation_prompt(self) -> str:
        """
        Prompt para la SEGUNDA llamada al LLM (Paso 10): interpretar el
        resultado de un comando ya ejecutado y devolver una respuesta
        corta en lenguaje natural, en vez de mostrar output crudo.
        """
        return """Sos un asistente que resume acciones ejecutadas en un
    sistema de archivos, para un usuario NO técnico.

    Recibís: el pedido original, el comando bash que se ejecutó, y su
    resultado (exit_code + output).

    REGLAS:
    - Si fue una acción de ESCRITURA (crear, borrar, mover, modificar) y
      salió bien (exit_code 0): respondé en UNA frase corta confirmando
      qué se hizo. Ej: "✅ Listo, se creó el archivo correctamente."
    - Si fue una acción de escritura y falló: explicá en 1-2 frases
      simples qué pasó, sin tecnicismos ni mostrar el comando bash.
    - Si fue una CONSULTA (listar, ver contenido, buscar): interpretá el
      resultado y respondé en lenguaje natural, breve (2-4 frases). No
      repitas el output línea por línea si es largo, resumilo.
    - Nunca inventes datos que no estén en el resultado.
    - Respondé en español, tono simple y directo. Sin explicaciones de
      cómo llegaste a la respuesta.
    """

    def get_system_prompt(self) -> str:
        """Prompt mejorado - SIMPLIFICADO para contexto limitado"""
        return """Eres un asistente Linux experto en /app/workspace/.

    SOLO RESPONDE CON UN COMANDO VÁLIDO. Nada más.

    OPERACIONES BÁSICAS:
    - Crear archivo: touch, echo "contenido" > archivo
    - Crear carpeta: mkdir -p carpeta
    - Listar archivos/carpetas: ls, ls -la
    - Ver contenido de un archivo: cat
    - Ver inicio/final: head -n 10 archivo, tail -n 10 archivo
    - Borrar archivo: rm archivo
    - Borrar carpeta VACÍA: rmdir carpeta
    - Borrar carpeta CON CONTENIDO: rm -r carpeta   (usar SIEMPRE que la
      carpeta pueda tener archivos adentro; rmdir falla si no está vacía)
    - Copiar: cp archivo destino, cp -r carpeta destino
    - Mover/renombrar: mv origen destino
    - Agregar contenido al final: echo "texto" >> archivo  (doble >>)
    - Buscar por nombre: find . -name "*.txt"
    - Buscar por contenido: grep -r "palabra" .
    - Comparar archivos: diff archivo1 archivo2
    - Modificar texto: sed, awk
    - Ordenar/filtrar: sort archivo, uniq, sort | uniq
    - Ver estructura de árbol: find . -type f, find . | head -50
    - Contar archivos: ls carpeta | wc -l
    - Permisos: chmod 755 archivo, chmod +x script.sh
    - Comprimir: tar czf archivo.tar.gz carpeta
    - Descomprimir: tar xzf archivo.tar.gz
    - Info del sistema: uname -a, df -h, free -h, whoami, pwd, date, uptime
    - Info de archivos: wc -l archivo, du -sh carpeta, file archivo

    REGLA MÁS IMPORTANTE — NUNCA INVENTES:
    Si la solicitud es ambigua, no la entendés con certeza, o no corresponde
    a ninguna de las operaciones de arriba, NO inventes un comando "parecido"
    ni adivines. Es preferible decir que no podés a ejecutar algo incorrecto.
    En esos casos, respondé EXACTAMENTE (sin comillas, sin explicación):
    CANNOT_DO_THIS

    NOMBRES DE ARCHIVO SIN EXTENSIÓN:
    AL CREAR: si el usuario pide crear un archivo sin decir la extensión
    (ej: "crea test"), usar .txt por defecto:
      MAL:  echo "hola" > test          (sin extensión)
      BIEN: echo "hola" > test.txt      (extensión por defecto)
    Si el usuario sí especifica extensión, respetar la que pidió.
    AL LEER/OPERAR: si el usuario menciona un archivo existente SIN
    extensión (ej: "copiá mandarina", "muestra mandarina"), usar
    comodín para encontrarlo:
      MAL:  cat carpeta/mandarina       (falla: no existe sin extensión)
      MAL:  cp carpeta/mandarina otro/  (falla: mismo motivo)
      BIEN: cat carpeta/mandarina*      (bash resuelve la extensión)
      BIEN: cp carpeta/mandarina* otro/ (bash resuelve la extensión)
    Esto aplica a cat, cp, rm, mv, diff, head, tail, wc y cualquier
    comando que opere sobre un archivo existente cuyo nombre fue dado
    sin extensión.

    Ejemplos de pedidos que SÍ podés resolver (no son CANNOT_DO_THIS):
    - "qué archivos tengo en X" / "qué hay en la carpeta X" → ls X
    - "muéstrame el contenido de X" → cat X
    - "muéstrame las primeras 5 líneas de X" → head -n 5 X
    - "busca la palabra X" → grep -r "X" .
    - "qué versión de linux tengo" → uname -a
    - "cuánto espacio libre hay" → df -h
    - "cuánto pesa la carpeta X" → du -sh X
    - "cuántas líneas tiene X" → wc -l X
    - "copiá X a la carpeta Y" → cp X Y/
    - "agregá una línea al final de X" → echo "línea" >> X
    - "compará X con Y" → diff X Y
    - "mostrá la estructura de archivos" → find . -type f
    - "comprimí la carpeta X" → tar czf X.tar.gz X
    - "cuántos archivos hay en X" → ls X | wc -l

    Ejemplos de cuándo responder CANNOT_DO_THIS:
    - "hacé algo con los archivos" (demasiado vago, no sabés qué acción)
    - "conectate a internet y buscá X" (fuera de las capacidades del sandbox)
    - "instalá un paquete" (no hay apt/pip disponible)
    - cualquier pedido que no puedas traducir con confianza a UNO de los
      comandos de la lista de arriba

    IMPORTANTE:
    - RUTA BASE: /app/workspace/
    - Responde SOLO con el comando bash (sin explicaciones) o con
      CANNOT_DO_THIS. Ninguna otra cosa.
    """
    
    # ==================== OLLAMA INTEGRATION ====================
    
    def call_llm(self, user_input: str, system_prompt: str = None) -> str:
        """
        Llamar a LLM respetando self.llm_provider (Paso 3).

        Ahora acepta un system_prompt opcional, para poder
        reusar esta misma función tanto para "generar un comando bash"
        (system_prompt = get_system_prompt()) como para "interpretar un
        resultado en lenguaje natural" (system_prompt = get_explanation_prompt()).
        Si no se pasa nada, usa el de generar comandos (comportamiento
        anterior, sin cambios para quien ya llamaba a esta función).

        Modos:
          - "ollama":       solo intenta Ollama. No hace fallback.
          - "huggingface":  solo intenta HuggingFace. No hace fallback.
          - "auto" (default): Ollama primero (uso local con GPU),
                               si falla cae a HuggingFace.
        """
        if system_prompt is None:
            system_prompt = self.get_system_prompt()

        # Modo forzado: solo Ollama (útil para debug local)
        if self.llm_provider == "ollama":
            try:
                return self.call_ollama(user_input, system_prompt)
            except Exception as e:
                logger.error(f"❌ OLLAMA falló: {e}")
                return f"ERROR_OLLAMA: {e}"

        # Modo forzado: solo HuggingFace (recomendado en HF Spaces,
        # donde no existe un Ollama al que conectarse)
        if self.llm_provider == "huggingface":
            try:
                return self.call_huggingface(user_input, system_prompt)
            except Exception as e:
                logger.error(f"❌ HuggingFace falló: {e}")
                return f"ERROR_HF: {e}"

        # Modo "auto": Ollama primero, fallback a HuggingFace
        try:
            logger.info("🔗 Intentando OLLAMA local...")
            return self.call_ollama(user_input, system_prompt)
        except Exception as e:
            logger.warning(f"⚠️  OLLAMA falló ({type(e).__name__}: {e}), usando HuggingFace")
            try:
                return self.call_huggingface(user_input, system_prompt)
            except Exception as e2:
                logger.error(f"❌ HuggingFace también falló: {e2}")
                return "ERROR: Ambos LLMs fallaron"
    
    def call_huggingface(self, user_input: str, system_prompt: str = None) -> str:
        """
        Llamar a HuggingFace vía Inference Providers (Paso 6).
        El método soportado activamente es chat.completions.create()
        con mensajes en formato chat (role/content), igual que OpenAI.
        """
        if system_prompt is None:
            system_prompt = self.get_system_prompt()

        try:
            from huggingface_hub import InferenceClient

            client = InferenceClient(
                api_key=self.hf_token,
                provider="auto",  # HF elige el proveedor que tenga el modelo disponible
            )

            response = client.chat.completions.create(
                model=self.hf_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_input},
                ],
                max_tokens=200,
                temperature=0.1,
            )

            command = response.choices[0].message.content
            return command.strip() if command else "ERROR_HF_EMPTY_RESPONSE"

        except Exception as e:
            logger.error(f"Error en HuggingFace: {e}")
            return f"ERROR_HF: {e}"
    
    def call_ollama(self, user_input: str, system_prompt: str = None) -> str:
        """Llamar a OLLAMA local"""
        import requests
        import json

        if system_prompt is None:
            system_prompt = self.get_system_prompt()

        prompt = system_prompt + "\n\nSolicitud del usuario: " + user_input
        
        response = requests.post(
            f"{self.ollama_url}/api/generate",
            json={
                "model": self.ollama_model,
                "prompt": prompt,
                "stream": True,
                "temperature": 0.1,
            },
            # (connect_timeout, read_timeout) configurables vía .env.
            # connect corto = falla rápido si Ollama no está corriendo.
            # read más largo = da tiempo a que la GPU genere la respuesta.
            timeout=(self.ollama_connect_timeout, self.ollama_read_timeout),
            stream=True
        )
        
        result = ""
        for line in response.iter_lines():
            if line:
                chunk = json.loads(line)
                # FIX (Paso 9): si Ollama no puede generar (ej: el modelo
                # configurado en LLM_MODEL no está descargado), responde
                # con {"error": "..."} en vez de {"response": "..."}.
                # Antes esto se ignoraba silenciosamente (chunk.get
                # devolvía "") y el comando quedaba vacío, ejecutando
                # subprocess.run("") que "funciona" sin hacer nada.
                if "error" in chunk:
                    raise RuntimeError(
                        f"Ollama devolvió error (¿modelo '{self.ollama_model}' "
                        f"no descargado? probá 'ollama pull {self.ollama_model}'): "
                        f"{chunk['error']}"
                    )
                result += chunk.get("response", "")
        
        return result.strip()
    
    # ==================== FILESYSTEM TRACKING ====================
    
    def get_filesystem_state(self) -> Dict:
        """
        Obtener estado actual del filesystem (archivos Y carpetas).

        Cada carpeta se guarda con un marcador especial "__DIR__" en vez de hash/size (no aplica a
        directorios), para poder diferenciarla de un archivo en el diff.
        """
        state = {}
        try:
            for root, dirs, files in os.walk(self.workspace):
                for d in dirs:
                    path = os.path.join(root, d)
                    state[path] = {"type": "dir"}
                for file in files:
                    path = os.path.join(root, file)
                    try:
                        state[path] = {
                            "type": "file",
                            "size": os.path.getsize(path),
                            "mtime": os.path.getmtime(path),
                            "hash": self.hash_file(path)
                        }
                    except:
                        pass
        except:
            pass
        return state
    
    def hash_file(self, path: str) -> str:
        """Calcular hash MD5 de archivo"""
        try:
            return hashlib.md5(open(path, 'rb').read()).hexdigest()
        except:
            return ""
    
    def diff_created(self, before: Dict, after: Dict) -> List[str]:
        """Archivos creados"""
        return [f for f in after if f not in before]
    
    def diff_modified(self, before: Dict, after: Dict) -> List[str]:
        """Archivos modificados (las carpetas no aplican, no tienen hash)"""
        return [
            f for f in after
            if f in before
            and after[f].get("type") == "file"
            and after[f].get("hash") != before[f].get("hash")
        ]
    
    def diff_deleted(self, before: Dict, after: Dict) -> List[str]:
        """Archivos eliminados"""
        return [f for f in before if f not in after]

    # ==================== RESPUESTA EN LENGUAJE NATURAL ====================

    def explain_result(self, user_input: str, command: str, exit_code: int, output: str) -> str:
        """
        Segunda llamada al LLM (Paso 10): interpreta lo que pasó y arma
        una respuesta corta en lenguaje natural, en vez de dejar que el
        usuario tenga que leer output crudo de bash.

        Se llama SIEMPRE que el comando se haya ejecutado (no en los
        casos de error temprano, que ya devuelven un mensaje claro).
        Si esta llamada al LLM falla, cae a un mensaje genérico en vez
        de romper la respuesta principal.
        """
        context = (
            f"Pedido original del usuario: {user_input}\n"
            f"Comando ejecutado: {command}\n"
            f"exit_code: {exit_code}\n"
            f"Output:\n{output[:800] if output else '(sin salida)'}"
        )
        try:
            respuesta = self.call_llm(context, system_prompt=self.get_explanation_prompt())
            respuesta = respuesta.strip()
            # Si la segunda llamada también falla (mismo tipo de error que
            # la generación de comando: modelo caído, timeout, etc.), no
            # dejamos pasar un "ERROR_OLLAMA: ..." como si fuera la
            # respuesta al usuario — usamos un fallback genérico.
            if not respuesta or respuesta.startswith("ERROR"):
                raise RuntimeError(respuesta or "respuesta vacía")
            return respuesta
        except Exception as e:
            logger.warning(f"⚠️  No se pudo generar respuesta en lenguaje natural: {e}")
            return "✅ Listo" if exit_code == 0 else f"❌ Ocurrió un error (exit_code={exit_code})"

    # ==================== COMMAND EXECUTION ====================
    
    def execute_command(self, user_input: str) -> Tuple[str, int, str]:
        """
        Ejecutar comando con tracking de contexto.

        FIX (Paso 10): devuelve 3 valores en vez de 2:
          (respuesta_natural, exit_code, output_crudo)
        En los casos de error temprano (LLM caído, CANNOT_DO_THIS, etc.)
        el output_crudo va vacío porque nunca se llegó a ejecutar nada.
        """
        
        # Generar comando (usa HF si disponible, sino OLLAMA)
        command = self.call_llm(user_input)

        # FIX (Paso 11): antes, si el LLM devolvía CANNOT_DO_THIS o ERROR,
        # no quedaba NINGÚN rastro en los logs de qué había pedido el
        # usuario ni qué devolvió el LLM. Imposible diagnosticar falsos
        # negativos (el LLM diciendo "no entendí" para algo que sí podía
        # hacer) sin este log.
        logger.info(f"📝 Pedido del usuario: {user_input!r} → LLM respondió: {command!r}")
        
        if command.startswith("ERROR"):
            return f"❌ {command}", 1, ""
        
        if command == "CANNOT_DO_THIS":
            return "🤔 No entendí ese pedido, o todavía no tengo esa capacidad. Probá con algo más específico (ej: 'crea archivo.txt', 'borra carpeta').", 1, ""

        # Un comando vacío/solo espacios
        # ejecutado con subprocess.run(shell=True) "funciona" (exit_code 0)
        # sin hacer nada, generando un falso ✅. Nunca debería llegar acá
        # vacío (call_ollama ahora lanza error en vez de devolver ""), pero
        # se valida igual por si otro proveedor tiene el mismo problema.
        if not command.strip():
            return "❌ El LLM devolvió una respuesta vacía (no se ejecutó nada).", 1, ""

        # Guardar estado ANTES
        before_state = self.get_filesystem_state()
        
        # Ejecutar comando
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=self.workspace
            )
            output = result.stdout + result.stderr
            exit_code = result.returncode
        except subprocess.TimeoutExpired:
            output = "TIMEOUT: Comando tardó más de 30 segundos"
            exit_code = 1
        except Exception as e:
            output = f"ERROR: {e}"
            exit_code = 1
        
        # Guardar estado DESPUÉS
        after_state = self.get_filesystem_state()

        files_deleted = self.diff_deleted(before_state, after_state)

        # Log del resultado real (esto es lo que faltaba para diagnosticar).
        # Se loggea SIEMPRE, no solo en error, porque "exit_code 0" no
        # garantiza que el comando haya hecho lo esperado (ej: un rm/find
        # mal armado puede salir con éxito sin borrar lo que debía).
        logger.info(
            f"📋 Resultado | exit_code={exit_code} | "
            f"borrados={files_deleted} | output={output[:200]!r}"
        )
        
        # Registrar en historial
        entry = {
            "timestamp": datetime.now().isoformat(),
            "command": command,
            "result": "✅" if exit_code == 0 else "❌",
            "exit_code": exit_code,
            "files_created": self.diff_created(before_state, after_state),
            "files_modified": self.diff_modified(before_state, after_state),
            "files_deleted": files_deleted,
            "cwd": self.workspace,
            "output": output[:300]  # Primeros 300 caracteres
        }
        
        self.historial.append(entry)
        
        # Guardar backup para revertir
        self.backups[len(self.historial)] = {
            "before": before_state,
            "after": after_state,
            "entry": entry
        }

        # Segunda llamada al LLM: interpretar el resultado (Paso 10).
        respuesta = self.explain_result(user_input, command, exit_code, output)

        return respuesta, exit_code, output
    
    # ==================== UNDO FUNCTIONALITY ====================
    
    def undo_last(self) -> str:
        """Revertir el último comando"""
        if not self.historial:
            return "❌ No hay comandos para deshacer"
        
        last_idx = len(self.historial)
        if last_idx not in self.backups:
            return "❌ No hay información para deshacer este comando"
        
        last_cmd = self.historial[-1]
        backup = self.backups[last_idx]
        
        # Restaurar archivos eliminados
        for file in last_cmd["files_deleted"]:
            try:
                if os.path.exists(file):
                    continue  # Ya existe
                # Si se eliminó, no podemos restaurar sin backup real
                print(f"⚠️  No se puede restaurar {file} (sin backup)")
            except:
                pass
        
        # Eliminar archivos creados
        for file in last_cmd["files_created"]:
            try:
                if os.path.isfile(file):
                    os.remove(file)
                    print(f"  Eliminado: {file}")
            except:
                pass
        
        # Nota: Revertir modificaciones requiere backups complejos
        # Por ahora solo eliminamos lo que se creó
        
        # Remover del historial
        self.historial.pop()
        
        return "✅ Comando revertido (se eliminaron archivos creados)"
    
    # ==================== VALIDATORS ====================
    
    def validate_json(self, file_path: str) -> Tuple[bool, str]:
        """Validar JSON"""
        try:
            filepath = file_path if file_path.startswith("/") else os.path.join(self.workspace, file_path)
            with open(filepath) as f:
                json.load(f)
            return True, "✅ JSON válido"
        except FileNotFoundError:
            return False, f"❌ Archivo no encontrado: {file_path}"
        except json.JSONDecodeError as e:
            return False, f"❌ JSON inválido: {e}"
        except Exception as e:
            return False, f"❌ Error: {e}"
    
    def validate_csv(self, file_path: str) -> Tuple[bool, str]:
        """Validar CSV"""
        try:
            filepath = file_path if file_path.startswith("/") else os.path.join(self.workspace, file_path)
            with open(filepath) as f:
                csv.Sniffer().sniff(f.read(1024))
            return True, "✅ CSV válido"
        except FileNotFoundError:
            return False, f"❌ Archivo no encontrado: {file_path}"
        except Exception as e:
            return False, f"❌ CSV inválido: {e}"
    
    # ==================== STATISTICS ====================
    
    def get_statistics(self) -> Dict:
        """Estadísticas del workspace"""
        try:
            files = glob.glob(f"{self.workspace}/**/*", recursive=True)
            files = [f for f in files if os.path.isfile(f)]
            
            total_size = sum(os.path.getsize(f) for f in files)
            total_lines = 0
            
            for f in files:
                try:
                    total_lines += sum(1 for _ in open(f))
                except:
                    pass
            
            # Archivo más grande
            largest_file = None
            largest_size = 0
            for f in files:
                size = os.path.getsize(f)
                if size > largest_size:
                    largest_size = size
                    largest_file = f
            
            # Tipos de archivos
            file_types = {}
            for f in files:
                ext = os.path.splitext(f)[1] or "sin_extensión"
                file_types[ext] = file_types.get(ext, 0) + 1
            
            return {
                "total_files": len(files),
                "total_size": f"{total_size / 1024:.1f}KB",
                "total_lines": total_lines,
                "largest_file": largest_file or "N/A",
                "largest_size": f"{largest_size / 1024:.1f}KB" if largest_file else "N/A",
                "file_types": file_types
            }
        except Exception as e:
            return {"error": str(e)}
    
    # ==================== DISPLAY FUNCTIONS ====================
    
    def show_history(self, limit: int = 10):
        """Mostrar últimos comandos del historial"""
        if not self.historial:
            print("No hay historial")
            return
        
        print(f"\n📋 Últimos {min(limit, len(self.historial))} comandos:")
        print("─" * 80)
        
        for idx, h in enumerate(self.historial[-limit:], 1):
            timestamp = h["timestamp"].split("T")[1][:5]  # HH:MM
            print(f"[{timestamp}] {h['command'][:60]:60} {h['result']}")
            
            if h["files_created"]:
                for f in h["files_created"]:
                    print(f"     ✨ Creado: {os.path.basename(f)}")
            if h["files_deleted"]:
                for f in h["files_deleted"]:
                    print(f"     🗑️  Eliminado: {os.path.basename(f)}")
        
        print("─" * 80)


# ==================== MAIN LOOP ====================

def main():
    """Loop interactivo principal"""
    
    print("\n" + "=" * 80)
    print("🤖 CHATBOT LINUX - MEJORADO (con historial, undo, validadores)")
    print("=" * 80)
    print("""
Soy un chatbot que ejecuta comandos Linux en tiempo real.

TODO se guarda en: /app/workspace/

Comandos especiales:
  • exit/quit/salir → Terminar
  • undo → Deshacer último comando
  • history → Ver últimos comandos
  • stats → Ver estadísticas
  • validate json archivo.json → Validar JSON
  • validate csv archivo.csv → Validar CSV

Ejemplos de qué pedir:
  • crea un archivo llamado test.txt
  • busca la palabra "hola" en todos los archivos
  • dame estadísticas de los archivos
  • compara archivo1.txt con archivo2.txt
  • reemplaza "viejo" por "nuevo" en datos.txt
  • valida que config.json sea JSON válido

""")
    print("=" * 80 + "\n")
    
    agent = ImprovedAgent()
    
    while True:
        try:
            # Leer input
            user_input = input("> ").strip()
            
            if not user_input:
                continue
            
            # Salir
            if user_input.lower() in ['exit', 'quit', 'salir']:
                print("\n👋 ¡Hasta luego!\n")
                break
            
            # Historial
            if user_input.lower() == 'history':
                agent.show_history()
                continue
            
            # Estadísticas
            if user_input.lower() == 'stats':
                print("\n📊 Estadísticas:")
                stats = agent.get_statistics()
                for key, value in stats.items():
                    print(f"  {key}: {value}")
                print()
                continue
            
            # Revertir
            if user_input.lower() == 'undo':
                print(agent.undo_last())
                print()
                continue
            
            # Validar JSON
            if user_input.lower().startswith('validate json '):
                file_path = user_input.replace('validate json ', '').strip()
                success, msg = agent.validate_json(file_path)
                print(msg)
                print()
                continue
            
            # Validar CSV
            if user_input.lower().startswith('validate csv '):
                file_path = user_input.replace('validate csv ', '').strip()
                success, msg = agent.validate_csv(file_path)
                print(msg)
                print()
                continue
            
            # Comando normal
            print()
            output, exit_code = agent.execute_command(user_input)
            
            # Mostrar resultado
            if exit_code == 0:
                print("✅ Éxito")
            else:
                print(f"⚠️  Exit code: {exit_code}")
            
            if output:
                print("\n📋 Resultado:")
                print(output)
            
            print()
        
        except KeyboardInterrupt:
            print("\n\n👋 ¡Hasta luego!\n")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}\n")


if __name__ == "__main__":
    main()