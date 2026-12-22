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
Machines are built one by one, not all first: when a build fails,
the machines before it already run the new system. Fix it and run the
same list again: a machine that already booted the build is not
rebooted. `check` builds every machine of an infra clan before a
merge.

It finds the address in the clan CLI's own order and turns its
`?Option=value&...` into ssh options:

1. the inventory's `deploy.targetHost`, when set (it wins over every
   network; infra clans set it through `flakeModules.infra-clan`);
2. the exported clan networks, highest priority first, the first peer
   that answers on SSH: the tailnet (clanServices `headscale`, 2500,
   D129), then clan-core's `internet` (2000);
3. the machine's `clan.core.networking.targetHost`.

home sets no inventory address: its machines are reached over the
tailnet, euc-hel-0 also over `internet`, and each home PC falls back to
a fixed address in a private IPv6 prefix on the home LAN
(`secrets.hosts.<m>.addresses.lan-fixed`, home
`flake-parts/nixosModules/deploy-address.nix`). A machine that was never
deployed with that module has no fixed address yet: it is reachable
over the tailnet only. The operator's machine must be on the tailnet,
or on the home LAN with an address in that prefix.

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
- `infra.adminKeys.<environment>` (flakeModules.terranix) is one key file or a list:
  every machine accepts all of them for root (set from the repo at
  each deploy), the deploy address names the first. The key a server
  gets from its provider at first boot only lets the first deploy in.
  To change the admin key: list the new key second and deploy every
  machine; then put it in the agent, list it first, drop the old one
  and deploy again. Never swap the single key in one step: no machine
  would accept the new address.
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
