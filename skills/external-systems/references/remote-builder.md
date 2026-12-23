# remote-builder

Use euc-hel-0 through the Nix daemon's configured distributed builders.
It is currently the org's only deployed builder, served by the
clanServices `remote-builder` instance `remote-builder`: an own sshd per
instance, the ssh alias `remote-builder-euc-hel-0` and the instance user
`rb-remote-builder`. home names the instance `trusted`: the `pc`
machines are one trust domain, and an untrusted builder refuses every
input a client built itself. Every `pc`-tagged clan
machine is a client; do not assume an unlisted machine has access.

The client configuration already contains the builder, SSH alias, root-only
client key, and pinned host key. Normal builds need no SSH command, remote
store flag, or Nix configuration edit.

## Choose the build mode

### Normal: let Nix schedule the build

Run the repository's ordinary command:

```sh
nix build .#<attr> -L
```

Nix prefers a compatible remote builder by default and can fall back to the
local machine when none is available. The builder advertises `x86_64-linux`
and emulated `aarch64-linux`, 16 concurrent jobs, speed factor 10, and the
features `benchmark`, `big-parallel`, `kvm`, and `nixos-test`. Speed factor
ranks builders; it does not mandate remote placement. Derivations marked
`preferLocalBuild` stay local when possible. `aarch64-linux` uses emulation
and can be slower than native x86_64 builds.

Keep substituters enabled for normal work. Both client and server use
`builders-use-substitutes`, so the builder can fetch dependencies directly
from binary caches instead of receiving them from the client. Results are
copied back to the client. Treat the builder's store as a cache, not an
archive: garbage collection can remove unreferenced outputs.

### Force one build to compile locally

Clear the remote-builder list only for that invocation:

```sh
nix build --builders '' .#<attr> -L
```

This changes no persistent configuration; later commands use euc-hel-0
again. It forces compilation locally but still permits cache substitution.
For a local compile test that must also reject cached outputs, use a fresh
derivation or disable substituters deliberately for that test.

Do not use `--max-jobs 0` for this: zero local jobs disables local builds.

### Prove that remote compilation works

First check the same root-only connection the daemon uses:

```sh
sudo -n nix store info --store ssh-ng://rb-remote-builder@remote-builder-euc-hel-0
```

A healthy result reports the remote Nix version and `Trusted: 1` (home's
instance is `trusted`; an `untrusted` instance reports `Trusted: 0` and
refuses unsigned inputs the client built itself: `lacks a signature by a
trusted key`). Plain `euc-hel-0` is not an ssh alias on
the clients. The instance key speaks the store protocol only (forced
`nix-daemon --stdio`), so an interactive SSH failure is not a builder
failure.

Then build a fresh derivation with local jobs and substituters disabled:

```sh
nix build --impure --expr \
  'with import <nixpkgs> {}; runCommand "remote-builder-proof-${toString builtins.currentTime}" {} "echo remote-ok > $out"' \
  --max-jobs 0 --option substituters '' -L --no-link --print-out-paths
```

The unique name prevents an existing output from hiding a skipped build.
Success requires a log line like:

```text
building '...drv' on 'ssh-ng://rb-remote-builder@remote-builder-euc-hel-0'...
```

For a real package, `nix build --max-jobs 0 -L .#<attr>` disables ordinary
local compilation; `preferLocalBuild` derivations are the exception. Add
`--option substituters ''` only when the test must compile rather than
substitute, and make sure the output is not already built. Do not add
`--rebuild` to the zero-local-jobs proof: on the deployed Nix version that
combination can fail instead of dispatching the rebuild.

## NixOS VM tests and large builds

Use the repository's `vm-test` runner (org-pkgs `flakeModules.vmTests`;
[vm-tests.md](vm-tests.md)) or build its test derivation.
The remote builder's `kvm` and `nixos-test` features satisfy the usual
NixOS VM-test requirements, and `big-parallel` suits large derivations.
Nix routes derivations by system and required features; a feature the
builder does not advertise cannot be silently ignored.

```sh
vm-test <test> --remote            # only on the remote builders (--max-jobs 0)
vm-test <test> --remote --rebuild  # boot it again although it passed before
vm-test --all --remote --rebuild   # every test, side by side within vmTests.parallel
# Or build the derivation directly:
nix build --max-jobs 0 -L .#legacyPackages.x86_64-linux.vmTests.<test>
```

A result that is already in the builder's store comes back without
booting anything; `vm-test` reports that as CACHED, not as a pass of
this run. `vm-test --rebuild` gets a fresh run by building a per-run
copy of the test (`vmTestsFresh`), which the builder accepts; plain
`nix build --rebuild` with `--max-jobs 0` fails (see above).

