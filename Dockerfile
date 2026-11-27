FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY config ./config
RUN pip install --no-cache-dir .
ENV GUARDRAIL_POLICY_PATH=/app/config/policy.yaml GUARDRAIL_DB_PATH=/data/audit.db
EXPOSE 8000
CMD ["uvicorn", "guardrail.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
