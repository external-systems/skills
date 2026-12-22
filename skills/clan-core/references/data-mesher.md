# data-mesher, dm-dns and pki

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## data-mesher

data-mesher is clan's mesh file-distribution daemon — the runtime plumbing
under the experimental distributed-services stack (dm-dns, pki, and
clan-community's dm-pull-deploy / dm-wireguard-star). It is a separate
project: https://git.clan.lol/clan/data-mesher (Go; **experimental** — the
README states upstream is exploring a new architecture; v0.1.0 was the old
CRDT-based design).

### What it is

A daemon for distributing **cryptographically signed files** across a
mesh network where peers gossip directly (libp2p/memberlist cluster,
default port 7946; local HTTP API on 7331):

- **Files** are identified by name (regex `^[a-z0-9_]{1,255}(/[a-z0-9_]{1,255})*$`)
  and must be signed by an authorized ED25519 key.
- **No central server** — every peer independently verifies signatures.
- **Self-healing** — files propagate via periodic push/pull with random
  peers; conflict resolution by signature timestamp (newer wins).
- **Tombstones** — deletion is a signed delete record that gossips.
- **Per-file TTL** (ADR-0009) — the author can commit a `ValidFor` duration
  into the signed metadata; every node independently reaps the file once
  `SignedAt + ValidFor` passes (no tombstone needed; tolerant of clock
  skew). This powers heartbeat-style announcements.
- **Static allowlists** — `dm.toml [files]` maps file name → list of
  base64 ED25519 signer pubkeys; only listed, validly signed files sync.
- **Signed namespaces** (ADR-0008) — a file path `{namespace}/{url-encoded
  signer pubkey}` is authorized automatically when the signer holds a
  certificate signed by the network key. Lets nodes publish under their own
  namespace without per-file config.

Upload flow: the client signs `content + filename + timestamp (+TTL)` and
POSTs to any node's HTTP API; the node verifies against the allowed
signers and gossips the signature; peers fetch, verify, and store locally.

CLI (package `data-mesher`):

```bash
data-mesher generate keypair|network|identity-key|signing-key
data-mesher peer id <identity.pub>            # derive libp2p peer ID
data-mesher certificate sign|verify           # network-key-signed node certs
data-mesher file update <path> --url http://localhost:7331 --key <priv> --name <file>
data-mesher file delete ...
data-mesher server
```

NixOS module (from the data-mesher flake,
`inputs.data-mesher.nixosModules.default`):
`services.data-mesher.{enable, package, user, group, openFirewall,
pluginDirectories, settings}` — `settings` is freeform TOML rendered to
`dm.toml` (`log_level`, `state_dir`, `cluster.{port,bootstrap_peers,push_pull_interval,interfaces}`, `http.{port,interface}`,
`network.{id,files,namespaces}`, identity key/cert paths).

data-mesher's own docs live in its repo: `docs/site/` (mkdocs) and the
ADRs in `docs/site/decisions/` — ADR-0002/0007 (CRDT → files),
ADR-0008 (signed namespaces), ADR-0009 (per-file TTL) tell you why it
looks the way it does. Key source: `pkg/model` (signature, name rules),
`pkg/state` (file/signature store, TTL sweeper), `pkg/crypto`
(keypairs, certificates), `cmd/` (CLI).

### The `dataMesher` export interface

clan-core centrally defines the interface
(`modules/clan/export-modules/data-mesher.nix`) that services use to
declare what the mesh should carry:

- `dataMesher.files` — attrsOf (listOf str): file name → base64 ED25519
  signer pubkeys. Merged across **all** exports in the clan, so any service
  can add its file to the mesh's allowlist.
- `dataMesher.namespaces` — listOf str: authorized signed namespaces,
  likewise merged fleet-wide.

### The `data-mesher` clanService

`clanServices/data-mesher` (experimental) wires the daemon into the
inventory. Roles: `default` (mesh node) and `bootstrap` (initial gateway).
The v1 `admin`/`peer`/`signer` roles are removed — assigning them fails
the eval with a migration message. Per instance:

- **vars generators** (this is the integration masterpiece — study it):
  - `data-mesher-network` — `share = true`; an ED25519 **network keypair**:
    the mesh's root of trust. `network.key` has `deploy = false` (signing
    input only); `network.pub` is public and **is the network ID** every
    file is signed for.
  - `data-mesher-node-identity` — `dependencies = ["data-mesher-network"]`;
    per-machine identity keypair, `peer.id` (libp2p ID from the pubkey),
    and an **identity certificate** signed by the network key
    (`data-mesher certificate sign --validity ${settings.certificateValidity}`,
    default `2160h`/90 days — regenerate before expiry). Secret files are
    owned by the daemon's user/group.
