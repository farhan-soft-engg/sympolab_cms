FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 10000
# Render provides PORT (10000 by default). Apply database migrations before
# accepting traffic so a fresh PostgreSQL database is ready on first deploy.
CMD ["sh", "-c", "alembic upgrade head && python seed_data.py && exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000}"]
