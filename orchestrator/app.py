from fastapi import FastAPI
from pathlib import Path
import json

app = FastAPI(title="Orchestrator Support")

@app.get("/.well-known/jwks.json")
def jwks():
    path = Path(__file__).parent / "keys" / "jwks.json"
    return json.loads(path.read_text())