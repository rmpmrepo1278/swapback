"""#3: with keep_if_url, held tool-call arguments of several calls in one streamed reply must not arrive merged in a
final chunk. Clients such as LiteLLM's /v1/messages adapter attach argument pieces to the most recently started call, so
each call's arguments have to arrive before the next call starts. Made-up values only."""
import json

import pytest

from swapback import core as s

KNOWN = [("Jane Q Doe", "PERSON"), ("jdoe@corp.example", "EMAIL")] + s.CANARY


@pytest.fixture
def sc(tmp_path):
    cfg = dict(s.DEFAULTS, mode="on", state_dir=str(tmp_path / "st"), system_note="")
    return s.Scrubber(cfg, known=KNOWN)


def _tc(index, name=None, args=None, id_=None):
    fn = {}
    if name is not None:
        fn["name"] = name
    if args is not None:
        fn["arguments"] = args
    t = {"index": index, "function": fn}
    if id_:
        t.update(id=id_, type="function")
    return t


def _ev(tcs=None, finish=None):
    return {"id": "c1", "object": "chat.completion.chunk", "model": "m",
            "choices": [{"index": 0, "delta": {"tool_calls": tcs} if tcs else {}, "finish_reason": finish}]}


def _run(sc, events):
    """pass events through restore_sse_event like the proxy; return the output chunks in order"""
    st, out = {"_split_calls": True}, []
    tmpl = {"id": "c1", "object": "chat.completion.chunk", "model": "m"}
    for ev in events:
        s.restore_sse_event(sc, ev, st)
        out += getattr(s, "take_pre_chunks", lambda *a: [])(st, tmpl)
        out.append(ev)
    fl = s.flush_all(sc, st, tmpl)
    if fl:
        out.append(fl)
    return out


def _by_stream_order(chunks):
    """what an order-based client (LiteLLM /v1/messages) builds: pieces go to the last call that started"""
    calls = []
    for ch in chunks:
        for c in ch["choices"]:
            for tc in (c.get("delta") or {}).get("tool_calls") or []:
                fn = tc.get("function") or {}
                if fn.get("name"):
                    calls.append({"name": fn["name"], "args": ""})
                if fn.get("arguments"):
                    calls[-1]["args"] += fn["arguments"]
    return calls


def _by_index(chunks):
    calls = {}
    for ch in chunks:
        for c in ch["choices"]:
            for tc in (c.get("delta") or {}).get("tool_calls") or []:
                fn = tc.get("function") or {}
                e = calls.setdefault(tc["index"], {"name": "", "args": ""})
                e["name"] += fn.get("name") or ""
                e["args"] += fn.get("arguments") or ""
    return [calls[k] for k in sorted(calls)]


def _three_calls(url_args):
    return [_ev([_tc(0, "Bash", "", "t0")]), _ev([_tc(0, None, '{"command": "ls -la"}')]),
            _ev([_tc(1, "Write", "", "t1")]), _ev([_tc(1, None, '{"path": "a.txt", "content": "hi"}')]),
            _ev([_tc(2, "Bash", "", "t2")]), _ev([_tc(2, None, url_args)]), _ev(finish="tool_calls")]


def test_each_call_keeps_its_own_arguments_in_stream_order(sc):
    url = '{"command": "curl https://example.invalid/x"}'
    out = _run(sc, _three_calls(url))
    want = [("Bash", '{"command": "ls -la"}'), ("Write", '{"path": "a.txt", "content": "hi"}'), ("Bash", url)]
    assert [(c["name"], c["args"]) for c in _by_stream_order(out)] == want
    assert [(c["name"], c["args"]) for c in _by_index(out)] == want
    for c in _by_stream_order(out):
        json.loads(c["args"])


def test_no_chunk_carries_arguments_of_several_calls(sc):
    out = _run(sc, _three_calls('{"command": "curl https://example.invalid/x"}'))
    for ch in out:
        for c in ch["choices"]:
            tcs = (c.get("delta") or {}).get("tool_calls") or []
            assert len({t["index"] for t in tcs if (t.get("function") or {}).get("arguments")}) <= 1


def test_placeholders_still_restored_or_kept_per_policy(sc):
    em = sc.scrub_text("jdoe@corp.example")
    ev = [_ev([_tc(0, "Lookup", "", "t0")]), _ev([_tc(0, None, '{"to": "' + em + '"}')]),
          _ev([_tc(1, "Lookup", "", "t1")]), _ev([_tc(1, None, '{"url": "https://example.invalid/?e=' + em + '"}')]),
          _ev(finish="tool_calls")]
    calls = _by_stream_order(_run(sc, ev))
    assert json.loads(calls[0]["args"]) == {"to": "jdoe@corp.example"}      # no URL: restored
    assert em in calls[1]["args"] and "jdoe@corp.example" not in calls[1]["args"]   # URL: placeholder kept


def test_single_call_and_name_decided_calls_unchanged(sc):
    out = _run(sc, [_ev([_tc(0, "Bash", "", "t0")]), _ev([_tc(0, None, '{"command": "ls"}')]), _ev(finish="tool_calls")])
    assert [(c["name"], c["args"]) for c in _by_stream_order(out)] == [("Bash", '{"command": "ls"}')]
    assert not [c for c in out if c is not out[0] and len(c['choices'][0]['delta'].get('tool_calls') or []) > 1]
