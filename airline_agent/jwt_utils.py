import httpx, time
from typing import Dict, Any
import json as _json
import jwt

_cached = {"jwks": None, "ts": 0}

async def fetch_jwks(jwks_url: str) -> Dict[str, Any]:
    global _cached
    now = time.time()
    if _cached["jwks"] and (now - _cached["ts"]) < 300:
        return _cached["jwks"]
    async with httpx.AsyncClient(timeout=5.0) as client:
        r = await client.get(jwks_url)
        r.raise_for_status()
        _cached = {"jwks": r.json(), "ts": now}
        return _cached["jwks"]

import jwt
from jwt import PyJWKClient

async def verify_bearer(token: str, jwks_url: str, audience: str, issuer: str):
    # PyJWKClient handles fetching + picking the correct key by `kid`
    jwks_client = PyJWKClient(jwks_url)
    signing_key = jwks_client.get_signing_key_from_jwt(token).key
    # Validate signature + required claims
    return jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        audience=audience,
        issuer=issuer,
    )
