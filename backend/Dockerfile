# API AgentFlow : FastAPI + LangGraph.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Les dépendances d'abord : cette couche reste en cache tant que requirements.txt ne change pas.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts
COPY workflows ./workflows
COPY fixtures ./fixtures

# workspace/ (le dossier de travail des outils) et var/ (les bases SQLite) sont des volumes :
# ils ne font pas partie de l'image et survivent à la reconstruction du conteneur.
VOLUME ["/app/workspace", "/app/var"]

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/sante', timeout=2)"

CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
