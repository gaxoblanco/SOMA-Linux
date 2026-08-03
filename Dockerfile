FROM python:3.11-slim

WORKDIR /app

# System dependencies
# Agrega 'ip' y 'ss' (T28/T30 de la suite de red fallaban
# con "command not found" porque python:3.11-slim no los trae por
# default).
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    git \
    iproute2 \
    net-tools \
    dnsutils \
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