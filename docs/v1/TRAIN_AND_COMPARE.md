# 🎓 ENTRENAR Y COMPARAR AGENTE OLLAMA

---

## 🎯 OBJETIVO

Entrenar un agente LLM para ejecutar comandos Linux y mejorar su score iterativamente.

```
Baseline: 50% → Iteración 1: 60% → Iteración 2: 75% → Meta: 80%+
```

---

## 📋 FLUJO GENERAL

```
1. PRIMERA EJECUCIÓN (Baseline)
   └─ docker-compose run soma-linux python train_ollama_agent.py
   └─ Genera: logs/run_train_*.txt, data/baseline_*.json
   └─ Score guardado para comparación futura

2. ANALIZAR RESULTADOS
   └─ python tools/analyze_logs.py
   └─ Ver: Score, errores, tareas fallidas

3. HACER CAMBIOS
   └─ Editar train_ollama_agent.py (mejorar prompt)
   └─ Editar .env (cambiar parámetros)
   └─ Editar tareas (simplificar o cambiar)

4. SEGUNDA EJECUCIÓN
   └─ docker-compose run soma-linux python train_ollama_agent.py
   └─ Genera: nuevo baseline, compara con anterior

5. COMPARAR PROGRESO
   └─ python tools/analyze_logs.py --compare
   └─ Ver: Score anterior vs actual, mejora %

6. ITERAR
   └─ Repetir pasos 3-5 hasta meta (80%+)
```

---

## 🚀 PASO 1: PRIMERA EJECUCIÓN (BASELINE)

### Comando

```bash
docker-compose run soma-linux python train_ollama_agent.py
```

### Qué VES

```
🚀 Ejecutando: python train_ollama_agent.py
[... output del training ...]

📊 SCORE GENERAL: 70.2%
📊 STATUS: stable

📈 MÉTRICAS:
   Success Rate: 60.0%
   Avg Attempts: 0.6
   Confidence: 60.0%
   Total Time: 8.7s

📋 Copiando datos...
✅ soma_baseline.json copiado a /app/data

📊 Análisis:
================================================================================
📊 Score: 70.2%
   🟢 Bueno

📈 Métricas:
   success_rate: 60.0%
   avg_attempts: 0.6
   confidence: 60.0%
   total_time: 8.7s

❌ Errores (4):
   • Error in run_task: sequence item 0
   ...

📋 Tareas (5):
   1. crear archivo con contenido
   2. crear directorio
   ...

✅ Post-run completado
```

### Archivos Generados

```
✅ logs/run_python_TIMESTAMP.txt
   └─ Log completo de ejecución

✅ data/baseline_TIMESTAMP.json
   └─ Métricas (score, success_rate, etc)

✅ results/analysis_TIMESTAMP.txt
   └─ Análisis automático
```

### Guardar Baseline

```bash
# Copiar baseline para referencia
Copy-Item data/baseline_*.json data/baseline_v1.json

# O crear nota
"Score baseline: 70.2%, Success Rate: 60%" > results/baseline_v1.txt
```

---

## 🔍 PASO 2: ANALIZAR RESULTADOS

### Ver Análisis Automático (ya se mostró)

El análisis se ejecuta automáticamente al terminar el training. Si quieres verlo de nuevo:

```bash
python tools/analyze_logs.py
```

**Qué BUSCAR:**
```
❌ Errores → Qué tareas fallaron
📈 Métricas → Dónde mejorar (success_rate, avg_attempts)
📋 Tareas → Cuáles necesitan trabajo
```

### Revisar Log Completo

```powershell
# Ver log completo
Get-Content logs/run_python_*.txt | Out-Host

# Buscar errores
Select-String "ERROR" logs/run_python_*.txt

# Buscar score
Select-String "SCORE" logs/run_python_*.txt
```

### Entender Errores

**Error típico: "sequence item 0: expected str instance, dict found"**

Significa:
- El agente generó comando inválido
- Probablemente necesita mejorar el prompt
- Ejemplo: generó `["mkdir", "-p", "dir"]` en lugar de `mkdir -p dir`

