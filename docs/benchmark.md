# Benchmark

Reproduce it yourself — made-up data, no network, no API key:

```bash
python evals/benchmark.py          # table
python evals/benchmark.py --json   # machine-readable
swapback selftest                  # the leak test: 7 request paths
```

The benchmark scrubs agent-like text with planted listed values (including
case and separator variants) at three sizes, restores it, and checks that
nothing planted leaked and the round trip is byte-exact. A naive
`str.replace` baseline is timed for context; it is **not** equivalent
protection — it leaks the case/separator variants, which the benchmark
demonstrates.

Measured 2026-12-13, Python 3.12, AMD EPYC 9D25 (shared CI-class core),
default config (pattern detectors on, optional NER off):

| size | scrub median | scrub p95 | restore median | naive replace | leaks | round trip |
|---|---|---|---|---|---|---|
| 1024 B | 1.376 ms | 1.551 ms | 0.184 ms | 0.004 ms | none | exact |
| 10240 B | 12.104 ms | 12.578 ms | 1.865 ms | 0.015 ms | none | exact |
| 102400 B | 117.542 ms | 126.802 ms | 18.797 ms | 0.424 ms | none | exact |

Reading it honestly:

- Scrubbing costs roughly **1.2 ms per KB** with the default detectors.
  A typical 20 KB agent request adds about 25 ms before the provider call;
  a 100 KB request about 120 ms. Provider latency is usually seconds, so
  this is rarely the bottleneck — but it is not free, and the naive
  baseline shows what the variant matching, pattern detectors and egress
  re-check cost.
- Restore is about 6x cheaper than scrub.
- The optional local NER (`swapback[newmean]`) is much slower on large
  inputs; see the [Hermes page](agents/hermes.md) for measured numbers
  and why the maintainer runs with it off.
- Detection quality (what is caught, what is missed) is scored separately
  by the holdout eval: `python evals/run_holdout.py`, summarized in
  [testing.md](testing.md). Latency without the leak numbers would be
  marketing; run both.

## Capability comparison (not a speed race)

No competitor latency numbers are quoted here: we have not run Presidio or
LLM Guard on this machine, and vendor numbers on other hardware would not
be comparable. Capability shape, from their public docs (Dec 2026):

| | swapback | Microsoft Presidio | LLM Guard |
|---|---|---|---|
| Primary shape | local LLM proxy + CLI | detection/anonymization SDK | LLM app scanners library |
| Listed-value swap + restore | yes, core design | anonymize operators, restore is your code | Anonymize/Deanonymize scanners |
| Fail-closed egress re-check | yes | no (library, no egress) | no |
| Tool-call placeholder policy | yes | no | no |
| Detection breadth | list + patterns + optional local NER | broad recognizers, images, structured data | many scanners beyond PII |
| File scrubbing | `swapback scrub-text` (plain text) | SDK on text/images | scanner API |

Pick Presidio for broad detection inside your own pipeline. Pick swapback
when named values must never reach a model API and replies must restore.
