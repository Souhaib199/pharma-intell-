# Migration Runbook

Schema changes are created as reviewed Alembic revisions and applied with `alembic upgrade head`. Production schema must never be edited manually. Before deployment, inspect the generated SQL and migration downgrade behavior where practical, and take a verified backup according to `docs/operations/backup-restore.md`.

Use an isolated database for migration rehearsal. Destructive changes require explicit review, a rollback or forward-repair plan, and confirmation that old application versions cannot write incompatible data. The application and worker deployment should use the same migration head before enabling new code paths.
