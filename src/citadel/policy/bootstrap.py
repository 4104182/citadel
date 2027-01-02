"""Load the versioned OpenFGA model and its dev tuples. Idempotent.

    make policy-bootstrap

That runs the `policy-bootstrap` one-shot, which mounts the Keycloak admin
password for the length of the run. Reading it from the environment stopped
working when credentials left `Config.Env` (#221, #273), and the always-on api
must not hold a credential that can mint identities.

`policy/model.json` is generated from `policy/model.fga` by `make policy-model`
and committed, so the container never needs the OpenFGA CLI.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Final

from openfga_sdk.client.models import ClientTuple
from openfga_sdk.models.create_store_request import CreateStoreRequest
from openfga_sdk.models.write_authorization_model_request import WriteAuthorizationModelRequest
from openfga_sdk.sync import OpenFgaClient

from citadel.env import secret
from citadel.net import open_url
from citadel.policy import PolicyError, documents, load_catalog
from citadel.policy.catalog import ToolSpec
from citadel.policy.openfga import auth_headers, configuration, resolve_store_id

MODEL_PATH = Path(os.environ.get("CITADEL_POLICY_MODEL", "/app/policy/model.json"))
# The corpus the document tuples are derived from. Absent by default, so a
# deployment that never mounts it grants no document and runs keep the tenant
# tag alone.
KNOWLEDGE_DIR: Final = Path(os.environ.get("CITADEL_KNOWLEDGE_DIR", "/knowledge"))

# Dev tenants and their members. Usernames are resolved to Keycloak subs.
TENANTS: dict[str, list[str]] = {"lab-a": ["alice", "carol"], "lab-b": ["bob"]}


MAX_HTTP_RESPONSE_BYTES: Final = 16_777_216


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {value}")


def _read_json(response: Any) -> Any:
    raw = response.read(MAX_HTTP_RESPONSE_BYTES + 1)
    if len(raw) > MAX_HTTP_RESPONSE_BYTES:
        raise PolicyError(
            f"HTTP response exceeded {MAX_HTTP_RESPONSE_BYTES} bytes"
        )
    return json.loads(raw, parse_constant=_reject_json_constant)


def _post_form(url: str, fields: dict[str, str]) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(fields).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with open_url(req, timeout=20) as r:
        payload: dict[str, Any] = _read_json(r)
    return payload


def _admin_get(base: str, path: str, token: str) -> Any:
    req = urllib.request.Request(f"{base}{path}", headers={"Authorization": f"Bearer {token}"})
    with open_url(req, timeout=20) as r:
        return _read_json(r)


def admin_token() -> str:
    base = os.environ.get("KEYCLOAK_ADMIN_URL", "http://keycloak:8080").rstrip("/")
    realm = os.environ.get("KEYCLOAK_REALM", "citadel")
    out = _post_form(
        f"{base}/realms/master/protocol/openid-connect/token",
        {
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": os.environ["KEYCLOAK_ADMIN_USER"],
            # Mounted as a file and named by KEYCLOAK_ADMIN_PASSWORD_FILE: a
            # password in Config.Env is readable through the socket proxy.
            "password": secret("KEYCLOAK_ADMIN_PASSWORD"),
        },
    )
    del realm
    if not isinstance(out, dict):
        raise PolicyError("keycloak token response is not an object")
    access_token = out.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise PolicyError("keycloak token response has no access_token")
    return access_token


def user_id(username: str, token: str) -> str:
    if not isinstance(username, str) or not username.strip():
        raise PolicyError("keycloak username must be a non-empty string")
    base = os.environ.get("KEYCLOAK_ADMIN_URL", "http://keycloak:8080").rstrip("/")
    realm = os.environ.get("KEYCLOAK_REALM", "citadel")
    encoded_realm = urllib.parse.quote(realm, safe="")
    encoded_username = urllib.parse.quote(username, safe="")
    users = _admin_get(
        base,
        f"/admin/realms/{encoded_realm}/users?username={encoded_username}&exact=true",
        token,
    )
    if not isinstance(users, list):
        raise PolicyError(f"keycloak user lookup for {username!r} did not return a list")
    if not users:
        raise PolicyError(f"user {username!r} does not exist; run scripts/bootstrap-identity.py")
    first = users[0]
    if not isinstance(first, dict):
        raise PolicyError(f"keycloak user entry for {username!r} is not an object")
    uid = first.get("id")
    if not isinstance(uid, str) or not uid:
        raise PolicyError(f"keycloak user entry for {username!r} has no id")
    return uid


def sub_ids() -> dict[str, str]:
    """Every dev username's Keycloak sub, which is what a tuple names.

    Shared with `citadel.policy.drift`, so the expected tuple set is built one
    way whether it is written (`make policy-bootstrap`) or compared
    (`make policy-drift`).
    """
    token = admin_token()
    return {user: user_id(user, token) for members in TENANTS.values() for user in members}


def tool_tuples(tenant: str, tools: dict[str, ToolSpec]) -> list[ClientTuple]:
    """The agent and tool objects one tenant owns, as the catalog declares them."""
    out: list[ClientTuple] = []
    for agent in sorted({spec.agent for spec in tools.values()}):
        out.append(
            ClientTuple(
                user=f"tenant:{tenant}", relation="tenant", object=f"agent:{tenant}/{agent}"
            )
        )
    for name, spec in tools.items():
        tool_object = f"tool:{tenant}/{name}"
        out.append(
            ClientTuple(user=f"tenant:{tenant}", relation="tenant", object=tool_object)
        )
        out.append(
            ClientTuple(user=f"agent:{tenant}/{spec.agent}", relation="agent", object=tool_object)
        )
    return out


def tuples_for(sub_ids: dict[str, str]) -> list[ClientTuple]:
    tools = load_catalog()
    out: list[ClientTuple] = []
    for tenant, members in TENANTS.items():
        for username in members:
            out.append(
                ClientTuple(
                    user=f"user:{sub_ids[username]}", relation="member", object=f"tenant:{tenant}"
                )
            )
        out.extend(tool_tuples(tenant, tools))
    # Documents are corpus-derived, not catalog-derived: an ingested file is one
    # object, and the tenant that ingests it may read it (ADR-030 decision 2).
    out.extend(document_tuples())
    return out


def document_tuples(root: Path = KNOWLEDGE_DIR) -> list[ClientTuple]:
    """One `document` object per corpus file, readable by the dev tenants.

    The walk is the ingest's own, so a URI here is byte-identical to the
    `doc:<uri>` tag `retrieval/ingest.py` writes on every chunk. Granting to the
    tenant keeps today's retrieval semantics; a `reader` tuple for one user is
    what separates two people with equal roles and different documents, and that
    difference is the cache partition.

    No corpus mounted means no tuple: the set stays the tenant tag, exactly as
    before the relation existed. Fail-closed, not fail-open.
    """
    if not root.exists():
        return []
    return [
        ClientTuple(user=f"tenant:{tenant}", relation="tenant", object=documents.object_id(uri))
        for uri in _document_uris(root)
        for tenant in TENANTS
    ]


def _document_uris(root: Path) -> list[str]:
    """The corpus URIs, minus dotfiles: repository furniture is not a document."""
    from citadel.retrieval.ingest import filesystem

    return [
        document.source_uri
        for document in filesystem(root)
        if not Path(document.source_uri.removeprefix("fs:")).name.startswith(".")
    ]


def tuple_keys(page: dict[str, Any]) -> set[tuple[str, str, str]]:
    """The (user, relation, object) triples in one `/read` page."""
    if not isinstance(page, dict):
        raise PolicyError("openfga read returned something other than an object")
    items = page.get("tuples", [])
    if not isinstance(items, list):
        raise PolicyError("openfga read returned non-list tuples")
    result: set[tuple[str, str, str]] = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("key"), dict):
            raise PolicyError("openfga read returned malformed tuple entry")
        key = item["key"]
        user, relation, obj = key.get("user"), key.get("relation"), key.get("object")
        if not (
            isinstance(user, str)
            and user.strip()
            and isinstance(relation, str)
            and relation.strip()
            and isinstance(obj, str)
            and obj.strip()
        ):
            raise PolicyError("openfga read returned invalid tuple key")
        result.add((user, relation, obj))
    return result


def new_tuples(
    desired: Iterable[ClientTuple], existing: set[tuple[str, str, str]]
) -> list[ClientTuple]:
    """The tuples the store does not hold yet.

    OpenFGA refuses a write that repeats an existing tuple, so an idempotent
    bootstrap has to ask rather than assume (#273).
    """
    return [t for t in desired if (t.user, t.relation, t.object) not in existing]


def existing_tuples(api_url: str, store_id: str) -> set[tuple[str, str, str]]:
    """Every tuple in the store, following the continuation token."""
    found: set[tuple[str, str, str]] = set()
    seen_tokens: set[str] = set()
    token = ""
    if not isinstance(store_id, str) or not store_id.strip():
        raise PolicyError("openfga store_id must be a non-empty string")
    base_url = api_url.rstrip("/")
    encoded_store_id = urllib.parse.quote(store_id, safe="")
    while True:
        body: dict[str, Any] = {"page_size": 100}
        if token:
            body["continuation_token"] = token
        req = urllib.request.Request(
            f"{base_url}/stores/{encoded_store_id}/read",
            data=json.dumps(body, allow_nan=False).encode(),
            headers={"Content-Type": "application/json", **auth_headers()},
            method="POST",
        )
        with open_url(req, timeout=20) as r:
            page: Any = _read_json(r)
        if not isinstance(page, dict):
            raise PolicyError("openfga read returned something other than an object")
        found |= tuple_keys(page)
        raw_token = page.get("continuation_token")
        if raw_token is not None and not isinstance(raw_token, str):
            raise PolicyError("openfga read returned non-string continuation_token")
        next_token = raw_token or ""
        if not next_token:
            return found
        if next_token == token or next_token in seen_tokens:
            raise PolicyError(f"openfga read repeated continuation_token {next_token!r}")
        seen_tokens.add(next_token)
        token = next_token


def main() -> int:
    api_url = os.environ.get("OPENFGA_API_URL", "http://openfga:8080")
    store_name = os.environ.get("OPENFGA_STORE_NAME", "citadel")

    model = json.loads(MODEL_PATH.read_text(encoding="utf-8"), parse_constant=_reject_json_constant)

    subs = sub_ids()

    bootstrap = OpenFgaClient(configuration(api_url))
    try:
        resolve_store_id(api_url, store_name)
        print(f"store {store_name!r} already exists")
    except PolicyError:
        bootstrap.create_store(CreateStoreRequest(name=store_name))  # type: ignore[no-untyped-call]
        print(f"created store {store_name!r}")

    store_id = resolve_store_id(api_url, store_name)
    client = OpenFgaClient(configuration(api_url, store_id))

    written = client.write_authorization_model(
        WriteAuthorizationModelRequest(  # type: ignore[no-untyped-call]
            schema_version=model["schema_version"],
            type_definitions=model["type_definitions"],
        )
    )
    print(f"wrote authorization model {written.authorization_model_id}")

    desired = tuples_for(subs)
    missing = new_tuples(desired, existing_tuples(api_url, store_id))
    if missing:
        client.write_tuples(missing)
    print(
        f"wrote {len(missing)} tuples "
        f"({len(desired) - len(missing)} of {len(desired)} already present)"
    )

    print(f"OPENFGA_STORE_ID={store_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
