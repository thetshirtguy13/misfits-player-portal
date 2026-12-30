FROM python:3.12-slim-trixie
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client-17 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8000
CMD if python transfer.py copy; then exec gunicorn --bind 0.0.0.0:$PORT app:app; else exec gunicorn --bind 0.0.0.0:$PORT standby:app; fi
