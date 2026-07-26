# SOMA Linux — Agentes LLM en Terminal Real

Harness para evaluar agentes LLM resolviendo tareas CLI en sandbox descartable.

**Estado:** Phase 0 - Initialization  
**Versión:** 1.0 (pre-implementation)  
**Timeline:** 18 días de desarrollo + validación

---

## ¿Qué es SOMA Linux?

Evolución de SOMA ficción (simulación de Mars Mission) → SOMA Linux (tareas reales en terminal).

**Flujo:**
```
Agente recibe tarea (lenguaje natural)
    ↓
Decide qué comando ejecutar (via LLM)
    ↓
Ejecuta en sandbox Docker aislado
    ↓
Verifica éxito con checks determinísticos
    ↓
Aprende de resultados (memoria episódica)
    ↓
Itera hasta resolver o agotar intentos
```

---

## Quick Start (cuando esté implementado)

```bash
# 1. Setup
python -m pip install -r requirements.txt
cp env.example .env
# (Editar .env con tus credenciales LLM)

# 2. Correr una tarea
python -m soma_linux.cli run tasks/examples/task_001_hello_world.yaml

# 3. Ver resultados
cat logs/linux_task_001_*/summary.json

# 4. Evals
python -m soma_linux.evals compare logs/linux_task_suite_001_*
```

---

## Estructura del proyecto

```
soma-linux/
├── core/
│   ├── linux/
│   │   ├── sandbox.py       ← Docker container aislado
│   │   ├── executor.py      ← Ejecución segura de comandos
│   │   ├── verifier.py      ← Checks determinísticos
│   │   └── constants.py     ← BLOCKED_PATTERNS, timeouts
│   ├── linux_agent.py       ← Agent specializado para CLI
│   └── linux_simulation.py  ← Loop principal
│
├── tasks/
│   └── examples/
│       ├── task_001.yaml    ← Easy
│       └── ...más tareas
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
│
├── logs/                    ← Resultados de runs
├── docs/
│   └── linux/
│       ├── MITIGATIONS_TRACKING.md
│       └── (documentación)
│
├── requirements.txt
├── env.example
└── README.md
```

---

## Fases de implementación

| Fase | Componente | Tiempo | Mitigations |
|------|-----------|--------|-------------|
| 0 | Setup + stubs | 1 día | — |
| 1 | Sandbox | 3 días | A2, A3, A6, A9 |
| 2 | Executor | 3 días | A1, A4, A5, A8 |
| 3 | Verifier | 2 días | A6 (completo) |
| 4 | LinuxAgent | 2 días | A7, A10 |
| 5 | Simulation | 2 días | B2-B5 |
| 6 | Evals | 2 días | B1-B5 |
| 7 | Tasks | 2 días | — |
| — | Validación | 1 día | — |
| — | **TOTAL** | **18 días** | — |

---

## Mitigaciones documentadas

**10 bugs A-tier (Execution):**
- A1-A10: Identificados y mitigados en código

**5 bugs B-tier (Evaluation):**
- B1-B5: Identificados y mitigados en evals

Ver: `docs/linux/MITIGATIONS_TRACKING.md`

---

## Evals incluidas (v1.0)

1. **decision_quality** — Clasifica good/neutral/bad
2. **failure_localization** — Dónde falló exactamente
3. **execution_distribution** — Qué comandos usa el agente
4. **attempt_efficiency** — Cuántos intentos para resolver
5. **learning_curve** — ¿Mejora a lo largo del tiempo?

(+3 más en Nivel 2)

---

## Requisitos

### Sistema
- Python 3.11+
- Docker 24+
- Linux/macOS (Windows con WSL2)
- 50GB espacio en disco (Docker images + logs)
- GPU 24GB (para modelos locales, opcional)

### LLM Provider
Elige uno:
- **Ollama** (local): `ollama pull qwen2.5:14b`
- **OpenAI**: `OPENAI_API_KEY=sk-...`
- **Anthropic**: `ANTHROPIC_API_KEY=sk-ant-...`
- **HuggingFace**: `HF_API_TOKEN=hf_...`

---

## Development

### Setup local

```bash
# 1. Clone / setup
git clone ...
cd soma-linux
git checkout -b linux-dev-exhaustive

# 2. Install dependencies
python -m pip install -r requirements.txt
python -m pip install -e .

# 3. Copy config
cp env.example .env
# (edit .env)

# 4. Run tests
pytest tests/ -xvs
```

### TDD Workflow

1. Escribir test que falla (pytest.skip → test real)
2. Ver que falla con mensaje claro
3. Implementar mínimo para pasar
4. Refactorizar si necesario
5. Test pasa → git commit

Referencia: `CHECKLIST_IMPLEMENTACION_DEFENSIVA.md`

---

## Documentación

**Planning & Design:**
- `INDICE_MAESTRO_DOCUMENTACION.md` — Mapa de todos los docs
- `01_PRE_IMPLEMENTACION_EXHAUSTIVA.md` — Plan exhaustivo
- `CHECKLIST_IMPLEMENTACION_DEFENSIVA.md` — Paso a paso

**Technical:**
- `SPECS_MODULOS_SOMA_LINUX.md` — Especificaciones de módulos
- `RESUMEN_VISUAL_ARQUITECTURA.md` — Diagramas

**Tracking:**
- `docs/linux/MITIGATIONS_TRACKING.md` — Vivo durante desarrollo

---

## Research base

Basado en:
- **τ-bench** (He et al., 2024) — Evaluación determinística
- **SWE-bench** (Jimenez et al., 2024) — Sandbox limpio, checks reales
- **AgentBench** (Liu et al., 2023) — Tareas multi-step
- **Generative Agents** (Park et al., 2023) — Reflexión periódica
- **Voyager** (Wang et al., 2024) — Skill distillation

+ 5 hallazgos de SOMA ficción (FINDINGS.md)

---

## Roadmap

### v1.0 (Rama 1 Nivel 1 oficial)
- ✅ Single-agent, single-task
- ✅ Sandbox descartable
- ✅ Evals determinísticas
- ✅ 10 tareas de prueba

### v1.1 (Robustness)
- Interview Action integrada
- Logging exhaustivo
- Recovery de fallos transientes

### v2.0 (Rama 1 Nivel 2)
- Suite de 25+ tareas
- Reflexión periódica
- Skill distillation
- Multi-agente collaboration

### v3.0 (Rama 1 Nivel 3)
- Arquitectura intercambiable
- Diferentes estrategias de razonamiento
- LLM-as-judge (experimental)

---

## Status

**Fase actual:** 0 (Setup)  
**Completitud:** Stubs + planning  
**Próximo:** Fase 1 (Sandbox)

---

## Licence

(Por definir)

---

## Contact

(Por definir)

---

**Última actualización:** Julio 2026  
**Autor(es):** (tú + plan exhaustivo)
