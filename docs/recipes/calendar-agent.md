# Recipe: calendar agent with private attendees

Goal: "move my 3pm with Jane to Thursday" works, while attendee names,
emails and locations stay off the provider.

1. `swapback init`, then list attendees in `known.yaml` (or build it from
   a contacts export: `swapback known init --vcf contacts.vcf`).
   Add recurring locations (home address, office) as `ADDRESS` values.
2. `upstream:` in `swapback.yaml` -> your provider/router;
   `swapback check-config`; `swapback-proxy`.
3. Point the agent at `http://127.0.0.1:8787/v1`.
4. Tool policy: calendar writes get real values, everything egress-shaped
   keeps placeholders:

   ```yaml
   tool_restore:
     default: keep
     allow: ["calendar_write", "create_event", "update_event"]
   ```

   Use your agent's actual tool names. Without the allow list, events get
   created for `«PERSON_1»` — safe, but useless; with too broad a list, a
   web tool can carry a real address out. `swapback check-config` prints
   the policy you ended up with.
5. Prove it with `swapback canary`, then one real reschedule.

Note: meeting titles you did not list (project codenames, client names)
are only caught if listed or pattern-shaped. List codenames as `PERSON`
or a custom type in `known.yaml` — the list is the protection.
