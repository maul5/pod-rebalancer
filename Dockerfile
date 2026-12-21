FROM harbor.local/manager/pod-rebalancer@sha256:e74c33ce06603a3e5e50b2d27af2ee640d4826300e82dd1460ceb6b065054d43 AS previous
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Retain kubectl 1.35.4 for the k3s 1.34 cluster.
COPY --from=previous /usr/local/bin/kubectl /usr/local/bin/kubectl

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

CMD ["python", "-m", "app.main"]
