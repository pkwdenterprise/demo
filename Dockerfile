FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src src
COPY config config
COPY extend-examples extend-examples
COPY contracts contracts
COPY fixtures fixtures
RUN useradd --create-home app && mkdir data && chown app data
USER app
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/src:/app/extend-examples WDKIT_HOME=/app PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["uvicorn", "portfolio.api:app", "--host", "0.0.0.0", "--port", "8080"]
