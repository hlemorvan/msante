FROM python:3.11-slim
WORKDIR /app

COPY storage /app/storage
COPY agents/requirements.txt /app/agents/requirements.txt
RUN pip install --no-cache-dir -r /app/agents/requirements.txt -e /app/storage

COPY agents /app/agents
WORKDIR /app/agents

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
