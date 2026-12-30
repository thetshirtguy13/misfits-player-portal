FROM python:3.12-slim-trixie
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client-17 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8000
CMD if [ -n "$BASEBALL_TARGET_URL" ]; then python transfer.py trial || echo "BASEBALL trial failed, keeping original database"; fi; exec gunicorn --bind 0.0.0.0:$PORT app:app
