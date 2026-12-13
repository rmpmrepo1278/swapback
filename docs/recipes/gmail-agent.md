# Recipe: email agent that never sends your contacts to the provider

Goal: an agent triages and drafts email with a cloud model, while names,
addresses and phone numbers from your real mail never reach the provider.

1. Build the known list from your contacts export:

   ```bash
   swapback init
   swapback known init --vcf contacts.vcf
   swapback check-config
   ```

2. Set `upstream:` in `swapback.yaml` to your provider/router and start
   the proxy: `swapback-proxy`.

3. Point the agent's model base URL at `http://127.0.0.1:8787/v1`
   (or use `swapback setup <harness>` where available).

4. Tool policy — the important part. Drafting tools may see real values;
   anything that can send data out keeps placeholders unless you allow it:

   ```yaml
   tool_restore:
     default: keep            # placeholders stay in tool calls
     allow: ["send_email", "create_draft", "calendar_write"]
   ```

   A prompt-injected `web_fetch` or `curl` call then carries
   `«EMAIL_1»`, not the address. Check your config's exact tool names
   against `swapback check-config` output before trusting the allow list.

5. Prove it: `swapback canary` sends a fake name/email through the proxy
   to the real provider and passes only if the provider saw placeholders
   and the reply restored.

Limits: unlisted names in incoming mail are caught only by the pattern
detectors (emails, phones, IDs) unless you enable the optional local NER.
See [limits.md](../limits.md).
