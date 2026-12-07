# swapback with OpenClaw

What was tested: [OpenClaw](https://github.com/openclaw/openclaw) 2026.10.7, a fresh clone, the swapback quickstart and one
provider block. That gave a scrubbed chat in a few minutes. Replies, streamed replies and tool calls came back with the
real values.

## Set up

1. `pip install swapback`, then `swapback init`. Put the values that must never reach a provider in `known.yaml`.
2. Set `upstream:` in `swapback.yaml` to your provider, run `swapback check-config`, start `swapback-proxy`.
3. Add one provider block to `openclaw.json` that points at the proxy:

```json5
{
  models: { providers: { scrub: {
    baseUrl: "http://127.0.0.1:8787/v1",   // swapback
    apiKey: "${PROVIDER_API_KEY}",         // your provider key; the proxy forwards it unchanged
    api: "openai-completions",
    models: [{ id: "your-model", name: "your-model via swapback", reasoning: false, input: ["text"],
               cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 128000, maxTokens: 4096 }],
  } } },
  agents: { defaults: { model: { primary: "scrub/your-model" } } },
}
```

## Tool calls

`exec`, `web_fetch`, `web_search`, `browser` and `message` keep placeholders by default, because each can carry a value
off your machine. `read`, `write`, `edit`, `apply_patch` and `cron` get real values so files stay correct. Allow
`message` only if replies go to your own channels or you approve each send. Details: the
[guide](../guide.md#tool-calls).

## What was not tested

- `api: "openai-completions"` was tested against a live model. `api: "anthropic-messages"` was checked against a mock
  Anthropic upstream only.
- When swapback blocks a request, OpenClaw 2026.10.7 (tested on swapback 0.4.0) showed a generic "couldn't connect" error. The
  proxy prints one line per block on stderr and `swapback health` shows the reason.
