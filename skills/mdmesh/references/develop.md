# Changing and extending MDMesh

Clone `MDMesh-app/MDMesh`; read `STRUCTURE.md`, `CONTRIBUTING.md` and
`docs/DEV.md` first. They have the build and test commands per part.

| Directory | What | Stack |
|---|---|---|
| `server/`, `common/`, `notification/`, `plugins/` | API and database | JDK 17, Tomcat 9, Jersey, Guice, MyBatis, Liquibase, Maven |
| `web/` | Console | React 19, TypeScript, Vite |
| `agent-android/` | Device agent | Kotlin, Hilt, Gradle |
| `supervisor/` | Updates, agent mirror, recovery page | Node, no dependencies |
| `proto/` | The agent contract | JSON Schema, shared test vectors |

## The loop

```sh
docker compose --env-file docker/dev.env up -d --build   # on every compose call
scripts/dev-seed.sh                                      # admin / admin, console :8088
scripts/agent-v1-e2e.sh http://localhost:8080            # curl plays a device
```

On NixOS run these in a shell with `openssl`, `python3`, `jdk17`,
`maven` and `nodejs`. The Android SDK comes from `androidenv`, as in
external-systems/android-apk; a Gradle-downloaded `aapt2` does not run on
NixOS, so point `android.aapt2FromMavenOverride` at the SDK's.

## Where things are

| Change | Start at |
|---|---|
| What a device is told | `common/.../util/DesiredConfigBuilder.java` |
| Which apps get queued | `AppReconciler`, `ConfigAppInstaller` (server) |
| Enroll, check-in | `AgentResource` (server); `AgentAdminResource` is the console's side |
| A command on the device | the agent's command handlers and `CapabilityRegistry` |
| The QR | `web/src/enroll/provisioning.ts` |
| SQL | annotations in `common/.../persistence/mapper/*.java` |
| Paths, trust of proxies | `docker/Caddyfile`, `docker/edge-peers.sh` |

## Rules the CI holds

- `/agent/v1` is **additive only**: agents in the field are old. New
  field: optional. New command: a capability token. Update `proto/` and
  the vectors in the same change.
- A released Liquibase changeset never changes; add a new one.
- A new setting goes through all of: column, mapper, domain class,
  `DesiredConfigBuilder`, `proto/`, agent, console.
- One change per PR, a fragment in `changes/`, `UPGRADING.md` when an
  operator must act.
- **No AI attribution** in commits or PRs to upstream. This overrides our
  usual trailer, there only.

## Extending without a fork that hurts

`web/EXTENDING.md` is the guide. Two folders core never touches, with the
same id:

- `web/src/extensions/<id>/`: pages, device tabs, configuration sections.
- `plugins/fork/<id>/`: REST, tables `plugin_<id>_*`, validators, and
  policy keys for the device (`DesiredConfigContributor`, booleans only).

Both are compiled in; nothing loads at run time. A plugin needs its row in
`plugins`, and permissions must be granted to role **2**, or the seeded
`admin` does not see it. A contributor that throws stops `config.apply`
for all devices of that configuration. A new policy also needs an agent
that knows it: until then devices report `unsupported`.

Try outside options first: an app of your own on the device
([webapp-apk.md](webapp-apk.md)) and the REST API need no fork.

## Own builds

- Images: `docker/{server,web,supervisor}.Dockerfile`. Push them to your
  registry and set the digests in the service or chart.
- Own agent: another package name and key. Build web with
  `VITE_AGENT_PACKAGE`, `VITE_AGENT_CHECKSUM` (`release/apk-checksum.sh`
  prints it) and `VITE_AGENT_APK_URL`. Stock agents cannot become yours
  without a factory reset, so decide before enrolling.
- The supervisor only mirrors agents from releases signed with
  `release/minisign.pub`: a fork that ships an agent needs its own key and
  `GITHUB_REPO`.
