# 🚀 QUICKSTART — SOMA Agent

## Requisitos
- Docker + Docker Compose
- Ollama corriendo en tu máquina (para GPU local)

---

## Setup (3 pasos)

### 1. Configurar
```bash
cp .env.example .env
# Editar .env si hace falta (LLM_MODEL, LLM_PROVIDER, etc.)
```

### 2. Levantar Ollama (en tu máquina, no en Docker)
```bash
ollama serve
ollama pull qwen2.5:7b
```

### 3. Levantar el dashboard
```bash
mkdir -p data
docker-compose up
```

Abrir `http://localhost:7860`

---

## Comandos de prueba

### Dashboard (uso normal)
Ya está arriba en `http://localhost:7860`. Usá las sugerencias
encadenadas (📄 Crear archivo → 📁 Crear carpeta → ➡️ Mover → 👁️ Leer)
para probar el flujo completo.

### Benchmark (evaluación automática)
```bash
# Suite completa (30 tareas)
docker-compose run soma-agent python -m soma.benchmark run

# Con un modelo específico, varias corridas
docker-compose run soma-agent python -m soma.benchmark run --model mistral --runs 3

# Solo una categoría (rápido, para probar)
docker-compose run soma-agent python -m soma.benchmark run --category archivos

# Ver resultados
docker-compose run soma-agent python -m soma.benchmark list
docker-compose run soma-agent python -m soma.benchmark compare
```

Los resultados quedan en `data/runs/*.json` (persisten en tu disco,
no se borran al destruir el container) y también se ven en la
pestaña "🏆 Benchmarks" del dashboard.

### CLI interactivo (sin dashboard)
```bash
docker-compose run -it soma-agent python simple_chatbot.py
```

---

## Cheatsheet Docker

| Comando | Qué hace |
|---|---|
| `docker-compose up` | Levantar el dashboard |
| `docker-compose down` | Parar |
| `docker-compose down --remove-orphans` | Parar y limpiar containers viejos |
| `docker-compose build --no-cache` | Reconstruir (si cambió requirements.txt) |
| `docker-compose run soma-agent bash` | Bash interactivo dentro del container |
| `docker-compose logs -f` | Ver logs en vivo |

---

## Troubleshooting

**"Permission denied" en /app/workspace**
El Dockerfile ya tiene `chmod 777`. Si persiste, reconstruir con `--no-cache`.

**Ollama no responde desde el container**
Verificar `ollama serve` corriendo en el host, y que `docker-compose.yml`
tenga `extra_hosts: host.docker.internal:host-gateway`.

**El LLM devuelve CANNOT_DO_THIS para algo que debería poder hacer**
Revisar `soma/prompts.py` — la operación puede faltar en la lista de
"OPERACIONES BÁSICAS" o en los "Ejemplos que SÍ podés resolver".

**Los resultados del benchmark no aparecen en el dashboard**
Verificar que `docker-compose.yml` tenga montado `./data:/app/data`.

---

## Ver también

- `README.md` — arquitectura completa y capacidades
- `DEPLOY_RENDER.md` — subir a producción (gratis)
- `PLAN_BENCHMARK.md` — diseño de la suite de evaluación
- `LEARNINGS_N2.md` — hallazgos del benchmark
