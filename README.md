<p align="center">
  <img src="https://raw.githubusercontent.com/rmpmrepo1278/swapback/main/docs/assets/logo.svg" alt="" width="72">
</p>
<h1 align="center">swapback</h1>

<p align="center"><b>List-first PII protection for AI agents.</b> Write down the names, emails, phones and IDs that must never reach a model provider; swapback swaps them for placeholders and restores them in the reply. Add a local name detector only if you want it to catch names you never listed. It fails closed, and keeps placeholders in tool calls that could send data out.</p>

<p align="center">
  <a href="https://pypi.org/project/swapback/"><img src="https://img.shields.io/pypi/v/swapback.svg" alt="PyPI version"></a>
  <a href="https://github.com/rmpmrepo1278/swapback/actions/workflows/tests.yml"><img src="https://github.com/rmpmrepo1278/swapback/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/rmpmrepo1278/swapback/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://pypi.org/project/swapback/"><img src="https://img.shields.io/pypi/pyversions/swapback.svg" alt="Python versions"></a>
  <a href="https://pepy.tech/projects/swapback"><img src="https://static.pepy.tech/badge/swapback" alt="Downloads"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/rmpmrepo1278/swapback/main/docs/assets/demo-fake-data.gif" alt="Animated walkthrough, about 40 seconds, made-up data. A request goes out with placeholders and comes back restored. A web_fetch tool call keeps its placeholder, so the email address cannot leave in a URL. An allowed send_email call gets the real address." width="760"><br>
  <sub>About 40 seconds, made-up data: the model sees placeholders, a <code>web_fetch</code> call keeps its placeholder, an allowed <code>send_email</code> gets the real value. Same output as <code>swapback demo</code>.</sub>
</p>

> **Use it when** the sensitive data is a list you can write down (family, clients, contacts, IDs) and you run agents
> that call tools.
> **Skip it when** you need unlisted-name detection on by default, image or PDF scrubbing, or a desktop app.

## Quickstart

```bash
pipx install swapback   # needs Python 3.11+; or `pip install swapback` in a venv
swapback demo
swapback init && swapback-proxy
```

Python 3.11 or newer. `swapback demo` runs a fake model with made-up data: no key, no network. The proxy listens on
`127.0.0.1:8787`; point your client at it and change nothing else:

```python
from openai import OpenAI
client = OpenAI(
    base_url="http://127.0.0.1:8787/v1")
```

### Set it up for a real provider

