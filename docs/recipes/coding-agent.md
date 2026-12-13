# Recipe: coding agent on a client codebase

Goal: use a cloud coding agent on code that contains client names,
internal hostnames and IDs, without those values reaching the provider.

1. In the project directory:

   ```bash
   swapback setup opencode      # or claude-code; hermes/codex/cursor also available
   ```

   Codex and Cursor setups are config-only (written from their documented
   config formats, not yet run end to end here) — setup output says so.
   Verify with `swapback canary` and one real prompt before trusting them.

2. List the sensitive values in `known.yaml`: client and person names,
   internal hostnames, account IDs, email domains. Detectors already
   catch API keys, cards, IBANs and similar patterns you did not list.
3. `swapback check-config`, then `swapback-proxy`, then run the agent.
4. Tool policy: file-edit tools restore (your code must contain real
   identifiers), shell/web tools keep placeholders — that is the built-in
   egress list's job; check it with `swapback check-config`. If the agent
   loads third-party MCP tools you cannot review, set
   `tool_restore.default: keep` and allow only the edit tools.
5. Before a big session: `swapback selftest` (leak test, fake data) and
   `swapback canary` (real provider, fake values).

What this does not do: it does not hide your source code, file names, or
unlisted identifiers. It protects the values you list, plus patterns.
See [limits.md](../limits.md).
