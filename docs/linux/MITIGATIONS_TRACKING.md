# Mitigations Tracking — SOMA Linux v1.0

**Estado:** Phase 0 - Initialization  
**Última actualización:** [timestamp cuando ejecutes git commit]  
**Próxima revisión después de:** Fase 1 (Sandbox implementation)

---

## Status por mitigación

### Bloque A: Execution Layer (Sandbox + Executor)

| Bug | Mitigación | Módulo | Test | Status | Fase | Notas |
|-----|-----------|--------|------|--------|------|-------|
| A1 | Validar comando vacío | executor | test_BUG_A1 | ⏳ TODO | 2 | Empty string validation |
| A2 | Permisos de escritura | sandbox | test_BUG_A2 | ⏳ TODO | 1 | Health check en start() |
| A3 | Docker daemon check | sandbox | test_BUG_A3 | ⏳ TODO | 1 | Fail fast si Docker down |
| A4 | Unicode en JSON | executor | test_BUG_A4 | ⏳ TODO | 2 | json.loads() auto-decode |
| A5 | Command injection | executor | test_BUG_A5 | ⏳ TODO | 2 | BLOCKED_PATTERNS[] |
| A6 | Timeout | verifier | test_BUG_A6 | ⏳ TODO | 3 | 5s/check + 30s total |
| A7 | Prompt fits context | agent | test_BUG_A7 | ⏳ TODO | 4 | Limitar historial a 10 |
| A8 | Compound commands | executor | test_BUG_A8 | ⏳ TODO | 2 | Detectar pero permitir |
| A9 | Reset cleans right dir | sandbox | test_BUG_A9 | ⏳ TODO | 1 | Solo /workspace, no /tmp |
| A10 | Agent learns errors | simulation | test_BUG_A10 | ⏳ TODO | 5 | Guardar en memoria |

### Bloque B: Evaluation Layer (Evals)

| Bug | Mitigación | Módulo | Test | Status | Fase | Notas |
|-----|-----------|--------|------|--------|------|-------|
| B1 | No command → neutral | evals | test_BUG_B1 | ⏳ TODO | 6 | Nueva categoría reasoning_without_action |
| B2 | Insufficient data | evals | test_BUG_B2 | ⏳ TODO | 6 | Status no booleano |
| B3 | Blocked = bad | evals | test_BUG_B3 | ⏳ TODO | 6 | Bloqueado = mala decisión |
| B4 | No failures | evals | test_BUG_B4 | ⏳ TODO | 6 | recovery_rate → None |
| B5 | Incomplete data flag | evals | test_BUG_B5 | ⏳ TODO | 6 | data_completeness |

---

## Notas por fase

### Fase 0: Setup & Stubs ✅ COMPLETADA
- [x] Estructura de carpetas creada
- [x] Stubs de módulos con docstrings
- [x] Test stubs con pytest.skip
- [x] requirements.txt + .env.example
- [x] Tracking document creado

### Fase 1: Sandbox + Mitigations A2, A3, A6, A9
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 0 ✅

**Checklist:**
- [ ] BUG-A2: write permissions validation
- [ ] BUG-A3: docker daemon health check
- [ ] BUG-A6: timeout per operation
- [ ] BUG-A9: reset cleans /workspace only
- [ ] 8/8 unit tests passing
- [ ] Commit: "phase-1: sandbox with A2, A3, A6, A9 mitigations"

**Evidencia esperada:**
- `pytest tests/unit/test_mitigations_plan.py::TestBugA2 -xvs` → PASS
- `pytest tests/unit/test_mitigations_plan.py::TestBugA3 -xvs` → PASS
- `pytest tests/unit/test_mitigations_plan.py::TestBugA6 -xvs` → PASS
- `pytest tests/unit/test_mitigations_plan.py::TestBugA9 -xvs` → PASS

### Fase 2: Executor + Mitigations A1, A4, A5, A8
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 1 ✅

**Checklist:**
- [ ] BUG-A1: empty command validation
- [ ] BUG-A4: unicode JSON decoding
- [ ] BUG-A5: command injection blocking
- [ ] BUG-A8: compound command detection
- [ ] 15/15 unit tests passing
- [ ] Commit: "phase-2: executor with A1, A4, A5, A8 mitigations"

### Fase 3: Verifier + Mitigations (checks)
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 2 ✅

### Fase 4: LinuxAgent + Mitigations A7, A10
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 3 ✅

### Fase 5: LinuxSimulation + Mitigations B2-B5
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 4 ✅

### Fase 6: Evals + Mitigations B1-B5
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 5 ✅

### Fase 7: Tasks + End-to-end testing
**Status:** ⏳ No comenzada  
**Dependencias:** Fase 6 ✅

---

## Descubrimientos de bugs durante implementación

(Sección para registrar bugs nuevos NO anticipados)

**Formato:**
```
BUG-NUEVA-1: [Descripción]
  - Descubierta en: [Fase X, línea Y de módulo.py]
  - Severity: [high/medium/low]
  - Mitigación: [descripción]
  - Test: [test_name]
  - Status: ⏳ TODO / ✅ DONE
```

(Ninguno registrado aún en Fase 0)

---

## Resumen por hito

### Hito 1 (Fase 1): Sandbox funcional
**Objetivo:** Docker está bajo control, BUG-A2/A3/A6/A9 mitigados

- [ ] Bugs evitados: {list}
- [ ] Bugs nuevos encontrados: {list}
- [ ] Learnings: {notas}

### Hito 2 (Fase 2): Executor seguro
**Objetivo:** Parsing robusto, seguridad, BUG-A1/A4/A5/A8 mitigados

### Hito 3 (Fase 3): Verifier determinístico
**Objetivo:** Checks funcionan, BUG-A6 completo

### Hito 4 (Fase 4): Agent funcional
**Objetivo:** Contexto CLI, memoria episódica

### Hito 5 (Fase 5): Loop principal
**Objetivo:** Simulación completa, logging, BUG-A10 completo

### Hito 6 (Fase 6): Evals funcionales
**Objetivo:** Todas las métricas, BUG-B1-B5 completo

### Hito 7 (Fase 7): Tasks y E2E
**Objetivo:** Suite de 10 tareas, reproducibilidad

### Final (Validación): Release v1.0
**Objetivo:** 3 runs, 3 modelos, benchmark

---

## NEXT

**Comenzar Fase 1 cuando estés listo.**

Referencia:
- CHECKLIST_IMPLEMENTACION_DEFENSIVA.md (paso a paso)
- SPECS_MODULOS_SOMA_LINUX.md (detalle técnico)
- 01_PRE_IMPLEMENTACION_EXHAUSTIVA.md (teoría + research)
