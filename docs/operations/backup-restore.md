# Backup and Restore Runbook

This runbook is a procedure, not a claim that backups are currently managed by this repository.

## Backup

Use the managed PostgreSQL provider's encrypted backup facility where available. For an operator-controlled export, run `pg_dump --format=custom --no-owner --file=<backup-file> "$DATABASE_URL"` from a trusted environment. Store the file outside the repository with restricted access and record its retention/expiry.

## Restore proof

1. Create a new isolated PostgreSQL database or temporary managed instance.
2. Restore with `pg_restore --no-owner --clean --if-exists --dbname="$RESTORE_DATABASE_URL" <backup-file>`.
3. Run `PYTHONPATH=apps/api apps/api/.venv/bin/alembic -c apps/api/alembic.ini upgrade head` against the restored database.
4. Run a read-only smoke check for `/api/v1/health`, `/api/v1/health/ready`, tenant-scoped reads, and a representative login/session lookup.
5. Compare the migration head, row counts for critical tables, and a small set of business invariants with the source environment.
6. Record duration, result, schema head, and any variance. Never restore over production as part of a test.

Do not place backup files, connection strings, or credentials in this repository. A restore is not considered proven until the isolated procedure has been executed and recorded by the operator.
