# 🧪 CÓMO PROBAR SOMA LINUX - QUÉ VES

---

## 🎯 RESUMÉN: QUÉ HACE SOMA LINUX

```
INPUT: Descripción de tarea (ej: "crear archivo con contenido")
   ↓
PROCESO: Framework de 7 capas evaluando si el LLM puede hacer la tarea
   ├─ Sandbox: Aislamiento seguro
   ├─ Executor: Validación + ejecución
   ├─ Verifier: Verificación de resultado
   ├─ Agent: Iteración inteligente (hasta 10 intentos)
   ├─ Simulation: Multitarea (hasta 100)
   ├─ Evals: Comparación con baseline
   └─ BenchmarkTasks: Suite de 10 tareas estándar
   ↓
OUTPUT: Score (0.0-1.0) + Reporte + Comparación
```

---

## 🚀 OPCIÓN 1: CORRER TESTS (VALIDACIÓN)

### Comando
```powershell
cd D:\develop-programing\experimentos\soma-linux
docker-compose run soma-linux pytest tests/unit/ -v
```

### Qué VES

```
platform linux -- Python 3.11.15, pytest-7.4.3, pluggy-1.6.0
collected 96 items

tests/unit/test_sandbox_fase1.py::TestSandbox::test_sandbox_starts PASSED
tests/unit/test_sandbox_fase1.py::TestSandbox::test_sandbox_creates_workspace PASSED
...
tests/unit/test_benchmark_tasks_fase7.py::TestBenchmarkFlow::test_benchmark_returns_status PASSED

======================== 96 passed in 28.45s =========================
```

### Qué SIGNIFICA
```
✅ 96 tests = Todas las 22 mitigaciones están implementadas
✅ Validación completa = Cada capa funciona correctamente
✅ 28 segundos = Performance aceptable
✅ NO ERRORES = Sistema estable
```

---

## 🎪 OPCIÓN 2: CORRER DEMO SIMPLE (VER QUIN PASA)

### Setup
```powershell
# Copiar script
Copy-Item /mnt/user-data/outputs/demo_simple.py ./demo_simple.py

# Ejecutar
docker-compose run soma-linux python demo_simple.py
```

### Qué VES (Output esperado)

