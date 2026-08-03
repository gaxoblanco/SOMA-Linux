# Próximos pasos — SOMA Agent vs. Plan de Estudios

## Dónde estás hoy (después de esta sesión)

```
Sistemas — Rama 1 (Agentes y RL)
  N1 Loop del agente      ✅ COMPLETO (adeudo de Ollama local resuelto)
  N2 Sandbox y verificación  🟡 PARCIAL → casi completo con el Paso A
  N3 Evaluación y fallos     🟡 PARCIAL → necesita benchmark real
  N4 SFT                     ⬜ BLOQUEADO (requiere LLMs Rama 2)
  N5 RL                      ⬜ BLOQUEADO (requiere N4)

Sistemas — Rama 2 (Memoria)
  N1 RAG                     🟡 PARCIAL (rag_bot existe, faltan evals)
  N2 Memoria agéntica        ⬜
  N3 Skill library           ⬜
  N4-N5                      ⬜ BLOQUEADO (requiere LLMs Rama 2)
```

## Los 3 caminos posibles (elegí 1, no 3)

### Camino A — Cerrar R1-N2 y R1-N3 (completar la base)

**Para quién:** si querés tener el agente evaluable con rigor antes
de agregarle memoria o skills. Es lo que el plan de estudios pide
como fundamento.

**Qué falta para R1-N2 (Sandbox y verificación):**
- Suite de ≥25 tareas en formato estándar (tarea.yaml: setup +
  instrucción + verificador). Ya tenés 10 en BenchmarkTasks —
  faltan 15 más, variadas en dificultad.
- Correr la suite desatendida, 2 veces, con resultados reproducibles.
- Entregables: formato estándar de tarea, generador de sandboxes
  (ya existe en core/linux/sandbox.py), reporte automático.

**Qué falta para R1-N3 (Evaluación y análisis de fallos):**
- Correr la suite con ≥3 modelos distintos (ej: qwen2.5:7b,
  mistral:7b, y uno vía API como GPT-4o-mini o Claude Haiku).
- N≥10 runs por modelo (para medir varianza).
- Tabla comparativa con costo (kWh local vs. factura API).
- Taxonomía de errores + ≥2 casos de "trampa" del agente.
- Primer computo.md del plan.

**Tiempo estimado:** 2-3 semanas.
**Dónde leer más:** roadmap-sistemas.md, secciones N2 y N3.

### Camino B — Agregar RAG (R2-N1, memoria entre sesiones)

**Para quién:** si querés que el agente recuerde conversaciones
pasadas y aprenda de su experiencia (lo que más valor visible agrega
al producto/demo).

**Qué falta para cerrar R2-N1:**
- Ya tenés rag_bot con ChromaDB + embeddings + guards.
- Adeudo: conectarlo a SOMA Agent para que persista conversaciones
  y las recupere en sesiones nuevas.
- Set de ≥15 preguntas-recuerdo para evaluar.
- Análisis de falsos recuerdos recuperados.

**Cómo se integra con lo que tenés:**
```
soma/
├── memory.py        ← NUEVO: wrapper de rag_bot adaptado
│   ├── save_conversation(historial)  ← al cerrar sesión
│   ├── recall(query) → contexto      ← al abrir sesión
│   └── inject_context(prompt, recall_result)
└── agent.py         ← modificar __init__ para cargar recuerdos
```

**Tiempo estimado:** 1-2 semanas.
**Dónde leer más:** roadmap-sistemas.md, sección R2-N1.
**Paper obligatorio:** RAG (Lewis et al. 2020), solo secciones 1-3.

### Camino C — Skill library (R2-N3, que aprenda procedimientos)

**Para quién:** si querés el diferenciador más fuerte vs. "un wrapper
de Ollama" — que el agente destile soluciones exitosas en scripts
reutilizables.

**Requiere:** idealmente R1-N2 (el harness) y R2-N1 (persistencia).
Se puede hacer sin ellos, pero pierde evaluabilidad.

**Cómo funciona (Voyager pattern):**
1. El agente resuelve "configurar nginx" en 8 pasos.
2. Destila esos 8 pasos a un script con firma, descripción y test.
3. La próxima vez que alguien pida "configurar nginx", recupera
   la skill y la ejecuta en 1 paso (sin LLM).

**Tiempo estimado:** 3-4 semanas (es el más largo).
**Dónde leer más:** roadmap-sistemas.md, sección R2-N3.
**Paper obligatorio:** Voyager (Wang et al. 2023).

## Mi recomendación: Camino A primero, después B

```
AHORA (2-3 semanas):
  Camino A — Cerrar R1-N2 y R1-N3
  ├── Completar suite a 25 tareas
  ├── Correr con 3 modelos
  ├── Primer computo.md
  └── Publicar resultados en el dashboard

DESPUÉS (1-2 semanas):
  Camino B — Agregar RAG
  ├── Conectar rag_bot a SOMA
  ├── Persistir conversaciones
  └── Evaluar con 15 preguntas-recuerdo

MÁS ADELANTE:
  Camino C — Skill library (cuando A y B estén cerrados)

BLOQUEADO HASTA HACER LLMs Rama 2:
  R1-N4 (SFT) y R1-N5 (RL) — tocar pesos
```

**Por qué A antes que B:** sin la suite de 25 tareas y la evaluación
rigurosa (N3), no tenés forma de medir si agregar RAG o skills
realmente mejora el agente — estarías agregando features sin saber
si ayudan. La base de medición es lo primero.

## Sobre MCP

MCP no es un nivel del plan — es un formato de empaquetado. Podés
exponer SOMA como servidor MCP en cualquier momento (es ~1 día de
trabajo), pero hacerlo antes de tener la evaluación (N3) y la
memoria (R2-N1) te deja con un servidor MCP que ejecuta comandos
sin verificar, sin iterar con contexto, y sin recordar — lo mismo
que ya hace `ollama run` solo.

**Cuándo conviene:** después del Camino B, cuando el agente tenga
verificación + iteración + memoria. Ahí el MCP expone algo que
realmente agrega valor sobre un LLM crudo.

## Dónde revisar cada decisión

| Decisión | Archivo del plan |
|---|---|
| ¿Qué sigue en agentes? | `roadmap-sistemas.md` → Rama 1 |
| ¿Qué sigue en memoria? | `roadmap-sistemas.md` → Rama 2 |
| ¿Puedo hacer SFT/RL? | `roadmap-llms.md` → Rama 2 (prerequisito) |
| ¿Qué convalidé? | `CONVALIDACIONES.md` → adeudos por nivel |
| ¿Qué papers leer? | Cada nivel lista sus 🔴 obligatorios |
| ¿Cuándo hacer MCP? | Después de R1-N3 + R2-N1 |
| ¿Cuándo hacer el OS? | `roadmap-sistemas.md` → Rama 3 (capstone) |
