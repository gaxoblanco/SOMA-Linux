FROM python:3.11-slim

# Establecer working directory
WORKDIR /app

# Instalar dependencias del sistema
RUN apt-get update && apt-get install -y \
    git \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copiar requirements
COPY requirements.txt .

# Instalar dependencias Python
RUN pip install --no-cache-dir -r requirements.txt

# Copiar código del proyecto
COPY . .

# Crear directorios necesarios
RUN mkdir -p /app/workspace /app/logs /app/data /app/results /app/tools

# Hacer entrypoint ejecutable
RUN chmod +x entrypoint.sh

# Usar entrypoint.sh
ENTRYPOINT ["bash", "entrypoint.sh"]

# Por defecto, ejecutar tests
CMD ["pytest", "tests/unit/test_sandbox_fase1.py", "-xvs"]