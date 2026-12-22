# Networking and how machines get updated

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## Networking and how machines get updated

### Reachability: networking services

Clan learns how to reach a machine through **networking services** —
configure several and the CLI tries them in priority order until one
connects (direct SSH fails → VPN → Tor fallback):

| Service | Priority | What |
|---|---|---|
| `p2p-ssh-iroh` | 3000 | NAT-traversing SSH over Iroh QUIC (experimental in 26.05, stable on main) |
| `internet` | 2000 | direct SSH via `settings.host` (+ `settings.port`, `settings.user` since 25.11) |
| `wireguard` | 1000 | WireGuard mesh, auto IPv6 |
| `zerotier` | 900 | ZeroTier mesh |
| `mycelium` | 800 | Mycelium overlay |
| `tor` | 10 | onion services, last resort |

**The order the CLI really uses** (`clan_lib/network/network.py`,
`get_best_remote`; `clan ssh` and `clan machines update` share it):

1. `inventory.machines.<m>.deploy.targetHost`, when set. It wins over
   every network: with it set, no network is ever tried.
2. The networks, highest `priority` first: for each that lists the
   machine as a peer, an SSH reachability test; the first that answers.
3. `clan.core.networking.targetHost` of the machine: the last fallback.

So to reach machines over a network, leave the inventory address unset
and keep the underlay address in `clan.core.networking.targetHost`.

A network is two exports of one service and instance: `networking`
(`priority`, `module`, default `clan_lib.network.direct`) at instance
scope and `peer` (`hosts`, `port`, `user`) per machine. The CLI reads
only those three peer fields: `peer.SSHOptions` is ignored, so a key
file or jump host comes from the operator's SSH configuration. A
kernel-routed VPN (Tailscale, WireGuard) uses the `direct` module. An
address is `user@host:port?Option=value`; an IPv6 literal goes in
brackets (`root@[2001:db8::1]`). The org's tailnet is such a network
(clanServices `headscale`, priority 2500, D129).

SSH agent forwarding (`clan.core.networking.forwardAgent` /
`inventory.machines.<name>.deploy.forwardAgent`) defaults to **off**; enable
per machine only when the build host needs your agent for private repos,
and consider deploy keys or token HTTPS instead.

### Deployment styles

Two styles are available; inventory, tags, and vars stay the source of
truth either way:

- **Pull-based (the home repo's style)** — CI publishes a release to
  FlakeHub; machines run the `apply-*` packages (`apply-now home`,
  `apply-and-reboot home` for a clean remote reboot). `fh apply` mechanics:
  the `determinate` skill. CI never SSH-pushes.
- **Push-based (`clan machines update <machine>`)** — direct SSH deploy
  from the operator box. 26.05 made updates safer: the new generation is
  registered in the bootloader **before** live activation, so a failed
  activation still leaves a bootable system (reboot to apply). Use
  `--no-check` to force past switch inhibitors, `--specialisation <name>`
  to activate a NixOS specialisation instead of the default. That also
  makes the specialisation the GRUB default until the next normal switch
  (reset: `/nix/var/nix/profiles/system/bin/switch-to-configuration boot`
  on the machine; [references/install.md](install.md)).

`clan.core.deployment.requireExplicitUpdate = true;` (set in
`flake-parts/nixosModules/clan.nix` in the home repo) excludes a machine
from `clan machines update` **with no machine argument** — so a stray
"update everything" fails to touch pull-deployed machines. A targeted
`clan machines update <machine>` still works.

`clan machines install <machine>` stays the first-time path: partitions
(disko), installs, bootstraps vars; after that, updates flow through the
chosen style.

**Owner rules for every install:** pass `--build-on local` (the build
then uses the local caches and remote builders), and run it from a PR
worktree, never `main` (install commits). A physical machine on the USB
installer gets `--phases disko,install` (no reboot back into the stick),
then a power off. Updates: `clan machines update <m> --build-host
localhost` (a target cannot fetch private inputs; `--upload-inputs`
only for a remote build host). Details, what install commits (vars, `facter.json`,
`installedAt`) and the full procedure:
[references/install.md](install.md).
