# Built from the top of the repository, because it uses the toolkit in workday-portfolio.
FROM python:3.13-slim
WORKDIR /app/appliance
RUN pip install --no-cache-dir uv==0.11.*
COPY workday-portfolio/pyproject.toml workday-portfolio/uv.lock /app/workday-portfolio/
COPY workday-portfolio/src /app/workday-portfolio/src
COPY appliance/pyproject.toml appliance/uv.lock ./
RUN uv sync --frozen --no-dev
COPY appliance/src src
COPY appliance/config config
RUN useradd --create-home app && mkdir data && chown app data
USER app
ENV PATH=/app/appliance/.venv/bin:$PATH PYTHONPATH=/app/appliance/src WDKIT_HOME=/app/appliance PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
