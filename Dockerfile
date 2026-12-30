FROM python:3.12-slim-trixie
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8000
CMD : "${BASEBALL_TARGET_URL:?Missing Render baseball database connection}" && exec gunicorn --bind 0.0.0.0:$PORT app:app
