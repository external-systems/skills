# clan vars and clan.core options

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## clan vars

Vars are clan's secrets and generated-values system. A **generator** is a
named unit that produces one or more **files** — by prompting the operator,
by running a script, or both, possibly consuming other generators as
dependencies. Files marked secret are encrypted at rest in the repo and
decrypted on the target machine at activation; public files (public key
halves, certs metadata) are stored as plain `value` files. Secrets are
never in Nix source, never plaintext in the store, and the encrypted copies
live **in the flake repo** (unless the age external store is used), so a
checkout is self-contained.

### Backends

`clan.vars.settings.secretStore` selects the backend **at clan level**
(`"sops"` default, `"password-store"`, `"age"`, `"custom"`). Setting the
backend per machine (`clan.core.vars.settings.secretStore`) is deprecated
and only consistency-checked.

- **sops** (default): sops + age recipients; integrates with sops-nix on
  machines. Admin identity at `~/.config/sops/age/keys.txt` (or
  `SOPS_AGE_KEY` / `SOPS_AGE_KEY_FILE`).
- **age** *(experimental in 26.05; default for new `clan init` clans on
  main)*: pure age encryption, machine keypairs with key indirection —
  each machine gets an age keypair whose private key is encrypted to your
  admin recipients; secrets are encrypted to the machine public keys. User
  key rotation re-encrypts only machine keys, not every secret. Identity
  discovery: `$AGE_KEY`, `$AGE_KEYFILE`, `~/.config/age/identities`,
  `~/.config/sops/age/keys.txt`, `~/.age/key.txt`. Recipient config
  (experimental): `vars.settings.recipients.default` (fallback) and
  `vars.settings.recipients.hosts.<machine>` (do not combine — host
  entries replace the default). Encrypted store layout: `secrets/age-keys/
  machines/<machine>/{pub,key.age}` + `secrets/clan-vars/...`;
  `clan.core.vars.age.secretLocation` is where the target receives them
  (default `/etc/secret-vars`). `vars.settings.age.externalStore = true` +
  `$CLAN_AGE_STORE_DIR` keeps the store out of a public repo (commits go
  to that dir's git if it is one).
- **password-store**: pass-compatible store; passage (age-based) is the
  default command (`passPackage` option removed — use
  `vars.settings.password-store.passCommand`).
- Removed: `fs`, `vm` (26.05).

Decryption phases (both sops and age, paths differ slightly): `users` →
before user/group creation (`/run/secrets-for-users` on sops,
`/run/user-secrets` on age), `partitioning` → before disko,
`activation` → before nixos-rebuild/install, `services` → runtime
(`/run/secrets`). Secrets sit on tmpfs and are re-decrypted each boot.

### Declaring generators

Declared in NixOS module land, anywhere a module evaluates (the home repo
declares them in `flake-parts/nixosModules/*.nix`, next to the config that
consumes them):

```nix
# prompt-only generator: value comes from the operator, stored once
clan.core.vars.generators.tailscale = {
  share = true;                       # one var under vars/shared/
  prompts.auth_key.persist = true;    # keep the answer across regenerations
};

services.tailscale.authKeyFile =
  config.clan.core.vars.generators.tailscale.files.auth_key.path;
```

```nix
# script generator: runs in a sandbox, writes files to $out
clan.core.vars.generators."storagebox-ssh-${cfg.boxUser}" = {
  share = true;
  files.ssh-private-key = {};                 # secret (default)
  files.ssh-public-key.secret = false;        # public var, stored as value
  runtimeInputs = with pkgs; [openssh];
  script = ''
    mkdir -p $out
    ssh-keygen -t ed25519 -f $out/ssh-private-key -N "" -C "${cfg.boxUser}-storagebox"
    mv $out/ssh-private-key.pub $out/ssh-public-key
  '';
};
```

Generator anatomy (`modules/clan/export-modules/generic-generator.nix` +
`nixosModules/clanCore/vars/`):

- `share = true` — store one copy under `vars/shared/` (vars many machines
  consume) instead of per-machine copies; generated once for the first
  machine that needs it.
- `files.<name>` — declared outputs; the script must produce exactly these
  under `$out`. Per file:
  - `secret = true` (default) encrypts; `false` stores plaintext.
  - `owner` (default `"root"`), `group` (`"root"` on NixOS, `"wheel"` on
    darwin), `mode` (`"0400"`, 4-digit octal).
  - `neededFor` — `"services"` (default), `"users"`, `"activation"`,
    `"partitioning"` (see phases above; `owner`/`group` forced root for
    `users`, e.g. `hashedPasswordFile`).
  - `deploy = false` — do not ship to the target; use the file only as an
    input to other generators.
  - `restartUnits` — sops-nix only, NixOS only; throws on darwin. For
    services, upstream recommends systemd `LoadCredential=` instead of
    owner/group tricks for non-root services.
- `prompts.<name>` — ask the operator; available to the script as
  `$prompts/<name>`. `persist = true` stores the answer as a secret file;
  `description`, and (via the display module) prompt display options.
- `dependencies = [ "<generator>" ... ]` — other generators whose outputs
  appear as `$in/<generator>/<file>`; forms a DAG (CA chains, cluster
  tokens).
- `validation = {...}` — attrs (bool/int/str, no lists) that invalidate
  the generated values when changed (hashed into `validationHash`); use to
  force regeneration on config changes.
- `runtimeInputs` / `script` — the computation half. Since 26.05,
  interactive prompts **reuse the previous value by default**; a value
  only changes when you pass `--regenerate` (prevents clearing a secret by
  pressing enter).

Two generators with the same name from different modules must merge —
declare with `config.clan.core.vars.generators = lib.mkMerge (...)` (the
home repo does that in `github-mcp.nix`, where generators are conditionally
created per user).

**Deployment permissions (hard-won, verified against clan-core).** sops-nix
deploys secret files `root:root 0400` under `/run/secrets.d/<gen>/vars/...`,
and every directory in that chain is `root:keys 0710` — so a non-root
service user cannot read (or even traverse to) a secret unless you do both
of:

1. add the service user to the `keys` group (directory traversal), and
2. tag the generator file with `owner`/`group`/`mode` (clan maps these onto
   `sops.secrets`, which chowns the deployed file).

A secret that must be readable by ordinary users (a machine-wide client
identity, a shared TLS bundle) cannot live under `/run/secrets` at all:
override `path` on the clan-mapped `sops.secrets` entry to materialize a
real copy elsewhere (e.g. `/etc/...`), and set a readable `mode` on the
generator file. Two traps: guard the override with
`builtins.pathExists "<dir>/vars/.../<file>/secret"` (clan's own filter —
defining the entry before the var is generated points it at the dummy
sopsFile), and never read `config.sops.secrets` from inside a
`sops.secrets` definition (infinite recursion — the membership check must
not come from the option you are defining). `environment.etc` is not an
alternative: it symlinks the `/run/secrets` target (mode ignored on
symlinks, target unreadable). Reference implementation:
`flake-parts/nixosModules/openshell-gateway.nix` in the home repo.

### Storage layout (sops backend)

Encrypted vars are committed to the flake repo:

```
vars/
├── shared/
│   └── openssh-ca/
│       ├── ssh_host_ed25519_key.pub/value   # public: plaintext
│       └── ssh_host_ed25519_key/secret      # secret: encrypted
└── per-machine/
    └── nixos/
        └── <generator>/
            └── <file>/(secret|value)
```

The `vars/` directory belongs to clan tooling. Never hand-edit an encrypted
`secret` file — create or rotate values through the CLI. (The age backend
adds the `secrets/age-keys` + `secrets/clan-vars` trees described above.)

### Consuming a var

Read generated files through the generator's file options:

```nix
services.tailscale.authKeyFile =
  config.clan.core.vars.generators.tailscale.files.auth_key.path;
```

- `.path` — a store path materialized at build time (throws a helpful
  "Try running 'clan vars generate' first" if the file is missing).
- `.value` — plaintext content, **only for non-secret files** (throws for
  secrets).
- `.exists` — whether a non-secret file exists (throws for secrets — the
  existence of an encrypted file cannot be checked at eval time).
- `clanLib.getPublicValue {generator, machine, file, flake;}` — read a
  public value from the in-repo backend, returning `null` when absent
  (service-side consumption without store paths).

Never copy a var's value into config; always reference `.path` so the
encrypted-in-repo / decrypted-on-target model holds.

### Workflow

```bash
# 1. after adding a service or generator: generate missing vars
clan vars generate <machine>          # prompts; empty input auto-generates

# 2. inspect
clan vars list <machine>              # secrets shown as ********
clan vars get <machine> <generator>/<file>   # decrypt and print one value
clan vars check [machines...]         # verify all vars exist (all machines if none given)
clan vars fix [machines...]           # bulk-regenerate missing/invalid vars

# 3. deploy (or push vars directly)
clan machines update <machine>        # home repo: fh apply instead
clan vars upload <machine>            # push generated vars to a machine

# 4. migrate / rotate
clan vars generate <machine> --generator <name> --regenerate
clan vars export / clan vars import   # decrypted dumps and backend migration
```

- `clan vars generate` is idempotent — existing vars are skipped; rerun
  after adding a generator. Missing vars are also auto-generated as part of
  `clan machines update`.
- `clan vars export` → change `secretStore` → `clan vars import` is the
  documented backend-migration path; delete the unencrypted dump after.

### CI and scripted use

- CI needs the admin age key as `SOPS_AGE_KEY` (sops backend) to decrypt
  vars. This repo exports it via varlock from `.env` in the devShell
  shellHook; on GitHub Actions, store it as a secret and set the env var
  directly. With the age backend, CI gets its own recipient key added to
  `vars.settings.recipients`.
- When a machine key is extracted into CI, mask it
  (`echo "::add-mask::$KEY"` in Actions) so it never lands in logs.
- One-shot provisioning with the sops backend: extract the machine age key
  (`clan secrets get <machine>-age.key`), inject it into a fresh VM
  (e.g. terraform cloud-init writes `/var/lib/sops-nix/key.txt`), and the
  machine decrypts everything on first boot — no manual secrets-upload step.
  See the borg repo docs (`documentation/docs/clan/sops.md`).

### `clan.core` machine options related to vars

`clan.core.vars.generators` (above); `clan.core.vars.settings` (backend,
deprecated at machine level); `clan.core.vars.age.secretLocation`;
`clan.core.vars.enableConsistencyCheck` (on by default when the machine can
see the clan config).

## Other `clan.core.*` options on machines

From `nixosModules/clanCore/`:

- `clan.core.settings` — read-only view of the clan: `directory`, `name`,
  `domain`, `tld`, `icon`, `machine.{name,icon,description}`. In tests,
  import `inputs.clan-core.nixosModules.clanCore` and set
  `clan.core.settings = {directory = self; machine.name = "<test>";}` so
  vars-to-sops wiring evaluates.
- `clan.core.networking` — `targetHost`, `buildHost` (both also settable
  from the inventory `deploy.*`), `forwardAgent`,
  `internalListenAddresses`, `extraHosts` (darwin /etc/hosts via launchd).
- `clan.core.deployment.requireExplicitUpdate` — see
  [Deployment styles](networking-deploy.md#deployment-styles).
- `clan.core.state.<name>` — state folders for `clan backups`
  (`folders`, `preBackupScript`, `postRestoreScript`, ...).
- `clan.core.image.*` — installer images (ISO/...), e.g. the `installer`
  service and `clan.core.image.iso.addFilesScript` (26.05).
- `clan.core.clanPkgs` — mostly removed in 26.05 (downstream-only packages
  like `zerotier-members`, `zerotierone` remain).
