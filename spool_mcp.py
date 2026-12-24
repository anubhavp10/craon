import os
import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Spool")
API = os.getenv("SPOOL_API", "http://127.0.0.1:8000")


@mcp.tool()
def list_media() -> list[dict]:
    """List local media available to this trusted client."""
    return httpx.get(API + "/library").raise_for_status().json()["files"]


@mcp.tool()
def ask_media(question: str, ids: list[str], thread: str = "external") -> dict:
    """Ask about selected media. Remote inference requires approval in the web app."""
    response = httpx.post(API + "/ask", json={"question": question, "ids": ids, "thread": thread}, timeout=90)
    if response.status_code == 403:
        return {"status": "approval_required", "message": "Ask this question in Spool to approve cloud analysis."}
    return response.raise_for_status().json()


if __name__ == "__main__":
    mcp.run(transport="stdio")
