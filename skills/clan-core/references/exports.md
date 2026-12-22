# Exports and the strict-eval check

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## Exports and the strict-eval check

ClanServices exchange facts **at build time** through exports *(still
experimental as of 26.05+)*: a service publishes values (node IPs,
interface names, MTUs, endpoints, auth material) and consumer services
select them during evaluation instead of hardcoding addresses in settings.

### Publishing

A service declares which export interfaces it may emit in
`manifest.exports.out`, then publishes values with `mkExports` (available
in the args of `perInstance` and `perMachine`); instance-/service-scoped
facts go in a top-level `exports` attribute keyed with
`clanLib.buildScopeKey`. `mkExports` scopes every key under the emitting
context (`service:instance:role:machine`) and scope ownership is enforced
at eval (a service writes only its own service scope; `perInstance` only
its instance scope; `perMachine` only its machine scope; an unregistered
interface name in `manifest.exports.out` throws with the available ones).
The full write-side pattern — with the borg repo's `lan` service as the
worked example — lives in the `clanservices` skill (§10).

### Built-in export interfaces

Since the 25.11→26.05 refactor the interfaces are centrally defined in
clan-core (`modules/clan/export-modules/`), and the built-in set is:

| Interface | Emits |
|---|---|
| `peer` | SSH-reachable hosts (`hosts` list of plain strings or var references), `name`, `port`, `user`, `SSHOptions` |
| `networking` | `interface`, `mtu`, `priority`, IP addresses |
| `endpoints` | service endpoints (new in 26.05) |
| `auth` | credentials/identity (new in 26.05) |
| `generators` | var-generator references (new in 26.05) |
| `dataMesher` | data-mesher overlay facts (new in 26.05) |

Custom interfaces were registered via `clan.exportInterfaces.<name>`; that
option is now **internal/hidden** in main (still settable — the home repo
inherits a community one — but treat it as experimental surface).

### Consuming

Consumers receive the whole exports tree and select with `clanLib` helpers.
Export keys are `service:instance:role:machine` scope strings; never touch
the raw keys — always go through `clanLib`:

- `clanLib.parseScope "svc:inst:role:machine"` →
  `{serviceName, instanceName, roleName, machineName}`.
- `clanLib.buildScopeKey {serviceName = "..."; ...}` → scope string (empty
  parts = `""` = wildcard level).
- `clanLib.selectExports (scope: scope.serviceName == "lan") exports` —
  predicate over the parsed scope; returns the matching subset keyed by
  scope string.
- `clanLib.getExport {serviceName = "lan"; machineName = "...";} exports` —
  one scope; throws with the full scope breakdown and available exports if
  missing.

```nix
# a consumer reading the borg repo's lan exports (condensed)
{
  exports,
  machine,
  ...
}: let
  # every machine's peer hosts in the named lan instance
  lanPeers = clanLib.selectExports
    (scope: scope.serviceName == "lan" && scope.instanceName == settings.network)
    exports;

  # one machine's netif export
  myNetif = clanLib.getExport {
    serviceName = "lan";
    instanceName = settings.network;
    machineName = machine.name;
  } exports;
in {
  # ...
}
```

**Every export-interface option needs a `default` — or every exporter must
set it.** An option left undefined passes every other static gate
(formatter, lint, machine evals, VM tests) and only explodes when the clan
CLI deep-evaluates the exports tree during `clan machines install/update`
(via `clan select 'clan.?exports'`): "accessed but has no value defined",
mid bring-up, on the operator box. This exact failure motivated the check
below.

### The strict-eval check

Force the same deep evaluation inside `nix flake check` so an undefined
export leaf surfaces as a red check instead of a deploy-time failure:

```nix
# flake-parts/checks.nix — pattern from andrewthomaslee/borg
{
  self,
  ...
}: {
  perSystem = {pkgs, ...}: {
    checks.clan-exports-strict-eval = pkgs.runCommand "clan-exports-strict-eval" {
      # exportsJson forces every export leaf at *eval* time: checks are
      # evaluated (not built) by `nix flake check`, so a throw in the
      # toJSON fails the check — the same deep eval `clan machines
      # install/update` performs via `clan select 'clan.?exports'`.
      exportsJson = builtins.toJSON self.clan.exports;
    } "touch $out";
  };
}
```

Add the check once any service sets `manifest.exports.out` — with no
exports, `self.clan.exports` is empty and the check passes trivially.
Serialize only `clan.exports`; do not `--json` the interfaces (see
Gotchas).
