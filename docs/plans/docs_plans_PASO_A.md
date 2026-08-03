# ✅ COMPLETADO — 31 julio 2026

# Plan — Paso A: Reconectar el framework al chatbot

## Situación actual (dos sistemas desconectados)

```
SISTEMA 1: simple_chatbot.py (lo que está desplegado)
  pedido → call_llm() → 1 comando → subprocess.run() → ✅/❌
  • Una sola oportunidad
  • Sin verificación real (confía en exit_code)
  • Sin iteración si falla
  • Sin score

SISTEMA 2: framework de 7 capas (96 tests, no conectado al dashboard)
  tarea → Executor → Sandbox → Verifier → Agent (hasta 10 intentos)
  • Itera aprendiendo del error anterior
  • Verifica con chequeos deterministas (no LLM)
  • Calcula score y confianza
  • Compara con baseline
```

## Objetivo

Que `execute_command()` use el loop del Agent en vez de un solo
`subprocess.run()`. El usuario escribe lo mismo ("crea test.txt"),
pero por detrás:

```
ANTES (hoy):
  "crea test.txt" → LLM → "touch test.txt" → run() → ✅ (confía)

DESPUÉS (Paso A):
  "crea test.txt" → Agent.run_task({
    goal: "crea test.txt",
    verification: "file_exists('/app/workspace/test.txt')"
  })
  → intento 1: "touch test.txt" → Verifier: ¿existe? → sí → ✅ (verificado)

  "crea config.json con {x:1}" → Agent.run_task(...)
  → intento 1: "echo {x:1} > config.json" → Verifier: ¿contenido ok? → no (escapó mal las comillas)
  → intento 2: "echo '{\"x\":1}' > config.json" → Verifier: ¿contenido ok? → sí → ✅
```

La diferencia visible para el usuario: cuando algo falla, en vez de
ver ❌ y tener que reintentar manualmente, el agente lo intenta
de nuevo solo (hasta N veces) y le muestra cuántos intentos necesitó.

## Qué se reutiliza vs. qué se escribe nuevo

### Se reutiliza tal cual (ya existe, ya tiene tests)
- `Sandbox` — aislamiento, ejecución, cleanup
- `Executor` — validación de seguridad + ejecución
- `Verifier` — verificación determinista de resultados

### Se adapta (existe pero necesita cambios)
- `LinuxAgent.run_task()` — hoy genera comandos con un prompt
  interno propio. Hay que cambiar el "cerebro" para que use
  el mismo `call_llm()` de simple_chatbot (que ya soporta
  Ollama/HuggingFace con fallback). El loop de iteración se
  mantiene tal cual.

### Se escribe nuevo
- **Generador de verificaciones**: dado un pedido en lenguaje
  natural, inferir qué chequeo determinista aplicar. Esto es
  la pieza clave que hoy no existe.

## El problema central: ¿cómo generar la verificación?

Hoy el usuario escribe "crea test.txt" y el sistema no sabe qué
verificar porque no tiene una tarea estructurada, solo texto libre.

Opciones (de más simple a más sofisticado):

### Opción 1 — Verificación por diff de filesystem (ya existe)
No requiere entender el pedido. Simplemente:
- Si se crearon archivos → verificar que existan
- Si se borraron archivos → verificar que no existan
- Si se modificaron → verificar que cambiaron

**Pro:** ya tenemos `get_filesystem_state()` y los diffs.
**Contra:** no verifica *contenido* ("crea test.txt con X" → se
creó, pero ¿tiene X adentro?).

### Opción 2 — Verificación por patrones del pedido (nueva, simple)
Parsear el pedido con reglas simples (no LLM) para extraer la
verificación:
- "crea archivo X" → file_exists(X)
- "crea archivo X con contenido Y" → file_exists(X) AND contains(X, Y)
- "borra X" → NOT file_exists(X)
- "mueve X a Y" → NOT file_exists(X) AND file_exists(Y)
- "crea carpeta X" → dir_exists(X)

**Pro:** determinista, rápido, sin llamada extra al LLM.
**Contra:** solo cubre los patrones que programemos.

