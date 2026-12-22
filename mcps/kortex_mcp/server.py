"""
Kortex MCP server (single official MCP): data plane + knowledge-api/1.

Always exposes the two data plane tools, backed by the Kortex backend data plane API:

  list_collections  — discover all collections accessible to the configured API key,
                      including their description and available version labels
  retrieve          — semantic search across accessible collections via Bedrock

and, when the knowledge login is configured, the knowledge tools of mcps/kortex_mcp/conocimiento
(perfil, consultar, ver_evidencia, estructura, dudas, responder_duda, estado_documentos,
estado_cargas, estado_sesion) over ${KORTEX_API_URL}/knowledge/v1 with the user's own token
(`kortex-mcp login`: Cognito SRP + TOTP, public client mcp-local, tokens encrypted at rest).

Configuration (environment variables, or ~/.kortex/config.json for the knowledge login):
  KORTEX_API_URL            Base URL of the Kortex API  (default: http://localhost:8080)
  KORTEX_API_KEY            API key in kx_live_... format (list_collections, retrieve)
  KORTEX_COGNITO_POOL_ID    knowledge login: official user pool id of the environment
  KORTEX_COGNITO_CLIENT_ID  knowledge login: public app client mcp-local (no secret)
  KORTEX_COGNITO_REGION     knowledge login: region (default: prefix of the pool id)

Personal keys are generated in Kortex → Integraciones → Servidor MCP and act on
behalf of the user who created them.

Claude Desktop config  (claude_desktop_config.json):
  {
    "mcpServers": {
      "kortex": {
        "command": "uvx",
        "args": [
          "--from", "https://github.com/ibkortex/kortex_mcp/archive/refs/tags/v0.2.0.zip",
          "kortex-mcp"
        ],
        "env": {
          "KORTEX_API_URL": "https://<kortex_data_plane_url>",
          "KORTEX_API_KEY": "kx_live_<id>_<secret>"
        }
      }
    }
  }
"""

import os
import sys
from typing import Optional

import httpx
from mcp.server.mcpserver import MCPServer

from . import release as _release
from .conocimiento import config as _config_conocimiento

# ── MCP server ────────────────────────────────────────────────────────────────

INSTRUCTIONS = (
    "You have access to the Kortex enterprise data plane. "
    "Call list_collections first to discover what collections are available and which "
    "version labels you can query. Use retrieve to perform semantic search — it queries "
    "Amazon Bedrock Knowledge Bases and returns the most relevant passages from the "
    "collections in scope."
)

# Data plane only, kept for compatibility. The console script serves crear_servidor().
mcp = MCPServer("Kortex", instructions=INSTRUCTIONS, version=_release.version_cliente())

# ── HTTP helpers ──────────────────────────────────────────────────────────────

_TIMEOUT = 30.0
_DEFAULT_API_URL = "http://localhost:8080"

__version__ = _release.version_cliente()  # MCP client version (version_cliente.py), not the platform release

_USER_AGENT = f"{_release.COMPONENTE}/{__version__}"


def _client() -> httpx.Client:
    # Read lazily on every call so the tools always use the current environment.
    base_url = (os.environ.get("KORTEX_API_URL") or _config_conocimiento.api_url_configurada() or _DEFAULT_API_URL).rstrip("/")
    api_key = os.environ.get("KORTEX_API_KEY", "")
    if not api_key:
        raise RuntimeError("KORTEX_API_KEY is not set")
    return httpx.Client(
        base_url=base_url,
        headers={"x-api-key": api_key, "User-Agent": _USER_AGENT},
        timeout=_TIMEOUT,
    )


def _check(resp: httpx.Response) -> None:
    if resp.is_error:
        try:
            detail = resp.json().get("detail", resp.text)
        except Exception:
            detail = resp.text
        raise RuntimeError(f"Kortex API {resp.status_code}: {detail}")


# ── tools ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def list_collections() -> dict:
    """
    List all collections accessible to this API key.

    Returns a list of collections, each containing:
    - id: unique collection identifier (use this in retrieve)
    - nombre / descripcion: human-readable name and description — read these to
      understand what a collection contains before deciding whether to query it
    - availableVersions: logical version labels you can query (e.g. ["v1", "v2"])

    Call this before retrieve to know which collection IDs and version labels are available.
    """
    with _client() as c:
        resp = c.get("/dataplane/collections")
        _check(resp)
        return resp.json()


@mcp.tool()
def retrieve(
    query: str,
    collections: Optional[list[str]] = None,
    number_of_results: int = 10,
) -> dict:
    """
    Semantic search across accessible collections using Amazon Bedrock Knowledge Bases.

    Args:
        query: Natural-language question or search phrase.
        collections: Which collections (and optionally which version) to search.
            Each entry is either:
              - "collection_id"           → search that collection at its default version
              - "collection_id:label"     → search that collection at the given version label
            Omit (or pass null) to search across all collections accessible to the API key,
            each at its default version. Use list_collections to discover IDs and labels.
        number_of_results: Maximum number of passages to return (default 10).

    Returns a list of results, each with:
    - collectionId / versionLabel: which collection and version the passage came from
    - content: the retrieved text passage
    - score: relevance score (higher is more relevant)
    - sourceUri: original document URI when available
    """
    payload: dict = {"query": query, "numberOfResults": number_of_results}
    if collections is not None:
        payload["collections"] = collections

    with _client() as c:
        resp = c.post("/dataplane/retrieve", json=payload)
        _check(resp)
        return resp.json()


# ── single served MCP: data plane + knowledge ─────────────────────────────────


def crear_servidor(conocimiento=None, fabrica=None) -> MCPServer:
    """
    The served MCP: list_collections and retrieve always; estado_sesion always; and the
    knowledge-api/1 tools when the knowledge login is configured (no network at start-up:
    each knowledge tool reads the encrypted session when called, so a later `kortex-mcp
    login` works without restarting the server).
    """
    from .conocimiento import herramientas

    if conocimiento is None:
        conocimiento = _config_conocimiento.configurado()
    instrucciones = INSTRUCTIONS + " " + (herramientas.instrucciones() if conocimiento else (
        "Kortex knowledge tools are not configured on this machine: if the user asks for them, call estado_sesion."))
    srv = MCPServer("Kortex", instructions=instrucciones, version=_release.version_cliente())
    from .conocimiento import c6
    escritor = c6.Escritor(lambda: _config_conocimiento.base())
    activo = lambda: herramientas._activa("MCP_OBSERVABILIDAD")        # noqa: E731 — OBS-C6, apagado por defecto
    for f in (list_collections, retrieve):
        srv.tool()(c6.medir(f, escritor=escritor, version=_release.version_cliente, entorno=_config_conocimiento.entorno_nombre,
                            activo=activo))
    herramientas.registrar_estado(srv)
    if conocimiento:
        herramientas.registrar(srv, fabrica)
    return srv


# ── entry point ───────────────────────────────────────────────────────────────


def main(argv: Optional[list[str]] = None) -> None:
    """Console-script entry point (`kortex-mcp`). Without arguments, serve over stdio as before."""
    # stdout carries the MCP protocol on stdio — diagnostics go to stderr (see cli.py).
    from .cli import main as cli_main

    sys.exit(cli_main(argv))


if __name__ == "__main__":
    main()
