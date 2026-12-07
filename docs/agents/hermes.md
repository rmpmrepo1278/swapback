# swapback with Hermes Agent

What this is: the maintainer runs [Hermes Agent](https://github.com/NousResearch/hermes-agent) behind swapback every day,
on real email and calendar traffic. This page describes that one setup. It is not a certification of every Hermes version
or configuration.

## The setup

- Hermes sends model calls to swapback on `127.0.0.1`, which forwards to a local OpenAI-compatible router.
- The known-values file comes from swapback's known-values builder (`swapback known init`).
- A cost-guard hook is in use (see the [guide's hooks section](../guide.md#hooks) for how hooks work).
- `tool_restore` keeps placeholders by default. A short allow list gives real values only to the agent's own send,
  compose and calendar-write tools.

## The name detector is off

The optional local name detector (`newmean`) is not enabled in this setup. With it on, scrubbing large requests
was too slow for the agent's time limit (measured: about 0.4 s for 2 KB, 4.4 s for 20 KB, and a 100 KB request timed out
after about 22 s; with it off, 17 to 78 ms). So this setup catches the names, emails, phones and IDs that are listed and
does not catch unlisted names. Do not assume the detector is running.

## Setup in general

Any agent that lets you set a provider base URL can sit behind the proxy; see [Use with agents](../guide.md#use-with-agents).
