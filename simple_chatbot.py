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
  docker-compose run -it soma-linux python simple_chatbot_improved.py
  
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

logging.basicConfig(
    level=logging.WARNING,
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
        
        self.ollama_url = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434")
        self.model = os.getenv("LLM_MODEL", "mistral")
    
    # ==================== PROMPT MEJORADO ====================
    
    def get_system_prompt(self) -> str:
        """Prompt mejorado con operaciones avanzadas"""
        return """Eres un asistente Linux experto especializado en /app/workspace/.

OPERACIONES QUE PUEDES HACER:

1. CREAR/BORRAR
   - Crear archivos: touch, echo, cat
   - Borrar archivos: rm
   - Crear/borrar directorios: mkdir, rmdir, rm -rf
   - Navegar carpetas: cd (pero siempre en /app/workspace/)

2. BUSCAR Y FILTRAR
   - Buscar texto en archivos: grep
   - Buscar archivos: find
   - Contar líneas: wc

3. TRANSFORMAR CONTENIDO
   - Reemplazar texto: sed
   - Procesar líneas: awk
   - Concatenar: cat

4. COMPARAR
   - Diferencias: diff
   - Listar: ls, tree

5. VALIDAR
   - JSON: python -m json.tool
   - CSV: Verificar estructura
   - Archivos: file

6. ESTADÍSTICAS
   - Contar archivos: find | wc
   - Tamaño total: du
   - Contar líneas: wc -l

IMPORTANTE:
- RUTA BASE: /app/workspace/ (SIEMPRE)
- DEVUELVE: SOLO EL COMANDO (una línea, sin explicaciones)
- MARKDOWN: NO uses backticks ni markdown
- IMPOSIBLE: Si no puedes hacerlo, devuelve exactamente: CANNOT_DO_THIS
- COMANDO: Un solo comando por vez

EJEMPLOS DE RESPUESTAS:

Usuario: busca la palabra "error" en todos los archivos
Respuesta: grep -r "error" /app/workspace/

Usuario: dame estadísticas de los archivos
Respuesta: find /app/workspace -type f | wc -l

Usuario: valida que datos.json sea JSON válido
Respuesta: python -m json.tool /app/workspace/datos.json > /dev/null

Usuario: compara archivo1 con archivo2
Respuesta: diff /app/workspace/archivo1.txt /app/workspace/archivo2.txt

Usuario: reemplaza "viejo" por "nuevo" en datos.txt
Respuesta: sed -i 's/viejo/nuevo/g' /app/workspace/datos.txt

Usuario: crea un archivo llamado test.txt
Respuesta: touch /app/workspace/test.txt

Usuario: lista todos los archivos .json
Respuesta: find /app/workspace -name "*.json" -type f

Usuario: muestra el contenido de archivo.txt
Respuesta: cat /app/workspace/archivo.txt

Usuario: copia archivo.txt a backup.txt
Respuesta: cp /app/workspace/archivo.txt /app/workspace/backup.txt

Usuario: renombra archivo.txt a nuevo_archivo.txt
Respuesta: mv /app/workspace/archivo.txt /app/workspace/nuevo_archivo.txt

NO HAGAS:
- ❌ Salir de /app/workspace/
- ❌ Acceder a /root/ o directorios del sistema
- ❌ Instalar paquetes (apt, pip)
- ❌ Cambiar permisos del sistema
- ❌ Ejecutar comandos interactivos
"""
    
    # ==================== OLLAMA INTEGRATION ====================
    
    def call_ollama(self, user_input: str) -> str:
        """Llamar a OLLAMA para generar comando"""
        try:
            import requests
            
            prompt = self.get_system_prompt() + "\n\nSolicitud del usuario: " + user_input
            
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "temperature": 0.1,
                },
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                command = result.get("response", "").strip()
                return command
            else:
                return f"ERROR_OLLAMA_{response.status_code}"
        
        except Exception as e:
            return f"ERROR: {e}"
    
    # ==================== FILESYSTEM TRACKING ====================
    
    def get_filesystem_state(self) -> Dict:
        """Obtener estado actual del filesystem"""
        state = {}
        try:
            for root, dirs, files in os.walk(self.workspace):
                for file in files:
                    path = os.path.join(root, file)
                    try:
                        state[path] = {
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
        """Archivos modificados"""
        return [f for f in after if f in before and after[f]["hash"] != before[f]["hash"]]
    
    def diff_deleted(self, before: Dict, after: Dict) -> List[str]:
        """Archivos eliminados"""
        return [f for f in before if f not in after]
    
    # ==================== COMMAND EXECUTION ====================
    
    def execute_command(self, user_input: str) -> Tuple[str, int]:
        """Ejecutar comando con tracking de contexto"""
        
        # Generar comando
        command = self.call_ollama(user_input)
        
        if command.startswith("ERROR"):
            return f"❌ {command}", 1
        
        if command == "CANNOT_DO_THIS":
            return "❌ No pude generar un comando válido para esa solicitud.", 1
        
        print(f"🔧 Comando: {command}")
        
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
        
        # Registrar en historial
        entry = {
            "timestamp": datetime.now().isoformat(),
            "command": command,
            "result": "✅" if exit_code == 0 else "❌",
            "exit_code": exit_code,
            "files_created": self.diff_created(before_state, after_state),
            "files_modified": self.diff_modified(before_state, after_state),
            "files_deleted": self.diff_deleted(before_state, after_state),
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
        
        return output, exit_code
    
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