A runner may perform its own nested `nix build`; flags given to `nix run`
do not automatically become flags for that nested build. Use the runner's
`--remote` flag (or `-- <nix build args>`) when forcing placement, and check `-L` output
when proof matters. Driver or interactive mode runs the VMs on the invoking
machine; use the sandboxed build for remote execution. VM tests stay out of
`checks`, and GitHub Actions never runs them or uses this builder.

## Debug from the client

Start with the error's build phase. Evaluation, input copying, remote
execution, and result copying have different causes.

1. Run the build with `-L`; retain the first failing derivation and the
   builder named in the log.
2. Check daemon-visible configuration without printing private keys:

   ```sh
   sudo -n cat /etc/nix/machines
   sudo -n nix store info --store ssh-ng://rb-remote-builder@remote-builder-euc-hel-0
   journalctl -u nix-daemon -b
   ```

   The machine entry should name `remote-builder-euc-hel-0` (user
   `rb-remote-builder`), both Linux systems, 16 jobs,
   speed factor 10, and the four features above. The key path is expected
   to be root-only because nix-daemon, not the calling user, opens SSH.
   When investigating an older incident, widen the journal time range;
   `-b` covers only the current boot.
3. Match the symptom to the next action:

| Symptom | Meaning and response |
|---|---|
| Build runs locally | Scheduling is allowed, not necessarily broken. Use the fresh-derivation proof when placement must be verified. |
| `Host key verification failed` or host key changed | The pinned host key no longer matches, commonly after a server reinstall. Do not disable host-key checking or delete the mismatch by hand. Verify the current public host-key var and client known-hosts generation; a human updates the source and redeploys. |
| `Permission denied (publickey)` | The client key is missing, unreadable by root, or not authorized on the server. Check vars presence and deployment state without printing either private half. A new client needs vars generation, then a server deploy to authorize its public key, then a client deploy. |
| `Nix daemon disconnected unexpectedly` right after the SSH login (`Trusted` never printed) | The server's nix-daemon refused the instance user: it is not in the server's `nix.settings.allowed-users`. The service adds its instance users since clanServices #65 and asserts the server sets its own list; an older deploy of the server has this bug. A human updates the server. |
| Connection timeout or refused | Check reachability and the server service. The configured alias fails after 5 seconds; with local jobs enabled Nix can fall back to local builds, while `--max-jobs 0` makes the failure explicit. |
| Required feature or system has no builder | Compare the derivation's system and `requiredFeatures` with `/etc/nix/machines`. VM tests need `kvm` and `nixos-test`; cross-system builds depend on the advertised emulated system. |
| Remote-only build failure | Inspect the `-L` remote build log and compare resources, emulation, and required features with a local run. A started remote build that fails does not automatically retry locally; fix the cause or rerun deliberately. |

Remote build logs are copied back, so local `nix log <drv>` can inspect a
completed attempt. `nix log --store ssh-ng://...` is not a supported
debugging path for this setup. Never work around authentication by copying
a client private key into a repository, command line, or user-writable
location.

## Test or change the clanService

The implementation and its tests live in external-systems/clanServices:

- `services/remote-builder/default.nix` — server/client modules.
- `services/remote-builder/tests/eval-tests.nix` — throwaway-clan tests for
  generators, SSH serving, build machines, aliases, and multi-instance
  namespacing.
- `services/remote-builder/flake-module.nix` — service and test registration.

After editing, stage new files before Nix evaluation, then run:

```sh
nix fmt .
nix build .#checks.x86_64-linux.nix-unit -L
nix flake check --show-trace
```

The focused check runs all service eval tests, including remote-builder.
When changing supported features or SSH timeouts, update their expected
values in `eval-tests.nix`; those assertions are intentional drift guards.
Its VM suite is `remote-builder` (`vm-test remote-builder --remote`); its
servers use a restricted `allowed-users` like the fleet. Test inventory wiring separately in
external-systems/home with its full `nix flake check`; home's current
`remote-builder` instance assigns `server` to euc-hel-0 and `client` to the
`pc` tag.

Agents do not deploy. Report the required human operation instead: generate
new vars, update the server before new clients, then update clients. Keep
server addresses in the values flake, never in this public skill.

## CI and trust boundary

home's instance has no CI key (`ciKey` off): it is `trusted`, and a
trusted server serves no other instance (DP-B1), so a CI key would be
root on the store too. CI that needs a builder gets its own untrusted
instance on another machine, with its shared CI key and an explicit
`--builders` entry (the clanServices README, section "CI"). No CI uses
the builder today: home's GitHub Actions workflow runs on
`ubuntu-latest`. Treat every authorized key of a `trusted` instance as
root on the builder's store.

## Source of truth

Re-read these files when behavior may have changed:

- `~/external-systems/clanServices/services/remote-builder/`
- `~/external-systems/home/inventory.nix`
- `~/external-systems/home/documentation/docs/fleet/remote-builder.md`

## GitHub rate limits: gh-prefetch

