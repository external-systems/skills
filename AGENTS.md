# AGENTS.md

external-systems/skills: every AI agent skill for the owner's fleet, as a
flake. It holds this repo's own skills (`skills/`), pins every external
skill source as a flake input, and exports the composed skills dir plus a
runtime of the tools the skills' scripts call. Public repo: no secrets, IP
literals or tokens in any file. To add or wire a skill, load the
external-systems skill first; its `references/skills-repo.md` has the
full procedure.

## Where things are
- A skill: `skills/<name>/SKILL.md`, with optional `references/` and `runtime.nix`. `skills/external-systems` is the org router: an org standard is a row in its "Org standards" table plus `references/<topic>.md`, not a new skill.
- What consumers evaluate: `flake-module.nix` (`sources`, `ownGroups`, `selections`, the `externalSkills` presets `base` and `full`, `mkSkillsTree`, `mkSkillsRuntime`, `packages.*`); its helpers are in `lib/`.
- What a skill's scripts need at run time: `runtime/default.nix` (`packages`, `python`, `node`, `office`); npm modules on `NODE_PATH` in `runtime/npm/`.
- The gates and the `package-skills` and `skills-drift` apps: `checks/flake-module.nix`.
- `rules/ground-rules.md`: the org ground rules, exported as `lib.groundRules` into every agent's system prompt. `checks.ground-rules-size` caps it at 2000 characters; `checks.router-size` caps the router's `SKILL.md` at 15,000.
- An external skill source is a `skills-*` flake input (`flake = false`).
- The standard files (`flake.nix`, `devenv.*`, `documentation/`, `.github/`, `.vscode/`) are the same in every org repo: `references/flake-standard.md` in the external-systems skill. CI changes are pkgs PRs, never made here.

## Consumers
- external-systems/modules (`flake-parts/homeModules/agents/agents.nix`): `homeModules.agents` calls `mkSkillsTree` and `mkSkillsRuntime` with `homeSpec.agents.skills.{preset,extraSources}` and links the tree into pi (`~/.agents/skills`), kimi-code (`~/.kimi-code/skills`), claude-code (`~/.claude/skills`) and opencode.
- external-systems/home: per-user profiles set `preset` and `extraSources`.
- Changes reach machines only after `nix flake update skills` in external-systems/home and a deploy. home has its own `skills` input and modules follows it (`modules.inputs.skills.follows`), so modules needs no bump; its own lock only serves its checks.

## Tool loop
- `git add` new files before any `nix` command. Nix evaluates the git tree, so untracked files do not exist for it.
- The shell is devenv. If `DEVENV_ROOT` is unset, run commands with `devenv shell -- <cmd>`.
- For any change, run `fmt` (treefmt: alejandra, deadnix, statix, nixf-diagnose, shellcheck, sizelint). `check-skills` validates frontmatter without Nix.
- Gate: `check` (`nix flake check`). It runs `treefmt`, `lock-sync`, `documentation`, `slides`, `skill-frontmatter`, `own-skills-grouped`, `skills-runtime-coverage`, `ground-rules-size`, `router-size`, the `base`/`full` trees, `skills-runtime`, `package-skills` and `vm-tests-skill-flags` (`skills/external-systems/references/vm-tests.md` documents every `vm-test --help` flag). Markdown-only skill edits still need `skill-frontmatter` and `own-skills-grouped`, so run the full check anyway: it is cheap apart from the first `skills-runtime` build.
- Inspect a tree: `ls $(nix build --no-link --print-out-paths .#base)`.
- Add a source: add the input, then `nix flake lock`. Bump one source with `nix flake update skills-<name>`. Never bump `pkgs` casually, because it moves nixpkgs for the whole org; when you do, run `sync-locks` in the same commit.
- Docs: `nix build .#documentation`, then open `result/index.html` from disk; `devenv up` for live preview on :8981.

## Rules
- Every own skill sits in exactly one `ownGroups` group. Add `core` only when every user should have the skill.
- `SKILL.md` frontmatter: `name` equals the directory name, `description` is always double-quoted, and name, description and H1 contain no angle-bracket markup.
- A skill that ships scripts (`.py .sh .js .mjs .ts`) needs a runtime entry. Use `{}` when it needs nothing beyond coreutils.
- Keep the README's "Current skills" list and group tables in step with `flake-module.nix`.
- Work on a branch and open a PR. Never push to `main`. Push with `push`, never bare `git push`: the check is local (the `pre-push` hook runs `check`; GitHub Actions checks nothing) and `push` posts the status `local / flake-check` a merge needs. Agents never deploy machines (`nixos-rebuild`, `clan machines update`); report the command for the human instead.
