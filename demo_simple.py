#!/usr/bin/env python3
"""
SOMA LINUX - DEMO CON OLLAMA LOCAL
====================================

Este script evalúa SOMA Linux usando OLLAMA (modelo local).

NO necesita:
  ❌ OpenAI API key
  ❌ Anthropic API key
  ❌ Internet

Necesita:
  ✅ OLLAMA instalado y corriendo en localhost:11434
  ✅ Un modelo (ej: mistral, llama2)

Instalación de OLLAMA:
  1. Descargar desde ollama.ai
  2. ollama pull mistral
  3. ollama serve (en otra terminal)
  4. Ejecutar este script

Qué modelo usar:
  - mistral (recomendado): rápido y bueno
  - llama2 (alternativa): más grandes pero más lento
  - neural-chat (ligero)
"""

import requests
import json
import logging
from typing import List, Dict

# Importar SOMA
from core.linux.sandbox import Sandbox
from core.linux.executor import Executor
from core.linux.verifier import Verifier
from core.linux_agent import LinuxAgent
from core.linux_simulation import LinuxSimulation
from core.linux_evals import LinuxEvals

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ============================================================================
# AGENTE OLLAMA LOCAL
# ============================================================================

class OllamaAgent(LinuxAgent):
    """
    Agente que usa OLLAMA local para decidir comandos.
    
    NO hace llamadas a APIs remotas.
    Usa el modelo local corriendo en localhost:11434.
    """
    
    def __init__(self, sandbox, executor, verifier, model: str = "mistral"):
        """
        Args:
            model: nombre del modelo en OLLAMA (ej: mistral, llama2)
        """
        super().__init__(sandbox, executor, verifier)
        self.model = model
        self.ollama_url = "http://localhost:11434"
        
        logger.info(f"OllamaAgent initialized with model: {model}")
        
        # Verificar que OLLAMA está disponible
        try:
            response = requests.get(f"{self.ollama_url}/api/tags", timeout=5)
            if response.status_code == 200:
                logger.info("✅ OLLAMA disponible en localhost:11434")
            else:
                raise Exception("OLLAMA no responde")
        except Exception as e:
            logger.error(f"❌ OLLAMA no disponible: {e}")
            logger.error("   Instala OLLAMA: ollama.ai")
            logger.error("   Ejecuta: ollama serve")
            raise
    
    def _decide_command(self, task_spec: Dict, history: List[str]) -> str:
        """
        Usa OLLAMA local para decidir qué comando ejecutar.
        
        Args:
            task_spec: especificación de tarea
            history: intentos previos fallidos
        
        Returns:
            Comando bash a ejecutar
        """
        
        # Construir prompt
        goal = task_spec.get("goal", "")
        target = task_spec.get("target", "")
        task_type = task_spec.get("type", "")
        
        prompt = f"""Eres un experto en Linux. Tu tarea es ejecutar SOLO un comando bash.

Objetivo: {goal}
Target: {target}
Tipo: {task_type}

Intentos previos fallidos:
{chr(10).join(history[-3:]) if history else 'ninguno'}

Responde SOLO con el comando bash exacto, sin explicación, sin comillas, sin markdown.
El comando debe ser una sola línea.
Comando:"""
        
        try:
            logger.info(f"📝 Pidiendo a OLLAMA ({self.model})...")
            
            # Llamar a OLLAMA
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "temperature": 0.3,
                    "num_predict": 50
                },
                timeout=30
            )
            
            if response.status_code != 200:
                logger.error(f"OLLAMA error: {response.status_code}")
                return "echo 'Error en OLLAMA'"
            
            result = response.json()
            command = result.get("response", "").strip()
            
            # Limpiar comando
            command = command.split('\n')[0].strip()  # Solo primera línea
            command = command.replace('```', '')  # Quitar markdown si hay
            command = command.replace('"', '')  # Quitar comillas extra
            
            if not command:
                command = "echo 'No se generó comando'"
            
            logger.info(f"💬 OLLAMA respondió: {command[:60]}...")
            return command
        
        except requests.exceptions.ConnectionError:
            logger.error("❌ No se pudo conectar a OLLAMA en localhost:11434")
            logger.error("   Asegúrate de ejecutar: ollama serve")
            return "echo 'OLLAMA no disponible'"
        except Exception as e:
            logger.error(f"Error en OLLAMA: {e}")
            return "echo 'Error en OLLAMA'"


# ============================================================================
# MAIN DEMO
# ============================================================================

