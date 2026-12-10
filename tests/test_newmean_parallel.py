"""Chunk-parallel detect tests (fake redactor: markers [[ ... ]] are spans, clipped at window edges like a real model)."""
import re
from types import SimpleNamespace
from swapback.newmean import NewmeanDetector


class Fake:
    def detect(self, text):
        out = []
        for m in re.finditer(r"\[\[(.*?)\]\]", text, re.S):
            out.append(SimpleNamespace(start=m.start(), end=m.end(), label="PERSON"))
        # a span cut by the window edge shows up clipped to the edge
        m = re.search(r"\[\[(?!.*\]\])", text, re.S)
        if m:
            out.append(SimpleNamespace(start=m.start(), end=len(text), label="PERSON"))
        m = re.match(r"(?!.*\[\[)[^\[]*?\]\]", text, re.S)
        if m:
            out.append(SimpleNamespace(start=0, end=m.end(), label="PERSON"))
        return out


def build(n, values):
    filler = "word " * (n // 5)
    parts = []
    step = n // (len(values) + 1)
    pos = 0
    for k, v in enumerate(values):
        target = step * (k + 1)
        parts.append(filler[pos:target])
        pos = target
        parts.append("[[" + v + "]]")
    parts.append(filler[pos:])
    return "".join(parts)


def spans(det, text):
    return sorted((s, e) for s, e, _t, _v in det.find(text))


def test_long_value_across_boundary_matches_serial():
    # chunk cut lands in the middle of a 600 and a 5000 char value
    for vlen in (600, 5000):
        text = build(100000, ["x" * 10, "y" * vlen, "z" * 10])
        serial = NewmeanDetector(redactor=Fake(), parallel_workers=1)
        par = NewmeanDetector(redactor=Fake(), parallel_workers=2, parallel_min_chars=1024)
        a, b = spans(serial, text), spans(par, text)
        assert a == b, (vlen, a, b)


def test_default_is_serial_and_validation():
    d = NewmeanDetector(redactor=Fake())
    assert d.parallel_workers == 1
    for bad in (0, 9):
        try:
            NewmeanDetector(redactor=Fake(), parallel_workers=bad)
            assert False
        except ValueError:
            pass


def test_no_forced_split_below_two_chunks():
    d = NewmeanDetector(redactor=Fake(), parallel_workers=4, parallel_min_chars=16000)
    assert d._parallel_chunks(20000) == []
    assert len(d._parallel_chunks(70000)) == 4


def test_executor_reused_and_closed():
    d = NewmeanDetector(redactor=Fake(), parallel_workers=2, parallel_min_chars=1024)
    t = build(10000, ["aa"])
    d.find(t)
    ex = d._executor
    d.find(t)
    assert d._executor is ex
    d.close()
    assert d._executor is None


class Counting(Fake):
    def __init__(self):
        self.calls = 0

    def detect(self, text):
        self.calls += 1
        return super().detect(text)


def test_cache_exact_and_bounded():
    r = Counting()
    d = NewmeanDetector(redactor=r, cache_entries=2, cache_min_chars=256)
    t1 = "word " * 200 + "[[Ann Example]]"
    t2 = "other " * 200 + "[[Bo Example]]"
    t3 = "third " * 200 + "[[Cy Example]]"
    a = d.find(t1)
    assert r.calls == 1
    assert d.find(t1) == a and r.calls == 1          # hit: identical spans, no model pass
    d.find(t2); d.find(t3)                            # t1 evicted (2 entries)
    n = r.calls
    assert d.find(t1) == a and r.calls == n + 1       # miss again, same answer
    short = "hi [[X Y]]"
    d.find(short); d.find(short)
    assert r.calls == n + 3                           # below cache_min_chars: never cached
    d.close()
    assert not d._cache


def test_cache_default_off_and_validation():
    r = Counting()
    d = NewmeanDetector(redactor=r)
    t = "word " * 600
    d.find(t); d.find(t)
    assert r.calls == 2
    for kw in ({"cache_entries": -1}, {"cache_entries": 2000}, {"cache_min_chars": 10}):
        try:
            NewmeanDetector(redactor=Fake(), **kw); assert False
        except ValueError:
            pass


def test_cache_stores_no_pii_values():
    d = NewmeanDetector(redactor=Counting(), cache_entries=4, cache_min_chars=256)
    t = "word " * 200 + "[[Ann Example]]"
    out = d.find(t)
    assert out[0][3] == "[[Ann Example]]"
    for _k, (spans, _n) in d._cache.items():
        for sp in spans:
            assert len(sp) == 3 and all(not isinstance(x, str) or x.isupper() for x in sp)
    # a different text with the same hash domain is never mixed: hit re-slices from the caller's text
    assert d.find(t)[0][3] == "[[Ann Example]]"


def test_cache_concurrent_hits_agree():
    import threading
    r = Counting()
    d = NewmeanDetector(redactor=r, cache_entries=8, cache_min_chars=256)
    texts = ["t%d " % i * 150 + "[[P%d Example]]" % i for i in range(5)]
    want = {t: NewmeanDetector(redactor=Fake()).find(t) for t in texts}
    errs = []

    def work():
        for _ in range(200):
            for t in texts:
                if d.find(t) != want[t]:
                    errs.append(t)
    th = [threading.Thread(target=work) for _ in range(8)]
    [x.start() for x in th]; [x.join() for x in th]
    assert not errs
    assert len(d._cache) <= 8


def test_cache_char_cap_evicts():
    d = NewmeanDetector(redactor=Counting(), cache_entries=100, cache_min_chars=256)
    d._CACHE_MAX_CHARS = 2500
    for i in range(10):
        d.find(("x%d " % i) * 400)          # ~1200 chars each
    assert d._cache_chars <= 2500
    assert 1 <= len(d._cache) <= 2


def test_repair_overflow_falls_back_to_serial():
    r = Counting()
    d = NewmeanDetector(redactor=r, parallel_workers=2, parallel_min_chars=1024)
    d._PARALLEL_MAX_REPAIRS = 0
    n, vlen = 100000, 5000          # longer than the overlap, so both chunks clip it
    start = n // 2 - vlen // 2
    text = ("word " * n)[:start] + "[[" + "y" * vlen + "]]" + ("word " * n)[: n - start - vlen - 4]
    out = d.find(text)
    assert [(a, b) for a, b, _t, _v in out] == [(start, start + vlen + 4)]
    assert r.calls == 3                       # two chunk reads, then one whole-text serial pass


def test_cache_with_parallel_combined():
    r = Counting()
    d = NewmeanDetector(redactor=r, parallel_workers=2, parallel_min_chars=1024,
                        cache_entries=4, cache_min_chars=2000)
    text = ("word " * 20000)[:50000] + "[[Ann Example]]" + " tail" * 100
    a = d.find(text)
    calls = r.calls
    assert calls >= 2
    assert d.find(text) == a and r.calls == calls


def test_cache_wired_for_pool(monkeypatch):
    import swapback.newmean as N
    r = Counting()
    monkeypatch.setattr(N, "_import_newmean", lambda: object())
    monkeypatch.setattr(N.NewmeanDetector, "_create_redactor", lambda self: r)
    d = N.NewmeanDetector(pool_size=2, cache_entries=4, cache_min_chars=256)
    t = "word " * 200 + "[[Ann Example]]"
    a = d.find(t)
    n = r.calls
    assert n >= 1 and d.find(t) == a and r.calls == n


def _persist_det(path, **kw):
    r = Counting()
    d = NewmeanDetector(redactor=r, cache_entries=8, cache_min_chars=256, cache_persist=True, **kw)
    d.attach_cache_file(str(path))
    return d, r


def test_persist_roundtrip_and_no_values_on_disk(tmp_path):
    import os, stat
    f = tmp_path / "c.json"
    t = "word " * 300 + "[[Ann Example]]"
    d1, r1 = _persist_det(f)
    a = d1.find(t)
    assert r1.calls == 1 and f.exists()
    assert "Ann Example" not in f.read_text() and "word word" not in f.read_text()
    assert stat.S_IMODE(os.stat(f).st_mode) == 0o600
    d2, r2 = _persist_det(f)               # "restart"
    assert d2.find(t) == a and r2.calls == 0


def test_persist_ignored_on_setting_change_corrupt_or_tampered(tmp_path):
    f = tmp_path / "c.json"
    t = "word " * 300 + "[[Ann Example]]"
    d1, _ = _persist_det(f); d1.find(t)
    d2, r2 = _persist_det(f, sensitivity=0.5)       # different settings: file discarded
    d2.find(t); assert r2.calls == 1
    d1.find(t)                                      # rewrite a valid file for the next checks
    f.write_text("{not json")
    d3, r3 = _persist_det(f); d3.find(t); assert r3.calls == 1
    good = _persist_det(tmp_path / "g.json")[0]; good.find(t)
    import json
    doc = json.loads((tmp_path / "g.json").read_text())
    doc["entries"][0][2][0][1] = 10_000_000          # span past the text
    f.write_text(json.dumps(doc))
    d4, r4 = _persist_det(f); d4.find(t); assert r4.calls == 1


def test_persist_off_by_default(tmp_path):
    f = tmp_path / "c.json"
    d = NewmeanDetector(redactor=Counting(), cache_entries=8, cache_min_chars=256)
    d.attach_cache_file(str(f))
    d.find("word " * 300)
    assert not f.exists()


def test_persist_oversized_entry_skipped_not_whole_file(tmp_path):
    import json
    f = tmp_path / "c.json"
    t1 = "word " * 300 + "[[Ann Example]]"
    t2 = "other " * 300 + "[[Bob Example]]"
    d1, _ = _persist_det(f); d1.find(t1); d1.find(t2)
    doc = json.loads(f.read_text())
    doc["entries"].insert(0, ["0" * 32, 1_500_000, [[0, 3, "NAME"]]])   # oversized entry first
    doc["entries"].insert(1, ["zz", 5, []])                              # malformed entry
    f.write_text(json.dumps(doc))
    d2, r2 = _persist_det(f)
    d2.find(t1); d2.find(t2)
    assert r2.calls == 0                                                 # the good entries survived


def test_persist_does_not_write_oversized_texts(tmp_path):
    import json
    f = tmp_path / "c.json"
    big = ("word " * 250_000) + "[[Ann Example]]"                        # over 1M chars
    d1, r1 = _persist_det(f)
    d1.find(big); d1.find("word " * 300)
    doc = json.loads(f.read_text())
    assert all(e[1] <= 1_000_000 for e in doc["entries"]) and len(doc["entries"]) == 1


def test_persist_saves_only_when_stored(tmp_path):
    f = tmp_path / "c.json"
    t = "word " * 300 + "[[Ann Example]]"
    d, _ = _persist_det(f)
    saves = []
    orig = d._save_cache_file
    d._save_cache_file = lambda: (saves.append(1), orig())
    d.find(t); d.find(t); d.find(t)               # one miss, two hits
    assert len(saves) == 1


def test_persist_stale_tmp_files_cleaned(tmp_path):
    f = tmp_path / "c.json"
    stale = tmp_path / "c.json.tmp.99999"
    stale.write_text("junk")
    other = tmp_path / "keep.txt"; other.write_text("x")
    d, _ = _persist_det(f)
    assert not stale.exists() and other.exists()
    d.find("word " * 300)
    assert [p.name for p in tmp_path.iterdir() if ".tmp." in p.name] == []


def test_persist_with_parallel_and_threads(tmp_path):
    import threading, json
    f = tmp_path / "c.json"
    texts = [("t%d " % i) * 600 + "[[Ann Example]]" for i in range(6)]
    d, r = _persist_det(f, parallel_workers=4, parallel_min_chars=1024)
    outs = {}
    def work(i):
        outs[i] = d.find(texts[i % 6])
    ths = [threading.Thread(target=work, args=(i,)) for i in range(24)]
    [t.start() for t in ths]; [t.join() for t in ths]
    doc = json.loads(f.read_text())                # file is valid and complete
    assert len(doc["entries"]) == 6
    d2, r2 = _persist_det(f, parallel_workers=4, parallel_min_chars=1024)
    for i in range(6):
        assert d2.find(texts[i]) == outs[i]
    assert r2.calls == 0
