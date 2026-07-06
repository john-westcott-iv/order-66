"""Allow running as: python -m order66"""

from order66.server import mcp

mcp.run(transport="stdio")
