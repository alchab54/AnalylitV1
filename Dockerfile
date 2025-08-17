# AnalyLit V1.0.9 - Dockerfile Principal
# Image principale pour le serveur web Flask

FROM python:3.11-slim

LABEL maintainer="AnalyLit Team"
LABEL version="1.0.9"
LABEL description="AnalyLit - AI-Powered Scientific Literature Analysis Platform"

# Configuration des variables d'environnement
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV FLASK_APP=server.py
ENV FLASK_ENV=production

# Installation des dépendances système
RUN apt-get update && apt-get install -y \
    curl \
    gcc \
    g++ \
    git \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

# Création de l'utilisateur applicatif
RUN groupadd -r analylit && useradd -r -g analylit -d /app -s /bin/bash analylit

# Création des répertoires
RUN mkdir -p /app/projects /app/logs /app/static
RUN chown -R analylit:analylit /app

# Installation des dépendances Python
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copie du code source
COPY --chown=analylit:analylit . /app/

# Configuration des volumes
VOLUME ["/app/projects", "/app/logs"]

# Configuration utilisateur
USER analylit

# Exposition du port
EXPOSE 5001

# Point d'entrée
WORKDIR /app
CMD ["python", "server.py"]

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD curl -f http://localhost:5001/api/health || exit 1