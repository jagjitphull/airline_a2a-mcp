import os

AGENT_NAME = "airline-agent"
DESCRIPTION = "Searches and books flights"
CAPABILITIES = ["search_flights", "hold_fare", "book_flight"]

# Where the agent expects the orchestrator JWKS
ORCH_JWKS_URL = os.getenv("ORCH_BASE", "http://127.0.0.1:7012") + "/.well-known/jwks.json"

# A2A endpoint (this service)
A2A_ENDPOINT = os.getenv("AIRLINE_BASE", "http://127.0.0.1:7011") + "/a2a"

# Auth params for Agent Card
ISSUER = os.getenv("ORCH_ISS", "orchestrator.local")
AUDIENCE = os.getenv("AIRLINE_AUD", "airline.local")

# MCP base
MCP_BASE = os.getenv("MCP_BASE", "http://127.0.0.1:7010")