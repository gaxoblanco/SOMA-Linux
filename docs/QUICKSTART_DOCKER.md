# 🚀 QUICKSTART: SOMA Linux + Docker (3 pasos)

## Requisitos
- ✅ Docker Desktop instalado (https://www.docker.com/products/docker-desktop)
- ✅ ZIP descargado: `soma-linux-fase1.zip`

---

## 🎯 PASO 1: Descomprime

```bash
unzip soma-linux-fase1.zip
cd soma-linux
```

Verificar que estés en el directorio correcto:
```bash
ls -la | grep -E "Dockerfile|docker-compose|requirements"
```

Esperado:
```
-rw-r--r-- Dockerfile
-rw-r--r-- docker-compose.yml
-rw-r--r-- requirements.txt
```

---

## 🎯 PASO 2: Build

```bash
docker-compose build
```

Espera a que termine (descarga Python 3.11 + instala paquetes).

Resultado esperado:
```
Building soma-linux
...
✓ soma-linux:latest built
```

---

## 🎯 PASO 3: Tests

```bash
docker-compose up
```

Espera a que terminen los tests.

Resultado esperado:
```
soma-linux-fase1  | 🚀 SOMA Linux Fase 1 - Docker
soma-linux-fase1  | ========================================
soma-linux-fase1  | 📋 Ejecutando tests Fase 1...
soma-linux-fase1  | ===== test session starts =====
soma-linux-fase1  | collected 14 items
soma-linux-fase1  |
soma-linux-fase1  | test_sandbox_validates_write_permissions PASSED ✓
soma-linux-fase1  | test_sandbox_checks_docker_daemon_availability PASSED ✓
soma-linux-fase1  | test_sandbox_execute_respects_timeout_per_operation PASSED ✓
soma-linux-fase1  | test_sandbox_execute_timeout_triggers PASSED ✓
soma-linux-fase1  | test_sandbox_reset_cleans_workspace_only PASSED ✓
soma-linux-fase1  | test_sandbox_reset_is_complete PASSED ✓
soma-linux-fase1  | test_sandbox_local_mode_initialization PASSED ✓
soma-linux-fase1  | test_sandbox_docker_mode_initialization PASSED ✓
soma-linux-fase1  | test_sandbox_local_mode_context_manager PASSED ✓
soma-linux-fase1  | test_sandbox_execute_local_returns_dict PASSED ✓
soma-linux-fase1  | test_sandbox_execute_capture_stdout_stderr PASSED ✓
soma-linux-fase1  | test_sandbox_observe_returns_dict PASSED ✓
soma-linux-fase1  | test_sandbox_multiple_executions PASSED ✓
soma-linux-fase1  | test_sandbox_exit_code_preserved PASSED ✓
soma-linux-fase1  |
soma-linux-fase1  | ====================== 14 passed in X.XXs ======================
```

🎉 **¡FASE 1 COMPLETA!**

---

## 🔧 PRÓXIMOS COMANDOS

### Debuggear en bash interactivo

```bash
docker-compose run soma-linux bash

# Adentro del contenedor:
pytest tests/unit/test_sandbox_fase1.py::TestBugA2 -xvs
exit
```

### Ver logs mientras corre

```bash
docker-compose logs -f
```

### Test específico

```bash
docker-compose run soma-linux pytest tests/unit/test_sandbox_fase1.py::TestBugA2 -xvs
```

### Limpiar todo

```bash
docker-compose down -v
```

### Reconstruir (si cambias requirements.txt)

```bash
docker-compose build --no-cache
docker-compose up
```

---

## 📝 Cheatsheet Docker

| Comando | Qué hace |
|---------|----------|
| `docker-compose build` | Construir imagen |
| `docker-compose up` | Correr tests |
| `docker-compose down` | Parar contenedor |
| `docker-compose run soma-linux bash` | Bash interactivo |
| `docker-compose logs -f` | Ver logs en vivo |
| `docker-compose exec soma-linux bash` | Bash en contenedor corriendo |
| `docker-compose down -v` | Eliminar todo (imagen + volumes) |

---

## ✅ MITIGACIONES FASE 1

| Bug | Test | Status |
|-----|------|--------|
| A2 | write_permissions | ✅ PASS |
| A3 | docker_daemon | ✅ PASS |
| A6 | timeout | ✅ PASS |
| A9 | reset_workspace | ✅ PASS |

---

## 🎯 PRÓXIMAS FASES

Cuando Fase 1 esté PASS:

```bash
git add .
git commit -m "phase-1: Sandbox dual mode with Docker support"
```

Luego: **FASE 2 (Executor)** - Mitigaciones A1, A4, A5, A8

---

**¡A codificar!** 🚀
