# kortex-mcp

MCP server that exposes the Kortex data plane to MCP clients (Claude Desktop, Claude Code, Cursor, VS Code).
Wraps the two data plane endpoints so Claude can discover and search enterprise datasets without leaving the conversation.

## Versions

Three independent versions, always shown separately:

| Version | Source | Current |
|---|---|---|
| **MCP client** (`kortex-mcp` package, own semver) | `mcps/kortex_mcp/version_cliente.py` (single source; `[tool.hatch.version]` in `pyproject.toml`) | `0.2.0` (continues from the last distributed tag `v0.0.4`, package metadata `0.1.0`) |
| **Kortex platform release** | the knowledge API announces it in the `X-Kortex-Release` response header; the `VERSION` file at the repository root is the release stamp shared by the five Kortex repositories and says which platform release this client was validated against | `1.0.0` |
| **API contract** | `knowledge-api/1` (decides compatibility) | `knowledge-api/1` |

The client version identifies this MCP (`kortex-mcp --version`, `User-Agent: kortex-mcp/0.2.0`, MCP `serverInfo`) and is the one the
signed-update verifier compares; it is never the platform release. `kortex-mcp estado` and the `estado_sesion` tool show the three
versions and warn (without blocking) when the major version of the platform in service differs from the validated one. Repository
tags follow the client version (`v0.2.0`), created when the package is published.

The MCP that the teams already have installed (the «kortex» line with signed automatic updates) keeps its own version scheme
(`AAAAMMDD.HHMM-<commit>`); its continuity line lives in [`continuidad/`](continuidad/).

## Evolution switches (off by default)

New tools and the C6 record are behind `KORTEX_FEATURE_<NAME>` switches (environment variable, or the `funciones` list of
`~/.kortex/config.json`): `MCP_CONOCIMIENTO` (tools `conocimiento` and `kqe`), `MCP_KQE_DECISIONES`, `MCP_CALIDAD` (tool `calidad`),
`MCP_CEE`, `MCP_SEE` (tool `see`) and `MCP_OBSERVABILIDAD` (local C6 log without content). With all of them off the tool list is the one
of the previous release. Conceptual validation (`laboratorio`, AI conceptual analysis) is rejected when
`KORTEX_EXPERIMENTACION_CONCEPTUAL=0`, and by default in the `prod` environment. Details: `CHANGELOG.md`, `docs/herramientas.json`.

## Prerequisites

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) (recommended) or pip
- A running Kortex backend data plane
- A Kortex personal API key (see below) whose owner has access to at least one collection

### Personal API keys

Personal keys are generated in **Kortex → Integraciones → Servidor MCP**. A personal key acts on behalf of the user who created it: the MCP server sees exactly the collections that user has been granted, and nothing else. The secret is shown only once — copy it straight into your client config, never commit that file, and revoke the key from the same page if it leaks.





## Claude Desktop setup

In Claude Desktop go to:
Customize > Developer > Edit Config
and edit the `claude_desktop_config.json` config file.

Choose **one** of the two options below, then restart Claude Desktop. The Kortex tools will appear in the tool picker (hammer icon).

### Option A — Directly from GitHub

Use this to always run the given tagged release without maintaining a local clone. `uvx` downloads, caches, and runs the package in one step.

```json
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
```

### Option B — Local clone for active development

Use this if you have cloned the repo and want to run your working copy.

```json
{
  "mcpServers": {
    "kortex": {
      "command": "uv",
      "args": [
        "run",
        "--project", "/absolute/path/to/kortex/src/kortex_mcp",
        "python", "-m", "mcps.kortex_mcp.server"
      ],
      "env": {
        "KORTEX_API_URL": "http://localhost:8080",
        "KORTEX_API_KEY": "kx_live_<id>_<secret>"
      }
    }
  }
}
```

Replace `/absolute/path/to/kortex/src/kortex_mcp` with the actual path on your machine.

### Installing uv

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows
winget install --id=astral-sh.uv -e
```

## Claude Code setup

```bash
claude mcp add kortex \
  --env KORTEX_API_URL=https://<kortex_data_plane_url> \
  --env KORTEX_API_KEY=kx_live_<id>_<secret> \
  -- uvx --from https://github.com/ibkortex/kortex_mcp/archive/refs/tags/v0.2.0.zip kortex-mcp