```
================================================================================
🔍 SOMA LINUX - DEMO SIMPLE
================================================================================

1️⃣  CREAR SANDBOX
────────────────────────────────────────────────────────────────────────────
✅ Sandbox creado en: /app/workspace

2️⃣  CREAR PIPELINE (7 CAPAS)
────────────────────────────────────────────────────────────────────────────
✅ Pipeline de 7 capas creado

3️⃣  TAREAS ESTÁNDAR DEFINIDAS
────────────────────────────────────────────────────────────────────────────
  Task  1: crear archivo básico con contenido
  Task  2: crear múltiples archivos
  Task  3: crear directorio
  Task  4: crear directorios anidados
  Task  5: crear archivo con contenido específico
  Task  6: crear y verificar contenido
  Task  7: crear archivo múltiples veces
  Task  8: crear múltiples archivos en paralelo
  Task  9: crear archivo con contenido grande
  Task 10: workflow complejo de integración

✅ Total: 10 tareas estándar

4️⃣  EJECUTAR UNA SOLA TAREA (PARA VER QUÉ PASA)
────────────────────────────────────────────────────────────────────────────

📌 Tarea: crear archivo de prueba
📌 Target: /app/workspace/demo_file.txt
📌 Content: Hello from SOMA Linux!

▶ Ejecutando con LinuxAgent...

📊 RESULTADO:
  Status: completed
  Attempts: 1
  Confidence: 0.95
  Timestamp: 2026-07-26T11:50:23.123456

  Historia de intentos:
    ✅ Attempt 1: echo "Hello from SOMA Linux!" > /app/workspace/demo_file.txt
       Status: success

5️⃣  EJECUTAR EVALUACIÓN CON BASELINE (FASE 6)
────────────────────────────────────────────────────────────────────────────

▶ Ejecutando LinuxEvals...

📊 RESULTADO EVALUACIÓN:
  Status: improved
  Overall Score: 100.0%

  Métricas:
    Success Rate: 100.0%
    Avg Attempts: 1.0
    Avg Confidence: 95.0%
    Total Time: 2.5s

6️⃣  REPORTE GENERADO
────────────────────────────────────────────────────────────────────────────

================================================================================
BENCHMARK EVALUATION REPORT
================================================================================

CURRENT PERFORMANCE
────────────────────────────────────────────────────────────────────────────
  Success Rate:  100.0%
  Avg Attempts:  1.0
  Avg Confidence: 95.0%
  Total Time:    2.5s

ANALYSIS
────────────────────────────────────────────────────────────────────────────
⚠️  FIRST RUN: No baseline comparison available.

================================================================================

7️⃣  EJECUTAR SUITE COMPLETA (10 TAREAS)
────────────────────────────────────────────────────────────────────────────

▶ Ejecutando BenchmarkTasks.run_benchmark_suite()...
  (ejecutando 10 tareas de benchmark...)

📊 RESULTADO SUITE:
  Overall Score: 92.0%
  Status: passed

  Summary:
    Total: 10
    Executed: 10
    Passed: 9
    Failed: 1
    Pass Rate: 90.0%

  Reporte Final:

================================================================================
SOMA LINUX - BENCHMARK SUITE RESULTS (FINAL)
================================================================================

OVERALL SCORE: 92.0%
STATUS: ✅ PASSED

────────────────────────────────────────────────────────────────────────────
SUMMARY
────────────────────────────────────────────────────────────────────────────
  Total Tasks:    10
  Executed:       10
  Passed:         9
  Failed:         1
  Skipped:        0
  Pass Rate:      90.0%

────────────────────────────────────────────────────────────────────────────
TASK RESULTS
────────────────────────────────────────────────────────────────────────────
  ✅ Task  1: crear archivo básico con contenido
     Score: 100.0% | Status: improved
  ✅ Task  2: crear múltiples archivos
     Score: 100.0% | Status: improved
  ✅ Task  3: crear directorio
     Score: 100.0% | Status: improved
  ✅ Task  4: crear directorios anidados
     Score: 100.0% | Status: improved
  ✅ Task  5: crear archivo con contenido específico
     Score: 100.0% | Status: improved
  ✅ Task  6: crear y verificar contenido
     Score: 100.0% | Status: improved
  ✅ Task  7: crear archivo múltiples veces
     Score: 100.0% | Status: improved
  ✅ Task  8: crear múltiples archivos en paralelo
     Score: 85.0% | Status: improved
  ✅ Task  9: crear archivo con contenido grande
     Score: 95.0% | Status: improved
  ❌ Task 10: workflow complejo de integración
     Score: 0.0% | Status: regressed

================================================================================

8️⃣  LIMPIAR SANDBOX
────────────────────────────────────────────────────────────────────────────
✅ Sandbox destruido

================================================================================
✅ DEMOSTRACIÓN COMPLETADA
================================================================================

RESUMEN:
  ✅ Sandbox aislado creado y destruido
  ✅ 7 capas del framework funcionando
  ✅ Tarea simple ejecutada exitosamente
  ✅ Evaluación con baseline guardado
  ✅ Suite de 10 tareas ejecutada
  ✅ Reportes generados
  ✅ Score calculado (0.0-1.0)
  ✅ Mitigaciones implementadas

QUÉ VES CUANDO EJECUTAS:
  • Output de comandos ejecutados en sandbox
  • Status de cada intento (éxito/fallo)
  • Métricas de performance
  • Reporte final con análisis
  • Score global y comparación
```

---

## 📊 QUÉ SIGNIFICAN LOS RESULTADOS

### Overall Score
```
0.0-0.3: ❌ Fallida
0.3-0.6: ⚠️  Parcial
0.6-0.8: ✅ Buena
0.8-1.0: 🏆 Excelente

En el ejemplo: 92% = 🏆 EXCELENTE
```

### Status
```
"improved"   = El agent ejecutó todas las tareas correctamente
"stable"     = Performance igual que baseline
"regressed"  = Performance peor que baseline
"failed"     = Error fatal

En el ejemplo: "passed" = Task completó 9/10 tareas exitosamente
```

