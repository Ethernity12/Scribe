FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --no-create-home bot && mkdir -p logs && chown bot logs
USER bot

CMD ["sh", "-c", "alembic upgrade head && exec python main.py"]
