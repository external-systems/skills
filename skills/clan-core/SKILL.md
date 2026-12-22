---
name: clan-core
description: "Fleet management with clan-core: inventory (machines/instances/roles/tags), clanServices (roles, perInstance/perMachine, darwin), the experimental exports system, the clan CLI, vars secrets (sops/age backends), data-mesher integration (mesh file sync, dm-dns, pki, pull-deploy), networking/deployment model, VM testing, and clan-core's own contributing/style guides. Load when working on anything clan.* or consuming inputs.clan-core."
---

# clan-core

[Clan](https://docs.clan.lol) is a toolset for managing a fleet of NixOS (and
nix-darwin) machines declaratively from one flake. `clan-core` is the flake
input that provides that toolset: a flake-parts module (the `clan` option),
the `clan` CLI, a library of prebuilt clanServices, the vars secrets system,
and `clanLib`. Load this skill when a flake has a `clan-core` input.

Worked examples are from the home repo (`andrewthomaslee/home`) and the fleet
repo (`andrewthomaslee/borg`) — the patterns are generic; substitute your
repo's names.

Researched against clan-core `main` post-26.05 (commit `8b9fd720b`,
VERSION `unstable`; latest stable branch `26.05`). Where a feature is flagged
*experimental*, upstream explicitly reserves the right to change it without
migration.

## Where the docs are

The docs site is always built from `main` (unstable); stable releases get
versioned URL prefixes. Prefer `26.05` links for stable behavior and
`unstable` for main-only features — check `docs/src/releases/next.md` in the
clan-core checkout for what is about to change.

| Topic | URL |
|---|---|
| Docs home | https://docs.clan.lol · https://clan.lol/docs/26.05 |
| 26.05 release notes | https://clan.lol/docs/26.05/releases/26-05 |
| Next release notes (main) | https://clan.lol/docs/unstable/releases/next |
| Inventory intro | https://clan.lol/docs/26.05/guides/inventory/intro-to-inventory |
| Autoincludes | https://clan.lol/docs/26.05/guides/inventory/autoincludes |
| Using clanServices | https://clan.lol/docs/26.05/guides/services/intro-to-services-revised |
| Authoring a clanService | https://clan.lol/docs/26.05/guides/services/community |
| Service author reference (`clan_service` options) | https://clan.lol/docs/26.05/reference/options/clan_service |
| Exports guide | https://clan.lol/docs/26.05/guides/services/exports |
| Vars intro | https://clan.lol/docs/26.05/guides/vars/intro-to-vars |
| Vars concepts | https://clan.lol/docs/26.05/guides/vars/vars-concepts |
| Custom generators | https://clan.lol/docs/26.05/guides/vars/vars-custom-generators |
| age backend | https://clan.lol/docs/26.05/guides/vars/age/age-backend |
| sops internals | https://clan.lol/docs/26.05/guides/vars/sops/secrets |
| Vars troubleshooting | https://clan.lol/docs/26.05/guides/vars/vars-troubleshooting |
| Networking guide | https://clan.lol/docs/26.05/guides/networking/networking |
| flake-parts guide | https://clan.lol/docs/26.05/guides/flake-parts |
| CLI reference | https://clan.lol/docs/26.05/reference/cli |
| `clan` (flake) options | https://clan.lol/docs/26.05/reference/options/clan |
| `clan.core` (machine) options | https://clan.lol/docs/26.05/reference/clan.core |
| ADRs | https://clan.lol/docs/26.05/decisions |
| Source / issues / PRs (Gitea) | https://git.clan.lol/clan/clan-core |
| Community services | https://git.clan.lol/clan/clan-community |

In a clan-core checkout the same content is at `docs/src/` (guides,
reference, releases, decisions), and the CLI reference is generated from
`pkgs/clan-cli` (`clan_cli/cli.py` is the command registry —
`register_parser` functions per subcommand). Options reference pages are
generated from the Nix modules, so the module source is the ground truth:
`flakeModules/clan.nix` (flake option), `modules/clan/` (inventory, vars,
templates), `modules/inventoryClass/` (inventory schema),
`lib/inventory/distributed-service/` (service evaluation),
`nixosModules/clanCore/` (`clan.core.*` machine options).

## Route the task

Read only the reference a task needs.