- **bootstrap peers** — machines in `roles.bootstrap.machines` are turned
  into libp2p multiaddrs via `clanLib.getPublicValue` of each machine's
  `peer.id`: `/dns/<name>.<domain>/tcp/<port>/p2p/<peerID>`, merged with
  `roles.default.settings.extraBootstrapPeers`. Assertion: at least one
  bootstrap peer must exist.
- **file authorization** — the service folds every `dataMesher.*` export in
  the clan together with role settings `network.files` /
  `network.namespaces` and writes them into `dm.toml`, so cooperating
  services (dm-dns below) get their files synced without any config here.
- Settings: `logLevel`, `port` (7946), `certificateValidity`, `interfaces`,
  `network.files`, `network.namespaces`, `extraBootstrapPeers`. HTTP is
  bound to `lo:7331` (loopback-only API; push from the machine itself).

### The `dm-dns` clanService — distributed internal DNS

`clanServices/dm-dns` (experimental) gives every machine fleet-internal
name resolution for `<endpoint>.<clan domain>`:

- `manifest.exports.inputs = ["endpoints"]` — it **consumes** the
  `endpoints` export (each service publishes `endpoints.hosts` for its
  public names); every internal host becomes a CNAME to
  `<machine>.<domain>`.
- Role `push` — holds the shared `dm-dns-signing-key` vars generator
  (data-mesher signing keypair) and **exports**
  `dataMesher.files."dns/cnames" = [ signing.pub ]`, authorizing its zone
  file on the mesh. Ships a `dm-send-dns` helper that signs and uploads
  `dns/cnames` to the local data-mesher.
- Role `default` — every machine: generates the shared `dm-dns` zone file
  (public var; `validation.zoneContent` forces regeneration when exports
  change), runs **unbound** on `127.0.0.1:5353` including
  `/var/lib/data-mesher/files/<network>/dns/*` (the mesh-delivered zone),
  with a `systemd.path` watching that directory to reload unbound on
  updates; **systemd-resolved** routes `~<domain>` queries to unbound. Also
  pins nginx/caddy virtual hosts of internal endpoints to
  `clan.core.networking.internalListenAddresses`.
- Requires the `data-mesher` service on all machines and at least one
  `push` machine; combine with the `pki` service for TLS on the internal
  names. Ordering: generate vars (`clan vars generate`) before deploys,
  then run `dm-send-dns` on a push machine whenever endpoints change.

### The `pki` clanService

`clanServices/pki` (new in 26.05, stable) — internal TLS for clan
endpoints. Also `manifest.exports.inputs = ["endpoints"]`; derives the
machine's internal endpoint names from exports and generates per-endpoint
cert/key vars generators (`cert-<endpoint>`), wiring caddy/nginx TLS
directives. Together `dm-dns + pki` make `https://<service>.<domain>` work
fleet-wide.

### clan-community services built on data-mesher

- **`dm-pull-deploy`** — pull-based NixOS deployment through the mesh:
  `push`-role machines distribute a flake reference as a signed
  data-mesher file (`dm-send-deploy github:org/repo/<rev>`); `default`-role
  machines watch the file and auto-`nixos-rebuild`, reporting their
  deployed revision back for rollout tracking. An alternative to the
  FlakeHub/`fh apply` pull model that works without any central registry.
- **`dm-wireguard-star`** — WireGuard star topology with dynamic peers:
  the controller publishes a static (signing-key-authorized) file; peers
  announce themselves via **signed namespaces** and re-publish every 2
  minutes with a 10-minute TTL, so dead peers are reaped by the TTL
  sweeper and removed from the controller's `wg syncconf` config — no
  rebuilds to add/remove peers.

### Use cases and when to reach for it

- **Fleet-internal service discovery**: services export `endpoints.hosts`;
  dm-dns + unbound make names resolve on every machine; pki adds TLS.
  This is the modern replacement for hand-maintained `networking.hosts`.
- **Distributing small signed blobs** cluster-wide: configs, join tokens,
  zone files, deployment targets — anything where per-file signer
  allowlists (or cert-derived namespaces) are the right authorization
  model and eventual consistency is acceptable.
- **Dynamic membership / heartbeats**: TTL-signed files + namespace
  authorization give nodes a self-cleaning way to announce themselves
  (dm-wireguard-star pattern).
- **Air-gapped / registry-less pull deploys**: dm-pull-deploy.
- Not for: large files (gossip bandwidth), strongly consistent state, or
  secrets — use clan vars for secrets; data-mesher files are
  world-readable in `/var/lib/data-mesher` once synced (signature
  integrity, not confidentiality — pair with vars when content must stay
  secret).

The home repo does not run data-mesher yet; the natural fit is internal
DNS/TLS for services on the lan/wan machines (replacing hand-maintained
host entries) once the experimental label is acceptable.
