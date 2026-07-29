#!/usr/bin/env python3
"""
SOMA LINUX + OLLAMA - SCRIPT SIMPLE
====================================

Usa OLLAMA que ya está corriendo en tu máquina.
Docker accede a través de host.docker.internal

Ejecutar:
  docker-compose run soma-linux python run_with_ollama.py
"""

import os
import sys
import logging
from typing import List, Dict

# Importar SOMA
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor
from core.linux.verifier import Verifier
from core.linux_agent import LinuxAgent
from core.linux_simulation import LinuxSimulation
from core.linux_evals import LinuxEvals

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class OllamaAgent(LinuxAgent):
    """Agente que usa OLLAMA local a través de host.docker.internal"""
    
    def __init__(self, sandbox, executor, verifier):
        super().__init__(sandbox, executor, verifier)
        
        # Leer URL de entorno (configurada en docker-compose.yml)
        self.ollama_url = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434")
        self.model = os.getenv("LLM_MODEL", "qwen2.5:14b")
        
        logger.info(f"✅ OLLAMA URL: {self.ollama_url}")
        logger.info(f"✅ Model: {self.model}")
        
        # Verificar conexión
        try:
            import requests
            response = requests.get(f"{self.ollama_url}/api/tags", timeout=5)
            if response.status_code == 200:
                logger.info("✅ OLLAMA conectado exitosamente")
            else:
                logger.error(f"❌ OLLAMA no responde: {response.status_code}")
                raise Exception("OLLAMA no disponible")
        except Exception as e:
            logger.error(f"❌ Error conectando a OLLAMA: {e}")
            logger.error("\n💡 Soluciones:")
            logger.error("   • Asegúrate que OLLAMA está corriendo: ollama serve")
            logger.error("   • Modelo debe estar descargado: ollama pull qwen2.5:14b")
            raise
    
    def _decide_command(self, task_spec: Dict, history: List[str]) -> str:
        """OLLAMA decide qué comando ejecutar"""
        import requests
        
        goal = task_spec.get("goal", "")
        target = task_spec.get("target", "")
        task_type = task_spec.get("type", "")
        
        prompt = f"""Eres experto en Linux. Tu tarea es SOLO ejecutar UN comando bash.

Objetivo: {goal}
Target: {target}
Tipo: {task_type}

Intentos previos fallidos:
{chr(10).join(history[-2:]) if history else 'ninguno'}

Responde SOLO con el comando bash, sin explicación.
Comando:"""
        
        try:
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "temperature": 0.3,
                    "num_predict": 50
                },
                timeout=60
            )
            
            if response.status_code != 200:
                logger.error(f"OLLAMA error: {response.status_code}")
                return "echo 'Error OLLAMA'"
            
            command = response.json().get("response", "").strip()
            command = command.split('\n')[0].strip()  # Solo primera línea
            command = command.replace('```', '')  # Quitar markdown
            
            if not command:
                command = "echo 'No se generó comando'"
            
            logger.info(f"💬 OLLAMA: {command[:50]}...")
            return command
        
        except requests.exceptions.Timeout:
            logger.error("⏱️  Timeout esperando OLLAMA")
            return "echo 'OLLAMA timeout'"
        except Exception as e:
            logger.error(f"❌ Error OLLAMA: {e}")
            return "echo 'Error en OLLAMA'"


def main():
    """Ejecuta SOMA con OLLAMA"""
    
    print("\n" + "="*80)
    print("🚀 SOMA LINUX + OLLAMA (Docker → Host)")
    print("="*80)
    
    try:
        # 1. Crear Sandbox
        print("\n1️⃣  CREAR SANDBOX")
        print("-" * 80)
        sandbox = Sandbox(mode="local")
        sandbox.start()
        print("✅ Sandbox creado")
        
        # 2. Crear Pipeline
        print("\n2️⃣  CREAR PIPELINE (7 CAPAS)")
        print("-" * 80)
        
        executor = Executor(sandbox)
        verifier = Verifier(sandbox)
        agent = OllamaAgent(sandbox, executor, verifier)
        
        simulation = LinuxSimulation(agent)
        evals = LinuxEvals(simulation)
        print("✅ Pipeline listo")
        
        # 3. Definir tareas
        print("\n3️⃣  TAREAS")
        print("-" * 80)
        
        tasks = [
            {
                "goal": "crear archivo de test con OLLAMA",
                "target": "/app/workspace/ollama_test.txt",
                "expected_content": "OLLAMA + SOMA Linux",
                "type": "file"
            },
            {
                "goal": "crear directorio de datos",
                "target": "/app/workspace/ollama_datos",
                "type": "directory"
            }
        ]
        
        print(f"✅ {len(tasks)} tareas definidas")
        
        # 4. Evaluar
        print("\n4️⃣  EJECUTAR EVALUACIÓN")
        print("-" * 80)
        print("(Esperando respuestas de OLLAMA...)")
        
        result = evals.run_benchmark(tasks, save_baseline=True)
        
        # 5. Resultados
        print("\n5️⃣  RESULTADOS")
        print("-" * 80)
        
        score = result['overall_score']
        status = result['status']
        
        print(f"\n📊 SCORE: {score:.1%}")
        print(f"📊 STATUS: {status}")
        
        metrics = result.get('current_metrics', {})
        print(f"\n📈 MÉTRICAS:")
        print(f"   Success Rate: {metrics.get('success_rate', 0):.1%}")
        print(f"   Avg Attempts: {metrics.get('avg_attempts', 0):.1f}")
        print(f"   Confidence: {metrics.get('avg_confidence', 0):.1%}")
        print(f"   Total Time: {metrics.get('total_time', 0):.1f}s")
        
        # 6. Reporte
        print("\n6️⃣  REPORTE")
        print("-" * 80)
        print(result.get('report', ''))
        
        # 7. Cleanup
        print("\n7️⃣  CLEANUP")
        print("-" * 80)
        sandbox.teardown()
        print("✅ Sandbox destruido")
        
        # Resumen
        print("\n" + "="*80)
        print("✅ SOMA + OLLAMA FUNCIONANDO")
        print("="*80)
        
        print(f"""
✨ ÉXITO:

  • Docker accedió a OLLAMA en host.docker.internal
  • OLLAMA generó respuestas
  • SOMA evaluó tareas
  • Score: {score:.1%}
  • Status: {status}

🚀 ¡SOMA Linux + OLLAMA Local en Docker funcionando!
        """)
        
        sandbox.teardown()
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        logger.error(f"Traceback:", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
