# DonSeTch local provider

Web Search Plus can use [DonSeTch](https://github.com/dondai44423/donsetch)
as a separately installed provider for web search and Markdown extraction.
We verified extraction on Linux x64 with 4.10.5, 5.7.13, 5.7.14 and 5.7.15.
The install example uses 4.10.3, the reference version for the full adapter.
DonSeTch is an independent AGPL-3.0-only project. Web Search Plus
does not bundle, copy, or redistribute its binary.

The WSP adapter starts the configured DonSeTch executable as a local stdio MCP
process and calls its `web_search` and `web_fetch` tools. Responses are
normalized into the normal WSP source-only result envelopes. DonSeTch remains
explicit-only by default; installing it does not silently change automatic
routing or fallback.

## Install DonSeTch separately

The upstream project distributes a platform binary through npm:

```bash
npm install -g donsetch@4.10.3
command -v donsetch
donsetch --version
donsetch doctor
```

The executable must be available to the Hermes process, not only to an interactive shell.

For Linux browser escalation, DonSeTch may require a usable Chromium/Chrome
installation and Xvfb. The WSP integration has not been declared browser-
verified on Linux hosts without that infrastructure.

## Configure Hermes

Set the absolute executable path in the active Hermes environment file or
process environment. Do not put API keys in the WSP repository:

```bash
export DONSETCH_BIN="$(command -v donsetch)"
```

For a persistent Hermes setup, store the absolute path in your profile with
`hermes config set DONSETCH_BIN /absolute/path/to/donsetch` or the DonSeTch
binary field in Hermes Desktop (Settings > Plugins > Web Search Plus). `DONSETCH_BIN` is a path, not a network URL or API credential.

## Use DonSeTch explicitly

```python
web_search_plus(
    query="Hermes Agent documentation",
    provider="donsetch",
    count=5,
)

web_extract_plus(
    urls=["https://example.com"],
    provider="donsetch",
)
```

The adapter supports source search and Markdown extraction. Each extraction
session reads the `web_fetch` schema from `tools/list` once for the whole batch.
DonSeTch 4.x can accept `media` and `tier`. On 5.7.13–5.7.15, the adapter omits
both and maps `tier` values `auto`, `1` and `2` to `tier2` values `auto`, `off`
and `force`. The `render_js` option requests `force`. Asking for images does
not enable OCR. Raw HTML and non-Markdown output require another provider.

If you explicitly choose DonSeTch and it rejects the arguments with
`fetch.invalid`, the affected URL stops there. A missing `web_fetch` schema
reports `donsetch_fetch_contract_failed`. Other failures, such as a timeout,
can still trigger fallback to another configured provider.

To deliberately allow DonSeTch in automatic routing after measuring it locally:

```bash
python ~/.hermes/plugins/web-search-plus/setup.py config set-auto-allow donsetch on
```

To return it to explicit-only mode:

```bash
python ~/.hermes/plugins/web-search-plus/setup.py config set-auto-allow donsetch off
```

## Migration from Hound

Web Search Plus 4.0 removes the Hound provider. Remove Hound-specific settings
and replace them with the DonSeTch executable path:

```bash
unset HOUND_MCP_URL
export DONSETCH_BIN="$(command -v donsetch)"
```

Change `provider="hound"` to `provider="donsetch"`. A Hound HTTP sidecar is no
longer read by WSP, and `HOUND_MCP_URL` has no effect in version 4.0.

## Point `DONSETCH_BIN` at the binary

Set `DONSETCH_BIN` to the absolute path of the DonSeTch binary, not to a
wrapper on `PATH`. With a global npm install (for example on WSL2),
`donsetch doctor` reports "2 distinct PATH installs": the `~/.local/bin/donsetch`
wrapper and the binary under `node_modules/donsetch/binaries/donsetch`. Both are
the same install; point `DONSETCH_BIN` (and any MCP client config) at the binary
path, as the doctor suggests. To keep a global `npm i -g donsetch` upgrade from
changing what Web Search Plus runs, install a private copy for it:

```bash
npm install --prefix ~/.hermes/donsetch donsetch@4.10.3
hermes config set DONSETCH_BIN ~/.hermes/donsetch/node_modules/donsetch/binaries/donsetch
```

Thanks to [@friday-cp](https://github.com/friday-cp) for the WSL2 note (#167).

## Supported versions and the MCP result shape

DonSeTch 4.7.0 and newer work. 4.10.3 is the tested version; `status` reports
`tested` for it and `compatible_unverified` for any other parsed version.
4.7.0 and 4.10.1 were verified with the same search and extract run.

Since 4.7.1, DonSeTch folds results for MCP clients it does not recognize into
`content` with a leading `[meta] {json}` line and no `structuredContent`. The
adapter needs the structured part, so it starts DonSeTch with
`DONSETCH_MCP__TEXT_ONLY=false` (upstream `[mcp] text_only = false`), which
restores the split result. This value is always set by the adapter: a
`DONSETCH_MCP__TEXT_ONLY` from your profile or environment is overridden, and
your own DonSeTch config file is not changed. As a safety net, if a folded
result arrives anyway, the adapter reads the leading `[meta]` line when it is a
JSON object with a boolean `ok`; anything else is still a contract error
(`donsetch_search_contract_failed`).

## Boundaries and attribution

- DonSeTch is installed and operated separately from Web Search Plus.
- DonSeTch's AGPL-3.0-only license remains applicable to that independent
  component; review its terms for your deployment.
- Search queries and fetched URLs still reach public search engines or target
  sites. Local control-plane execution does not mean offline or anonymous.
- WSP owns the routing, normalization, error envelope, cache, and receipt
  boundary; DonSeTch owns its local retrieval engine and runtime state.
- In the standalone MCP package, explicit DonSeTch calls get a 195-second outer
  subprocess budget, covering the adapter's 180-second stdio timeout; other
  provider budgets remain unchanged.
- This integration was tested against DonSeTch 4.10.3, 4.10.2, 4.10.1 and 4.7.0 for stdio MCP
  initialization, Search, Fetch, and structured error handling. Successful
  browser/anti-bot execution remains an environment-dependent open gate.
