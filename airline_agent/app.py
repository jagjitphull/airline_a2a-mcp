from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
from typing import Any, Dict
import os

from . import config
from .jwt_utils import verify_bearer
from .mcp_client import MCPClient

app = FastAPI(title="Airline Agent")
mcp = MCPClient(config.MCP_BASE)

# 1) Agent Card
@app.get("/.well-known/agent.json")
async def agent_card():
    return {
        "schema_version": "1.0",
        "name": config.AGENT_NAME,
        "description": config.DESCRIPTION,
        "capabilities": config.CAPABILITIES,
        "a2a": {
            "endpoint": config.A2A_ENDPOINT,
            "auth": {
                "type": "bearer-jwt",
                "jwks": config.ORCH_JWKS_URL,
                "audience": config.AUDIENCE,
                "issuer": config.ISSUER
            }
        },
        "tasks": [
            {
                "name": "search_flights",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "from": {"type": "string"},
                        "to": {"type": "string"},
                        "depart_date": {"type": "string", "format": "date"},
                        "passengers": {"type": "integer", "minimum": 1}
                    },
                    "required": ["from", "to", "depart_date", "passengers"]
                },
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "options": {"type": "array"}
                    },
                    "required": ["options"]
                }
            }
        ]
    }

class A2ARequest(BaseModel):
    task: str
    input: Dict[str, Any]

# 2) A2A endpoint
@app.post("/a2a")
async def a2a(req: Request, body: A2ARequest):
    # Verify Bearer JWT
    auth = req.headers.get("authorization") or req.headers.get("Authorization")
    if not auth or not auth.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = auth.split(" ", 1)[1]

    try:
        _claims = await verify_bearer(
            token,
            config.ORCH_JWKS_URL,
            audience=config.AUDIENCE,
            issuer=config.ISSUER
        )
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")

    # Route tasks
    if body.task == "search_flights":
        # Delegate to MCP tool
        result = await mcp.invoke("flights.search", body.input)
        if not result.get("ok"):
            raise HTTPException(status_code=500, detail="MCP tool error")
        return result["result"]

    raise HTTPException(status_code=400, detail=f"Unknown task: {body.task}")