**Solución:**
- Mejorar ejemplos en el prompt
- Agregar más contexto
- Usar few-shot learning

---

## ✏️ PASO 3: HACER CAMBIOS

### A. Mejorar Prompt (Recomendado)

Editar `train_ollama_agent.py`:

```python
# Buscar: self.few_shot_examples
# Cambiar ejemplos de comandos correctos

BUENOS EJEMPLOS:
  ✅ Goal: crear archivo
     Command: echo "contenido" > /app/workspace/test.txt
  
  ✅ Goal: crear directorio
     Command: mkdir -p /app/workspace/datos
  
  ✅ Goal: crear múltiples archivos
     Command: touch /app/workspace/file1.txt /app/workspace/file2.txt

MALOS EJEMPLOS (evitar):
  ❌ Goal: crear archivo
     Command: ["echo", "contenido"]  ← Lista, no string
  
  ❌ Goal: crear archivo
     Command: create file test.txt   ← No es comando bash
```

### B. Cambiar Parámetros (.env)

```bash
# Editar .env
nano .env

# PARÁMETROS IMPORTANTES:

# Timeout (más tiempo = más intentos)
TIMEOUT_PER_ATTEMPT=60          # 30 → 60 (más tiempo por intento)
MAX_ATTEMPTS=15                 # 10 → 15 (más oportunidades)

# Modelo
LLM_MODEL=mistral               # qwen2.5:14b → mistral (mejor)

# Temperatura (0=determinístico, 1=creativo)
LLM_TEMPERATURE=0.1             # 0.3 → 0.1 (más preciso)

# Logging
LOG_LEVEL=DEBUG                 # INFO → DEBUG (ver detalles)
```

### C. Simplificar Tareas

Editar `train_ollama_agent.py`:

```python
# Buscar: training_tasks
# Cambiar tareas por más fáciles

MÁS FÁCIL:
  ✅ crear archivo
  ✅ crear directorio
  ✅ crear archivo con contenido

MÁS DIFÍCIL (evitar al principio):
  ❌ crear estructura anidada compleja
  ❌ workflow con múltiples pasos
  ❌ tareas que requieren piping
```

### D. Cambiar Modelo

Si score es muy bajo:

```bash
# Probar otro modelo
ollama pull mistral           # Ya descargar
ollama pull neural-chat       # Otro opción

# Cambiar en .env
LLM_MODEL=neural-chat
```

---

## 🔄 PASO 4: SEGUNDA EJECUCIÓN

### Ejecutar de Nuevo

```bash
docker-compose run soma-linux python train_ollama_agent.py
```

**Qué pasa automáticamente:**
1. Lee cambios de .env
2. Entrena con nueva configuración
3. Guarda nuevo baseline
4. Compara con anterior
5. Ejecuta análisis

### Ver Cambios

```bash
# Ver último análisis
python tools/analyze_logs.py

# Ejemplo output:
📊 Score: 75.2%  (era 70.2%, +5%)
📈 Success Rate: 80.0%  (era 60.0%, +20%)
```

---

## 📊 PASO 5: COMPARAR PROGRESO

### Comparar Múltiples Runs

```bash
python tools/analyze_logs.py --compare
```

### Qué VES

```
📊 COMPARATIVA DE EJECUCIONES
================================================================================

Log                                           Score    Success
────────────────────────────────────────────────────────────────
07-28 19:56                                  70.2%      60.0%
07-28 19:57                                  75.2%      80.0%
07-28 19:58                                  78.5%      85.0%

Progreso: 70.2% → 78.5% (+8.3%)
✅ Mejorando
```

### Interpretar Resultados

```
✅ Score sube: Mejoras funcionando
❌ Score baja: Cambios no ayudaron
⚠️  Score igual: No tuvo efecto (revertir cambios)
```

---

## 🎯 PASO 6: ITERAR HASTA META

### Ciclo de Mejora Típico