| The task | Read |
|---|---|
| Register or consume a clanService, the tag-service pattern, core and community services | [references/services.md](references/services.md) (authoring one: the `clanservices` skill) |
| Exports between services, `clanLib` selectors, the strict-eval check | [references/exports.md](references/exports.md) |
| data-mesher, `dm-dns`, `pki`, pull deploys over the mesh | [references/data-mesher.md](references/data-mesher.md) |
| How the CLI finds a machine's address, networking services, `clan machines update` | [references/networking-deploy.md](references/networking-deploy.md) |
| A first install (`clan machines install`), what it commits | [references/install.md](references/install.md) |
| A `clan` command | [references/cli.md](references/cli.md) |
| Vars: generators, backends, files, permissions, `clan.core.*` options | [references/vars.md](references/vars.md) |
| VM tests of a service or a module that reads `clan.core.*` | [references/testing.md](references/testing.md) |
| A PR to clan-core, its docs style | [references/contributing.md](references/contributing.md) |

## What it adds to a flake

Plain `nixosConfigurations` already cover per-machine config. clan-core adds
the fleet layer on top:

- **Machine registry** — one `inventory` lists every machine, its SSH deploy
  target, and tags. Adding a machine is adding an entry, not a wiring change.
- **Tag-driven config** — services and config attach to tags
  (`pc`, `server`, `dev`, ...), not to machine names. A new machine with the
  right tags automatically gets the right config.
- **Cross-machine services** — clanServices are reusable units with roles
  and multi-instance support, resolved from the inventory. Since 25.11 they
  can target nix-darwin as well (`darwinModule` alongside `nixosModule`).
