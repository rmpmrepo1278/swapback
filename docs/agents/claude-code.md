# swapback with Claude Code

What was tested: Claude Code 2.1.337, verified end to end through the proxy against live free-tier models in
Anthropic Messages mode. Listed values were restored byte-exact in the replies.

The path: `claude` to swapback on `127.0.0.1:8787` to an upstream that serves `/v1/messages`.

## Set up

```bash
pip install swapback
swapback init                  # then put your values in known.yaml and set upstream in swapback.yaml
swapback setup claude-code     # writes .claude/settings.json in the current project
```

`swapback setup claude-code` writes an `env` block that points Claude Code at the local proxy (`ANTHROPIC_BASE_URL` and
model names). Your key stays an environment variable and is never written to a file. Project-local by default; pass
`--force` to overwrite an existing file (a `.bak` copy is kept). Then start `swapback-proxy` and run `claude`.

## Tool calls

From Claude Code's tools reference: `Bash`, `PowerShell`, `WebFetch`, `WebSearch`, `SendMessage` and `PushNotification`
keep placeholders. `Read`, `Write`, `Edit`, `NotebookEdit`, `Glob` and `Grep` get real values so files on your machine
stay correct. See the [guide](../guide.md#tool-calls).

## What was not tested

Only the models and prompts of the end-to-end run above. Long multi-tool sessions and other providers were not part
of that check.