**Run 1 (Baseline)**
```
Score: 50%
Errores: 4 tareas fallando
Problema: Prompt no es claro
```

**Run 2 (Mejorar prompt)**
```
Score: 60% (+10%)
Errores: 3 tareas fallando
Problema: Tareas complejas
```

**Run 3 (Simplificar tareas)**
```
Score: 70% (+10%)
Errores: 2 tareas fallando
Problema: Modelo limitado
```

**Run 4 (Cambiar modelo)**
```
Score: 80% (+10%)
Errores: 1 tarea fallando
Status: ✅ META ALCANZADA
```

---

## 💡 TIPS PARA MEJORAR SCORE

### 1. Mejorar Prompt (Impacto: +10-15%)

```python
# ❌ Malo
task = "crear archivo"

# ✅ Bueno
task = """
TAREA: crear archivo de prueba
RUTA: /app/workspace/test.txt
CONTENIDO: Hello World
EJEMPLO: echo "Hello World" > /app/workspace/test.txt
RESTRICCIÓN: usar solo /app/workspace/
FORMATO: un solo comando bash, sin markdown
"""
```

### 2. Few-Shot Learning (Impacto: +5-10%)

```python
# Agregar ejemplos en el prompt
examples = [
    {
        "goal": "crear archivo",
        "command": "echo 'contenido' > /app/workspace/file.txt",
        "success": True
    },
    {
        "goal": "crear directorio",
        "command": "mkdir -p /app/workspace/dir",
        "success": True
    }
]
```

### 3. Aumentar Intentos (Impacto: +5%)

```bash
# En .env
MAX_ATTEMPTS=15    # 10 → 15
TIMEOUT_PER_ATTEMPT=60  # Más tiempo por intento
```

### 4. Cambiar Modelo (Impacto: +10-20%)

```bash
# Probar modelos
ollama pull mistral
ollama pull neural-chat

# Cambiar en .env
LLM_MODEL=mistral
```

### 5. Simplificar Tareas (Impacto: +20%)

```python
# Enfocarse en tareas básicas primero
tareas = [
    "crear archivo",
    "crear directorio",
    "crear con contenido"
]

# No intentar tareas complejas al principio
```

---

## 🔧 TROUBLESHOOTING

### Score muy bajo (< 30%)

**Problema:** Algo está mal fundamentalmente

**Soluciones:**
1. Verificar OLLAMA está corriendo: `ollama serve`
2. Verificar modelo está descargado: `ollama list`
3. Cambiar modelo: `ollama pull mistral`
4. Ver logs: `Get-Content logs/run_python_*.txt | Select-String ERROR`
5. Revertir cambios: `git checkout train_ollama_agent.py`

### Score no sube (igual después de cambios)

**Problema:** Los cambios no tienen efecto

**Soluciones:**
1. Verificar cambios se guardaron en archivo
2. Hacer cambios más drásticos (no incrementales)
3. Cambiar modelo completamente
4. Simplificar tareas significativamente

### Score baja (regresión)

**Problema:** Cambios empeoraron performance

**Soluciones:**
1. Revertir cambios: `git checkout train_ollama_agent.py`
2. O hacer cambio opuesto (si subiste temperatura, bajarla)
3. Comparar con log anterior: `python tools/analyze_logs.py --compare`

### Timeout durante entrenamiento

**Problema:** Toma mucho tiempo

**Soluciones:**
1. Aumentar TOTAL_TIMEOUT en .env: `TOTAL_TIMEOUT=600`
2. Reducir número de tareas
3. Cambiar modelo más rápido: `mistral` en lugar de `qwen2.5:14b`

---

## 📋 CHECKLIST: FLUJO COMPLETO

