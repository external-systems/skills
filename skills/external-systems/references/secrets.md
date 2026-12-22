# Secrets: varlock and 1Password

Every secret has one home, and no secret is ever written into git, Nix
code, the Nix store, a `.env` file, a PR or terminal output.

| Secret | Home | How it is used |
|---|---|---|
| What a repo's tooling needs on a developer machine: the clan SOPS admin key, API and registry tokens, Terraform/OpenTofu variables | 1Password, owner's personal account (`my.1password.com`), vault `Personal` | varlock loads it from `.env.schema` for one command (below) |
| What a NixOS machine needs at runtime: service passwords, keys, tokens, certificates | clan vars in external-systems/home (`sops/`, `vars/`) | the `clan-core` skill; generate on a branch (home's `AGENTS.md`) |
| Addresses, interfaces, deploy targets | external-systems/secrets (values, not credentials) | `inputs.secrets.values.*` |
| A terranix repo's provider tokens, state keys and admin SSH key | 1Password, the repo's own vault | [infra-repos.md](infra-repos.md) |
| What CI needs | nothing: org CI is `nix flake check` and needs no secret | private inputs use the workflow's own token |

## The repo side: `.env.schema`

A repo whose tooling needs a secret commits `.env.schema` (the
`@env-spec` format) and never a `.env` with values: `.gitignore` has
`.env`, `.env.*` and `!*.env.schema`. Values come from 1Password through the varlock
1Password plugin with desktop-app authentication, so nothing is stored
on disk and every read is approved in the 1Password app:

```env-spec
# @plugin(./.devenv/state/varlock-plugins/1password-plugin)
# @initOp(allowAppAuth=true, account=my.1password.com)
# @defaultRequired=true @defaultSensitive=true
# ---

# @type=string(startsWith="AGE-SECRET-KEY")
SOPS_AGE_KEY=op(op://Personal/clan-sops-age/credential)

# @sensitive=false @type=string(startsWith="age")
SOPS_AGE_PUBLIC_KEY="age1..."
```

- varlock and its plugins are org-pkgs packages, pinned by hash
  (`varlock` 1.26.0, `varlock-plugins` with the 1Password plugin 2.0.6;
  bump them together). The org shell and the `tofu-<stack>` wrappers
  link the plugins to `.devenv/state/varlock-plugins`, and a schema
  names one by path: `./.devenv/state/...` from the repo root,
  `../../../.devenv/state/...` from `infra/_env/<env>/`. Never name the
  npm package (`@plugin(@varlock/1password-plugin@2.0.6)`): varlock
  then downloads code at run time that sees every secret. Never `bunx`
  either (a download per run). varlock itself: in a flake
  `org-pkgs.packages.<system>.varlock`; in `devenv.nix`
  `inputs.org-pkgs.packages.${pkgs.stdenv.hostPlatform.system}.varlock`,
  or `config.org.terranix.varlock` in a shell that imports
  `org-pkgs/devenv/terranix` (the org devenv shell applies no overlays,
  so devenv's `pkgs` has no `varlock`).
- Public values (public keys, ids that are not secret) sit in the schema
  with `@sensitive=false`.
- Check the schema without printing values: `varlock load` shows each
  item masked and fails on a missing or invalid one.
- Editor support: modules `homeSpec.programs.vscodium.envSpec.enable`.
  Questions about varlock itself: the varlock docs MCP server
  (`homeSpec.agents.mcp.varlock-docs`).

## The shell side: scope a secret to its command

Load secrets for the one command that needs them, not into the dev
shell. An agent's shell then never holds a secret, and `fmt` or `check`
never asks 1Password for anything:

```nix
# devenv.nix: the command gets the secret, the shell does not
{inputs, pkgs, ...}: let
  varlock = inputs.org-pkgs.packages.${pkgs.stdenv.hostPlatform.system}.varlock;
in {
  packages = [varlock];
  scripts.clan.exec = ''exec ${varlock}/bin/varlock run -- "$DEVENV_STATE/clan-cli/bin/clan" "$@"'';
}
```

Never `eval "$(varlock load --format shell)"` in `enterShell`, never
export a secret in `devenv.nix`, and never add a `.env` fallback.

## 1Password items

- Personal account (`--account my.1password.com`), vault `Personal`.
- Category **API Credential**: the secret in the concealed `credential`
  field, so the reference is `op://Personal/<item>/credential`. Public
  halves and notes go in plain text fields on the same item.
- Title `<tool>-<purpose>`, lowercase with hyphens (`clan-sops-age`).
- The owner creates and rotates items. Create from a file through `jq`
  and `op item create` on stdin, so the value never reaches argv or
  shell history:

```sh
jq -n --rawfile v SECRET_FILE '{title: "TOOL-PURPOSE", category: "API_CREDENTIAL",
  fields: [{id: "credential", type: "CONCEALED", label: "credential", value: ($v | rtrimstr("\n"))}]}' |
  op item create --account my.1password.com --vault Personal
```

## GitHub Actions settings

The org's CI secrets are not varlock items: GitHub stores them, and the
owner sets them (`gh secret set`, `gh variable set`). Where each comes
from: pkgs `documentation/docs/ci.md`.

- `NIX_APP_PRIVATE_KEY` (+ variable `NIX_APP_CLIENT_ID`): private flake
  inputs.
- Not GitHub settings, same handoff:
  - the PCs' `dev` cache token: home shared var `attic-cache-push`,
    filled from `attic-cache-tokens/dev` (euc-hel-0 mints its own);
  - the infra clans' tailnet key:
    `op://infrastructure-test/headscale-authkey/credential` (ephemeral,
    `tag:infra-test`, 90 days), created with `op item create` from piped
    JSON so the key is never on a command line.
- Agents cannot move these: Claude Code's permission check refuses a
  command that reads a secret and sends it on (`clan vars get ... | gh
  secret set`), even with the owner's approval. Write a script that
  prints no value and have the owner run it (`! bash <path>`). The
  owner's `gh` token has `admin:org`, so org-level secrets and variables
  work from the shell.

## Agents

- Never print a secret: no `op read` to the terminal, no `cat` of a key,
  no `printenv` of a value. Check a secret by something derived from it
  (`op read ... | age-keygen -y` prints the public key) or by presence.
- Never create, edit or delete 1Password items, and never write a `.env`
  with values. Tell the owner which item and field are needed.
- A command that needs a secret triggers a 1Password approval for the
  owner; when nobody approves it, stop and report instead of working
  around it.
