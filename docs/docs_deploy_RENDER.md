# Deploy SOMA Agent en Render (Docker, gratis)

## Por qué Render
- ✅ Docker real = aislamiento de verdad (el agente vive en un container)
- ✅ Sin tarjeta de crédito
- ✅ 750h/mes gratis (alcanza para 1 servicio 24/7)
- ⚠️ Se duerme a los 15min sin actividad, tarda ~30s en despertar

## Archivos que necesitás (estructura completa)
```
Dockerfile
docker-compose.yml
requirements.txt
config.toml
simple_chatbot.py
app.py
soma/
├── __init__.py
├── agent.py
├── llm.py
├── executor.py
├── verifier.py
├── prompts.py
├── filesystem.py
├── undo.py
├── config.py
├── validators.py
├── stats.py
└── benchmark/
    ├── __init__.py
    ├── tasks.py
    ├── runner.py
    ├── metrics.py
    └── __main__.py
```

Usar el `Dockerfile` adaptado (con `chmod 777 /app/workspace`),
no el de desarrollo local.

## Paso 1: Crear cuenta en Render

1. Ir a https://render.com → Sign Up (con GitHub es más rápido)
2. No pide tarjeta de crédito

## Paso 2: Subir código a GitHub

Render despliega desde un repo de GitHub. Si no tenés uno:

```bash
# En tu carpeta del proyecto
git init
git add Dockerfile requirements.txt simple_chatbot.py app.py config.toml
git commit -m "SOMA Agent - initial deploy"

# Crear repo en github.com y conectar
git remote add origin https://github.com/TU_USUARIO/soma-agent.git
git branch -M main
git push -u origin main
```

## Paso 3: Crear Web Service en Render

1. En el dashboard de Render → **New** → **Web Service**
2. Conectar tu repo de GitHub (`soma-agent`)
3. Configurar:

| Campo | Valor |
|---|---|
| **Name** | `soma-agent` |
| **Region** | Oregon (o el más cercano) |
| **Runtime** | **Docker** (detecta el Dockerfile automáticamente) |
| **Instance Type** | **Free** |

4. Click en **Create Web Service**

## Paso 4: Configurar variables de entorno

En la página del servicio → **Environment** → **Add Environment Variable**:

| Key | Value |
|---|---|
| `LLM_PROVIDER` | `huggingface` |
| `HF_API_TOKEN` | `hf_xxx...` (tu token real) |
| `HF_MODEL` | `Qwen/Qwen2.5-7B-Instruct` |

Render reinicia el servicio automáticamente al guardar.

## Paso 5: Esperar el build

- Render clona el repo, hace `docker build`, y levanta el container
- Tarda 3-5 min la primera vez
- Ver progreso en la pestaña **Logs** del servicio

**Qué buscar en los logs:**
```
✅ Bueno:
INFO - 🔧 LLM_PROVIDER=huggingface | ... (token=sí)
You can now view your Streamlit app in your browser.

❌ Malo:
INFO - ... (token=no)
→ Revisar que HF_API_TOKEN esté en Environment Variables
```

## Paso 6: Probar

Render te da una URL tipo:
```
https://soma-agent.onrender.com
```

La primera vez (o después de 15min sin uso) tarda ~30s en despertar.
Después funciona normal.

## Troubleshooting

### "Service is sleeping"
Normal en el tier gratuito. Esperá 30-60s, se levanta solo al
recibir un request.

### "Permission denied" al crear archivos
Verificar que el Dockerfile tenga `chmod 777 /app/workspace`.

### Build falla
Revisar que `requirements.txt` tenga `huggingface-hub>=1.20.0`
y no la versión vieja `0.19.0`.

### El LLM no responde
Verificar en Logs que aparezca `(token=sí)`. Si dice `(token=no)`,
falta `HF_API_TOKEN` en Environment Variables.

## Actualizar la app

Cada `git push` a `main` dispara un redeploy automático:
```bash
# Editar archivos...
git add .
git commit -m "fix: mejorar prompt"
git push
```
Render detecta el push y reconstruye (~2-3 min).