```
PRIMERA VEZ:
  □ docker-compose build
  □ docker-compose run soma-linux python train_ollama_agent.py
  □ Ver logs en ./logs/
  □ Ver análisis (automático al terminar)
  □ Guardar baseline: data/baseline_v1.json

MEJORAR:
  □ Editar train_ollama_agent.py (prompt, tareas)
  □ Editar .env (parámetros)
  □ docker-compose run soma-linux python train_ollama_agent.py
  □ Ver nuevo análisis: python tools/analyze_logs.py
  □ Comparar: python tools/analyze_logs.py --compare

ITERAR (repetir "MEJORAR"):
  □ 3-5 iteraciones típicamente
  □ Cada iteración +5-10% score
  □ Meta: 80%+

DOCUMENTAR:
  □ Guardar logs de cada run
  □ Anotar cambios: results/progress.txt
  □ Nota: qué funcionó, qué no
```

---

## 📊 EJEMPLO PRÁCTICO

### Día 1: Baseline

```bash
# Ejecutar
docker-compose run soma-linux python train_ollama_agent.py

# Resultado
Score: 50%
Errores: 4 tareas
Tomar nota: "Prompt demasiado genérico"
```

### Día 2: Mejorar Prompt

```bash
# Editar train_ollama_agent.py
# Agregar ejemplos más específicos
# Agregar restricciones claras

# Ejecutar
docker-compose run soma-linux python train_ollama_agent.py

# Resultado
Score: 60% (+10%)
Errores: 3 tareas
Tomar nota: "Mejor, tareas simples funcionan"
```

### Día 3: Few-Shot Learning

```bash
# Editar train_ollama_agent.py
# Agregar 5 ejemplos correctos

# Ejecutar
docker-compose run soma-linux python train_ollama_agent.py

# Resultado
Score: 70% (+10%)
Errores: 2 tareas
Tomar nota: "Ejemplos ayudaron mucho"
```

### Día 4: Cambiar Modelo

```bash
# Editar .env
LLM_MODEL=mistral

# Ejecutar
docker-compose run soma-linux python train_ollama_agent.py

# Resultado
Score: 80% (+10%)
Errores: 1 tarea
Tomar nota: "Modelo mistral es mejor"

# ✅ META ALCANZADA
```

### Comparar Progreso

```bash
python tools/analyze_logs.py --compare

# Resultado
50% → 60% → 70% → 80%
Progreso: +30% en 4 días
```

---

## 🎓 CONCEPTOS IMPORTANTES

### Score (0.0-1.0)

```
Score = (success_rate × 0.4) + (confidence × 0.3) + (efficiency × 0.3)

Ejemplo:
  success_rate = 80% (8 de 10 tareas)
  confidence = 75% (confianza promedio)
  efficiency = 70% (intentos mínimos)
  
  Score = (0.8 × 0.4) + (0.75 × 0.3) + (0.7 × 0.3)
        = 0.32 + 0.225 + 0.21
        = 0.755 = 75.5%
```

### Success Rate

```
= (Tareas completadas) / (Total tareas)

80% = 8/10 tareas completadas
```

### Confidence

```
= Confianza promedio del verificador

0.0 = Completamente inseguro
1.0 = Completamente seguro

Verifier verifica: ¿se completó la tarea?
```

### Avg Attempts

```
= Promedio de intentos por tarea

1.0 = Perfecto (cada tarea en 1 intento)
2.0 = Necesita 2 intentos en promedio
10.0 = Muchos intentos (malo)

IDEALMENTE: < 2.0
```

---

## 🚀 COMANDO RÁPIDO

```bash
# One-liner para ciclo completo
# 1. Entrenar, 2. Ver resultado, 3. Comparar

docker-compose run soma-linux python train_ollama_agent.py && python tools/analyze_logs.py --compare
```

---

## 📚 REFERENCIAS

- `README_SIMPLE.md` - Setup básico
- `QUICK_REFERENCE.md` - Comandos rápidos
- `PLAN_ACCION_30MIN.md` - Plan concreto para mejorar
- `tools/analyze_logs.py` - Herramienta de análisis
- `logs/` - Historial de entrenamientos
- `data/` - Baselines guardados
- `results/` - Análisis generados

---

**¡A entrenar y mejorar!** 🚀
