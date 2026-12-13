"""cache_chunk_chars: chunk splitting, offsets, reuse, validation (fake scan, no model needed)."""
import pytest
from swapback import newmean as nm

def _det(**kw):
    d = nm.NewmeanDetector.__new__(nm.NewmeanDetector)
    import threading
    from collections import OrderedDict
    d.cache_entries = 64; d.cache_min_chars = 500; d.cache_chunk_chars = kw.get("chunk", 1000); d.cache_persist = False
    d._cache = OrderedDict(); d._cache_chars = 0; d._cache_lock = threading.Lock(); d._cache_path = None; d._cache_io_lock = threading.Lock()
    d.scanned = []
    def fake(text):
        d.scanned.append(len(text)); i = 0; out = []
        while True:
            i = text.find("Zed", i)
            if i < 0: return out
            out.append((i, i + 3, "PERSON", text[i:i + 3])); i += 3
    d._find_uncached = fake
    return d

def _doc(n=120):
    return "\n".join("line %d some filler text to make it longer %s" % (i, "Zed" if i % 17 == 0 else "") for i in range(n))

def test_offsets_match_whole():
    d = _det(); t = _doc(); out = d.find(t)
    assert [(a, b) for a, b, _x, _y in out] == [(i, i + 3) for i in range(len(t)) if t.startswith("Zed", i)]
    assert all(t[a:b] == v for a, b, _x, v in out)

def test_edit_rescans_only_neighbours():
    d = _det(); t = _doc(); d.find(t); first = sum(d.scanned); d.scanned.clear()
    lines = t.split("\n"); lines[60] = "changed Zed here"; d.find("\n".join(lines))
    assert 0 < sum(d.scanned) < first * 0.5

def test_identical_text_all_cached():
    d = _det(); t = _doc(); d.find(t); d.scanned.clear(); d.find(t); assert d.scanned == []

def test_chunks_cover_text():
    t = _doc(); parts = nm.NewmeanDetector._split_lines(t, 1000)
    assert "".join(c for _o, c in parts) == t and all(t[o:o + len(c)] == c for o, c in parts)

def test_option_validation():
    for bad in (-1, 100, "x", 1.5, 10**7): 
        with pytest.raises(ValueError): nm.normalize_config({"cache_entries": 8, "cache_chunk_chars": bad})
    assert nm.normalize_config({"cache_entries": 8, "cache_chunk_chars": 3000})["cache_chunk_chars"] == 3000
