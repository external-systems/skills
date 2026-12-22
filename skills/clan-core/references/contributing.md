# Contributing to clan-core and its docs style

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## Contributing to clan-core

From `docs/src/guides/contributing/CONTRIBUTING.md`:

- **Forge**: Gitea at git.clan.lol — fork clan-core there, add upstream
  (`git remote add upstream gitea@git.clan.lol:clan/clan-core.git`), PR
  from branches. CI runs on Gitea and blocks merges until green.
- **Devshell**: per-package `.envrc` — for CLI work `cd pkgs/clan-cli &&
  direnv allow`. The devshell brings `clan`, Python, formatters, and test
  runners. Linux and macOS supported.
- **Pre-commit**: `./scripts/pre-commit` installs a hook running `nix fmt`
  + lint on staged files; `nix fmt` manually otherwise.
- **Docs workflow**: source in `docs/src/`, dev server in `pkgs/clan-site`
  (hot reload); see `writing-documentation.md` for registering pages in
  the navigation.
- **Overriding sibling projects** (data-mesher, nixos-facter,
  nixos-anywhere, disko): clone locally and point the package reference at
  your checkout (any flake ref works — even a PR), e.g. replace
  `["nixos-anywhere"]` in a `nix_shell` call with
  `["<local-src>#nixos-anywhere"]`.
- **Backports**: `scripts/backport-pr 25.11 <commit>...` cherry-picks onto
  `backport/<target>/<sha>`, pushes, opens a `[<target>] ...` PR via `tea`;
  skips commits that never shipped on the release; `-n` for dry-run.
- **Coding standards CI enforces**: new module names kebab-case; vars
  definitions kebab-case where possible; CLI help strings start with a
  capital letter and no trailing period.
- **Testing expectations**: every feature ships with automated tests —
  prefer unit tests over VM tests; VM tests only for high-level
  integration (they are slow and run without network access).

## clan-core documentation style guide

From `docs/src/guides/contributing/styleguide.md` (follow it for docs and
README prose in clan-* repos):

- **Audience**: assume competence, not familiarity — readers know the
  command line but not Clan or Nix concepts. Show, don't tell: minimal
  working example first, explanation second, deeper theory linked not
  inlined.
- **Grammar**: simple direct sentences; imperative mood; address the reader
  as "you"; active voice; present tense ("This creates ...", never "This
  will create ..."); avoid nominalizations ("Select from the list", not
  "Make a selection"); delete filler words (simply/just/easily/basically/
  obviously, "in order to", "allows you to").
- **Procedures**: one instruction per sentence; don't bury limitations at
  the end — lead with them ("This service does not support multiple
  instances.").
- **Terminology**: one term per concept, always ("machine", never rotate
  host/node/device). **machine = Clan identity; device = hardware.**
  Capitalization list: Clan, NixOS, Nix, Flakes, WireGuard, ZeroTier,
  macOS, Linux, Wi-Fi, DHCP, DNS, git, direnv, bootable USB drive.
- **Code examples**: copy-paste from a terminal where the command actually
  ran — never retype from memory; replace secrets with `<YOUR-KEY>`-style
  placeholders; abbreviate keys/IPs (`ssh-ed25519 AAAAC3NzaC…`,
  `192.168.XXX.XXX`); capitalized `$VARIABLES` directly usable in
  copy-paste; no `# elided` / `# omitted` markers — keep examples focused
  with one concept each and minimal comments.
- **Links**: descriptive text, never "click here"; only link directly
  relevant destinations (no generic Wikipedia-style links).
- **UI language**: match UI labels exactly (wording, casing, spacing).
- **Clean-system discipline**: write steps from a fresh VM / new user
  account, not from memory on a warmed-up dev machine.
- **Docs admonition syntax** (their svelte-md renderer):
  `:::admonition[Title]{type=info collapsible open}` ... `:::` with types
  info | important | tip | example | warning | danger.
