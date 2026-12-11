# API FastAPI + moteur de score + modèle d'IA
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
# Au premier démarrage : crée les données (MongoDB + Neo4j) et entraîne le modèle, puis lance l'API
CMD ["python", "-m", "scripts.docker_start"]
