# The gate on Cloud Run (deploy.py). gate.py reads its secrets from Secret Manager at start (GCP_PROJECT is set).
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client && rm -rf /var/lib/apt/lists/* && useradd -m app
WORKDIR /app
COPY gate.py agent.py ./
USER app
ENV PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "gate.py"]
