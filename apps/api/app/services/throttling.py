"""Distributed login abuse protection backed by Redis."""

import hashlib
import hmac
import logging
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings

logger = logging.getLogger(__name__)
_BUCKET_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = ARGV[1]
end
return {count, ttl}
"""


@dataclass(frozen=True, slots=True)
class ThrottleDecision:
    allowed: bool
    retry_after: int | None = None
    degraded: bool = False


class LoginThrottleService:
    """Use independent expiring buckets so no single account lockout is permanent."""

    def __init__(self, redis: Redis | None, settings: Settings) -> None:
        self.redis = redis
        self.settings = settings

    async def record_attempt(self, email: str, source: str) -> ThrottleDecision:
        if not self.settings.auth_throttle_enabled:
            return ThrottleDecision(allowed=True)

        if self.redis is None:
            self._log_degraded("redis_not_configured")
            return self._degraded_decision()

        keys = self._keys(email, source)
        limits = (
            self.settings.auth_throttle_account_limit,
            self.settings.auth_throttle_source_limit,
            self.settings.auth_throttle_combined_limit,
        )
        windows = (
            self.settings.auth_throttle_account_window_seconds,
            self.settings.auth_throttle_source_window_seconds,
            self.settings.auth_throttle_combined_window_seconds,
        )

        try:
            async with self.redis.pipeline(transaction=True) as pipeline:
                for key, window in zip(keys, windows, strict=True):
                    pipeline.eval(_BUCKET_SCRIPT, 1, key, window)
                results = await pipeline.execute()
        except (RedisError, OSError, TimeoutError):
            self._log_degraded("redis_unavailable")
            return self._degraded_decision()

        counts = [int(result[0]) for result in results]
        ttls = [int(result[1]) for result in results]
        blocked_ttls = [
            ttl for count, limit, ttl in zip(counts, limits, ttls, strict=True) if count > limit
        ]
        if not blocked_ttls:
            return ThrottleDecision(allowed=True)

        return ThrottleDecision(allowed=False, retry_after=max(1, max(blocked_ttls)))

    async def record_success(self, email: str, source: str) -> None:
        """Clear account-specific failures without clearing the source-wide bucket."""

        if not self.settings.auth_throttle_enabled or self.redis is None:
            return

        try:
            keys = self._keys(email, source)
            await self.redis.delete(keys[0], keys[2])
        except (RedisError, OSError, TimeoutError):
            self._log_degraded("redis_unavailable_on_success_reset")

    async def record_action(self, action: str, identity: str, source: str) -> ThrottleDecision:
        """Throttle marketplace actions without sharing authentication buckets."""
        if not self.settings.auth_throttle_enabled or self.redis is None:
            if self.settings.auth_throttle_enabled and self.redis is None:
                self._log_degraded("redis_not_configured")
            return self._degraded_decision()
        key = (
            f"pharma:market:action:{self._digest(action, identity)}:"
            f"{self._digest('source', source or 'unknown')}"
        )
        try:
            result = await self.redis.eval(
                _BUCKET_SCRIPT,
                1,
                key,
                self.settings.market_action_window_seconds,
            )
        except (RedisError, OSError, TimeoutError):
            self._log_degraded("redis_unavailable")
            return self._degraded_decision()
        count, ttl = int(result[0]), int(result[1])
        return ThrottleDecision(
            allowed=count <= self.settings.market_action_limit,
            retry_after=max(1, ttl) if count > self.settings.market_action_limit else None,
        )

    def _keys(self, email: str, source: str) -> tuple[str, str, str]:
        account = self._digest("account", email.strip().lower())
        source_digest = self._digest("source", source or "unknown")
        combined = self._digest("combined", f"{email.strip().lower()}\x00{source or 'unknown'}")
        return (
            f"pharma:auth:fail:account:{account}",
            f"pharma:auth:fail:source:{source_digest}",
            f"pharma:auth:fail:combined:{combined}",
        )

    def _digest(self, dimension: str, value: str) -> str:
        secret = self.settings.auth_throttle_key_secret
        if not secret:
            if self.settings.app_env not in {"development", "test"}:
                raise RuntimeError(
                    "AUTH_THROTTLE_KEY_SECRET is required outside local development."
                )
            secret = "local-development-only-throttle-key"

        return hmac.new(
            secret.encode("utf-8"),
            f"{dimension}:{value}".encode(),
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def _log_degraded(reason: str) -> None:
        logger.warning("authentication_throttling_degraded", extra={"reason": reason})

    def _degraded_decision(self) -> ThrottleDecision:
        if (
            self.settings.app_env.lower() in {"production", "prod"}
            and self.settings.auth_throttle_fail_closed
        ):
            return ThrottleDecision(allowed=False, retry_after=30, degraded=True)
        return ThrottleDecision(allowed=True, degraded=True)
