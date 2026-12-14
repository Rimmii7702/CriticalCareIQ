FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps && rm -rf /var/lib/apt/lists/*
ENV PYTHONUNBUFFERED=1 SPARK_LOCAL_IP=127.0.0.1
WORKDIR /app
COPY requirements-spark.txt requirements.txt ./
RUN pip install --no-cache-dir -r requirements-spark.txt -r requirements.txt
COPY criticalcareiq ./criticalcareiq
ENTRYPOINT ["python", "-m", "criticalcareiq"]
