import os
import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

mcp = MCPServer("Spool")
API = os.getenv("SPOOL_API", "http://127.0.0.1:8000")


@mcp.tool()
def list_media() -> list[dict]:
    """List local media available to this trusted client."""
    return httpx.get(API + "/library").raise_for_status().json()["files"]


@mcp.tool()
def ask_media(question: str, ids: list[str], thread: str = "external", local: bool = False) -> dict:
    """Ask about selected media. Set local to keep analysis on this device. Remote inference requires approval in the web app."""
    response = httpx.post(API + "/ask", json={"question": question, "ids": ids, "thread": thread, "use_local": local},
                          timeout=300)
    if response.status_code == 403:
        return {"status": "approval_required", "message": "Ask this question in Spool to approve cloud analysis."}
    if response.is_error:
        detail = response.json().get("detail") if "json" in response.headers.get("content-type", "") else None
        raise ToolError(detail if isinstance(detail, str) else f"Spool returned {response.status_code}.")
    return response.json()


if __name__ == "__main__":
    mcp.run(transport="stdio")
