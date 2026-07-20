FROM python:3.11-slim
WORKDIR /app

COPY storage /app/storage
COPY gateway/requirements.txt /app/gateway/requirements.txt
RUN pip install --no-cache-dir -r /app/gateway/requirements.txt -e /app/storage

COPY gateway /app/gateway
WORKDIR /app/gateway

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
