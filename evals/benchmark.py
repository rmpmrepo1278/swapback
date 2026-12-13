"""Reproducible swapback benchmark: scrub/restore latency + leak check.

Made-up data only, no network, no API key:

    python evals/benchmark.py            # human-readable table
    python evals/benchmark.py --json     # machine-readable

What it measures:
- scrub_text / restore_text latency (median + p95) at 1 KB / 10 KB / 100 KB
  of agent-like text with planted listed values;
- leak check: planted values must not appear in scrubbed output, and the
  round trip must be byte-exact;
- a naive baseline (plain str.replace per listed value, no variants, no
  patterns, no egress re-check) for latency context. The baseline is NOT
  equivalent protection: it misses case/separator variants and unlisted
  patterns, which the leak check demonstrates.
"""
import json
import statistics
import sys
import time

sys.path.insert(0, ".")
from swapback import core as s  # noqa: E402

KNOWN = [("Jane Q Doe", "PERSON"), ("jdoe@corp.example", "EMAIL"),
         ("Ozzie Pellam", "PERSON"), ("+1 425-555-0182", "PHONE")]
PARA = ("Meeting notes: Jane Q Doe (jdoe@corp.example) asked Ozzie Pellam to call "
        "+1 425-555-0182 about the launch. JANE Q DOE confirmed by email; "
        "jane.q.doe also appears in the thread. Ordinary prose follows here "
        "with no personal data at all, just filler words to reach the size. ")


def make_text(size):
    reps = max(1, size // len(PARA) + 1)
    return (PARA * reps)[:size]


def bench(fn, text, runs):
    times = []
    out = None
    for i in range(runs):
        t = text + " run-%d" % i          # unique tail: no result caching across runs
        t0 = time.perf_counter()
        out = fn(t)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return out, statistics.median(times), times[int(len(times) * 0.95) - 1]


def main(as_json=False):
    cfg = dict(s.DEFAULTS, mode="on", state_dir="", system_note="")
    scr = s.Scrubber(cfg, known=KNOWN, vault_path=":memory:")
    rows = []
    for size, runs in ((1024, 200), (10240, 100), (102400, 20)):
        text = make_text(size)
        f0 = s.Forms()
        exact = scr.restore_text(scr.scrub_text(text, forms=f0), forms=f0) == text
        forms = s.Forms()
        scrubbed, med, p95 = bench(lambda t: scr.scrub_text(t, forms=forms), text, runs)
        _, rmed, rp95 = bench(lambda t: scr.restore_text(t, forms=forms), scrubbed, runs)
        _, bmed, _ = bench(lambda t: _naive(t), text, runs)
        leaked = [v for v, _ in KNOWN if v in scrubbed]
        variant_leaked = "JANE Q DOE" in scrubbed or "jane.q.doe" in scrubbed
        naive = _naive(text)
        rows.append({
            "bytes": len(text), "runs": runs,
            "scrub_ms_median": round(med, 3), "scrub_ms_p95": round(p95, 3),
            "restore_ms_median": round(rmed, 3), "restore_ms_p95": round(rp95, 3),
            "naive_replace_ms_median": round(bmed, 3),
            "leaked_listed": leaked, "variant_leaked": variant_leaked,
            "round_trip_exact": exact,
            "naive_variant_leaked": "JANE Q DOE" in naive or "jane.q.doe" in naive,
        })
    if as_json:
        print(json.dumps({"benchmark": rows}, indent=2))
    else:
        print("| size | scrub median | scrub p95 | restore median | naive replace | leaks | round trip |")
        print("|---|---|---|---|---|---|---|")
        for r in rows:
            print("| %d B | %.3f ms | %.3f ms | %.3f ms | %.3f ms | %s | %s |" % (
                r["bytes"], r["scrub_ms_median"], r["scrub_ms_p95"], r["restore_ms_median"],
                r["naive_replace_ms_median"],
                "none" if not r["leaked_listed"] and not r["variant_leaked"] else "LEAK",
                "exact" if r["round_trip_exact"] else "MISMATCH"))
        print("\nNaive str.replace baseline leaks case/separator variants: %s "
              "(it is a latency reference, not equivalent protection)."
              % all(r["naive_variant_leaked"] for r in rows))
    ok = all(not r["leaked_listed"] and not r["variant_leaked"] and r["round_trip_exact"] for r in rows)
    return 0 if ok else 1


def _naive(text):
    for i, (v, t) in enumerate(KNOWN):
        text = text.replace(v, "«%s_%d»" % (t, i + 1))
    return text


if __name__ == "__main__":
    sys.exit(main(as_json="--json" in sys.argv))
