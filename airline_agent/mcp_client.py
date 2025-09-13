import httpx

class MCPClient:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    async def list_tools(self):
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{self.base}/mcp/tools")
            r.raise_for_status()
            return r.json()

    async def invoke(self, tool: str, payload: dict):
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(f"{self.base}/mcp/invoke", json={"tool": tool, "input": payload})
            r.raise_for_status()
            return r.json()