def main():
    """Ejecuta demo con OLLAMA local."""
    
    print("\n" + "="*80)
    print("🚀 SOMA LINUX - DEMO CON OLLAMA LOCAL")
    print("="*80)
    
    print("""
    Esto evalúa SOMA Linux usando OLLAMA (modelo local).
    
    NO necesita:
      ❌ OpenAI API key
      ❌ Anthropic API key
      ❌ Internet
    
    Necesita:
      ✅ OLLAMA corriendo: ollama serve
      ✅ Modelo descargado: ollama pull mistral
    """)
    
    try:
        # ====================================================================
        # PASO 1: Crear Sandbox
        # ====================================================================
        print("\n1️⃣  CREAR SANDBOX")
        print("-" * 80)
        
        sandbox = Sandbox(mode="local")
        sandbox.start()
        print(f"✅ Sandbox creado")
        
        # ====================================================================
        # PASO 2: Crear Pipeline
        # ====================================================================
        print("\n2️⃣  CREAR PIPELINE (7 CAPAS)")
        print("-" * 80)
        
        executor = Executor(sandbox)
        verifier = Verifier(sandbox)
        
        # Crear agente OLLAMA (SIN OpenAI, SIN Anthropic)
        agent = OllamaAgent(
            sandbox=sandbox,
            executor=executor,
            verifier=verifier,
            model="mistral"  # o "llama2"
        )
        print("✅ OllamaAgent creado (modelo local)")
        
        simulation = LinuxSimulation(agent)
        evals = LinuxEvals(simulation)
        print("✅ Pipeline de 7 capas creado")
        
        # ====================================================================
        # PASO 3: Definir Tareas Personalizadas
        # ====================================================================
        print("\n3️⃣  TAREAS PERSONALIZADAS")
        print("-" * 80)
        
        # Tareas simples para OLLAMA local
        custom_tasks = [
            {
                "goal": "crear archivo de prueba",
                "target": "/app/workspace/demo_ollama.txt",
                "expected_content": "hola mundo",
                "type": "file"
            },
            {
                "goal": "crear directorio de datos",
                "target": "/app/workspace/datos_ollama",
                "type": "directory"
            }
        ]
        
        print(f"✅ {len(custom_tasks)} tareas definidas")
        
        # ====================================================================
        # PASO 4: Ejecutar Evaluación
        # ====================================================================
        print("\n4️⃣  EJECUTAR EVALUACIÓN")
        print("-" * 80)
        print("(Esto puede tomar 30-60 segundos mientras OLLAMA genera respuestas)")
        
        result = evals.run_benchmark(custom_tasks, save_baseline=True)
        
        # ====================================================================
        # PASO 5: Mostrar Resultados
        # ====================================================================
        print("\n5️⃣  RESULTADOS")
        print("-" * 80)
        
        print(f"\n📊 SCORE: {result['overall_score']:.1%}")
        print(f"📊 STATUS: {result['status']}")
        
        metrics = result.get('current_metrics', {})
        print(f"\n📈 MÉTRICAS:")
        print(f"   Success Rate: {metrics.get('success_rate', 0):.1%}")
        print(f"   Avg Attempts: {metrics.get('avg_attempts', 0):.1f}")
        print(f"   Confidence: {metrics.get('avg_confidence', 0):.1%}")
        print(f"   Total Time: {metrics.get('total_time', 0):.1f}s")
        
        # ====================================================================
        # PASO 6: Reporte
        # ====================================================================
        print("\n6️⃣  REPORTE")
        print("-" * 80)
        print(result.get('report', ''))
        
        # ====================================================================
        # PASO 7: Limpiar
        # ====================================================================
        print("\n7️⃣  CLEANUP")
        print("-" * 80)
        
        sandbox.teardown()
        print("✅ Sandbox destruido")
        
        # ====================================================================
        # RESUMEN
        # ====================================================================
        print("\n" + "="*80)
        print("✅ DEMO COMPLETADA CON ÉXITO")
        print("="*80)
        
        print(f"""
✨ RESUMEN:

  ✅ OLLAMA Local funcionando
  ✅ SOMA Linux evaluó tareas
  ✅ Score: {result['overall_score']:.1%}
  ✅ Status: {result['status']}
  ✅ Sin API keys, sin internet
  
PRÓXIMOS PASOS:

  1. Cambiar "mistral" por otro modelo:
     agent = OllamaAgent(..., model="llama2")
  
  2. Agregar más tareas personalizadas
  
  3. Integrar en CI/CD pipeline
  
  4. Monitorear performance en el tiempo

¡SOMA Linux con OLLAMA Local está funcionando! 🚀
        """)
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\n💡 Soluciones:")
        print("   1. Verificar que OLLAMA está corriendo:")
        print("      ollama serve")
        print("   2. Descargar modelo:")
        print("      ollama pull mistral")
        print("   3. Verificar que OLLAMA escucha en localhost:11434:")
        print("      curl http://localhost:11434/api/tags")
        raise


if __name__ == "__main__":
    main()