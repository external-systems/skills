---
name: external-systems
description: "The external-systems GitHub org and its standards: which repo owns what and where a change goes, flake and devenv wiring, CI, rulesets, worktrees, PRs and merge order, plus references for secrets (varlock and 1Password), terranix and infra clans, NixOS VM tests, the euc-hel-0 remote builder, docs and slides, and agent skills. Load at the start of any work in an org repo or ~/external-systems, and whenever secrets, .env files, tofu stacks, VM tests, remote builds, docs, slides or skills come up."
---

# external-systems — the org's repos

The owner's Nix setup is split across flakes in the **external-systems**
GitHub org. Each repo has one job, every repo has the same shape and CI,
and every change goes through a PR. The ground rules (clones on main,
worktrees, no deploys) are in your system prompt; if they are missing,
read `rules/ground-rules.md` in external-systems/skills
(`~/external-systems/skills`). Code style is the
`nix-style` skill. Repo-specific facts live in each repo's `AGENTS.md`:
read it before editing there.

## The repos

Clones live in `~/external-systems/<repo>`, named exactly like the
GitHub repo (capital S in `clanServices`); look there before cloning.
They stay on `main`; branches live in worktrees under
`~/external-systems/.worktrees/<repo>/<branch>`. In a cloud session
check the working directory first.

```
                    pkgs  (input name: org-pkgs)
   nixpkgs, flake-parts, import-tree, overlays, packages,
   flakeModules.default, the devenv shell, the repo template
        |               |              |            |
     skills        not-secrets    clanServices   every repo's
        |               |                        flake.nix and
        v               v                        devenv
     modules         secrets
        |               |
        v               v
  ==================  home  ==================
     clan machines, inventory, users, deploys
```

A repo never imports something below it: pkgs knows nothing about
machines, modules nothing about users or IPs, and only a clan repo
(home, infra clans) names machines.

| Repo | Owns | Never holds |
|---|---|---|
| **pkgs** | The single nixpkgs, flake-parts and import-tree every repo follows. Packages and `overlays.{default,kubernetes,ifstate,tools}`, `flakeModules.default` (also `.treefmt`, `.docs`, `.vmTests`, `.python`, `.terranix`), the org devenv shell (`org-pkgs/devenv`, `org-pkgs/devenv/python`), the repo template, `org-ci.yml`. | Inventory, clan vars, fleet policy |
| **skills** | Every agent skill (`skills/`), external sources as `skills-*` inputs, presets, `mkSkillsTree`, `mkSkillsRuntime`, the skill checks and apps. See [references/skills-repo.md](references/skills-repo.md). | Secrets, IPs, hostnames |
| **modules** | Reusable NixOS (`nixosModules.*`, `hostSpec.*`) and home-manager (`homeModules.*`, `homeSpec.*`) modules, all off until enabled. `homeModules.agents` installs the skills tree. | Machines, users, packages, IPs, account ids |
| **not-secrets** | The values schema, `lib`, `flakeModules.{values,checks}`, public placeholder values (RFC 5737/3849/7042/2606 ranges only). | Any real value (`checks.placeholders-only`) |
| **secrets** | Private. Only `values/`: real addresses, interfaces, MACs, deploy targets, storage box ids. Same outputs as not-secrets; `checks.shape-parity`. | Credentials (those are clan vars) |
| **home** | The clan: `inventory.nix`, `machines/`, users and their home-manager profiles, home-only clan services, `sops/`, `vars/`. Deploys run from here. | Packages, overlays, reusable modules, skills, IP literals |
| **clanServices** | Standalone clan services (`rke2`, `k3s`, `netif`, `routed-fabric`, `edge`, ...); `SPEC.md` is its contract. home consumes `remote-builder`; infrastructure tests the rest on Hetzner. | Machines, real values |

Every other repo in the org is **standalone**: a project of its own
that follows the same standard and consumes pkgs, and that nothing
consumes. Its `AGENTS.md` says what it is. An **infra clan**
(infrastructure) is a private clan that also owns what it runs on
([references/infra-repos.md](references/infra-repos.md)).

How the links work:

- **Values:** a consumer reads `inputs.secrets.values.hosts.<machine>...`
  and never writes an address, interface or deploy target as a literal.
  home pins the private secrets repo (evaluating machines needs a token
  that can read it; the devenv shell sets it). Public
  consumers pin not-secrets under the same input name.
- **Skills reach machines through modules:** `homeModules.agents` calls
  `inputs.skills.lib.mkSkillsTree` with each user's
  `homeSpec.agents.skills.{preset,extraSources}`. home's own `skills`
  input decides the revision (`modules.inputs.skills.follows`).

## Where a change goes

| The change | Repo |
|---|---|
| A package, overlay, container image, pinned binary or chart | pkgs |
| Formatting, docs/slides build, devenv shell, CI, the repo template | pkgs |
| A NixOS or home-manager module, a `hostSpec`/`homeSpec` option | modules |
| A skill, a skill source, a preset or a skill check | skills |
| A new value field or section (schema) | not-secrets, then secrets |
| A real IP, MAC, interface, domain or storage box id | secrets (plus a placeholder in not-secrets) |
| A clan service for more than one fleet | clanServices |
| A machine, a user profile, an inventory instance, a user's skills | home |

