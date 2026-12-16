"""Expose Scrapling's public text extraction to the industry research Bot."""

from urllib.parse import urlsplit

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from scrapling.core.ai.server import ScraplingMCPServer


server = MCPServer("Scrapling public text")


@server.tool()
async def fetch_public_text(url: str, css_selector: str | None = None) -> str:
    """Read an openly accessible HTTPS page as Markdown, optionally selecting a section."""
    target = urlsplit(url)
    if target.scheme != "https" or not target.hostname or target.username is not None:
        raise ToolError("Use a public HTTPS URL without credentials.")
    page = await ScraplingMCPServer.make_request(
        url,
        css_selector=css_selector,
        impersonate=None,
        stealthy_headers=False,
        timeout=15,
        follow_redirects=False,
        retries=1,
    )
    if page.status != 200:
        raise ToolError(f"Page returned HTTP {page.status}.")
    return "\n\n".join(page.content)


if __name__ == "__main__":
    server.run()