- **Build-time exports** — services publish facts (node addresses,
  interfaces, MTUs, endpoints) that other services consume during
  evaluation, not at deploy — see
  [Exports](references/exports.md#exports-and-the-strict-eval-check). Still experimental.
- **Secrets lifecycle** — vars generate, encrypt, store, and deploy secrets
  — see [clan vars](references/vars.md#clan-vars).
- **Operational tooling** — `clan machines update|install|create|ssh`, `clan
  vars`, `clan secrets`, `clan select`, `clan flash`, `clan backups`,
  `clan init`.

Clan follows a "clan as library" design ([ADR
02](https://clan.lol/docs/26.05/decisions/02-clan-as-library)): every piece
is importable on its own. It composes with flake-parts via flakeModules, so
the flake's other outputs (packages, devShells, checks) are unaffected.
Machines are evaluated statically from the inventory — clan never contacts a
machine to evaluate.

`machineClass` defaults to `"nixos"`; set `"darwin"` explicitly for Macs
(there is no auto-detection: NixOS and nix-darwin module systems differ).
`x86_64-darwin` was dropped in 26.05; only Apple-silicon darwin remains.

## How it works with flake-parts

```nix
# flake.nix
inputs = {
  # 26.05 archive (or /archive/main.tar.gz for unstable)
  clan-core.url = "https://git.clan.lol/clan/clan-core/archive/26.05.tar.gz";

  # one nixpkgs instance serves the whole graph. Following
  # clan-core/nixpkgs tracks the nixpkgs clan's own CI tests against;
  # following your own nixpkgs instead means you control the pin but
  # drop ahead of clan's testing. Pick one and stay consistent.
  nixpkgs.follows = "clan-core/nixpkgs";

  # clan-core is a flake-parts flake: reuse its instance instead of
  # carrying a second flake-parts.
  flake-parts.follows = "clan-core/flake-parts";
};
```

Community flake inputs must follow the same clan-core instance:
`inputs.clan-core.follows = "clan-core"` on the community input (the home
repo does this for `clan-community`).

```nix
# outputs — import the flake module, then configure under the `clan` option
{
  imports = [inputs.clan-core.flakeModules.default];
  clan = {
    meta.name = "my-clan";
    meta.domain = "my-clan.lol";
    # everything else: inventory, machines, modules, vars.settings, ...
  };
}
```

The `clan` option (a submodule of class `"clan"`, defined in
`modules/clan/top-level-interface.nix`) accepts, among others:

- `meta` — `name`, `domain` (both required, unique across the clans you
  manage), `description`, `icon`.
- `inventory` — the fleet: `machines`, `instances`, `tags` (see below).
- `machines.<name>` — per-machine NixOS/nix-darwin config modules (merged
  with the autoincluded `machines/<name>/` files).
- `modules` — registry of clanServices by scoped name
  (`"@org/name"`). Consumed via `inventory.instances.<i>.module.name`.
- `specialArgs` — extra args passed to every machine module system.
- `vars.settings` — clan-wide vars backend selection and options
  (`secretStore`, `recipients`, `age.externalStore`) — see [vars](references/vars.md#clan-vars).
- `templates` — clan templates (`clan templates`).
- `checks` — assertions that abort evaluation with a message when false.
- `deprecatedModules` — names of `modules` entries that are migration stubs
  for removed services: registered so inventory references produce a helpful
  error, skipped by docs/schema/CLI service listings.
- `pkgsForSystem` / `perSystem.<system>.clan.pkgs` — one global package set
  for all machines (performance; `nixpkgs.*` options ignored when set).
- `exportInterfaces` — **internal/hidden in current main**; the exports
  interfaces are now centrally defined in clan-core (see
  [Exports](references/exports.md#exports-and-the-strict-eval-check)).
- Outputs produced for you: `nixosConfigurations`, `darwinConfigurations`,
  `nixosModules."clan-machine-<name>"`, `darwinModules."clan-machine-<name>"`,
  and the internal-but-stable `clanInternals` interface the CLI evaluates.

The home repo keeps the tree modular instead of one inline `clan` block:

```nix
# flake-parts/default.nix
clan = {
  inventory = import (relativeToRoot "inventory.nix") {inherit customLib;};
  specialArgs = {inherit customLib inputs self;};
  # inherit exportInterfaces from a community service flake-module
  inherit ((import "${inputs.clan-community}/services/rancher/flake-module.nix" {}).clan) exportInterfaces;
};
```

and registers its services from `clanServices/*/flake-module.nix` files
(each `clan.modules."@andrewthomaslee/<name>" = ./default.nix;`, collected by
`clanServices/flake-module.nix`) — either way they land in `flake.clan.modules`.

## How clan evaluates a flake

- **Autoincludes** — every directory under `machines/<name>/` is
  auto-registered as a machine; `configuration.nix`,
  `hardware-configuration.nix`, `facter.json`, and `disko.nix` inside are
  imported automatically. Machine dirs need no import list.
- **`.clan-flake`** — sentinel file marking the repo root for the CLI and
  clan's Nix evaluation; falls back to `.git`, `.hg`, `.svn`, or `flake.nix`.
  `CLAN_DIR` must point at this root for the CLI (the home repo's devShell
  shellHook sets it via varlock).
- **`inventory.json`** — clan-managed install metadata at the repo root,
  merged into the inventory (currently carries `machines.<name>.installedAt`
  timestamps). Generated by clan tooling — never hand-edit (same class as
  `flake.lock`).
- **Git tree only** — clan evaluates machine configs and services from the
  git tree (`builtins.filterSource`-style restricted eval); untracked files
  are invisible. `git add` new files before evaluating.
- **Evaluation entry points** — machines are built by
  `nixpkgs.lib.nixosSystem` / `nix-darwin.lib.darwinSystem` with
  `modules = [ (config.outputs.moduleForMachine.<name> or { }) ]` plus
  `specialArgs = { inherit clan-core; } // config.specialArgs`. If
  specialArgs are not threaded through, machine evals die with
  `attribute '<arg>' missing` (see the circularity exception in the
  `nix-style` skill).

## The inventory

`inventory.nix` is the machine source of truth. Two-part mental model:

```nix
inventory = {
  machines = { ... };   # what exists
  instances = { ... };  # what runs on it
};
```

Upstream examples put everything in a `clan.nix` file; the option is
`clan.inventory`, so a repo may split it into its own `inventory.nix`
(dendritic style — the home repo does) or inline it.

### machines

```nix
inventory.machines = {
  nixos = {
    deploy.targetHost = "root@nixos";   # SSH address for clan deploy tooling
    tags = ["pc" "intel" "lan" "dev"];
  };
};
```

Per-machine options (`modules/inventoryClass/inventory.nix`):

- `deploy.targetHost` — SSH address (`user@host:port?SSHOption=value&...`),
  default null (local deploys only). Also settable per machine module as
  `clan.core.networking.targetHost`.
- `deploy.buildHost` — remote builder for `nixos-rebuild`; null = build on
  the target.
- `deploy.forwardAgent` — per-machine SSH agent forwarding override; null
  inherits `clan.core.networking.forwardAgent` (default **false** since the
  25.11→26.05 cycle — enabling it globally is a security decision).
- `machineClass` — `"nixos"` (default) or `"darwin"`.
- `installedAt` — unix timestamp set by the installer (lives in
  `inventory.json`).
- `tags` — membership labels, plus `name` / `description` / `icon` meta.

**Tags.** Clan provides built-in tags `all`, `nixos`, and `darwin` (by
`machineClass`); every other tag exists because machines list it.
`inventory.tags` can additionally define tags statically
(`inventory.tags.foo = ["machineA" "machineB"]`) or dynamically as a
function of the machines — with a recursion warning: never compute tags
from `machine.tags`. The home repo uses plain per-machine `tags`.

### instances

An instance puts a service to work: it names the service module and says
which machines fill which roles:

```nix
inventory.instances = {
  # one user account per person — same service, twice, via module.name
  netsa = {
    module.name = "users";
    module.input = "self";        # optional: which flake input provides it
    roles.default = {
      settings = {
        user = "netsa";
        share = true;
      };
      tags = ["netsa"];            # machines by tag ...
      extraModules = [(relativeToRoot "users/netsa")];
    };
  };
};
```

- **Roles** — each service defines its roles (`default` for uniform
  services, named roles like `client`/`server` for asymmetric ones). Assign
  machines by tag (`roles.<role>.tags = [...]`) or by name
  (`roles.<role>.machines."<name>" = {}`); both may be mixed and are unioned.
- **Settings** — `roles.<role>.settings` applies role-wide; per-machine
  `roles.<role>.machines.<name>.settings` merge on top. `= {}` means
  "include, nothing extra".
- **`module.name`** — the service module the instance uses. Defaults to the
  instance's attribute name; set it to reuse one service in several
  instances (e.g. `user-sally` and `user-fred`, both `module.name =
  "users"`). Not every service supports multi-instance — check its docs.
- **`module.input`** — flake input providing the module: `"self"` for
  repo-local services, an input name for community flakes; unset/null means
  clan-core's own library (`users`, `sshd`, `wifi`, `borgbackup`, ...).

## Gotchas

- **`git add` before eval** — clan evaluates machine configs and services
  from the git tree; untracked files are invisible to Nix.
- **`inventory.json` is clan-managed** — regenerated by tooling; never
  hand-edit (same class as `flake.lock`, `disko.nix`, `facter.json`).
- **Tags must resolve** — a role assigned by tag matches only machines
  carrying that tag; keep tag sets consistent between `machines` and
  `instances`, or config silently applies to nothing.
- **Export options need a default** — an export-interface option without a
  `default` (unset by some exporter) passes all static gates and only
  throws when the clan CLI deep-evaluates exports during `install/update`;
  gate it with `checks.clan-exports-strict-eval`
  (see [Exports](references/exports.md#exports-and-the-strict-eval-check)).
- **Don't `--json` the interfaces** — `nix eval .#clan.exportInterfaces
  --json` can never pass: clan's `apply` wrap embeds `mkOption` functions
  in the applied value. Evaluate interfaces through clan's submodule wrap
  instead (the borg repo's `clan-export-interfaces-strict-eval` does
  this); serialize only `clan.exports`. Note `clan.exportInterfaces` is
  internal/hidden on main — custom interfaces are experimental surface.
- **Machine-eval arg circularity** — machine modules get args via
  `clan.specialArgs`, but a module's *config value* cannot use them (see
  the `relativeToRoot` exception in the `nix-style` skill).
- **`deployment.requireExplicitUpdate`** — the home repo sets it
  (`flake-parts/nixosModules/clan.nix`) so pull-deployed machines are
  excluded from bare `clan machines update` (no args); targeted updates
  still work.
- **Backend selection is clan-level** — `clan.vars.settings.secretStore`;
  machine-level `clan.core.vars.settings.secretStore` is deprecated (the
  machine asserts consistency when it can see the clan config). Everything
  under `clan.core.vars` (recipients, age locations) is experimental and
  may change without migration.
- **`users` service prompts** — on main, `roles.default.settings.prompt`
  defaults to `false` (random passwords are generated); set `prompt =
  true` to keep being asked. Existing generated passwords are unaffected.
- **`sshd` issues host certificates by default** — since 26.05 the CA is
  always set up and `meta.domain` is the cert search domain; on first
  upgrade expect `File 'id_ed25519.pub' of generator 'openssh-ca' does not
  exist` — run `clan vars generate` and redeploy.
- **Switch inhibitors are not failed deploys** — since 26.05 the
  generation is bootloader-registered before activation; when live
  activation is inhibited (e.g. dbus-broker switch), reboot applies it.
  `--no-check` forces through.
- **SSH agent forwarding defaults off** — deployments relying on forwarded
  agents for private git inputs must set `deploy.forwardAgent` (inventory
  per machine or `clan.core.networking.forwardAgent`) or use deploy
  keys/token HTTPS.
- **Never touch secrets state by hand** — manage admin users/groups with
  `clan secrets`, service values with `clan vars`; manual `clan secrets
  set/remove` can break vars integrity.
