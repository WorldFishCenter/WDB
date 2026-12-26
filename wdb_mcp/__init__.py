"""WDB as a Claude connector: a remote MCP server people sign in to with their WDB account, whose
read tools give Claude what the knowledge base holds.

:mod:`wdb_mcp.server` holds the tools, :mod:`wdb_mcp.auth` checks Clerk's access tokens, and
:mod:`wdb_mcp.app` is the ``wdb-mcp`` service.
"""
