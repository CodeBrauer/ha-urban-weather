"""
The user's Netatmo account, taken from the core `netatmo` integration.

The core integration owns the account and its token; this module is the only place that
reads them. Never open a second OAuth session on that token: two refreshes at the same
time could invalidate each other.
"""

from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.hass_dict import HassKey

from custom_components.urban_weather.const import (
    DOMAIN,
    LOGGER,
    NETWORK_INFO_URL,
    REQUEST_TIMEOUT_S,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiRateLimitError,
)
from custom_components.urban_weather.rate_limiter import (
    RateLimiter,
    RequestDeferredError,
    async_get_request_store,
)

from .common import HEADERS, HTTP_BAD_REQUEST, HTTP_TOO_MANY_REQUESTS, retry_after

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

NETATMO_DOMAIN = "netatmo"
CLOUD_IMPLEMENTATION = "cloud"
PUBLIC_DATA_URL = "https://api.netatmo.com/api/getpublicdata"

# Netatmo allows an app with one user 2 requests per 10 s. The hourly cap is our own: it
# leaves the larger part of the user's quota to the core integration.
PACE_WINDOW_S = 10
REQUESTS_PER_HOUR = 40
ACCOUNT_LIMITS = ((2, PACE_WINDOW_S), (REQUESTS_PER_HOUR, 3600))

# Passing failures of Netatmo's backend: HTTP 503 (code 27) names a Retry-After of a few
# seconds, HTTP 500 (code 11) names none.
RETRY_STATUSES = frozenset({500, 503})
MAX_RETRIES = 3
RETRY_DELAY_S = 10
MAX_RETRY_DELAY_S = 30
# Netatmo reports a used up quota as HTTP 403 with this code, or as HTTP 429.
HTTP_FORBIDDEN = 403
QUOTA_USED_CODE = 26

DATA_ACCOUNT: HassKey[NetatmoAccount] = HassKey(f"{DOMAIN}_netatmo_account")


class AccountProblem(StrEnum):
    """Why the account of the core integration cannot be used."""

    # Not set up, or disabled.
    MISSING = "netatmo_missing"
    # Linked through Home Assistant Cloud: requests would use Nabu Casa's app and quota.
    CLOUD = "netatmo_cloud"
    # Still starting, retrying or waiting for a new login; it reports that itself.
    NOT_LOADED = "netatmo_not_loaded"
    # A version of the core integration that keeps its token elsewhere.
    INCOMPATIBLE = "netatmo_incompatible"


# Problems only the user can solve; each one is a repair issue.
REPAIR_ISSUES = (
    AccountProblem.MISSING,
    AccountProblem.CLOUD,
    AccountProblem.INCOMPATIBLE,
)
PROBLEM_TEXTS = {
    AccountProblem.MISSING: "the Netatmo integration is not set up",
    AccountProblem.CLOUD: "Netatmo is linked through Home Assistant Cloud",
    AccountProblem.NOT_LOADED: "the Netatmo integration is not loaded",
    AccountProblem.INCOMPATIBLE: "the Netatmo integration does not offer its token",
}


class AccountError(ApiError):
    """The account of the core integration cannot be used."""

    def __init__(self, problem: AccountProblem) -> None:
        """Store the problem."""
        super().__init__(PROBLEM_TEXTS[problem])
        self.problem = problem


def _core_entry(hass: HomeAssistant) -> ConfigEntry | None:
    entries = hass.config_entries.async_entries(
        NETATMO_DOMAIN, include_ignore=False, include_disabled=False
    )
    return entries[0] if entries else None


def _token_getter(entry: ConfigEntry) -> Any:
    """Return the token method of the core integration, None if it is gone."""
    auth = getattr(getattr(entry, "runtime_data", None), "auth", None)
    getter = getattr(auth, "async_get_access_token", None)
    return getter if callable(getter) else None


def account_problem(hass: HomeAssistant) -> AccountProblem | None:
    """Return why the account cannot be used, None if it can. Sends no request."""
    entry = _core_entry(hass)
    if entry is None:
        return AccountProblem.MISSING
    if entry.data.get("auth_implementation") == CLOUD_IMPLEMENTATION:
        return AccountProblem.CLOUD
    if entry.state is not ConfigEntryState.LOADED:
        return AccountProblem.NOT_LOADED
    return None if _token_getter(entry) else AccountProblem.INCOMPATIBLE


@callback
def async_update_issues(hass: HomeAssistant, problem: AccountProblem | None) -> None:
    """Show the repair issue of the current problem and remove the others."""
    for issue in REPAIR_ISSUES:
        if issue is not problem:
            ir.async_delete_issue(hass, DOMAIN, issue)
            continue
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue,
            is_fixable=False,
            learn_more_url=NETWORK_INFO_URL.format(network=NETATMO_DOMAIN),
            severity=ir.IssueSeverity.ERROR,
            translation_key=issue,
        )


