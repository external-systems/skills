# Clan repos: shared tooling and deploys

Every clan repo (home, the infra clans) takes its clan tooling from
external-systems/pkgs and copies none of it. Reference: pkgs' docs page
"Clan repos" (`documentation/docs/clan.md`). Read this before changing
how a clan repo builds, deploys or reaches its machines.

## What clanServices gives

| Piece | Gives |
|---|---|
| `clanServices.flakeModules.default` | the services' export interfaces and fleet checks; `packages.clan-cli` at the repo's `clan-core`; `checks.clan-core-pin` (it is the one clanServices pins); `checks.machine-<name>` with `org.clan.machineChecks = true` (right for a few servers, not for a fleet of desktops) |
| `clanServices.flakeModules.infra-clan` | an infra clan's clan from `infra.join`: tags, the deploy address, the provider's NixOS module (`infra.clan.providerModules`, hcloud: `nixosModules.hcloud-machine`), `infra.clan.machineModules` |
| `clanServices/devenv/clan` | `clan` (the root `.env.schema`'s sops key through `varlock run`), `deploy boot\|switch`, clan-cli build and completion, admin key copies, the `clan vars check` pre-push hook |

A missing piece is a clanServices PR, never a copy in the repo. The full
page: `documentation/docs/guides/clan-repos.md` there.

## Is a machine online

Check before a deploy, an `ssh` or a debugging session on another
machine, in this order, from the clan repo's devenv shell:

| Try | Tells | Mind |
|---|---|---|
| 1. `clan network ping <machine>` | whether it answers on SSH over a clan network, the way `deploy` and `clan ssh` reach it | Read the words `reachable` or `not reachable`: the exit code is 0 for both. An offline machine takes about 30 s; let it finish. It checks the port, not the login |
| 2. `tailscale status` | every tailnet node at once, with `offline, last seen ...`; instant, no 1Password | Only the tailnet; `-` or `idle` is online |
| 3. `clan ssh <machine>` | that the login works too | Opens a shell; for one command add `-c <command>` |

`clan network list` shows the networks and their peers, `clan network
overview` the state of all of them (slow when machines are offline).
"not found in any network" is a wrong name or a machine on no clan
network, not an offline one. A PC that is off is normal: say so and go
on with what does not need it, never retry in a loop.

## deploy

The default way to change a machine in every clan repo. `clan machines
update` by hand is only for what `deploy` cannot do (`--specialisation`,
`--no-check`).

```sh
deploy boot <machine>...       # ping it, build it, clan vars upload, nixos-rebuild boot, reboot, check
deploy switch <machine>...   # ping it, build it, clan machines update --build-host localhost, check
```

Per machine, one at a time, in the order given: check it is online
(`clan network ping`, else SSH to its own deploy address; no answer
stops before anything is built), build that machine's
system (a failure stops before anything changes), change it, then
check `/run/current-system` is what was built, or stop before the next.
The steps, the order, what a second run skips and how a failed build
behaves: pkgs' docs page "Clan repos", section "deploy"
(`~/external-systems/pkgs/documentation/docs/clan.md`), its one
description.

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

- The mode is always named; there is no default.
- `boot` (boot and reboot): the first deploy of a machine that booted
  the org image, the kernel, the boot loader, the network, and when in
  doubt. It refuses to reboot the machine it runs on.
- `switch`: a service, a package, a setting.
- Never `clan machines install` on a machine that booted the org image:
  it formats the disk.
- Who may run it is the repo's `AGENTS.md` (home: the owner gives the
  command; hetzner-infrastructure: agents, with the owner's approval).

## SSH keys and the 1Password agent

- An admin key's private half lives in 1Password, its public half in
  the repo (`keys/<environment>.pub` in an infra clan; public by
  nature).
- `infra.adminKeys.<environment>` (one key file or a list) is the one
  source of an admin key: stacks upload it, machines accept it, deploy
  addresses name it. How a key changes without a lockout: pkgs' docs
  page "Clan repos" (the same file), never a one-step swap.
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