`swapback init` writes `swapback.yaml` and `known.yaml`. Put the names, emails, phones and IDs that must never reach a
provider in `known.yaml` (or build it from a contacts export with `swapback known init --vcf contacts.vcf`), set
`upstream:` in `swapback.yaml`, run `swapback check-config`, then start `swapback-proxy`. The full steps, including
OpenRouter and Anthropic base URLs, are in the [guide](https://github.com/rmpmrepo1278/swapback/blob/main/docs/guide.md#set-it-up-for-a-real-provider).

Prefer Docker? `docker compose up -d` with the included
[docker-compose.yml](https://github.com/rmpmrepo1278/swapback/blob/main/docker-compose.yml)
(image on GHCR, config and vault mounted, published on loopback only).
See [docs/docker.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/docker.md).

## Works with

- **[OpenClaw](https://github.com/openclaw/openclaw)**: tested end to end (2026.10.7) with one provider block; its
  `exec`, `web_fetch`, `web_search`, `browser` and `message` tools keep placeholders by default.
  [Config](https://github.com/rmpmrepo1278/swapback/blob/main/docs/guide.md#use-with-agents), [OpenClaw page](https://github.com/rmpmrepo1278/swapback/blob/main/docs/agents/openclaw.md).
- **[OpenCode](https://opencode.ai)**: verified end to end (1.19.6): a live run through the proxy against the
  built-in mock upstream (of 779 upstream requests, none contained a listed value; replies restored byte-exact,
  streamed) and one live free-tier model call. `swapback setup opencode` writes the provider block.
- **[Claude Code](https://code.claude.com)**: verified end to end (2.1.337) through the proxy against live
  free-tier models in Anthropic Messages mode, values restored byte-exact. `swapback setup claude-code`
  writes the `.claude/settings.json` env block. [Claude Code page](https://github.com/rmpmrepo1278/swapback/blob/main/docs/agents/claude-code.md).
- **Basic check** (Pi 0.73.1, Crush 0.105.0, Aider 0.86.2, Goose 1.62.0, CodeWhale 0.10.4): one short prompt each
  through the proxy, fake data only, no file-edit or multi-tool runs. Against a mock upstream no request contained
  a listed value and placeholders came back restored; a live free-model call returned the real values. This is a
  weaker check than OpenCode and Claude Code above. Per-tool settings (no keys) in
  [docs/harnesses.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/harnesses.md).
  CodeWhale (formerly DeepSeek-TUI) sends its own usage telemetry outside the proxy (turn it off with
  `codewhale config set telemetry false`) and checks GitHub for newer releases in the background at startup (its
  docs describe `[update] check_for_updates = false` to stop that; not tested here).
- **Qwen Code 0.29.6**: same basic check, with a warning. In 0.29.6 it rewrites `name@domain` in a prompt to
  `name @domain` before sending (observed). The email is then no longer recognised as an email, so the proxy cannot
  mask it as one. A listed name part is still swapped, but the domain can go upstream. Avoid `@` addresses in Qwen
  prompts.
- **[Hermes Agent](https://github.com/NousResearch/hermes-agent)**: runs in front of the maintainer's own Hermes agent
  every day, on real email and calendar traffic. `swapback setup hermes` writes the `model.provider: custom`
  config. [Hermes page](https://github.com/rmpmrepo1278/swapback/blob/main/docs/agents/hermes.md).
- **Codex CLI / Cursor** (config-only): `swapback setup codex` writes the `[model_providers.swapback]`
  block; `swapback scrub-text notes.txt --out notes.scrubbed.txt  # plain-text file scrub, fail-closed
swapback setup cursor` writes the exact GUI steps (Cursor's base-URL override has no documented
  config file, and covers Chat/Agent, not Tab). Neither has been run end to end here yet — setup output
  says so; verify with `swapback canary` and one real prompt.
- **Any OpenAI-compatible client**: OpenAI Chat Completions and Responses (the official SDKs, OpenRouter, LiteLLM
  clients). Set the base URL, change nothing else.
- **Anthropic Messages**: the Anthropic SDK, plain and streamed, including `tool_use`.
- **LangChain 1.0+**: thin reversible `SwapbackMiddleware` (`pip install 'swapback[langchain]'`) that swaps PII on the wire and restores replies and allowed tool calls. [Guide](https://github.com/rmpmrepo1278/swapback/blob/main/docs/langchain.md).
- Tool-policy recipes for Claude Code and Codex CLI: [framework recipes](https://github.com/rmpmrepo1278/swapback/blob/main/docs/guide.md#framework-recipes).
- **MCP server**: `swapback mcp` exposes `swap_text` / `restore_text` / `swap_stats` over stdio for MCP
  clients, same config and vault as the proxy. [docs/mcp.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/mcp.md).

## How it works

```mermaid
flowchart LR
    A["Your app or agent"] -- "Email Jane Q Doe" --> S["swapback (127.0.0.1:8787)"]
    S -- "Email «PERSON_1»" --> P["LLM provider"]
    P -- "Hi «PERSON_1» ..." --> S
    S -- "Hi Jane Q Doe ..." --> A
```

1. **Swap.** Values from your own list are matched in their common spellings (case, separators, escapes, nested JSON);
   detectors catch phones, emails, cards, IBANs and API keys you did not list. Each becomes a typed placeholder.
2. **Check.** An egress re-check scans the outgoing request again. If anything listed is still there, or the scrub
   fails, the request is blocked (`503`). It fails closed.
3. **Restore.** Placeholders in the reply are put back byte-exact, in plain and streamed replies and in tool-call
   arguments. Network, shell and send-style tool calls keep the placeholder unless you allow the tool, so a
   prompt-injected `web_fetch` cannot carry your email out.

No model to download by default: exact matching plus patterns, about 7,900 lines of Python, 3 core
dependencies. Need to catch unlisted names or multilingual PII? Opt in to the optional local NER backend
(`pip install 'swapback[newmean]'`, 2.6–15.5 MB, 54 languages, powered by [newmean.ai](https://newmean.ai)
`newmean-pii`, Apache-2.0). Re-run the leak test yourself with `swapback selftest` (made-up data, 7 request paths,
about 12 s).

## Documentation

| Topic | Where |
|---|---|
| Why swapback, setup, agents, tool calls, configuration, hooks | [docs/guide.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/guide.md) |
| What it does not catch, and security notes | [docs/limits.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/limits.md) |
| Leak test, performance, detection score | [docs/testing.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/testing.md) |
| LangChain 1.0+ reversible PII middleware & proxy setup | [docs/langchain.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/langchain.md) |
| Docker / GHCR image | [docs/docker.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/docker.md) |
| MCP server (swap/restore tools) | [docs/mcp.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/mcp.md) |
| Benchmark: latency, leak check, reproducible script | [docs/benchmark.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/benchmark.md) |
| Recipes: email, calendar, coding agents | [docs/recipes/](https://github.com/rmpmrepo1278/swapback/tree/main/docs/recipes) |
| Comparison with PasteGuard, Maskit, Veil, piighost and Kiji, plus Presidio, LLM Guard, Skyflow and Nightfall | [docs/comparison.md](https://github.com/rmpmrepo1278/swapback/blob/main/docs/comparison.md) |
| Changes per release | [CHANGELOG.md](https://github.com/rmpmrepo1278/swapback/blob/main/CHANGELOG.md) |
| Reporting a vulnerability | [SECURITY.md](https://github.com/rmpmrepo1278/swapback/blob/main/SECURITY.md) |

Project facts: Python 3.11+, about 7,900 lines (384 KB), 3 core dependencies (PyYAML, phonenumbers, pyahocorasick), stdlib
HTTP server, MIT.

## Development

```bash
pip install -e ".[test]"
pytest -q                      # the full suite, including the holdout score as a regression floor
python evals/run_holdout.py    # the detection score table in docs/testing.md (--misses lists the cases not caught)
python examples/smoke.py       # end-to-end: mock upstream + proxy, plain and streamed
```

The vendored rule sets live
in `swapback/vendor` (see `THIRD_PARTY_NOTICES.md`); `tools/build_vendor.py` regenerates the Presidio patterns.

See [CONTRIBUTING.md](https://github.com/rmpmrepo1278/swapback/blob/main/CONTRIBUTING.md) and the [changelog](https://github.com/rmpmrepo1278/swapback/blob/main/CHANGELOG.md).

## Roadmap

- ~~Restore Anthropic Messages streams.~~ Done in 0.1.1.
- ~~Catch separator and case variants of listed values (NBSP, `.`, `_`, `-`, `%20`, all caps) under one placeholder.~~
  Done in 0.1.1.
- ~~Restore OpenAI Responses API streams.~~ Done in 0.3.0.
- ~~Keep placeholders in tool calls that could send data out.~~ Done in 0.3.0.
- ~~Build the known-values file from a contacts export.~~ Done in 0.3.0 (`swapback known init`).
- ~~Optional, pluggable NER for names you never listed, off by default.~~ Optional `swapback[newmean]` backend (powered by [newmean.ai](https://newmean.ai) `newmean-pii`, Apache-2.0).
- More national ID and address patterns, with tests from synthetic data.
- ~~Release on PyPI.~~ Done: `pip install swapback`.
- ~~Hooks for spend caps, local fallback and usage accounting.~~ Done in 0.4.0.
- ~~A public, re-runnable leak test.~~ Done in 0.4.2 (`swapback selftest`).

Ideas and pull requests are welcome; open an issue first for anything large.

## License

MIT, see [LICENSE](https://github.com/rmpmrepo1278/swapback/blob/main/LICENSE). Bundled rule data: gitleaks (MIT) and Microsoft Presidio (MIT), see
[THIRD_PARTY_NOTICES.md](https://github.com/rmpmrepo1278/swapback/blob/main/THIRD_PARTY_NOTICES.md).
