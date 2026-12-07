"""Claude account status, parsed from `claude auth status` (JSON)."""

import json
from dataclasses import dataclass
from datetime import datetime

_PLANS = {"team": "Team", "pro": "Pro", "max": "Max", "enterprise": "Enterprise", "free": "Free"}


@dataclass(frozen=True)
class AccountStatus:
    logged_in: bool
    email: str = ""
    organization: str = ""
    plan: str = ""
    expires_at: datetime | None = None
    error: str = ""

    @property
    def summary(self) -> str:
        if not self.logged_in:
            return "Sin sesión"
        return " · ".join(x for x in (self.email, self.plan) if x)


def parse_status(text: str) -> AccountStatus:
    """Never raises: a broken answer means "not logged in" with an error message."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return AccountStatus(False, error="Respuesta inesperada de «claude auth status».")
    if not isinstance(data, dict) or not data.get("loggedIn"):
        return AccountStatus(False)
    expires = None
    raw = data.get("loginExpiresAt")
    if isinstance(raw, str):
        try:
            expires = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone()
        except ValueError:
            expires = None
    plan = data.get("subscriptionType") or ""
    return AccountStatus(
        logged_in=True,
        email=data.get("email") or "",
        organization=data.get("orgName") or "",
        plan=_PLANS.get(plan, plan.capitalize()),
        expires_at=expires,
    )
