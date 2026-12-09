FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8010

COPY pyproject.toml README.md ./
COPY src ./src
COPY static ./static

RUN pip install --no-cache-dir .

EXPOSE 8010
VOLUME ["/app/data"]

CMD ["python", "-m", "sentinel.main", "serve", "--port", "8010"]
