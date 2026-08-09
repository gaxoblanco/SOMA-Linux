FROM python:3.11-slim

WORKDIR /app

# System dependencies
# Agrega 'procps' (ps, free, pkill, kill, top) — soma/services/
# (RamHog/DiscoHog) necesita que el agente pueda diagnosticar y matar
# procesos de verdad; sin esto, "ps aux"/"free -h"/"pkill -f X" fallan
# con "command not found", mismo patrón que el de ip/ss. 'psmisc' de
# más, por las dudas — algunas versiones de Debian separan ahí
# killall/fuser, no cuesta nada tenerlo.
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    git \
    iproute2 \
    net-tools \
    dnsutils \
    procps \
    psmisc \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application files
COPY soma/ ./soma/
COPY simple_chatbot.py .
COPY app.py .

# Streamlit config
RUN mkdir -p /app/.streamlit
COPY config.toml /app/.streamlit/config.toml

# Workspace con permisos abiertos (Render corre como no-root)
RUN mkdir -p /app/workspace && chmod 777 /app/workspace

EXPOSE 7860

HEALTHCHECK CMD curl --fail http://localhost:7860/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py", "--server.port=7860", "--server.address=0.0.0.0"]