## Org standards

Read the linked file or skill when a task touches the standard.

| Standard | The rule | Detail |
|---|---|---|
| Repo shape, the gate | One `org-pkgs` input, `flakeModules.default`, devenv shell, docs, `AGENTS.md`. Checks are local: hooks (`fmt` on commit, `check` on push) and `push`; CI only publishes on `main` | [references/flake-standard.md](references/flake-standard.md) |
| Secrets | Tooling secrets live in 1Password and load through varlock (`.env.schema` committed, no `.env` values); machine secrets are clan vars | [references/secrets.md](references/secrets.md) |
| Git and PRs | Clones on `main`, one worktree per branch, squash PRs, upstream merges first | the ground rules, "Changing a repo" and "Merge order" below |
| Nix code | treefmt (alejandra, deadnix, statix, nixf-diagnose), nesting and quoting rules, `fmt` then `check` | the `nix-style` skill |
| Docs and slides | Plain Markdown in `documentation/`, built by `flakeModules.docs`, published to Pages by CI | [references/org-docs.md](references/org-docs.md) |
| VM tests | `vm-tests/*.nix`, never in `checks` or CI, run with `vm-test` on KVM or `--remote` | [references/vm-tests.md](references/vm-tests.md), [references/vm-tests-recipes.md](references/vm-tests-recipes.md) |
| Builds, cache | euc-hel-0 builds and hosts Headscale and attic (the dev machines' cache); never weaken its SSH | [references/remote-builder.md](references/remote-builder.md) |
| Python | uv workspace, `flakeModules.python`, ruff and ty | the `uv2nix` skill |
| Agent skills | Every skill in external-systems/skills, picked per user in home | [references/skills-repo.md](references/skills-repo.md) |
| Clan repos | Machines, vars in a clan repo; is a machine up: `clan network ping`; change it with `deploy boot\|switch` | [references/clan-repos.md](references/clan-repos.md), `clan-core` |
| Terranix, infra clans, images | `flakeModules.terranix` stacks; infra clans add `fleet.nix`, `facts.json` | [references/infra-repos.md](references/infra-repos.md) |

A new org standard is one row here plus `references/<topic>.md`; a
whole technology with its own trigger words is its own skill instead.
This file stays a router: `checks.router-size` keeps it under 15,000
characters.

## Changing a repo

- **Never push to `main`.** Every change is a branch in its own
  worktree (the ground rules) and a PR in the repo that owns it. One concern per PR, one PR per repo.
- **Before pushing:** `git add -A` (Nix only sees tracked files),
  `fmt`, `check`, and build what you touched. Then `push`, never bare
  `git push`: the check is local (the `pre-push` hook), GitHub Actions
  checks nothing, and `push` posts the status the merge needs
  ([references/flake-standard.md](references/flake-standard.md), "The
  local gate"). `check`
  (`nix run .#flake-check`) also fails on dangerous evaluation warnings
  (`evalWarnings.deny`).
- **GitHub from the shell:** read settings with
  `gh api repos/external-systems/<repo> --jq '<fields>'` (`gh repo view`
  lacks some). The gate is the commit
  status `local / flake-check`: `gh api
  repos/external-systems/<repo>/commits/<sha>/status`.
- **Private inputs outside devenv**: Nix gets a 404 without a token;
  for one command, `NIX_CONFIG="access-tokens = github.com=$(gh auth token)"`.
- **Commits:** imperative subject naming the change, body says why. The
  PR is squash-merged and its title becomes the commit on `main`: make
  it a good one.
- **PR description:** What (file by file where it helps), Why, Checks
  (commands and results; what could not run: nothing else will run it), plus what
  the reviewer must know: behaviour or URL changes, lock-size changes,
  merge order, monthly cost for infrastructure.
- **Agents never merge, approve, bypass or deploy** (`clan machines
  update`, `nixos-rebuild`, `tofu apply`): report the command. The
  owner may allow merging per session. A test stack named in
  `AGENTS.md`: agents apply, destroy and deploy to it.
- **A repo with its own gates** says so in its `AGENTS.md`;
  they come on top of these rules.

## Merge order across repos

Upstream first; each consumer bumps its input in its own PR after the
upstream merges. Say the order in every PR of a cross-repo change.

1. **pkgs.** Consumers run `nix flake update org-pkgs`, then `sync-locks`
   in the same commit.
2. **not-secrets, then secrets** (`nix flake update not-secrets`).
3. **modules** (its own changes only; it needs no bump for a skills
   change).
4. **home last:** `nix flake update modules secrets skills` (and
   `org-pkgs`). home pins `skills` itself and modules follows it, so a
   skills change is one `nix flake update skills` in home.

clanServices and the standalone repos consume pkgs only. To test before the
upstream merges:

- **Locally**, one command only:
  `nix flake check --override-input modules path:$HOME/external-systems/modules`.
- **In the consumer PR's CI**, lock the upstream PR's head commit
  (`nix flake lock --override-input org-pkgs github:external-systems/pkgs/<sha>`),
  say so in the PR, and re-lock to `main` once it merges.

Never commit a `path:` lock.
