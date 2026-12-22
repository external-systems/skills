# Testing clanServices with NixOS VM tests

Part of the `clan-core` skill ([SKILL.md](../SKILL.md)).

## Testing clanServices with NixOS VM tests

clanServices are plain NixOS config in the end, so the hermetic VM-test
harness tests them directly. **Authoring eval/VM tests for a service you
are writing (nix-unit, `clan.nixosTests`, `update-vars`, `clanLib.clan`
throwaway clans): the `clanservices` skill, §17.** This section covers
testing the home repo's own modules through its VM-test harness. The test
file imports the repo's
`nixosModules.default` (not the clan machinery) and flips the `hostSpec.*`
options the service's `perInstance`/`perMachine` modules would set — see
the external-systems skill's `references/vm-tests.md` for the full hermeticity rule, the `vm-test` runner
and the agent loop. The clan-specific additions:

- Import `inputs.clan-core.nixosModules.clanCore` and set minimal
  `clan.core.settings = {directory = self; machine.name = "<test>";}`
  when the module under test reads `clan.core.*` (the opencode test does
  this so vars-to-sops wiring evaluates).
- Give the test machine sshd so clan's sops backend can derive its age key
  from the SSH host key (no provisioned key exists for a non-inventory
  test VM).
- Fake secrets as `/etc` plain files with an option override pointing at
  them (`patFile = "/etc/vm-github-pat"`-style) instead of real clan vars.

Prefer a module switch over faking clan vars: modules'
`hostSpec.services.openshell.gateway` takes `provisionSecrets = false`
plus explicit secret-file options, which a test points at fakes built
with `runCommand`.

Upstream's own patterns (in a clan-core checkout):

- VM tests live in `checks/<name>/default.nix`, registered in
  `checks/flake-module.nix` via `self.clanLib.test.baseTest ./<name>
  nixosTestArgs`, exported as `checks.x86_64-linux.<name>`.
- Services with vars need generated test vars first:
  `nix run .#checks.x86_64-linux.<name>.update-vars`, then
  `nix run .#checks.x86_64-linux.<name>`. The `clan.directory` option
  decides where vars are written and read.
- Cheaper tiers: NixOS container tests, pytest unit tests under
  `pkgs/clan-cli` (`pytest`), Nix eval tests (`lib/**/test_*.nix`).
- The contributing guide: `docs/src/guides/contributing/testing.md`.
