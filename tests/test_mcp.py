"""MCP server: stdio JSON-RPC swap/restore/stats tools. Made-up values only."""
import io
import json

from swapback import core as s
from swapback.mcp import McpServer

KNOWN = [("Jane Q Doe", "PERSON"), ("jdoe@corp.example", "EMAIL")]


def _server(tmp_path):
    cfg = dict(s.DEFAULTS, mode="on", state_dir=str(tmp_path / "st"), system_note="")
    return McpServer(scrubber=s.Scrubber(cfg, known=KNOWN), cfg=cfg)


def _call(srv, method, params=None, mid=1):
    return srv.handle({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})


def test_initialize_and_tools_list(tmp_path):
    srv = _server(tmp_path)
    r = _call(srv, "initialize", {"protocolVersion": "2024-11-05"})
    assert r["result"]["serverInfo"]["name"] == "swapback"
    names = [t["name"] for t in _call(srv, "tools/list")["result"]["tools"]]
    assert names == ["swap_text", "restore_text", "swap_stats"]


def test_swap_restore_round_trip(tmp_path):
    srv = _server(tmp_path)
    r = _call(srv, "tools/call", {"name": "swap_text",
                                  "arguments": {"text": "Email Jane Q Doe at jdoe@corp.example"}})
    out = r["result"]["structuredContent"]
    assert "Jane" not in out["text"] and "jdoe@" not in out["text"]
    assert out["counts"].get("PERSON") and out["counts"].get("EMAIL")
    r2 = _call(srv, "tools/call", {"name": "restore_text", "arguments": {"text": out["text"]}}, mid=2)
    assert r2["result"]["structuredContent"]["text"] == "Email Jane Q Doe at jdoe@corp.example"


def test_stats_counts_only(tmp_path):
    srv = _server(tmp_path)
    r = _call(srv, "tools/call", {"name": "swap_stats", "arguments": {}})
    out = r["result"]["structuredContent"]
    assert out["known"] >= 2 and "Jane" not in json.dumps(out)


def test_unknown_tool_and_method(tmp_path):
    srv = _server(tmp_path)
    r = _call(srv, "tools/call", {"name": "nope", "arguments": {}})
    assert r["result"]["isError"] is True
    r = _call(srv, "nope/method")
    assert r["error"]["code"] == -32601
    assert srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_serve_stdio_lines(tmp_path):
    srv = _server(tmp_path)
    inp = io.StringIO("\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "swap_text", "arguments": {"text": "Jane Q Doe"}}},
    ]) + "\n")
    out = io.StringIO()
    assert srv.serve(inp, out) == 0
    lines = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [x["id"] for x in lines] == [1, 2]
    assert "Jane" not in lines[1]["result"]["structuredContent"]["text"]
