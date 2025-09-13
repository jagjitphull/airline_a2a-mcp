import time
import json
import httpx
import jwt
from pathlib import Path
import os

ORCH_BASE = os.getenv("ORCH_BASE", "http://127.0.0.1:7012")
AIRLINE_BASE = os.getenv("AIRLINE_BASE", "http://127.0.0.1:7011")
ISS = os.getenv("ORCH_ISS", "orchestrator.local")
AUD = os.getenv("AIRLINE_AUD", "airline.local")

JWKS_URL = f"{ORCH_BASE}/.well-known/jwks.json"

PRIV_KEY = (Path(__file__).parent / "keys" / "private_key.pem").read_text()
#KID = "key-1"
KID = "i5RL1KATCRXpSxSnEIh4bw1HZKpbXjRZkqMulVh1CDI"  # from gen_jwks.py

def get_kid_from_jwks():
    r = httpx.get(JWKS_URL, timeout=5.0)
    r.raise_for_status()
    keys = r.json().get("keys", [])
    if not keys:
        raise SystemExit("No keys in JWKS")
    return keys[0]["kid"]

def sign_jwt(audience: str):
    now = int(time.time())
    kid = os.getenv("KID") or get_kid_from_jwks()  # env override or auto
    return jwt.encode(
        {"iss": ISS, "aud": audience, "iat": now, "exp": now + 300},
        PRIV_KEY,
        algorithm="RS256",
        headers={"kid": kid},
    )

async def get_agent_card():
    async with httpx.AsyncClient(timeout=5.0) as client:
        r = await client.get(f"{AIRLINE_BASE}/.well-known/agent.json")
        r.raise_for_status()
        return r.json()

def sign_jwt(audience: str):
    now = int(time.time())
    token = jwt.encode(
        {"iss": ISS, "aud": audience, "iat": now, "exp": now + 300},
        PRIV_KEY,
        algorithm="RS256",
        headers={"kid": KID}
    )
    return token

async def a2a_post(task: str, payload: dict):
    card = await get_agent_card()
    endpoint = card["a2a"]["endpoint"]
    token = sign_jwt(card["a2a"]["auth"]["audience"])

    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            endpoint,
            json={"task": task, "input": payload},
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        )
        r.raise_for_status()
        return r.json()

if __name__ == "__main__":
    import asyncio
    async def main():
        resp = await a2a_post(
            "search_flights",
            {"from": "BOM", "to": "DEL", "depart_date": "2025-09-20", "passengers": 1}
        )
        print(json.dumps(resp, indent=2))
    asyncio.run(main())