```

Add `--scope user` to make the server available in every project (the default scope is the current project only). Check it with `claude mcp list` or `/mcp` inside a session.

## Cursor setup

Create `.cursor/mcp.json` in your project (or `~/.cursor/mcp.json` for all projects):

```json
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
```

## VS Code setup

Create `.vscode/mcp.json` in your workspace (note the top-level key is `servers` and each entry needs `"type": "stdio"`):

```json
{
  "servers": {
    "kortex": {
      "type": "stdio",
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
```

If the workspace is shared or versioned, keep the key out of the file with an `inputs` entry (`"type": "promptString", "password": true`) and reference it as `"${input:<id>}"`.


## Tools

### `list_collections`

Lists all collections the API key has access to.

Returns each collection with:
- `id` — use this in `retrieve`
- `nombre` / `descripcion` — human-readable name and description
- `availableVersions` — logical version labels you can query (e.g. `["v1", "v2"]`)

Call this first to discover which collection IDs and version labels are available.

---

### `retrieve(query, ...)`

Semantic search against Amazon Bedrock Knowledge Bases.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `query` | string | — | Natural-language question or search phrase |
| `collections` | `string[]` | all accessible | Collections to search. Each entry is `"collection_id"` or `"collection_id:version_label"`. Omit to search all accessible collections at their default version. |
| `number_of_results` | integer | `10` | Maximum passages to return |

Each result includes `collectionId`, `versionLabel`, `content`, `score`, and `sourceUri`.

Requesting a collection outside the API key's scope returns a 403 — Claude cannot query collections it has not been granted access to.


## Knowledge tools (`knowledge-api/1`)

The same MCP (there is only one) adds the Kortex knowledge tools when the official login is configured. They call only
`${KORTEX_API_URL}/knowledge/v1` with **the user's own access token**; every permission is computed by the API from that token on
each request. No tool takes identity, role, scope-of-reading or permission arguments, and the client refuses to send such fields.

| Tool | Endpoint | Notes |
|---|---|---|
| `perfil` | `GET /me` | your scopes (`contrato:equipo`), roles and capabilities |
| `consultar(pregunta, modo?)` | `POST /consulta` | answer + literal citations (`consulta-v1`); abstains when the documentation does not support an answer |
| `ver_evidencia(documento, segmento?)` | `GET /documentos/{doc}/segmentos` | literal text to check a citation |
| `estructura(id? \| entidad?)` | `GET /estructuras` | full procedure / template, step by step |
| `dudas(ambito?, limite?, cursor?)` | `GET /dudas` | open questions to your teams |
| `responder_duda(duda, opcion?, texto?, confirmar?)` | `POST /dudas/{duda}/respuesta` | two steps (preview → `confirmar=<code>`), `Idempotency-Key` |
| `estado_documentos(...)` | `GET /documentos[/{doc}]` | read only |
| `estado_cargas(...)` | `GET /cargas[/{carga}]` | read only |
| `estado_sesion` | — | local: how to configure / log in |

### Configuration

Ask the Kortex team for your `config.json` and save it as `~/.kortex/config.json` (Windows: `%USERPROFILE%\.kortex\config.json`),
or set the variables. **This repository is public: no real pool ids, client ids, domains or keys are ever committed here.**

```json
{"entorno": "dev", "entornos": {"dev": {"api_url": "https://<api-of-the-environment>",
  "cognito_pool_id": "<region>_<pool>", "cognito_client_id": "<public client mcp-local>"}}}
```

| Variable | |
|---|---|
| `KORTEX_API_URL` | base URL of the official API (https) |
| `KORTEX_COGNITO_POOL_ID` / `KORTEX_COGNITO_CLIENT_ID` / `KORTEX_COGNITO_REGION` | official pool and public client `mcp-local` (no secret) |
| `KORTEX_ENTORNO` or `--entorno` | environment of `config.json` |
| `KORTEX_ACTUALIZACION_URL` | optional: official channel of signed update manifests |

### Login

```
kortex-mcp login      # user, password (not echoed, never stored) and the 6-digit code of your authenticator app (SRP + TOTP)
kortex-mcp estado     # environment, session state, client version, platform release and API contract (never prints tokens)
kortex-mcp logout     # revokes the refresh token and purges the local session
```

The session lasts 30 days (refresh token of the public client). Tokens are encrypted at rest with Windows DPAPI under
`~/.kortex/<entorno>/sesion.dpapi`. On other operating systems there is no supported secure store yet, so the login **fails closed**
(nothing is written). If your account has no authenticator app yet, sign in once on the official web first.

Local HTTP transport (for policies that do not allow stdio servers): `kortex-mcp serve --http-local [--port 8765]` listens only on
127.0.0.1, checks Host/Origin and requires a local bearer file (`kortex-mcp registro` prints the `claude mcp add` command).

### Signed updates

`kortex-mcp actualizacion` reads `${KORTEX_ACTUALIZACION_URL}/manifest.json` and `manifest.json.sig` and accepts them only if the
ECDSA P-256 / SHA-256 signature verifies with the public key shipped in the package (`conocimiento/clave_publica_mcp.pub`); then it
checks schema `kortex-mcp-manifest/3`, a strictly newer version, https URL on the same channel host, size and SHA-256. It never
installs anything. The private key lives in KMS and never in this repository; until the real public key replaces the placeholder,
no update is offered. Contract: `mcps/kortex_mcp/conocimiento/actualizacion.py`. Key custody, publication channel, rotation and
compromise procedure: [`docs/FIRMA_Y_PUBLICACION.md`](docs/FIRMA_Y_PUBLICACION.md).

### Development

```
uv sync --python 3.14
uv run --python 3.14 pytest
uv run --python 3.14 python tools/barrido_secretos.py   # fails if real ids, keys, domains or e-mails appear
```

## Testing with MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) wraps the server process and opens a local web UI where you can call tools interactively — no Claude Desktop needed.

**Local clone:**

```bash
npx @modelcontextprotocol/inspector \
  -e KORTEX_API_KEY=kx_live_<token>  \
  -e KORTEX_API_URL=http://localhost:8080 \
  uvx --from ~/kortex/src/kortex_mcp kortex-mcp
```
**From GitHub:**

```bash
npx @modelcontextprotocol/inspector \
  -e KORTEX_API_KEY=kx_live_<token>  \
  -e KORTEX_API_URL=https://<kortex_data_plane_url> \
  uvx --from https://github.com/ibkortex/kortex_mcp/archive/refs/tags/v0.2.0.zip kortex-mcp
```

# SKILL

* enable skill in claude
- Configure env vars
