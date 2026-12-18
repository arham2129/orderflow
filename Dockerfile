FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m demo
COPY --chown=demo:demo . .
USER demo
CMD ["daphne","-b","0.0.0.0","-p","8000","core.asgi:application"]
