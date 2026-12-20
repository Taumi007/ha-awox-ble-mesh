"""Read the credentials of the mesh from the AwoX/EGLO account.

Addresses and keys of the app are taken from fsaris/home-assistant-awox,
Copyright (c) 2020 Frans Saris, MIT license.
"""

from __future__ import annotations

import logging
from typing import Any, NamedTuple
from uuid import uuid4

from aiohttp import ClientError, ClientSession, ClientTimeout

URLS = (
    "https://l4hparse-prod.awox.cloud/parse/",
    "https://l4hparse-hc-prod.awox.cloud/parse/",
)
APPLICATION_ID = "55O69FLtoxPt67LLwaHGpHmVWndhZGn9Wty8PLrJ"
CLIENT_KEY = "PyR3yV65rytEicteNlQHSVNpAGvCByOrsLiEqJtI"
_LOGGER = logging.getLogger(__name__)

TIMEOUT = ClientTimeout(total=20)
# Lamps with Zigbee have their own password, the older ones use "mesh"
SERVICES = ("zigbee", "mesh")


class CloudError(Exception):
    """The cloud is not reachable or answers unexpectedly."""


class CloudLoginError(CloudError):
    """Account or password is wrong."""


class MeshCredentials(NamedTuple):
    """Access to a mesh."""

    name: str
    password: str
    key: str


async def async_fetch_credentials(
    session: ClientSession, username: str, password: str
) -> list[MeshCredentials]:
    """Return the meshes of an account, those of the newer lamps first."""
    headers = {
        "x-parse-application-id": APPLICATION_ID,
        "x-parse-client-key": CLIENT_KEY,
        "x-parse-installation-id": str(uuid4()),
    }
    error: CloudError = CloudLoginError()
    # An account can have meshes on both servers
    found: list[tuple[int, MeshCredentials]] = []
    logged_in = False
    for url in URLS:
        try:
            login = await _post(
                session,
                f"{url}login",
                headers,
                {"username": username, "password": password, "_method": "GET"},
            )
            logged_in = True
            owner = {
                "__type": "Pointer",
                "className": "_User",
                "objectId": login["objectId"],
            }
            answer = await _post(
                session,
                f"{url}classes/Credential",
                {**headers, "x-parse-session-token": login["sessionToken"]},
                {"where": {"owner": owner}, "_method": "GET"},
            )
            # Names and fields only, the values are secret
            _LOGGER.warning(
                "AwoX cloud %s: %s",
                url,
                [
                    (item.get("service"), item.get("client_id"), sorted(item))
                    for item in answer["results"]
                ],
            )
            found += [
                (
                    SERVICES.index(item["service"]),
                    MeshCredentials(
                        item["client_id"],
                        item["access_token"],
                        item.get("refresh_token") or "",
                    ),
                )
                for item in answer["results"]
                if item.get("service") in SERVICES
                and item.get("client_id")
                and item.get("access_token")
            ]
        except CloudLoginError:
            continue
        except CloudError as err:
            error = err
            continue
        except (KeyError, TypeError, AttributeError) as err:
            error = CloudError(f"Unexpected answer: {type(err).__name__}")
            continue
    if found:
        return [item for _, item in sorted(found, key=lambda entry: entry[0])]
    if logged_in:
        raise CloudError("No mesh in this account")
    raise error


async def _post(
    session: ClientSession, url: str, headers: dict[str, str], data: dict[str, Any]
) -> dict[str, Any]:
    try:
        async with session.post(
            url, headers=headers, json=data, timeout=TIMEOUT
        ) as response:
            if response.status in (400, 401, 403, 404):
                raise CloudLoginError
            if response.status != 200:
                raise CloudError(f"Status {response.status}")
            return await response.json(content_type=None)
    except (ClientError, TimeoutError, ValueError) as err:
        raise CloudError(type(err).__name__) from err