def _error_code(body: Any) -> int | None:
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, int) else None


class _TemporaryError(ApiConnectionError):
    """A failure of Netatmo's backend that a retry after `delay` seconds can solve."""

    def __init__(self, message: str, delay: float) -> None:
        super().__init__(message)
        self.delay = delay


class NetatmoAccount:
    """Requests with the user's account; one instance, shared by all areas."""

    def __init__(
        self, hass: HomeAssistant, session: aiohttp.ClientSession, limiter: RateLimiter
    ) -> None:
        """Keep the session and the request windows of the account."""
        self._hass = hass
        self._session = session
        self._limiter = limiter

    def check_access(self) -> None:
        """Raise AccountError, with its repair issue, if the account is not usable."""
        if problem := account_problem(self._hass):
            async_update_issues(self._hass, problem)
            raise AccountError(problem)

    async def _async_access_token(self) -> str:
        """Return a valid token of the core integration, which refreshes it."""
        problem = account_problem(self._hass)
        token: str | None = None
        if problem is None and (entry := _core_entry(self._hass)):
            try:
                token = await _token_getter(entry)()
            except (aiohttp.ClientError, HomeAssistantError, TimeoutError) as err:
                # The type only: the message can contain the token request.
                msg = f"No access token from Netatmo: {type(err).__name__}"
                raise ApiConnectionError(msg) from err
            except (AttributeError, TypeError) as err:
                LOGGER.debug("Unexpected Netatmo integration: %s", type(err).__name__)
            if not isinstance(token, str):
                problem = AccountProblem.INCOMPATIBLE
        async_update_issues(self._hass, problem)
        if problem or token is None:
            raise AccountError(problem or AccountProblem.INCOMPATIBLE)
        return token

    async def _async_wait_for_turn(self) -> None:
        """Wait for the short window; a used up hour defers the request instead."""
        while wait := self._limiter.wait_time():
            if wait > PACE_WINDOW_S:
                raise RequestDeferredError(wait)
            await asyncio.sleep(wait)
        self._limiter.acquire()

    async def async_get_public_data(self, params: Mapping[str, str]) -> Any:
        """
        Return the JSON of a getpublicdata request, repeated after passing failures.

        Every attempt counts towards the budget. Raises AccountError,
        ApiRateLimitError, RequestDeferredError, ApiConnectionError or ApiError.
        """
        retries = 0
        while True:
            token = await self._async_access_token()
            await self._async_wait_for_turn()
            try:
                return await self._async_request(params, token)
            except _TemporaryError as err:
                if retries == MAX_RETRIES:
                    raise
                retries += 1
                LOGGER.debug("%s, retry %d in %.0f s", err, retries, err.delay)
                await asyncio.sleep(err.delay)

    async def _async_request(self, params: Mapping[str, str], token: str) -> Any:
        try:
            async with self._session.get(
                PUBLIC_DATA_URL,
                params=params,
                headers={**HEADERS, "Authorization": f"Bearer {token}"},
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S),
            ) as response:
                try:
                    body = await response.json(content_type=None)
                except ValueError:
                    body = None
                if response.status >= HTTP_BAD_REQUEST:
                    self._raise_for_status(response, _error_code(body))
                return body
        except (aiohttp.ClientError, TimeoutError) as err:
            msg = f"Error fetching Netatmo stations: {type(err).__name__}"
            raise ApiConnectionError(msg) from err

    def _raise_for_status(
        self, response: aiohttp.ClientResponse, code: int | None
    ) -> None:
        status = response.status
        if status == HTTP_TOO_MANY_REQUESTS or (
            status == HTTP_FORBIDDEN and code == QUOTA_USED_CODE
        ):
            wait = retry_after(response.headers)
            # The quota belongs to the account, so the other areas wait as well.
            self._limiter.block_for(wait)
            raise ApiRateLimitError(wait)
        msg = f"HTTP {status} (code {code}) for Netatmo stations"
        if status in RETRY_STATUSES:
            delay = (
                min(retry_after(response.headers), MAX_RETRY_DELAY_S)
                if "Retry-After" in response.headers
                else RETRY_DELAY_S
            )
            raise _TemporaryError(msg, delay)
        raise ApiError(msg)


async def async_get_account(hass: HomeAssistant) -> NetatmoAccount:
    """Return the account shared by all areas, with its request windows restored."""
    requests = await async_get_request_store(hass)
    # No await from here on, so concurrent first calls share one account.
    if DATA_ACCOUNT not in hass.data:
        limiter = RateLimiter(ACCOUNT_LIMITS)
        requests.async_track("netatmo.account", limiter)
        hass.data[DATA_ACCOUNT] = NetatmoAccount(
            hass, async_get_clientsession(hass), limiter
        )
    return hass.data[DATA_ACCOUNT]
