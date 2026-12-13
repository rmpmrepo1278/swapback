"""swapback MCP server: swap/restore as Model Context Protocol tools.

Stdio transport, newline-delimited JSON-RPC 2.0, no extra dependencies.
An MCP client (Claude Code, Cursor, Codex, Hermes, ...) can call:

  swap_text     text -> text with listed values replaced by placeholders
  restore_text  text -> placeholders replaced back with the real values
  swap_stats    counts only (known values, vault size); never a value

The same config and vault as the proxy are used (SWAPBACK_CONFIG /
./swapback.yaml), so placeholders minted here restore in the proxy and
vice versa. Run it with `swapback mcp` or `swapback-mcp`.

Security note: restore_text hands real values to whoever can call the
tool. Only register this server with clients you trust, on your own
machine. It binds no network port.
"""
import json
import sys

from . import __version__
from .core import Scrubber, load_cfg

TOOLS = [
    {
        "name": "swap_text",
        "description": "Replace listed personal values (names, emails, phones, IDs) and detected "
                       "patterns in text with typed placeholders like «PERSON_1». Use before sending "
                       "text to a model or tool that must not see the real values.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "restore_text",
        "description": "Replace swapback placeholders («PERSON_1», «EMAIL_1», ...) in text with the "
                       "real values from the local vault. Only for output that stays on this machine.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "swap_stats",
        "description": "Counts only: known values loaded, vault size, mode. Never returns a value.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class McpServer:
    def __init__(self, scrubber=None, cfg=None):
        self.cfg = cfg if cfg is not None else load_cfg()
        self.scr = scrubber if scrubber is not None else Scrubber(self.cfg)

    def call_tool(self, name, args):
        args = args or {}
        if name == "swap_text":
            counts = {}
            out = self.scr.scrub_text(str(args.get("text", "")), counts)
            self.scr.save_vault()
            return {"text": out, "counts": counts}
        if name == "restore_text":
            return {"text": self.scr.restore_text(str(args.get("text", "")))}
        if name == "swap_stats":
            return {"mode": self.cfg.get("mode"), "known": self.scr.known_count(),
                    "vault": len(self.scr.rev)}
        raise ValueError("unknown tool %r" % (name,))

    def handle(self, msg):
        """One JSON-RPC message -> response dict, or None for notifications."""
        method = msg.get("method", "")
        mid = msg.get("id")
        if mid is None:                       # notification: no reply
            return None
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": (msg.get("params") or {}).get("protocolVersion", "2024-11-05"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "swapback", "version": __version__},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = msg.get("params") or {}
                out = self.call_tool(params.get("name", ""), params.get("arguments"))
                result = {"content": [{"type": "text", "text": json.dumps(out)}],
                          "structuredContent": out, "isError": False}
            else:
                return {"jsonrpc": "2.0", "id": mid,
                        "error": {"code": -32601, "message": "method not found: %s" % method}}
        except Exception as e:                # tool errors are results, not protocol errors
            if method == "tools/call":
                result = {"content": [{"type": "text", "text": "swapback error: %s" % e}],
                          "isError": True}
            else:
                return {"jsonrpc": "2.0", "id": mid,
                        "error": {"code": -32603, "message": str(e)}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def serve(self, inp=None, out=None):
        inp = inp if inp is not None else sys.stdin
        out = out if out is not None else sys.stdout
        for line in inp:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            resp = self.handle(msg)
            if resp is not None:
                out.write(json.dumps(resp) + "\n")
                out.flush()
        return 0


def main(argv=None):
    return McpServer().serve()


if __name__ == "__main__":
    sys.exit(main())