A source from GitHub (`fetchFromGitHub`, `fetchurl` of a github.com URL)
is downloaded by curl inside the build sandbox, with no token: Nix's
`access-tokens` and `netrc-file` cover flake inputs and substituters,
not these. GitHub limits them per address, so a big archive (a kernel)
can fail with `curl: (22) ... 429` on a PC and on euc-hel-0 alike.

- attic's `dev` cache (below) holds every path a PC or euc-hel-0 built
  or fetched, so a source is downloaded once for the org. A 429 hits
  only a source nobody has yet.
- Fix: take the source `.drv` from the error (`Cannot build
  '/nix/store/...-source.drv'`) and run `gh-prefetch <that .drv>` (org
  shell, pkgs `devenv/gh-prefetch.sh`). It reads the token
  `github-public-read` through varlock (1Password, Private; one
  approval), downloads archives over `api.github.com` (an account's
  limit) and adds the file with `nix store prefetch-file
  --expected-hash` and the derivation's own hash: a file that does not
  match is refused. watch-store then pushes it to `dev`. Rebuild (with
  `--max-jobs 0` the builder gets the path from this store).
- The token: fine-grained, no repository access, no permissions (it
  still reads public repositories with an account's limit), with an
  expiry. It lives only in 1Password: no clan var, no repo schema, never
  on a machine. A build never uses it by itself.
- Never retry a 429 in a loop, and never put a token into a build
  (`NIX_CURL_FLAGS`, `impure-env`): unproven, and it could leak the
  token to other hosts.

## Headscale and attic on euc-hel-0

euc-hel-0 also runs the org's Headscale (`https://hs.<org>`, the
zone `secrets.domains.org`) and the attic binary cache
(`http://euc-hel-0.tail.<org>:8080`, on `tailscale0` only), from
clanServices `headscale` and `attic` (home `inventory.nix`, instances
`tailnet` and `cache`).

- **A clan network (D129):** the tailnet is how `clan ssh`, `clan
  machines update` and `deploy` reach home's machines
  (`<machine>.tail.<org>`, priority 2500), before `internet` and the
  machine's `targetHost` ([clan-repos.md](clan-repos.md)).
- **Who is on the tailnet:** euc-hel-0 (`tag:cache`), every `pc`
  machine (user nodes, shared key var `headscale-tailnet-authkey`),
  and infrastructure's
  terranix machines as ephemeral `tag:infra-test` nodes (key in
  1Password `infrastructure-test`, item `headscale-authkey`); that
  tag reaches attic's port only (clanServices D126). No GitHub runner
  joins: CI left the tailnet (`ci.enable = false`). An ephemeral
  node offline for 30 min is deleted.
- **DNS:** split (clanServices D123): only `tail.<org>` goes to
  MagicDNS; PCs keep their LAN's DNS.
- **Cache:** one, `dev`: what the dev machines built (clanServices
  D127). The `public` and `private` caches CI filled are gone, with
  the CI tokens (CI checks nothing and uses no cache).
- **Who pulls and pushes:** the PCs and euc-hel-0, by
  `attic-cache-watch-store` (every new store path; on euc-hel-0 that
  is every remote build, so one PC's remote build reaches the others).
  PC token: shared var `attic-cache-push`; euc-hel-0 mints its own.
  Nix gives up on attic after 5 s.
- **Trust:** euc-hel-0 is a trusted builder, so any PC or agent can
  put any path into its store, and an attic push is trusted as-is (Nix
  cannot check an input-addressed path against its derivation). Only
  the dev machines read `dev`; nothing that must not trust them may.
- **Limits:** Headscale faces the internet on 443 and 3478/udp without a
  proxy; the firewall drops per-source floods (clanServices D124), with
  nftables (an own table) or iptables (`hashlimit`).
- **The client is self-contained** (clanServices D125): the headscale
  `client` role brings the tray on a graphical desktop, the session
  operator rule (the user who logs in becomes the Tailscale operator),
  UDP GRO forwarding for subnet routers and loose rpfilter. Another
  fleet joins with clanServices alone; modules has no tailscale module.
- **Deploying euc-hel-0:** `deploy switch euc-hel-0`, which builds on the
  machine you run it on. When it must build on itself it cannot fetch the
  private `secrets` input: `clan machines update euc-hel-0 --upload-inputs`.

For agents:

- Nodes: `headscale nodes list` on euc-hel-0 (root, through the
  owner's deploy access; agents only read).
- Cache health: `curl -sf http://euc-hel-0.tail.<org>:8080/public/nix-cache-info`
  from a tailnet machine (any PC or euc-hel-0).
- The CI key, tokens and public keys are the owner's: never print them.
  Their names and where they go are in pkgs `documentation/docs/ci.md`
  and home `documentation/docs/fleet/tailnet-cache.md`.
