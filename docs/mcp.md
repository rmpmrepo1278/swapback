# swapback as an MCP server

`swapback mcp` (or `swapback-mcp`) runs a Model Context Protocol server on
stdio — newline-delimited JSON-RPC, no network port, no extra
dependencies. It uses the same config and vault as the proxy, so
placeholders minted here restore in the proxy and vice versa.

Tools:

| tool | what it does |
|---|---|
| `swap_text` | text -> placeholders + counts per type |
| `restore_text` | placeholders -> real values from the local vault |
| `swap_stats` | counts only (known values, vault size, mode); never a value |

Register it with an MCP client, for example:

```json
{
  "mcpServers": {
    "swapback": {
      "command": "swapback",
      "args": ["mcp"],
      "env": { "SWAPBACK_CONFIG": "/path/to/swapback.yaml" }
    }
  }
}
```

Use it when an agent should scrub text before handing it to another tool
or model, or restore placeholders in a reply it is about to show you.

**Security:** `restore_text` returns real values to whoever can call the
tool. Register this server only with clients you trust, on your own
machine. If an untrusted prompt can invoke your MCP tools, it can ask for
restores — the same reason the proxy must stay on loopback.
