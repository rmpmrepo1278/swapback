# Other coding agents: settings that worked

These tools were each given one short prompt through the proxy, with fake data only (no file edits, no multi-tool
runs). Against a mock upstream, no request carried a listed value, and a live free-model call returned the real
values. OpenCode and Claude Code have fuller checks: use `swapback setup opencode` and `swapback setup claude-code`.

Start the proxy first (`swapback-proxy`, default `http://127.0.0.1:8787`). Replace `YOUR_KEY` with your provider key
and `MODEL` with a model your provider serves. Run each tool from a folder with no personal context files, because
the agents read `AGENTS.md`, `GEMINI.md` or `QWEN.md` from the working folder and its parents and send them as
prompt text.

## Pi (0.73.1)

`~/.pi/agent/models.json`:

```json
{"providers":{"swapback":{"baseUrl":"http://127.0.0.1:8787/v1","api":"openai-completions","apiKey":"YOUR_KEY",
 "models":[{"id":"MODEL","name":"MODEL via swapback","reasoning":false,"input":["text"],
 "cost":{"input":0,"output":0,"cacheRead":0,"cacheWrite":0},"contextWindow":131072,"maxTokens":8192}]}}}
```

Run: `pi -p --provider swapback --model MODEL "your prompt"`

## Crush (0.105.0)

`~/.config/crush/crush.json`:

```json
{"providers":{"swapback":{"type":"openai-compat","base_url":"http://127.0.0.1:8787/v1","api_key":"YOUR_KEY",
 "models":[{"id":"MODEL","name":"MODEL","context_window":131072,"default_max_tokens":4096}]}}}
```

Run: `crush run -m swapback/MODEL "your prompt" < /dev/null` (close stdin in scripts; Crush reads it).

## Aider (0.86.2)

Aider needs Python below 3.13. If your system Python is newer: `uv tool install --python 3.12 aider-chat`.

```sh
export OPENAI_API_BASE=http://127.0.0.1:8787/v1 OPENAI_API_KEY=YOUR_KEY
aider --model openai/MODEL --no-analytics
```

## Goose (1.62.0)

```sh
export GOOSE_PROVIDER=openai GOOSE_MODEL=MODEL OPENAI_API_KEY=YOUR_KEY
export OPENAI_HOST=http://127.0.0.1:8787 OPENAI_BASE_PATH=v1/chat/completions
goose run --no-session -t "your prompt"
```

## CodeWhale (0.10.4, formerly DeepSeek-TUI)

`config.toml` (pass with `--config`):

```toml
provider = "openai"
default_text_model = "MODEL"

[providers.openai]
api_key = "YOUR_KEY"
base_url = "http://127.0.0.1:8787/v1"
model = "MODEL"
```

Run: `codewhale --config config.toml exec "your prompt"`. It sends usage telemetry outside the proxy (counts, no
content, per its notice). Turn it off with `codewhale config set telemetry false`. It also checks GitHub for newer
releases in the background at startup; its docs describe `[update] check_for_updates = false` to stop that (not
tested here).

## Qwen Code (0.29.6): read the warning

```sh
export OPENAI_BASE_URL=http://127.0.0.1:8787/v1 OPENAI_API_KEY=YOUR_KEY OPENAI_MODEL=MODEL
qwen --auth-type openai -p "your prompt"
```

In 0.29.6, Qwen Code rewrites `name@domain` in a prompt to `name @domain` before it sends the request (observed).
The email is then no longer recognised as an email, so the proxy cannot mask it as one. A listed name part is still
swapped, but the domain can go upstream. Avoid email addresses with `@` in Qwen prompts. Qwen also
loads `QWEN.md` and memory files from the working folder and its parents; use `--safe-mode` and an empty folder to
keep personal files out of the prompt.
