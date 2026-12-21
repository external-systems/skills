# Clan repos: shared tooling and deploys

Every clan repo (home, the infra clans) takes its clan tooling from
external-systems/pkgs and copies none of it. Reference: pkgs' docs page
"Clan repos" (`documentation/docs/clan.md`). Read this before changing
how a clan repo builds, deploys or reaches its machines.

## What pkgs gives

| Piece | Gives |
|---|---|
| `flakeModules.clan` | `packages.clan-cli` at the repo's own `clan-core` pin; `checks.machine-<name>` with `org.clan.machineChecks = true` (right for a few servers, not for a fleet of desktops) |
| `flakeModules.infra-clan` | an infra clan's clan from `infra.join`: tags, the deploy address, the provider's NixOS module (`infra.clan.providerModules`, hcloud: `nixosModules.hcloud-machine`), `infra.clan.machineModules` |
| `org-pkgs/devenv/clan` | `clan` (the root `.env.schema`'s sops key through `varlock run`), `deploy [--switch]`, clan-cli build and completion, admin key copies, the `clan vars check` pre-push hook |

A missing piece is a pkgs PR, never a copy in the repo.

## deploy

```sh
deploy <machine>...            # build it, clan vars upload, nixos-rebuild boot, reboot, check
deploy --switch <machine>...   # build it, clan machines update --build-host localhost, check
```

Per machine, one at a time, in the order given: build that machine's
system first (a failure stops before anything changes), change it, then
check `/run/current-system` is what was built, or stop before the next.
It reads the address where clan does (the inventory's
`deploy.targetHost`, then the machine's
`clan.core.networking.targetHost`) and turns its `?Option=value&...`
into ssh options.

- Default (boot and reboot): the first deploy of a machine that booted
  the org image, the kernel, the boot loader, the network, and when in
  doubt. It refuses to reboot the machine it runs on.
- `--switch`: a service, a package, a setting.
- Never `clan machines install` on a machine that booted the org image:
  it formats the disk.
- Who may run it is the repo's `AGENTS.md` (home: the owner gives the
  command; hetzner-infrastructure: agents, with the owner's approval).

## SSH keys and the 1Password agent

- An admin key's private half lives in 1Password, its public half in
  the repo (`keys/<environment>.pub` in an infra clan; public by
  nature).
- The 1Password SSH agent offers keys only from the vaults its
  `~/.config/1Password/ssh/agent.toml` lists. home manages it
  (`users/netsa/default.nix`); a vault of another account needs
  `account = "..."`. Symptom of a missing vault: `Server accepts key`,
  then no signature and no approval prompt.
- The agent holds more keys than sshd's `MaxAuthTries` (6): every
  connection names one key with `IdentitiesOnly`. `infra-clan` writes it
  into each deploy address
  (`?IdentityFile=~/.cache/org-clan-keys/<sha256 of the file>.pub&IdentitiesOnly=yes`);
  `devenv/clan` copies `keys/*.pub` there with mode 0600 (ssh ignores a
  key file others can read).
- By hand, a `Host` block by name in home (`Host netsam-*`, `*.infra.external.systems`),
  never by address: home is public.
- The shell an agent runs in may point `SSH_AUTH_SOCK` at an empty agent;
  the 1Password one is `~/.1password/agent.sock`.
