# The API, as it runs.
#
# Two things this image is careful about, because both have already caused
# a silent failure in this project:
#
#   * Migrations run as the database owner; the application connects as
#     medixos_app, which is NOSUPERUSER NOBYPASSRLS. A superuser connection
#     ignores every tenant-isolation policy, and the product looks fine
#     while doing it.
#   * The entrypoint waits for PostgreSQL rather than assuming it is up.

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

# postgresql-client supplies psql and pg_isready, both used at start-up.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first, so editing application code does not reinstall them.
COPY pyproject.toml ./
RUN python -m pip install --no-cache-dir \
    "alembic>=1.13,<2.0" \
    "asyncpg>=0.29,<1.0" \
    "argon2-cffi>=23.1,<26.0" \
    "boto3>=1.35,<2.0" \
    "cryptography>=42.0,<47.0" \
    "email-validator>=2.2,<3.0" \
    "fastapi>=0.115,<1.0" \
    "psycopg[binary]>=3.2,<4.0" \
    "pyotp>=2.9,<3.0" \
    "python-multipart>=0.0.9,<1.0" \
    "redis[hiredis]>=5.0,<6.0" \
    "sqlalchemy[asyncio]>=2.0,<3.0" \
    "uvicorn[standard]>=0.30,<1.0" \
    "pydantic-settings>=2.4,<3.0"

COPY . .

EXPOSE 8000
ENTRYPOINT ["/srv/scripts/entrypoint.sh"]
