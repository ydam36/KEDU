FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 EMBEDDING_DEVICE=cpu MPLBACKEND=Agg KEDU_RUNTIME_DIR=/runtime
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements-cloud.txt .
COPY coaching/requirements.txt coaching/requirements.txt
COPY coaching/requirements.txt coaching/requirements.txt
RUN pip install --no-cache-dir -r requirements-cloud.txt
COPY . .
CMD ["sh", "-c", "exec python -m uvicorn web.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
