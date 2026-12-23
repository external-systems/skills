# The clan CLI

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## The clan CLI

The CLI is the fleet's control plane. It needs `CLAN_DIR` pointing at the
repo root and the flake in the git tree. It talks to the flake through the
stable Nix interface `flake.clanInternals` (hidden option, "stable nix
interface interacted by the clan cli") — that is also the seam for
debugging (`nix show-config`-style evaluation of what the CLI sees).

Top-level commands (registry in `pkgs/clan-cli/clan_cli/cli.py`):

| Command | What it does |
|---|---|
| `clan init <name>` | scaffold a new clan (replaces the removed `clan flakes create`; interactive; new clans get the age backend, `p2p-ssh-iroh`, sshd/users/inventory instances) |
| `clan machines list / create / delete` | machine registry ops (`machines create <name> --tags ... --target-address ...`) |
| `clan machines update <machine>` | SSH deploy (bootloader-registered, `--no-check`, `--specialisation`); in org repos use `deploy boot\|switch <machine>` instead |
| `clan machines install <machine>` | first-time install (disko + vars bootstrap); commits to the current branch, see [references/install.md](install.md) |
| `clan machines build` | build a machine closure (`--no-secrets`, `--no-sandbox`, `--system` since 26.05; `vm` format removed) |
| `clan machines hardware` | gather `facter.json` reports |
| `clan machines generations` | list generations (up-to-date check removed on main) |
| `clan ssh <machine>` | SSH to a machine through the networking-service chain |
| `clan vars ...` | secrets workflow (below) |
| `clan secrets ...` | low-level sops secrets ops (admin users/groups, debugging — prefer vars) |
| `clan select <selector> [--impure]` | evaluate a flake selector, print JSON (e.g. `clan select 'clan.?exports'`) |
| `clan network ping <machine>` | is it online, over the clan networks in priority order; read the words, the exit code is 0 for `not reachable` too |
| `clan network list` / `clan network overview` | networks and their peers / the state of all of them |
| `clan show` | clan meta |
| `clan backups list` | state backups (driven by `clan.core.state`) |
| `clan flash` / `clan templates` / `clan completions` | imaging, clan templates, shell completions |

Removed along the way: `clan vms`, `clan state` (the `clan.core.state`
options remain for backups), the `vm` vars backend.

Scripting notes:

- The CLI prints lines like `warning: unknown setting 'eval-cores'` on
  stdout. Filter any line starting with `warning:` before feeding output to
  a parser. The home repo's `get-keys` app
  (`flake-parts/apps/get-keys.nix`) wraps the CLI in Python with that
  filter to extract machine age keys for provisioning.
- `clan vars get` output is for consoles and provisioning scripts, not for
  pasting into Nix.
- The CLI is available as a package:
  `inputs'.clan-core.packages.clan-cli` (use it in devShell
  `runtimeInputs` or apps).
