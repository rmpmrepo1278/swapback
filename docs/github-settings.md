# GitHub settings checklist (maintainer)

These live in repository settings, not in git. Apply once in the GitHub UI
(or `gh api` with an authenticated maintainer token):

- [ ] **Social preview**: Settings -> General -> Social preview ->
      upload `docs/assets/social-preview.png` (1280x640, already in repo).
- [ ] **Discussions**: Settings -> General -> Features -> Discussions on.
      Categories: Announcements, Q&A, Show and tell (template in
      `.github/DISCUSSION_TEMPLATE/`), Ideas.
- [ ] **Topics**: already set (agent-security, llm-proxy, pii-redaction,
      ...). Add `mcp` and `docker` now that both ship.
- [ ] **Labels**: `good first issue` and `help wanted` exist by default;
      keep 3-5 seeded good-first-issues open (new national ID patterns,
      harness basic-checks, recipe fixes — each with fake-data tests).
- [ ] **GHCR package**: after the first docker workflow run on main,
      set the `swapback` package visibility to public and link it to
      this repository (Packages -> swapback -> Package settings).
- [ ] **Branch protection** on `main`: require the tests workflow.
      (Direct maintainer pushes then need a PR or an admin bypass —
      decide deliberately.)
- [ ] **PyPI trusted publishing**: already wired in `release.yml`
      behind the `PYPI_PUBLISH` repository variable.
