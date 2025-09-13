from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pathlib import Path
import json

app = FastAPI(title="MCP Server (Mock)")

# Minimal MCP-like schema
@app.get("/mcp/tools")
def list_tools():
    return {
        "tools": [
            {
                "name": "flights.search",
                "description": "Search flights by from/to/date/passengers",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "from": {"type": "string"},
                        "to": {"type": "string"},
                        "depart_date": {"type": "string", "format": "date"},
                        "passengers": {"type": "integer", "minimum": 1}
                    },
                    "required": ["from", "to", "depart_date", "passengers"]
                }
            }
        ]
    }

class InvokeRequest(BaseModel):
    tool: str
    input: dict

@app.post("/mcp/invoke")
def invoke_tool(body: InvokeRequest):
    if body.tool != "flights.search":
        raise HTTPException(status_code=400, detail="Unknown tool")

    data_path = Path(__file__).parent / "data" / "flights.json"
    flights = json.loads(data_path.read_text())

    src = body.input.get("from")
    dst = body.input.get("to")
    date = body.input.get("depart_date")

    # Filter simple mock inventory
    options = [f for f in flights if f["from"]==src and f["to"]==dst and f["depart_date"]==date]

    return {"ok": True, "result": {"options": options[:10]}}