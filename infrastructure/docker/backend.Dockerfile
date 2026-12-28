FROM python:3.12-slim

WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt "psycopg[binary]>=3.2.0"

COPY backend /app

RUN useradd -m -u 10001 devmind && mkdir -p /app/data && chown -R devmind:devmind /app
USER devmind

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
