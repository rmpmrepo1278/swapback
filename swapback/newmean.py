"""Optional local multilingual PII detector backed by newmean-pii (Apache-2.0, by newmean.ai).

Install the optional extra to use this backend:
    pip install 'swapback[newmean]'

newmean-pii runs a small quantized token-classification model (2.6-15.5 MB, 54 languages) on
CPU with no PyTorch or spaCy. Swapback wraps its spans with reversible swap-and-restore,
vault persistence, streaming restore, egress tool policies, and fail-closed checks.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import hashlib
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Callable, Iterable, Mapping

__all__ = [
    "LABEL_MAP",
    "VALID_SIZES",
    "NewmeanDetector",
    "normalize_config",
]

VALID_SIZES = ("nano", "small", "medium", "large")

# Map newmean-pii labels (level 1 + level 2) to Swapback's canonical entity types.
LABEL_MAP: dict[str, str] = {
    "PERSON": "PERSON",
    "PERSON_L2": "PERSON",
    "EMAIL": "EMAIL",
    "PHONE": "PHONE",
    "ADDRESS": "ADDRESS",
    "ID_NUMBER": "ID",
    "FINANCIAL": "ACCOUNT",
    "ORG": "ORG",
    "USERNAME": "PROFILE",
    "URL": "PROFILE",
    "URL_L2": "PROFILE",
    "DATE_OF_BIRTH": "DOB",
    "SECRET": "SECRET",
}

_ALLOWED_CONFIG_KEYS = frozenset(
    {
        "enabled",
        "pool_size",
        "size",
        "variant",
        "sensitivity",
        "labels",
        "regex",
        "keep_emoji",
        "whole_words",
        "strict_short_names",
        "allow",
        "block",
        "lists_id",
        "model_dir",
        "cache_dir",
        "model_url",
        "label_map",
        "parallel_workers",
        "parallel_min_chars",
        "cache_entries",
        "cache_min_chars",
        "cache_chunk_chars",
        "cache_persist",
    }
)

_INSTALL_HINT = (
    "newmean-pii is not installed. Install the optional backend with: "
    "pip install 'swapback[newmean]'"
)



_KEEP_DOT_ABBREV = frozenset(
    {
        "st", "ave", "rd", "blvd", "dr", "ln", "ct", "pl", "ter", "pkwy", "hwy", "cir", "trl",
        "apt", "ste", "bldg", "fl", "rm", "no", "jr", "sr", "mr", "mrs", "ms", "dr", "prof",
        "inc", "ltd", "llc", "corp", "co", "dept", "univ",
    }
)


def _trim_span(text: str, s: int, e: int, label: str) -> tuple[int, int]:
    """Trim trailing sentence punctuation that NER models occasionally attach to the final token."""
    if label in ("SECRET", "URL", "URL_L2"):
        return s, e
    while e > s and text[e - 1] in " 	,;!?":
        e -= 1
    if e > s and text[e - 1] == ".":
        # Preserve initials ("J.", "U.S.") and common street/name/org abbreviations ("St.", "Inc.").
        head = text[s : e - 1]
        tail_word = ""
        i = len(head) - 1
        while i >= 0 and head[i].isalpha():
            i -= 1
        tail_word = head[i + 1 :]
        is_initial = len(tail_word) == 1 and tail_word.isupper()
        is_abbrev = tail_word.lower() in _KEEP_DOT_ABBREV
        if not is_initial and not is_abbrev:
            e -= 1
    return s, e


def _import_newmean() -> Any:
    try:
        import newmean_pii  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(_INSTALL_HINT) from exc
    return newmean_pii


def normalize_config(value: Any) -> dict[str, Any] | None:
    """Normalize a ``newmean:`` config value (bool | str | dict | None) to options or None.

    Raises ValueError on malformed values so ``load_cfg`` can surface a single-line ConfigError.
    """
    if value is None or value is False:
        return None
    if value is True:
        return {"size": "medium"}
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("", "0", "false", "off", "no", "none"):
            return None
        if s in ("1", "true", "on", "yes"):
            return {"size": "medium"}
        if s in VALID_SIZES:
            return {"size": s}
        raise ValueError(
            "newmean must be false, true, a model size (%s), or a mapping; got %r"
            % (", ".join(VALID_SIZES), value)
        )
    if isinstance(value, Mapping):
        unknown = sorted(set(value) - _ALLOWED_CONFIG_KEYS)
        if unknown:
            raise ValueError("newmean has unknown key(s): %s" % ", ".join(unknown))
        enabled = value.get("enabled", True)
        if isinstance(enabled, str):
            enabled = enabled.strip().lower() not in ("0", "false", "off", "no", "")
        if not enabled:
            return None
        opts = {k: v for k, v in value.items() if k != "enabled"}
        size = opts.get("size", "medium")
        if not isinstance(size, str) or size.strip().lower() not in VALID_SIZES:
            raise ValueError(
                "newmean.size must be one of %s, not %r" % (", ".join(VALID_SIZES), size)
            )
        opts["size"] = size.strip().lower()
        pool_size = opts.get("pool_size", 1)
        if type(pool_size) is not int or not 1 <= pool_size <= 2:
            raise ValueError("newmean.pool_size must be an integer from 1 to 2")
        pw = opts.get("parallel_workers", 1)
        if type(pw) is not int or not 1 <= pw <= 8:
            raise ValueError("newmean.parallel_workers must be an integer from 1 to 8")
        pmc = opts.get("parallel_min_chars", 16000)
        if type(pmc) is not int or not 1024 <= pmc <= 1000000:
            raise ValueError("newmean.parallel_min_chars must be an integer from 1024 to 1000000")
        ce = opts.get("cache_entries", 0)
        if type(ce) is not int or not 0 <= ce <= 1024:
            raise ValueError("newmean.cache_entries must be an integer from 0 to 1024")
        cmc = opts.get("cache_min_chars", 2000)
        if type(cmc) is not int or not 256 <= cmc <= 1000000:
            raise ValueError("newmean.cache_min_chars must be an integer from 256 to 1000000")
        ccc = opts.get("cache_chunk_chars", 0)
        if type(ccc) is not int or (ccc != 0 and not 500 <= ccc <= 200000):
            raise ValueError("newmean.cache_chunk_chars must be 0 (off) or an integer from 500 to 200000")
        if "cache_persist" in opts and type(opts["cache_persist"]) is not bool:
            raise ValueError("newmean.cache_persist must be true or false")
        if "sensitivity" in opts and opts["sensitivity"] is not None:
            sens = opts["sensitivity"]
            if isinstance(sens, bool):
                raise ValueError("newmean.sensitivity must be a number, not bool")
            try:
                f = float(sens)
            except (TypeError, ValueError) as exc:
                raise ValueError("newmean.sensitivity must be a number, not %r" % (sens,)) from exc
            if f != f or f in (float("inf"), float("-inf")):
                raise ValueError("newmean.sensitivity must be finite, not %r" % (sens,))
            opts["sensitivity"] = f
        if "labels" in opts and opts["labels"] is not None:
            labels = opts["labels"]
            if isinstance(labels, str) or not isinstance(labels, Iterable):
                raise ValueError("newmean.labels must be a list of label names")
            opts["labels"] = [str(x).strip().upper() for x in labels]
        if "allow" in opts and opts["allow"] is not None:
            allow = opts["allow"]
            if isinstance(allow, str) or not isinstance(allow, Iterable):
                raise ValueError("newmean.allow must be a list of strings or [value, label] pairs")
            norm_allow = []
            for item in allow:
                if isinstance(item, str):
                    norm_allow.append(item)
                elif isinstance(item, (list, tuple)) and len(item) == 2:
                    norm_allow.append((str(item[0]), None if item[1] is None else str(item[1])))
                else:
                    raise ValueError("newmean.allow entries must be a string or [value, label] pair")
            opts["allow"] = norm_allow
        if "block" in opts and opts["block"] is not None:
            block = opts["block"]
            if isinstance(block, str) or not isinstance(block, Iterable):
                raise ValueError("newmean.block must be a list of [value, label] pairs")
            norm_block = []
            for item in block:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    norm_block.append((str(item[0]), str(item[1])))
                else:
                    raise ValueError("newmean.block entries must be [value, label] pairs")
            opts["block"] = norm_block
        if "label_map" in opts and opts["label_map"] is not None:
            lm = opts["label_map"]
            if not isinstance(lm, Mapping):
                raise ValueError("newmean.label_map must be a mapping of label -> Swapback type")
            opts["label_map"] = {str(k).upper(): str(v).upper() for k, v in lm.items()}
        return opts
    raise ValueError(
        "newmean must be false, true, a model size (%s), or a mapping; got %r"
        % (", ".join(VALID_SIZES), value)
    )


class NewmeanDetector:
    """Swapback detector adapter around ``newmean_pii.create_redactor``.

    Returns Swapback-shaped spans ``[(start, end, TYPE, value)]`` using ``LABEL_MAP``.
    The underlying ONNX/C model is loaded lazily on first ``find()`` (or eagerly via ``load()``),
    and all calls into the redactor are serialized under a lock for thread safety.
    """

    def __init__(
        self,
        size: str = "medium",
        variant: str | None = None,
        *,
        sensitivity: float = 0.0,
        labels: Iterable[str] | None = None,
        regex: bool = False,
        keep_emoji: bool = False,
        whole_words: bool = True,
        strict_short_names: bool = False,
        allow: Iterable[Any] | None = None,
        block: Iterable[tuple[str, str]] | None = None,
        lists_id: str | None = None,
        model_dir: str | None = None,
        cache_dir: str | None = None,
        model_url: str | None = None,
        on_progress: Callable[[str, int, int], None] | None = None,
        label_map: Mapping[str, str] | None = None,
        redactor: Any = None,
        pool_size: int = 1,
        parallel_workers: int = 1,
        parallel_min_chars: int = 16000,
        cache_entries: int = 0,
        cache_min_chars: int = 2000,
        cache_chunk_chars: int = 0,
        cache_persist: bool = False,
    ) -> None:
        if type(pool_size) is not int or not 1 <= pool_size <= 2:
            raise ValueError("pool_size must be an integer from 1 to 2")
        if type(parallel_workers) is not int or not 1 <= parallel_workers <= 8:
            raise ValueError("parallel_workers must be an integer from 1 to 8")
        if type(parallel_min_chars) is not int or not 1024 <= parallel_min_chars <= 1000000:
            raise ValueError("parallel_min_chars must be an integer from 1024 to 1000000")
        if type(cache_entries) is not int or not 0 <= cache_entries <= 1024:
            raise ValueError("cache_entries must be an integer from 0 to 1024")
        if type(cache_min_chars) is not int or not 256 <= cache_min_chars <= 1000000:
            raise ValueError("cache_min_chars must be an integer from 256 to 1000000")
        if pool_size > 1 and redactor is not None:
            raise ValueError("injected redactor requires pool_size=1")
        self.pool_size = pool_size
        self.parallel_workers = parallel_workers
        self.parallel_min_chars = parallel_min_chars
        self.cache_entries = cache_entries
        self.cache_min_chars = cache_min_chars
        self.cache_persist = bool(cache_persist)
        self.cache_chunk_chars = int(cache_chunk_chars)
        self._cache_path: str | None = None
        self._cache_io_lock = threading.Lock()
        self._cache: "OrderedDict[bytes, tuple]" = OrderedDict()
        self._cache_chars = 0
        self._cache_lock = threading.Lock()
        self._executor = None
        self._exec_lock = threading.Lock()
        self._pool = None
        size_norm = str(size).strip().lower()
        if size_norm not in VALID_SIZES:
            raise ValueError(
                "size must be one of %s, not %r" % (", ".join(VALID_SIZES), size)
            )
        if isinstance(sensitivity, bool) or sensitivity != sensitivity or sensitivity in (
            float("inf"),
            float("-inf"),
        ):
            raise ValueError("sensitivity must be a finite number")

        self.size = size_norm
        self.variant = variant
        self.sensitivity = float(sensitivity)
        self.labels = None if labels is None else tuple(str(x).upper() for x in labels)
        self.regex = bool(regex)
        self.keep_emoji = bool(keep_emoji)
        self.whole_words = bool(whole_words)
        self.strict_short_names = bool(strict_short_names)
        self.allow = None if allow is None else list(allow)
        self.block = None if block is None else list(block)
        self.lists_id = lists_id
        self.model_dir = model_dir
        self.cache_dir = cache_dir
        self.model_url = model_url
        self.on_progress = on_progress

        merged_map = dict(LABEL_MAP)
        if label_map:
            for k, v in label_map.items():
                merged_map[str(k).upper()] = str(v).upper()
        self.label_map = merged_map

        self._lock = threading.Lock()
        self._redactor = redactor
        self._owns_redactor = redactor is None
        if redactor is None:
            # Verify the optional dependency is installed immediately so fail-closed
            # callers get a clear ImportError at startup rather than mid-request.
            _import_newmean()
        if pool_size > 1:
            options = dict(size=self.size, variant=self.variant, sensitivity=self.sensitivity,
                           labels=self.labels, regex=self.regex, keep_emoji=self.keep_emoji,
                           whole_words=self.whole_words, strict_short_names=self.strict_short_names,
                           allow=self.allow, block=self.block, lists_id=self.lists_id,
                           model_dir=self.model_dir, cache_dir=self.cache_dir, model_url=self.model_url,
                           on_progress=self.on_progress, parallel_workers=self.parallel_workers,
                           parallel_min_chars=self.parallel_min_chars, label_map=self.label_map)
            self._pool = _InstancePool([NewmeanDetector(**options) for _ in range(pool_size)])

    @classmethod
    def from_config(cls, value: Any) -> "NewmeanDetector | None":
        """Build a NewmeanDetector from a ``swapback.yaml`` ``newmean:`` entry (or None if off)."""
        opts = normalize_config(value)
        if opts is None:
            return None
        return cls(**opts)

    def _create_redactor(self) -> Any:
        mod = _import_newmean()
        kwargs: dict[str, Any] = {
            "size": self.size,
            "variant": self.variant,
            "sensitivity": self.sensitivity,
            "labels": list(self.labels) if self.labels is not None else None,
            "regex": self.regex,
            "keep_emoji": self.keep_emoji,
            "whole_words": self.whole_words,
            "strict_short_names": self.strict_short_names,
            "allow": self.allow,
            "block": self.block,
            "lists_id": self.lists_id,
            "model_dir": self.model_dir,
            "cache_dir": self.cache_dir,
            "model_url": self.model_url,
            "on_progress": self.on_progress,
        }
        # Drop None values for optional arguments so older newmean-pii versions stay compatible.
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        return mod.create_redactor(**kwargs)

    def load(self) -> Any:
        """Load the underlying newmean-pii redactor now (thread-safe, idempotent)."""
        if self._pool is not None:
            with self._pool.borrow() as detector:
                return detector.load()
        if self._redactor is None:
            with self._lock:
                if self._redactor is None:
                    self._redactor = self._create_redactor()
        return self._redactor

    def map_label(self, label: str) -> str:
        """Map a newmean-pii label name to a Swapback entity type."""
        key = str(label).upper()
        return self.label_map.get(key, key)

    _CACHE_MAX_CHARS = 8_000_000  # total input chars the scan cache may represent

    def find(self, text: str) -> list[tuple[int, int, str, str]]:
        """Detect PII in ``text`` and return ``[(start, end, TYPE, value)]``.

        With cache_entries > 0, an input of cache_min_chars or more that was scanned before returns
        the same spans without a model pass (a detector's settings are fixed, so the same text
        always gives the same spans). Only offsets and types are kept (values are re-sliced from the caller's text);
        no text or matched value is ever stored. Optionally persisted to disk, see attach_cache_file.
        """
        if not text:
            return []
        if not self.cache_entries or len(text) < self.cache_min_chars:
            return self._find_uncached(text)
        if self.cache_chunk_chars and len(text) >= 2 * self.cache_chunk_chars:
            return self._find_chunked(text)
        return self._find_keyed(text)

    @staticmethod
    def _split_lines(text: str, target: int) -> list[tuple[int, str]]:
        """Split ``text`` at line breaks into chunks of about ``target`` chars.

        Cut points depend on the line content (a hash of the line), not on the running offset, so changing a few
        lines moves only the chunks next to them and the rest keep their cache keys."""
        out: list[tuple[int, str]] = []
        start = pos = 0
        n = len(text)
        while pos < n:
            nl = text.find("\n", pos)
            end = n if nl < 0 else nl + 1
            line = text[pos:end]
            size = end - start
            cut = end >= n
            if not cut and size >= target // 2:
                h = hashlib.blake2b(line.encode("utf-8", "surrogatepass"), digest_size=2).digest()
                cut = h[0] % 4 == 0 or size >= 2 * target
            if cut:
                out.append((start, text[start:end]))
                start = end
            pos = end
        if start < n:
            out.append((start, text[start:]))
        return out

    def _find_chunked(self, text: str) -> list[tuple[int, int, str, str]]:
        """Scan only the chunks not seen before; a prompt that changes a few lines rescans a few chunks.

        Chunks end at line breaks, so a span that crosses a line break is not detected here; that and the loss of
        cross-chunk context are why this is opt-in (cache_chunk_chars) and covered by a recall test."""
        out: list[tuple[int, int, str, str]] = []
        for off, chunk in self._split_lines(text, self.cache_chunk_chars):
            for a, b, ty, _v in self._find_keyed(chunk):
                out.append((a + off, b + off, ty, text[a + off:b + off]))
        return out

    def _find_keyed(self, text: str) -> list[tuple[int, int, str, str]]:
        key = hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=16).digest()
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit is not None and all(b <= len(text) for _a, b, _t in hit[0]):
                self._cache.move_to_end(key)
                # rebuild the values from this call's own text: nothing PII-bearing is kept
                return [(a, b, t, text[a:b]) for a, b, t in hit[0]]
        out = self._find_uncached(text)
        stored = False
        with self._cache_lock:
            if key not in self._cache:
                self._cache[key] = (tuple((a, b, t) for a, b, t, _v in out), len(text))
                self._cache_chars += len(text)
                stored = True
            while self._cache and (len(self._cache) > self.cache_entries or self._cache_chars > self._CACHE_MAX_CHARS):
                _k, (_v, n) = self._cache.popitem(last=False)
                self._cache_chars -= n
        if stored:  # a duplicate concurrent scan stores nothing, so it rewrites nothing
            self._save_cache_file()
        return out

    # disk persistence of the scan cache (offsets and types only; never text or values) ----------
    _CACHE_FILE_VERSION = 1

    def _cache_fingerprint(self) -> str:
        try:
            ver = getattr(_import_newmean(), "__version__", "?")
        except ImportError:
            ver = "injected"
        cfg = [self._CACHE_FILE_VERSION, str(ver), self.size, self.variant, self.sensitivity, self.labels,
               self.regex, self.keep_emoji, self.whole_words, self.strict_short_names,
               self.allow, self.block, self.lists_id, sorted(self.label_map.items()),
               self._redactor is not None and not self._owns_redactor]
        return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()

    def attach_cache_file(self, path: str) -> None:
        """Keep the scan cache in ``path`` across restarts (needs cache_entries > 0 and cache_persist).

        The file holds a hash of each cached text plus (start, end, type) spans: no text and no
        matched values. It is tied to the detector settings and newmean-pii version, so any change
        discards it. An unreadable file, or one with a bad header, is ignored whole; a single invalid or
        oversized (over 1,000,000 chars) entry is skipped and the rest is kept. Mode 0600.

        Privacy and threat model: the file reveals PII types, positions and lengths, plus an unsalted
        hash of each cached text (someone who can guess a text can confirm it was scanned). It sits in the
        state dir next to the vault, with the same 0600 protection. The settings fingerprint guards against
        accidents, not attackers: it is not a MAC. Anyone who can write the state dir could craft entries
        that make a hit mask the wrong spans, but that access already allows editing the vault itself.
        Call this once, before any find(); a later call replaces the in-memory cache with the file's.
        """
        if not (self.cache_entries and self.cache_persist) or not path:
            return
        self._cache_path = path
        self._clean_stale_tmp(path)
        self._load_cache_file()

    @staticmethod
    def _clean_stale_tmp(path: str) -> None:
        """Remove ``<path>.tmp.<pid>`` leftovers from a crash between write and rename."""
        import glob
        for stale in glob.glob(glob.escape(path) + ".tmp.*"):
            try:
                os.unlink(stale)
            except OSError:
                pass

    def _load_cache_file(self) -> None:
        try:
            with open(self._cache_path, encoding="utf-8") as fh:
                d = json.load(fh)
            if (not isinstance(d, dict) or d.get("v") != self._CACHE_FILE_VERSION
                    or d.get("fp") != self._cache_fingerprint() or not isinstance(d.get("entries"), list)):
                return
            loaded: "OrderedDict[bytes, tuple]" = OrderedDict()
            chars = 0
            for ent in d["entries"][-self.cache_entries:]:
                try:
                    hx, n, spans = ent
                    if (type(hx) is not str or len(hx) != 32 or type(n) is not int or not 1 <= n <= 1_000_000
                            or not isinstance(spans, list)):
                        continue
                    clean = []
                    for a, b, t in spans:
                        if (type(a) is not int or type(b) is not int or type(t) is not str
                                or not 0 <= a < b <= n or not 0 < len(t) <= 32):
                            raise ValueError("bad span")
                        clean.append((a, b, t))
                    key = bytes.fromhex(hx)
                except (ValueError, TypeError):
                    continue  # skip this entry only
                if key in loaded:
                    chars -= loaded.pop(key)[1]
                loaded[key] = (tuple(clean), n)
                chars += n
            if chars > self._CACHE_MAX_CHARS:
                return
        except (OSError, ValueError, TypeError):
            return
        with self._cache_lock:
            self._cache = loaded
            self._cache_chars = chars

    def _save_cache_file(self) -> None:
        path = self._cache_path
        if not path:
            return
        try:
            with self._cache_io_lock:
                # snapshot inside the io lock: writes then land in snapshot order, so the last write is the newest
                with self._cache_lock:
                    ents = [[k.hex(), n, [list(sp) for sp in spans]] for k, (spans, n) in self._cache.items()
                            if n <= 1_000_000]  # the loader skips longer ones, so do not write them
                tmp = "%s.tmp.%d" % (path, os.getpid())
                try:
                    os.unlink(tmp)  # never reuse a leftover file (it would keep its old mode)
                except FileNotFoundError:
                    pass
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        json.dump({"v": self._CACHE_FILE_VERSION, "fp": self._cache_fingerprint(), "entries": ents}, fh)
                    os.replace(tmp, path)
                except BaseException:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
                    raise
        except OSError:
            pass  # the cache is an optimization; a failed save changes nothing else

    def _find_uncached(self, text: str) -> list[tuple[int, int, str, str]]:
        if not text:
            return []
        if self._pool is not None:
            with self._pool.borrow() as detector:
                return detector.find(text)
        from .core import _tick
        _tick()
        redactor = self.load()
        if self.parallel_workers > 1 and len(text) >= self.parallel_min_chars:
            _tick()
            spans = self._detect_parallel(redactor, text)
        else:
            with self._lock:
                _tick()
                spans = redactor.detect(text)
        out: list[tuple[int, int, str, str]] = []
        n = len(text)
        wanted = None if self.labels is None else set(self.labels)
        for sp in spans:
            s = int(sp.start)
            e = int(sp.end)
            lbl = str(sp.label).upper()
            if wanted is not None and lbl not in wanted:
                continue
            if s < 0 or e <= s or e > n:
                continue
            s, e = _trim_span(text, s, e, lbl)
            if e <= s:
                continue
            out.append((s, e, self.map_label(lbl), text[s:e]))
        return out

    _PARALLEL_OVERLAP = 2048  # context chars read past each chunk edge
    _PARALLEL_MAX_REPAIRS = 32

    def _parallel_chunks(self, n: int) -> list[tuple[int, int, int, int]]:
        """Split ``n`` chars into (read_start, read_end, emit_start, emit_end) chunks.

        Emit ranges partition [0, n); each read range extends _PARALLEL_OVERLAP chars past its
        emit range. Returns [] when fewer than two chunks of parallel_min_chars fit (run serial).
        """
        nchunks = min(self.parallel_workers, n // max(1, self.parallel_min_chars))
        if nchunks < 2:
            return []
        base = n // nchunks
        bounds = [0] + [i * base for i in range(1, nchunks)] + [n]
        out = []
        for k in range(nchunks):
            es, ee = bounds[k], bounds[k + 1]
            out.append((max(0, es - self._PARALLEL_OVERLAP), min(n, ee + self._PARALLEL_OVERLAP), es, ee))
        return out

    def _get_executor(self) -> ThreadPoolExecutor:
        ex = self._executor
        if ex is None:
            with self._exec_lock:
                ex = self._executor
                if ex is None:
                    ex = self._executor = ThreadPoolExecutor(
                        max_workers=self.parallel_workers, thread_name_prefix="swapback-newmean")
        return ex

    def _detect_parallel(self, redactor: Any, text: str) -> list[Any]:
        """detect() over chunks of ``text`` on parallel threads; merged span list.

        Thread safety: newmean-pii documents that a redactor can be shared between threads (model
        immutable, GIL released while it runs; newmean_pii 1.6.1 _redactor.py and README), so the
        chunks share one instance and the per-instance lock is not held across them.

        A chunk keeps a span when the span's midpoint lies in its emit range. A span that touches
        the edge of the window a chunk read (not the edge of the whole text) may have been cut by
        that edge, so it is re-read in a window grown around it until it is whole. More than
        _PARALLEL_MAX_REPAIRS such spans falls back to one serial pass, the exact old result.
        """
        n = len(text)
        chunks = self._parallel_chunks(n)
        if not chunks:
            with self._lock:
                return list(redactor.detect(text))

        def one(chunk: tuple[int, int, int, int]) -> tuple[list[Any], list[tuple[int, int]]]:
            rs, re_, es, ee = chunk
            wlen = re_ - rs
            keep: list[Any] = []
            clipped: list[tuple[int, int]] = []
            for sp in redactor.detect(text[rs:re_]):
                a, b = int(sp.start), int(sp.end)
                if (rs > 0 and a == 0) or (re_ < n and b == wlen):
                    clipped.append((rs + a, rs + b))
                    continue
                if es <= rs + (a + b) // 2 < ee:
                    keep.append(SimpleNamespace(start=rs + a, end=rs + b, label=sp.label))
            return keep, clipped

        ex = self._get_executor()
        parts = list(ex.map(one, chunks))
        spans = [sp for keep, _ in parts for sp in keep]
        todo = sorted({c for _, cl in parts for c in cl})
        if len(todo) > self._PARALLEL_MAX_REPAIRS:
            with self._lock:
                return list(redactor.detect(text))
        seen: set[tuple[int, int, str]] = {(sp.start, sp.end, str(sp.label)) for sp in spans}
        for cs, ce in todo:
            span_len = max(ce - cs, 1)
            reach = max(self._PARALLEL_OVERLAP, span_len)
            while True:
                ws = max(0, cs - self._PARALLEL_OVERLAP)
                we = min(n, ce + reach)
                found = redactor.detect(text[ws:we])
                wl = we - ws
                hit = [sp for sp in found
                       if ws + int(sp.end) > cs and ws + int(sp.start) < ce
                       and not ((we < n and int(sp.end) == wl) or (ws > 0 and int(sp.start) == 0))]
                grown = [sp for sp in found
                         if ws + int(sp.end) > cs and ws + int(sp.start) < ce
                         and we < n and int(sp.end) == wl]
                if not grown or we >= n:
                    for sp in (hit or [x for x in found if ws + int(x.end) > cs and ws + int(x.start) < ce]):
                        key = (ws + int(sp.start), ws + int(sp.end), str(sp.label))
                        if key not in seen:
                            seen.add(key)
                            spans.append(SimpleNamespace(start=key[0], end=key[1], label=sp.label))
                    break
                reach *= 2
        spans.sort(key=lambda x: (x.start, x.end))
        return spans

    def __call__(self, text: str) -> list[tuple[int, int, str, str]]:
        return self.find(text)

    def info(self) -> dict[str, Any]:
        """Return model metadata from the underlying redactor (loads if not loaded)."""
        if self._pool is not None:
            with self._pool.borrow() as detector:
                return detector.info()
        redactor = self.load()
        fn = getattr(redactor, "info", None)
        return dict(fn()) if callable(fn) else {"size": self.size}

    def summary(self) -> dict[str, Any]:
        """Safe, value-free config summary for check-config and /scrubber/health."""
        if self._pool is not None:
            summaries = self._pool.summaries()
            result = dict(summaries[0])
            result.update(pool_size=self.pool_size, loaded=all(x["loaded"] for x in summaries),
                          loaded_instances=sum(x["loaded"] for x in summaries))
            return result
        return {
            "enabled": True,
            "size": self.size,
            "loaded": self._redactor is not None,
            "sensitivity": self.sensitivity,
            "labels": list(self.labels) if self.labels is not None else "all",
        }

    def close(self) -> None:
        with self._cache_lock:
            self._cache.clear()
            self._cache_chars = 0
        ex, self._executor = self._executor, None
        if ex is not None:
            ex.shutdown(wait=True)
        if self._pool is not None:
            self._pool.close()
            return
        with self._lock:
            red = self._redactor
            if red is not None and self._owns_redactor:
                close_fn = getattr(red, "close", None)
                if callable(close_fn):
                    close_fn()
                self._redactor = None

    def __enter__(self) -> "NewmeanDetector":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class _InstancePool:
    """Bounded model instances. Close waits for users; no request text is stored."""
    def __init__(self, detectors):
        self.detectors = tuple(detectors)
        self.available = list(detectors)
        self.condition = threading.Condition()
        self.closing = False

    @contextmanager
    def borrow(self):
        from .core import _TL, _tick, ScrubError
        with self.condition:
            while True:
                _tick()
                deadline = getattr(_TL, "deadline", None)
                remaining = None if deadline is None else deadline[0] - time.monotonic()
                if remaining is not None and remaining <= 0:
                    raise ScrubError("request took longer than %g s to check (scrub_timeout_s); nothing was forwarded" % deadline[1])
                if not self.closing and self.available:
                    detector = self.available.pop(0)
                    break
                self.condition.wait(timeout=remaining)
        try:
            _tick()
            yield detector
        finally:
            with self.condition:
                self.available.append(detector)
                self.condition.notify_all()

    def summaries(self):
        with self.condition:
            return [d.summary() for d in self.detectors]

    def close(self):
        with self.condition:
            while self.closing:
                self.condition.wait()
            self.closing = True
            try:
                while len(self.available) != len(self.detectors):
                    self.condition.wait()
                for detector in self.detectors:
                    detector.close()
            finally:
                self.closing = False
                self.condition.notify_all()
