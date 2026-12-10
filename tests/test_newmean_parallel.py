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
