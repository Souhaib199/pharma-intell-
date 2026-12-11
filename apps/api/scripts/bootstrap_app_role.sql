-- Application database role.
--
-- Row-level security is bypassed entirely by a superuser, and by any role
-- holding BYPASSRLS, regardless of ENABLE or FORCE on the table. An
-- application that connects as the bootstrap superuser has no tenant
-- isolation at all, however many policies exist.
--
-- So the application gets its own role: it can read and write every table,
-- and it is subject to every policy. Migrations keep using the owner.
--
-- Run once per database, as the owner:
--   psql "$ADMIN_DATABASE_URL" -v app_password="'...'" -f bootstrap_app_role.sql
--
-- tests/test_rls.py asserts at runtime that the connected role is neither a
-- superuser nor BYPASSRLS, so a misconfigured deployment fails loudly
-- rather than quietly serving every tenant's data to everyone.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'medixos_app') THEN
        CREATE ROLE medixos_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

-- Set the password every run, so rotating it is this one command and so a
-- first deployment does not end with a role that cannot log in. This file
-- documented the variable and never used it, which produced exactly that.
ALTER ROLE medixos_app PASSWORD :app_password;

-- Never let this drift: an ALTER elsewhere must not hand the app a bypass.
-- Only issued when something has drifted, because a managed database's
-- owner (Render's, for one) is not a superuser and may not touch these
-- attributes at all; on a clean role there is nothing to undo. If one has
-- drifted and the owner cannot undo it, this fails, and the app does not
-- start, which is the point.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'medixos_app'
          AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb)
    ) THEN
        ALTER ROLE medixos_app NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO medixos_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO medixos_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO medixos_app;

-- Tables created by future migrations are covered automatically.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO medixos_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO medixos_app;

-- The audit trail is append-only. The trigger blocks UPDATE and DELETE, but
-- the grant should not suggest otherwise in the first place.
REVOKE UPDATE, DELETE ON audit_events FROM medixos_app;

-- Action transitions are what the staff performance view is computed from. A
-- score anyone can edit the inputs of measures nothing, so the log is
-- append-only at the privilege level and not merely by convention in code.
REVOKE UPDATE, DELETE ON action_transitions FROM medixos_app;
