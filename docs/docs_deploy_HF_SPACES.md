# Deploy en Hugging Face Spaces (Gradio)

## Nota importante

Docker SDK en HF Spaces es de pago (julio 2026). La alternativa
gratuita es Gradio SDK, pero el agente pierde el aislamiento de
Docker (los comandos se ejecutan en el servidor de HF, no en un
container). Para producción con aislamiento real, usar **Render**
(ver `docs/deploy/RENDER.md`).

## Si aún así querés usar HF Spaces (demo, sin aislamiento)

### Archivos necesarios (4)
```
requirements.txt       ← cambiar streamlit por gradio>=4.0.0
simple_chatbot.py
app.py                 ← versión Gradio (reescribir desde la de Streamlit)
README.md              ← con header YAML para HF
```

### Header YAML obligatorio en README.md
```yaml
---
title: SOMA Agent
emoji: 🤖
colorFrom: green
colorTo: blue
sdk: gradio
sdk_version: "5.29.0"
app_file: app.py
pinned: false
---
```

### Secrets (en Settings del Space)
| Secret | Valor |
|---|---|
| LLM_PROVIDER | huggingface |
| HF_API_TOKEN | hf_xxx... |
| HF_MODEL | Qwen/Qwen2.5-7B-Instruct |

### Pasos
1. Crear Space en huggingface.co/new-space → SDK **Gradio**
2. Configurar Secrets
3. Subir los 4 archivos
4. Esperar 1-2 min de build

## Recomendación

Usar **Render** en vez de HF Spaces: Docker gratis, aislamiento
real, y el mismo código que usás en local.