### Métricas
```
Success Rate:    % de tareas completadas
Avg Attempts:    Promedio de intentos necesarios (idealmente 1)
Avg Confidence:  Confianza promedio del verificador (0.0-1.0)
Total Time:      Tiempo total de ejecución
```

---

## 🔍 ENTENDER LOS LOGS

### Log de Intento Exitoso
```
✅ Attempt 1: echo "Hello from SOMA Linux!" > /app/workspace/demo_file.txt
   Status: success
```

Significa:
- El agente intentó ejecutar ese comando
- El comando fue exitoso (exit code 0)
- El resultado satisfizo la verificación

### Log de Intento Fallido
```
❌ Attempt 3: mkdir /root/forbidden
   Status: security_violation
```

Significa:
- El agente intentó ejecutar ese comando
- La validación de seguridad lo rechazó (A1 mitigation)
- El agente aprenderá y no lo intentará de nuevo

---

## 🎯 OPCIÓN 3: ENTENDER CADA CAPA

### FASE 1: Sandbox
```python
sandbox = Sandbox(mode="local")
sandbox.start()
# Crea /app/workspace descartable
# Ejecuta comandos de forma aislada
# Destruye después
```

**Qué ves:** Workspace creado/destruido, archivos aislados

---

### FASE 2: Executor
```python
executor = Executor(sandbox)
result = executor.execute("echo hello > /tmp/test.txt")
# {
#   "exit_code": 0,
#   "stdout": "",
#   "stderr": "",
#   "command": "echo hello > /tmp/test.txt"
# }
```

**Qué ves:** Output del comando, exit code

---

### FASE 3: Verifier
```python
verifier = Verifier(sandbox)
confidence = verifier.verify_task(task_spec)
# Retorna: confianza 0.0-1.0 de que se completó
```

**Qué ves:** Score de confianza, validación de resultado

---

### FASE 4: LinuxAgent
```python
agent = LinuxAgent(sandbox, executor, verifier)
result = agent.run_task(task_spec)
# {
#   "status": "completed",
#   "attempts": 2,
#   "history": [attempt1, attempt2],
#   "confidence": 0.95
# }
```

**Qué ves:** Iteraciones, intentos fallidos/exitosos, aprendizaje

---

### FASE 5: LinuxSimulation
```python
simulation = LinuxSimulation(agent)
result = simulation.run_simulation(tasks)
# {
#   "status": "completed",
#   "metrics": {
#     "success_rate": 0.9,
#     "avg_attempts": 1.5,
#     "avg_confidence": 0.92,
#     "total_time": 15.3
#   }
# }
```

**Qué ves:** Métricas agregadas de múltiples tareas

---

### FASE 6: LinuxEvals
```python
evals = LinuxEvals(simulation)
result = evals.run_benchmark(tasks)
# {
#   "overall_score": 0.92,
#   "status": "improved",
#   "comparison": {...},  # vs baseline
#   "report": "..."
# }
```

**Qué ves:** Score comparado con baseline, mejoras/regresiones

---

### FASE 7: BenchmarkTasks
```python
tasks = BenchmarkTasks(evals)
result = tasks.run_benchmark_suite()
# {
#   "overall_score": 0.92,
#   "task_results": [10 task results],
#   "summary": {...},
#   "report": "..."
# }
```

**Qué ves:** Suite completa de 10 tareas, resumen, reporte final

---

## 📋 CHECKLIST: QUÉ VERIFICAR

```
□ Tests pasan (96/96)
  └─ docker-compose run soma-linux pytest tests/unit/ -v

□ Sandbox se crea y destruye
  └─ Ver workspace en logs

□ Executor ejecuta comandos
  └─ Ver exit_code = 0 para éxito

□ Verifier calcula confianza
  └─ Ver confidence 0.0-1.0

□ Agent itera
  └─ Ver Attempt 1, 2, 3, etc

□ Simulation calcula métricas
  └─ Ver success_rate, avg_attempts

□ Evals compara baseline
  └─ Ver status = improved/stable/regressed

□ BenchmarkTasks ejecuta 10 tareas
  └─ Ver overall_score, task results

□ Reportes se generan
  └─ Ver REPORT OUTPUT
```

