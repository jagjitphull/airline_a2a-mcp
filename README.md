A2A + MCP Airline
** use case end-to-end on your machine.

---

# 0) Prereqs

* Python 3.10+ (venv), `pip`
* `openssl`, `curl`, (optional) `jq`
* Ports **7010/7011/7012** free
* Project laid out as in your canvas (“A2A + MCP Airline — E2E Project”)

---

# 1) Set up the environment

```bash
cd a2a-mcp-airline
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> If `jwcrypto` isn’t already installed:
> `pip install jwcrypto`

---

# 2) Create the signing key & JWKS (pick ONE option)

## Option A — **Use the JWKS’ real kid** (recommended: zero mismatch risk)

```bash
# Generate private key (if you don’t have one yet)
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out orchestrator/keys/private_key.pem

# Make JWKS with a thumbprint kid (script prints the kid)
python orchestrator/gen_jwks.py
# Start JWKS server (serves /.well-known/jwks.json)
python -m uvicorn orchestrator.app:app --port 7012 --reload
# Confirm kid value
curl -s http://127.0.0.1:7012/.well-known/jwks.json | jq -r '.keys[0].kid'
```

Run the orchestrator **using that exact kid** (no code change needed):

```bash
KID=$(curl -s http://127.0.0.1:7012/.well-known/jwks.json | jq -r '.keys[0].kid') \
python orchestrator/orchestrator.py
```

## Option B — **Force kid="key-1"** (if you prefer a fixed value)

```bash
# Generate private key (if you don’t have one yet)
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out orchestrator/keys/private_key.pem

# Regenerate JWKS with kid="key-1"
python orchestrator/gen_jwks.py
# Start JWKS server
python -m uvicorn orchestrator.app:app --port 7012 --reload
# Verify kid is literally "key-1"
curl -s http://127.0.0.1:7012/.well-known/jwks.json | jq '.keys[0].kid'
```

Ensure the orchestrator uses the same kid:

```python
# orchestrator/orchestrator.py
KID = "key-1"
```

---

# 3) Verify Airline Agent config & JWT verification

* **airline\_agent/config.py** must point to your JWKS and claim values:

  * `ORCH_JWKS_URL = "http://127.0.0.1:7012/.well-known/jwks.json"`
  * `ISSUER = "orchestrator.local"`
  * `AUDIENCE = "airline.local"`

* **airline\_agent/jwt\_utils.py** should use PyJWKClient:

```python
# jwt_utils.py (core)
import jwt
from jwt import PyJWKClient

async def verify_bearer(token, jwks_url, audience, issuer):
    jwks_client = PyJWKClient(jwks_url)
    signing_key = jwks_client.get_signing_key_from_jwt(token).key
    return jwt.decode(token, signing_key, algorithms=["RS256"], audience=audience, issuer=issuer)
```

---

# 4) Start all services (robust launcher)

```bash
chmod +x run_all.sh
./run_all.sh
```

The script:

* Kills any old PIDs / processes on ports 7010–7012
* Starts **MCP server** (7010), **Airline Agent** (7011), **JWKS server** (7012)
* Waits for each health endpoint
* Logs → `logs/*.log`

---

# 5) Quick health checks

```bash
# MCP tool list
curl -s http://127.0.0.1:7010/mcp/tools | jq

# Agent Card advertises A2A + auth details
curl -s http://127.0.0.1:7011/.well-known/agent.json | jq '.a2a'

# JWKS kid
curl -s http://127.0.0.1:7012/.well-known/jwks.json | jq '.keys[0].kid'
```

---

# 6) Run the orchestrator (end-to-end)

### If you chose **Option A** (dynamic kid):

```bash
KID=$(curl -s http://127.0.0.1:7012/.well-known/jwks.json | jq -r '.keys[0].kid') \
python orchestrator/orchestrator.py
```

### If you chose **Option B** (fixed kid="key-1"):

```bash
python orchestrator/orchestrator.py
```

**Expected output:** a JSON object with an `options` array of flight choices.

---

# 7) Self-test signing & verifying (proves your kid/keys before /a2a)

```bash
python - <<'PY'
import time, json, jwt, pathlib, requests
from jwt import PyJWKClient
jwks_url = "http://127.0.0.1:7012/.well-known/jwks.json"
kid = requests.get(jwks_url, timeout=5).json()["keys"][0]["kid"]
priv = pathlib.Path("orchestrator/keys/private_key.pem").read_text()
now = int(time.time())
tok = jwt.encode({"iss":"orchestrator.local","aud":"airline.local","iat":now,"exp":now+300},
                 priv, algorithm="RS256", headers={"kid":kid})
signing_key = PyJWKClient(jwks_url).get_signing_key_from_jwt(tok).key
claims = jwt.decode(tok, signing_key, algorithms=["RS256"], audience="airline.local", issuer="orchestrator.local")
print("OK", json.dumps(claims), "kid:", jwt.get_unverified_header(tok)["kid"])
PY
```

---

# 8) Common fixes if you hit 401

* **“Unable to find a signing key that matches …”**
  `kid` in JWT ≠ `kid` in JWKS → either sign with the JWKS kid (Option A) or regenerate JWKS with `kid="key-1"` and keep orchestrator `KID="key-1"` (Option B).

* **InvalidAudienceError / InvalidIssuerError**
  Ensure:

  * Orchestrator signs `iss="orchestrator.local"`, `aud="airline.local"`.
  * Agent Card `a2a.auth.issuer="orchestrator.local"`, `a2a.auth.audience="airline.local"`.

* **ExpiredSignatureError / iat too far in future**
  Fix system time (`date`); token uses `iat/exp`.

Check logs:

```bash
tail -n +1 logs/mcp.log logs/airline.log logs/orch.log
```

(Temporary debug in `airline_agent/app.py` helps:)

```python
except Exception as e:
    print("JWT verify error:", repr(e))
    raise HTTPException(status_code=401, detail=f"Invalid token: {e}")
```

---

# 9) Stop everything

```bash
xargs -r kill < <(cat .pid_mcp .pid_airline .pid_orch 2>/dev/null)
rm -f .pid_*
```

That’s the full flow. If you want, I can add `hold_fare`/`book_flight` tasks + a small Planner agent next.


#######################################################

EXPLANATION

Gotcha. Here’s a clear, file-by-file tour of the Airline A2A + MCP project and how the whole thing works end-to-end.

# Big picture (how requests flow)

1. **Orchestrator** asks the **Airline Agent** for its **Agent Card** (`/.well-known/agent.json`) to learn the A2A endpoint + auth.
2. Orchestrator **signs a JWT** (RS256) whose `kid` matches the **JWKS** it serves.
3. Orchestrator calls **Airline `/a2a`** with `{ task: "search_flights", input: {...} }` + `Authorization: Bearer <JWT>`.
4. Airline Agent **verifies JWT** using the orchestrator’s **JWKS**.
5. Airline Agent **delegates to MCP**: invokes `flights.search` on the **MCP Server**.
6. MCP returns flight options → Airline returns `{ options: [...] }` to the Orchestrator → Orchestrator prints your itinerary.

---

# Repository components (what each file does)

## Top-level

* **`requirements.txt`**
  Python dependencies: FastAPI, Uvicorn, Pydantic, httpx, PyJWT, python-dotenv, jwcrypto.
* **`.env`** *(optional)*
  Central place for ports/URLs (e.g., `MCP_PORT`, `AIRLINE_PORT`, `ORCH_PORT`, base URLs, issuer/audience). Loaded by `run_all.sh` and code.
* **`run_all.sh`**
  Hardened launcher:

  * Kills old processes **and** anything bound to ports 7010/7011/7012.
  * Starts services via `python -m uvicorn` using your venv.
  * Waits for each health URL before proceeding.
  * Writes PIDs (`.pid_*`) and logs (`logs/*.log`).

---

## MCP server (mock tools)

* **`mcp_server/app.py`**

  * Exposes a tiny MCP-like API:

    * `GET /mcp/tools` → advertises available tools (here: **`flights.search`** with its input schema).
    * `POST /mcp/invoke` → runs a tool. For `flights.search`, it:

      1. Reads mock inventory from `data/flights.json`.
      2. Filters by `from`, `to`, `depart_date`.
      3. Returns `{ ok: true, result: { options: [...] } }`.
* **`mcp_server/data/flights.json`**

  * Sample flight inventory (carrier, flight\_no, price, times, etc.). Easy to extend for demos.

**Why this exists:** it lets the Airline Agent “use a tool” without wiring real external APIs. In production, you’d replace/augment this with real MCP servers that wrap real systems.

---

## Airline agent (Agent Card + A2A + JWT verify + MCP client)

* **`airline_agent/config.py`**

  * Central config for the agent:

    * Identity/capabilities for the **Agent Card**.
    * `ORCH_JWKS_URL` → where to fetch JWKS.
    * `ISSUER`/`AUDIENCE` → what the Airline expects in JWT claims.
    * `MCP_BASE` → where the MCP server lives.

* **`airline_agent/mcp_client.py`**

  * Lightweight httpx client with:

    * `list_tools()` → GET `/mcp/tools`.
    * `invoke(tool, payload)` → POST `/mcp/invoke`.
  * Airline Agent uses this to call `flights.search`.

* **`airline_agent/jwt_utils.py`**

  * **JWT verification** utility.
  * Recommended version uses **`PyJWKClient`** from PyJWT:

    * Fetches JWKS, picks the right key by `kid`, verifies signature, claims (`iss`, `aud`, `exp`, `iat`).

* **`airline_agent/app.py`**

  * FastAPI app:

    * `GET /.well-known/agent.json` → **Agent Card**. Describes:

      * What the agent can do (tasks + schemas).
      * A2A endpoint URL.
      * Auth parameters (`jwks`, `issuer`, `audience`).
    * `POST /a2a` → **A2A task** entry point.

      * Extracts `Authorization: Bearer <JWT>`.
      * Verifies JWT via `jwt_utils`.
      * Routes `task == "search_flights"` to MCP: `mcp.invoke("flights.search", body.input)`.
      * Returns `{ "options": [...] }` per the card’s output schema.

**Why this exists:** this is the “specialist” agent you call via A2A. It advertises itself via **Agent Card** and performs work by calling MCP tools.

---

## Orchestrator (JWKS, signer, client)

* **`orchestrator/app.py`**

  * Tiny FastAPI app serving `/.well-known/jwks.json`.
  * This is how the Airline Agent discovers the orchestrator’s **public keys** for JWT verification.

* **`orchestrator/gen_jwks.py`**

  * Utility script to generate a **JWKS** from your private RSA key.
  * Two variants:

    * **Fixed `kid="key-1"`** (simple; use same in orchestrator signer).
    * Or **thumbprint kid** (deterministic, no hardcoding)—if you choose this, read the kid at runtime or export it via env.

* **`orchestrator/orchestrator.py`**

  * The **client** you run:

    1. Fetches the Airline **Agent Card**.
    2. **Signs a JWT** (`RS256`) with header `kid` matching the JWKS key.
    3. Calls Airline `/a2a` with `{task:"search_flights", input:{...}}` + `Bearer <JWT>`.
    4. Prints the merged result (`options`) nicely.

**Why this exists:** it acts as the “brain/UI side” that discovers agents and securely delegates tasks.

---

# What each process listens on (default)

* **MCP Server** → `http://127.0.0.1:7010`

  * `GET /mcp/tools`
  * `POST /mcp/invoke`
* **Airline Agent** → `http://127.0.0.1:7011`

  * `GET /.well-known/agent.json`
  * `POST /a2a`
* **Orchestrator JWKS** → `http://127.0.0.1:7012`

  * `GET /.well-known/jwks.json`

---

# Key data contracts (interfaces)

## Agent Card (served by Airline)

Minimal shape:

```json
{
  "schema_version": "1.0",
  "name": "airline-agent",
  "capabilities": ["search_flights", "hold_fare", "book_flight"],
  "a2a": {
    "endpoint": "http://127.0.0.1:7011/a2a",
    "auth": {
      "type": "bearer-jwt",
      "jwks": "http://127.0.0.1:7012/.well-known/jwks.json",
      "audience": "airline.local",
      "issuer": "orchestrator.local"
    }
  },
  "tasks": [
    {
      "name": "search_flights",
      "input_schema": { "...": "..." },
      "output_schema": { "type": "object", "properties": { "options": {"type":"array"} }, "required":["options"] }
    }
  ]
}
```

## A2A request (Orchestrator → Airline)

```json
{
  "task": "search_flights",
  "input": {
    "from": "BOM",
    "to": "DEL",
    "depart_date": "2025-09-20",
    "passengers": 1
  }
}
```

Headers:

```
Authorization: Bearer <RS256 JWT with correct kid/iss/aud>
Content-Type: application/json
```

## MCP invoke (Airline → MCP)

```json
{
  "tool": "flights.search",
  "input": {
    "from": "BOM",
    "to": "DEL",
    "depart_date": "2025-09-20",
    "passengers": 1
  }
}
```

Response:

```json
{ "ok": true, "result": { "options": [ { "carrier":"6E", ... }, ... ] } }
```

---

# Typical problems (and exactly which file fixes them)

* **401 “Unable to find a signing key that matches …”**
  Cause: JWT header `kid` ≠ JWKS `kid`.
  Fix:

  * **`orchestrator/orchestrator.py`** → set `KID` to match JWKS, or read it dynamically.
  * **`orchestrator/gen_jwks.py`** → regenerate JWKS with your desired kid and keep both sides consistent.

* **InvalidAudienceError / InvalidIssuerError**
  Cause: claims mismatch.
  Fix:

  * **`airline_agent/config.py`** → `AUDIENCE`, `ISSUER`.
  * **`orchestrator/orchestrator.py`** → sign with `aud` and `iss` matching those.

* **Signature/expiry errors**
  Cause: wrong key, expired token, or clock skew.
  Fix:

  * Ensure `private_key.pem` matches JWKS; sync system time; token uses `iat/exp`.

---

# How to extend

* Add new tasks: `hold_fare`, `book_flight`

  * **Agent Card** → add tasks + schemas.
  * **Airline `/a2a`** → route new tasks.
  * **MCP Server** → add `flights.hold`, `flights.book` tools.
* Add **Hotel**/**Car** agents: copy the Airline pattern with their own MCP tools.

---

# TL;DR: each component’s responsibility

* **MCP server**: exposes tools your agents call (mock or real systems).
* **Airline agent**: publishes capabilities (Agent Card), verifies JWT, and uses MCP tools to get work done.
* **Orchestrator**: discovers agents, signs JWT, calls A2A tasks, aggregates results.
* **JWKS** (in orchestrator): public keys for agents to verify your JWTs.
* **Launcher script**: starts/stops all processes safely and waits for health.

If you want, I can generate a small **sequence diagram** PNG (or a prettier slide-ready JPEG) from this flow using your final ports and names.
