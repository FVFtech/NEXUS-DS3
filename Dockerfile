FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 nexus && useradd --uid 10001 --gid nexus --no-create-home nexus
RUN mkdir -p /app/var && chown 10001:10001 /app/var
COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY --chown=10001:10001 nexus /app/nexus
COPY --chown=10001:10001 infra/migrations /app/infra/migrations
COPY --chown=10001:10001 infra/certs /app/infra/certs
COPY --chown=10001:10001 openapi.json /app/openapi.json
RUN sha256sum -c infra/certs/SHA256SUMS
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3)"
CMD ["uvicorn", "nexus.web:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--limit-concurrency", "100"]