### Opción 3 — Verificación generada por el LLM (nueva, flexible)
Pedirle al LLM que genere tanto el comando como la verificación:
"Dado este pedido, respondé con:
 COMMAND: <el comando bash>
 CHECK: <un comando bash que devuelva exit_code 0 si funcionó>"

**Pro:** cubre cualquier caso sin programar reglas.
**Contra:** el LLM puede generar una verificación mala (un 7B a
veces genera `echo "ok"` como "verificación"), y estaríamos
verificando con lo mismo que puede fallar.

### Recomendación: Opción 2 primero, Opción 1 como fallback

La opción 2 cubre el 80% de los casos de uso del chatbot (crear,
borrar, mover, copiar) de forma determinista. Para lo que no matchee
ningún patrón, caer a la opción 1 (diff de filesystem) que al menos
verifica que *algo* cambió.

## Implementación por etapas

### Etapa 1 — Integrar Executor (validación de seguridad)
**Qué cambia:** antes de ejecutar un comando, pasa por las
validaciones de seguridad del Executor (A1, A4, A5, A8) en vez de
ir directo a subprocess.run(). Esto agrega la capa de seguridad
que hoy falta (el prompt dice "no salgas del workspace" pero nada
lo impide en código).

**Archivos:** importar `Executor` en `simple_chatbot.py`, reemplazar
`subprocess.run()` por `executor.execute()`.

**Tests afectados:** los 21 tests del Executor ya pasan.

### Etapa 2 — Integrar Verifier (verificación determinista)
**Qué cambia:** después de ejecutar, el Verifier chequea el resultado
con reglas deterministas (no LLM). Se implementa el generador de
verificaciones (opción 2 de arriba).

**Archivos:** importar `Verifier`, agregar `_infer_verification()`
que parsea el pedido del usuario y devuelve una spec de verificación.

**Tests afectados:** los 14 tests del Verifier ya pasan.

### Etapa 3 — Integrar LinuxAgent (iteración)
**Qué cambia:** si el Verifier dice que falló, el agente reintenta
(hasta N veces) inyectando el error anterior en el contexto del
siguiente intento. El dashboard muestra "Intento 2/10..." en vez
de ❌ directo.

**Archivos:** adaptar `LinuxAgent` para que use `call_llm()` como
cerebro (en vez de su propio cliente). Actualizar `app.py` para
mostrar intentos.

**Tests afectados:** los 11 tests del LinuxAgent ya pasan.

### Etapa 4 — Dashboard (mostrar el proceso)
**Qué cambia en la UI:**
- El spinner dice "Intento 1/10..." → "Intento 2/10..." si reintenta
- El estado muestra "✅ Verificado en 1 intento" o "✅ Resuelto en
  3 intentos" en vez de solo "✅ Éxito"
- Los logs muestran cada intento con su comando y resultado

## Impacto en el roadmap

Completar estas 4 etapas cierra los adeudos de:
- **R1-N1** (loop del agente): el agente itera, con cerebro local ✅
- **R1-N2** (sandbox + verificación): verificación programática ✅

Y deja preparado el terreno para:
- **R1-N3** (evaluación): `LinuxEvals` y `BenchmarkTasks` ya existen,
  solo falta conectarlos para correr la suite de ≥25 tareas

## Orden de trabajo

```
Etapa 1 (Executor)    ← seguridad real, ~2h
Etapa 2 (Verifier)    ← verificación determinista, ~4h
Etapa 3 (Agent loop)  ← iteración, ~3h
Etapa 4 (Dashboard)   ← UI, ~2h
                         ─────────
                         Total: ~11h de trabajo
```

## Qué NO cambia

- `app.py` sigue siendo Streamlit (o Gradio para HF)
- El proveedor LLM sigue siendo configurable (Ollama/HF)
- El prompt del agente se mantiene (las reglas de extensión,
  comodín, CANNOT_DO_THIS, etc.)
- El historial y tracking de filesystem se mantienen
- La segunda llamada al LLM para interpretar resultados se mantiene
