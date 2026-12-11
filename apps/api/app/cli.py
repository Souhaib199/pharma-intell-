"""Trusted operator CLI for administrative provisioning."""

import argparse
import asyncio
import getpass
import sys
from datetime import UTC, date, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.db.tenancy import platform_scope, tenant_scope
from app.domains.actions.service import ActionService
from app.domains.actions.sweeps import run_detection_sweeps
from app.domains.auth.models import AuthSession
from app.domains.communications.models import CommunicationDelivery
from app.domains.orders.sweep import DEFAULT_HOLD_HOURS, release_stale_reservations
from app.domains.portal.models import PortalInvitation, PortalPasswordResetToken, PortalSession
from app.domains.tenants.models import Tenant
from app.domains.tenants.schemas import TenantCreate
from app.domains.users.schemas import UserCreate
from app.services.provisioning import ProvisioningConflict, TenantAdminProvisioningService


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser("create-tenant-admin")
    provision.add_argument("--legal-name", required=True)
    provision.add_argument("--display-name", required=True)
    provision.add_argument("--tenant-slug", required=True)
    provision.add_argument("--email", required=True)
    provision.add_argument("--first-name", required=True)
    provision.add_argument("--last-name", required=True)
    for name in ("cleanup-sessions", "cleanup-tokens", "cleanup-communications"):
        cleanup = commands.add_parser(name)
        cleanup.add_argument("--older-than-days", type=int, default=30)
    sweep = commands.add_parser("release-stale-reservations")
    sweep.add_argument(
        "--hold-hours",
        type=int,
        default=DEFAULT_HOLD_HOURS,
        help="How long a confirmed order may hold stock without being picked.",
    )
    commands.add_parser(
        "detect-actions",
        help="Raise Actions for lapsed certificates and overdue invoices. Run daily.",
    )
    return parser


async def _detect_actions() -> int:
    """Raise the Actions that a date, not a person, makes true.

    Run once a day. Safe to run more often: every Action is deduplicated, so
    a second run the same day raises nothing new.
    """
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is required for maintenance.")
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    today = date.today()
    certificates = payments = near_expiry = reorder = expired = documents = 0
    try:
        async with session_factory() as session:
            async with platform_scope(session):
                tenant_ids = list(await session.scalars(select(Tenant.id)))
            for tenant_id in tenant_ids:
                async with tenant_scope(session, tenant_id):
                    counts = await run_detection_sweeps(
                        session, tenant_id, ActionService(session), today
                    )
                certificates += counts.certificates_expired
                payments += counts.payments_overdue
                near_expiry += counts.near_expiry_at_risk
                reorder += counts.reorder_points_breached
                expired += counts.expired_stock_on_hand
                documents += counts.documents_expiring
            await session.commit()
    finally:
        await engine.dispose()
    print(
        f"detect-actions: certificates_expired={certificates} payments_overdue={payments} "
        f"near_expiry_at_risk={near_expiry} reorder_points_breached={reorder} "
        f"expired_stock_on_hand={expired} documents_expiring={documents}"
    )
    return 0


async def _release_stale_reservations(args: argparse.Namespace) -> int:
    """Free stock held by orders nobody is working, tenant by tenant.

    Run on a schedule. Without it a reservation has no expiry, and the
    depot's sellable stock drifts below what it actually holds.
    """
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is required for maintenance.")
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            async with platform_scope(session):
                tenant_ids = list(await session.scalars(select(Tenant.id)))
            total = 0
            for tenant_id in tenant_ids:
                async with tenant_scope(session, tenant_id):
                    result = await release_stale_reservations(
                        session,
                        tenant_id,
                        hold_hours=args.hold_hours,
                        actions=ActionService(session),
                    )
                    total += result.released_reservations
                    if result.released_reservations:
                        print(
                            f"{tenant_id}: released {result.released_reservations} "
                            f"reservations ({result.released_units} units) across "
                            f"{len(result.affected_orders)} orders"
                        )
            await session.commit()
    finally:
        await engine.dispose()
    print(f"release-stale-reservations: released={total}")
    return 0


async def _create_tenant_admin(args: argparse.Namespace, password: str) -> int:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is required for provisioning.")

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            try:
                result = await TenantAdminProvisioningService(session, settings).provision(
                    tenant=TenantCreate(
                        legal_name=args.legal_name,
                        display_name=args.display_name,
                        slug=args.tenant_slug,
                    ),
                    user=UserCreate(
                        email=args.email,
                        first_name=args.first_name,
                        last_name=args.last_name,
                    ),
                    password=password,
                )
            except IntegrityError as exc:
                raise ProvisioningConflict(
                    "Tenant or user data conflicts with existing records."
                ) from exc
    finally:
        await engine.dispose()

    print(
        f"Created tenant-admin: tenant_id={result.tenant_id} "
        f"user_id={result.user_id} email={result.email} role={result.role_key}"
    )
    return 0


async def _cleanup(args: argparse.Namespace) -> int:
    if args.older_than_days < 1 or args.older_than_days > 3650:
        raise ValueError("older-than-days must be between 1 and 3650.")
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is required for maintenance.")
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=args.older_than_days)
    try:
        async with session_factory() as session:
            removed = 0
            if args.command == "cleanup-sessions":
                for model in (AuthSession, PortalSession):
                    result = await session.execute(
                        delete(model).where(
                            or_(
                                model.expires_at <= now,
                                model.revoked_at.is_not(None),
                                model.updated_at <= cutoff,
                            )
                        )
                    )
                    removed += int(result.rowcount or 0)
            elif args.command == "cleanup-tokens":
                for model in (
                    PortalInvitation,
                    PortalPasswordResetToken,
                ):
                    result = await session.execute(
                        delete(model).where(
                            or_(
                                model.expires_at <= now,
                                model.used_at.is_not(None),
                                model.revoked_at.is_not(None),
                                model.created_at <= cutoff,
                            )
                        )
                    )
                    removed += int(result.rowcount or 0)
            else:
                sent_cutoff = now - timedelta(days=settings.communication_retention_days)
                dead_letter_cutoff = now - timedelta(
                    days=settings.communication_dead_letter_retention_days
                )
                result = await session.execute(
                    delete(CommunicationDelivery).where(
                        (CommunicationDelivery.status == "sent")
                        & (CommunicationDelivery.created_at <= sent_cutoff)
                        | CommunicationDelivery.status.in_(("failed", "dead_letter"))
                        & (CommunicationDelivery.created_at <= dead_letter_cutoff)
                    )
                )
                removed = int(result.rowcount or 0)
            await session.commit()
    finally:
        await engine.dispose()
    print(f"{args.command}: removed={removed}")
    return 0


def main() -> int:
    args = _parser().parse_args()
    if args.command == "release-stale-reservations":
        return asyncio.run(_release_stale_reservations(args))
    if args.command == "detect-actions":
        return asyncio.run(_detect_actions())
    if args.command != "create-tenant-admin":
        try:
            return asyncio.run(_cleanup(args))
        except (ValidationError, ValueError) as exc:
            print(f"Maintenance rejected: {exc}", file=sys.stderr)
            return 2
        except Exception:
            print("Maintenance failed.", file=sys.stderr)
            return 1

    password = getpass.getpass("New administrator password: ")
    confirmation = getpass.getpass("Confirm administrator password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 2

    try:
        return asyncio.run(_create_tenant_admin(args, password))
    except (ProvisioningConflict, ValidationError, ValueError) as exc:
        print(f"Provisioning rejected: {exc}", file=sys.stderr)
        return 2
    except Exception:
        print("Provisioning failed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
