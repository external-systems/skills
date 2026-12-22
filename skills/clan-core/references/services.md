# clanServices: the operator view

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## clanServices

clanServices are clan's service model (the successor to `clanModules` —
see the migration guide). A service is a module with `_class =
"clan.service"`, declaring a manifest, roles, and the NixOS/darwin config
each role applies. **Authoring or editing a service (argument contracts,
manifest fields, multi-instance namespacing, exports writes, vars inside
services, testing, upstreaming): load the `clanservices` skill** — this
section is the operator view: what services are, how they get registered,
and how to consume them from the inventory.

```nix
# clanServices/machine-type/default.nix (shape only — the clanservices skill has the full contract)
{
  _class = "clan.service";
  manifest = {
    name = "machine-type";
    description = "Machine classification/profiles";
    readme = "...";              # or builtins.readFile ./README.md
    categories = ["..."];
    maintainers = ["..."];      # since 25.11
    exports.out = ["peer"];     # only if the service exports (see Exports)
  };

  roles = {
    pc = {
      interface = {lib, ...}: {          # role-wide settings options
        options.someSetting = lib.mkOption {type = lib.types.str;};
      };
      perInstance = {
        instanceName,
        settings,
        machine,
        roles,
        meta,
        ...
      }: {
        nixosModule = ./pc.nix;          # config for machines in role pc
        # darwinModule = ./pc-darwin.nix;  # since 25.11
      };
      description = "Personal Computer";
    };
  };

  # common configuration for every machine of every instance
  perMachine = {instances, machine, meta, ...}: {
    nixosModule = {self, inputs, lib, pkgs, ...}: {
      imports = [self.nixosModules.default];
    };
  };
}
```

Key facts for using services (authoring depth lives in the `clanservices`
skill):

- **Roles** — each service defines its roles (`default` for uniform
  services, named roles like `client`/`server` for asymmetric ones);
  instances assign machines to roles by tag or name, with role-wide and
  per-machine settings that merge on top.
- **`roles.<role>.interface`** — the machine-agnostic option declarations
  that `roles.<role>.settings` in the inventory targets. `perInstance` runs
  per (instance × machine of that role) and returns the `nixosModule` /
  `darwinModule` (25.11+) applied to that machine; inside it, normal
  NixOS-module rules apply (import repo modules, declare vars generators).
- **Registration** — the service lives at a repo path and is registered in
  `flake.clan.modules` under a scoped name: home repo convention
  `@andrewthomaslee/<name>` (each `clanServices/<name>/flake-module.nix`),
  upstream core services bare names, community unprefixed. Inventory
  instances then set `module.name` / `module.input = "self"`.

`clanServices/` sits at the repo root, **not** under `flake-parts/` —
import-tree loads `flake-parts/*.nix` as flake-parts modules, while clan
imports clanServices from the paths registered in `flake.clan.modules`.
Mixing them up double-loads or mis-classifies modules.

### The tag-service pattern

The home repo attaches config to tags with one clanService whose roles are
the tags themselves:

```nix
# clanServices/tags/default.nix
{
  _class = "clan.service";
  manifest.name = "tags";
  roles = {
    dev   = {perInstance.nixosModule = ./dev.nix; description = "Dev Computer";};
    intel = {perInstance.nixosModule = ./intel.nix;};
    lan   = {perInstance.nixosModule = ./lan.nix;};
    wan   = {perInstance.nixosModule = ./wan.nix;};
  };
}
```

```nix
# inventory.nix — each role is offered to machines carrying that tag
tags = {
  module.input = "self";
  module.name = "@andrewthomaslee/tags";
  roles = {
    dev.tags.dev = {};
    intel.tags.intel = {};
    lan.tags.lan = {};
    wan.tags.wan = {};
  };
};
```

`lan.nix` just sets `hostSpec.networking.lan.enabled = true`. The payoff:
tagging a machine in the inventory (`tags = ["lan" "dev"]`) pulls in all its
config — no service edit, no machine edit beyond the tags.

### Core services (26.05)

`admin` (deprecated), `borgbackup`, `certificates`, `data-mesher`,
`dm-dns` *(new)*, `dyndns`, `emergency-access`, `garage`, `hello-world`,
`importer`, `installer` *(new, experimental — turn a machine into an
install image)*, `internet`, `kde`, `localbackup`, `matrix-synapse`,
`monitoring` (new client/server roles; telegraf removed), `mycelium`,
`ncps` *(new — nix binary cache proxy)*, `p2p-ssh-iroh` *(new; stable on
main)*, `packages`, `pki` *(new — static certificates)*, `sshd`, `syncthing`,
`tor`, `trusted-nix-caches`, `users`, `wifi`, `wireguard`, `yggdrasil`,
`zerotier` (reworked for multi-instance; `clan.core.networking.zerotier.*`
removed). `coredns` moved to clan-community.

### Community services

Community flakes (e.g. [clan-community](https://git.clan.lol/clan/clan-community))
add more; they must follow the repo's clan-core input. The home repo imports
a community service's interface directly:

```nix
# inherit exportInterfaces from a community service flake-module
inherit
  ((import "${inputs.clan-community}/services/rancher/flake-module.nix" {}).clan)
  exportInterfaces
  ;
```
