# computo.md — R1-N2/N3: Análisis de cómputo

## Contexto

Suite de 30 tareas corrida con 3 modelos locales (Ollama) en GPU
consumer. Sin uso de APIs de pago. Este documento cumple el eje
transversal de cómputo del plan de estudios.

## Hardware utilizado

| Componente | Especificación |
|---|---|
| GPU | 8GB VRAM (consumer) |
| Modelos | qwen2.5:7b, mistral:7b, phi3:mini (3.8B) |
| Cuantización | Q4_K_M (default Ollama) |
| Inferencia | Ollama local |
| Container | Docker (Python 3.11-slim) |

## Costo por corrida (30 tareas)

### Local (lo que se usó)

| Modelo | Tiempo total | VRAM pico | Tokens aprox. | Costo eléctrico* |
|---|---|---|---|---|
| phi3:mini | ~36s | ~2.5GB | ~3,000 | ~$0.001 |
| mistral:7b | ~36s | ~4.5GB | ~3,000 | ~$0.001 |
| qwen2.5:7b | ~44s | ~4.5GB | ~3,000 | ~$0.001 |

*Estimado: GPU consumer ~150W × 40s = 0.0017 kWh × $0.50/kWh ≈ $0.001

### API (lo que habría costado)

| Modelo API | Tokens input | Tokens output | Costo/corrida |
|---|---|---|---|
| GPT-4o-mini | ~30,000 | ~3,000 | ~$0.006 |
| Claude Haiku | ~30,000 | ~3,000 | ~$0.008 |
| GPT-4o | ~30,000 | ~3,000 | ~$0.12 |

(Estimaciones basadas en pricing público a julio 2026)

### Comparativa (10 corridas × 3 modelos = 30 corridas)

| Método | Costo total | Tiempo total |
|---|---|---|
| Local (GPU 8GB) | ~$0.03 | ~20 min |
| API (GPT-4o-mini) | ~$0.18 | ~15 min |
| API (GPT-4o) | ~$3.60 | ~10 min |

## Decisión

**Se eligió local** por tres razones:
1. **Costo cero efectivo** — la electricidad es despreciable
2. **Sin límites de rate** — se pueden correr N runs sin throttling
3. **Reproducibilidad** — el mismo modelo local da resultados
   consistentes; los modelos API pueden cambiar entre versiones

## Cuándo tendría sentido usar API

- Para el **modelo techo** en la comparación del N3 (un solo run
  con GPT-4o o Claude Sonnet para medir la brecha con modelos locales)
- Si la suite creciera a >100 tareas con modelos >14B que no entren
  en la GPU local
- Para SFT (N4): generar trayectorias de calidad con un modelo
  grande como "profesor", filtrarlas, y entrenar local con QLoRA

## Conclusión

Para este nivel (benchmark de 30 tareas CLI), el costo de cómputo
local es 100x menor que API, con resultados comparables en calidad.
La GPU de 8GB es suficiente para modelos hasta 7B cuantizados.
El bottleneck no es cómputo sino calidad del prompt y diseño de
tareas — ambos mejorables sin gastar más.
