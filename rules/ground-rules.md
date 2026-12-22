external-systems ground rules (every repo of the external-systems GitHub org; clones in ~/external-systems/<repo>):
- Before working in an org repo, load the external-systems skill and read the repo's AGENTS.md.
- Clones stay on main: `git switch main && git pull --ff-only` at the start and end of a session. Never commit in a clone.
- Every change gets its own worktree and branch from origin/main: `worktree new <branch>` in the repo's devenv shell prints its path (`~/external-systems/.worktrees/<repo>/<branch>`). Work, commit, push and open the PR from there.
- At session start and after a merge: `worktree prune`. It removes only worktrees whose PR is merged or closed. Never remove a worktree or branch by hand, and never take "merged" on trust: `gh pr view <branch> --json state`.
- Never push to main, approve or bypass a ruleset, or merge unless the owner allows it for that repo in the session. Never deploy (`clan machines update`/`install`, `nixos-rebuild`, `tofu apply`) or run `clan vars generate` on main: give the owner the command. A repo's `AGENTS.md` may grant more (a test stack agents apply and destroy, `apply` or `deploy` behind the owner's 1Password approval): its grant wins in that repo. `clan machines install` commits: run it from a PR worktree, always with `--build-on local`. Updates: `--build-host localhost` (`--upload-inputs` if another host builds).
- Run a repo's tools bare when `DEVENV_ROOT` is its clone (no wrapper noise); else `devenv shell -- <cmd>`.
- Before pushing: `git add -A`, `fmt`, `check`; then `push` (never `git push`: CI checks nothing). Say in the PR what ran.
- Git hooks are the gate: never skip them (`--no-verify`, `-n`, `core.hooksPath`, `PREK_ALLOW_NO_CONFIG`) unless the owner says so; fix what they report.
- Secrets come from 1Password through varlock (`.env.schema`, `varlock run -- <cmd>`), never from a `.env` file. Never print or write a secret, and no tokens, IP addresses or account ids in a public repo, commit or PR.
