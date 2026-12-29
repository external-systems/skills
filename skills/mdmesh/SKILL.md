---
name: mdmesh
description: "MDMesh (github.com/MDMesh-app/MDMesh), the self-hosted Android device management server and Device Owner agent: enrolling devices by QR, uploading and updating APKs, configurations and kiosk mode, the REST API, its PostgreSQL database, backup and restore, deploying it on NixOS (the clanServices mdmesh service behind the Traefik ingress) or Kubernetes (Helm chart included), upgrades, debugging, and changing or extending its code. Also wrapping a website as a locked-down WebView APK (external-systems/android-apk) and pinning devices to it. Load for any MDM, Android kiosk, Device Owner or fleet-of-tablets task."
---

# mdmesh

MDMesh manages Android devices that were factory reset and enrolled as
**Device Owner**. It is a fork of Headwind MDM with a new agent; Java
packages (`com.hmdm`), table names and some seed data keep the old name.

## Read the branch you need

| Task | Read |
|---|---|
| Put an app on devices, enroll, kiosk, commands, agent updates, the REST API | [references/use.md](references/use.md) |
| Make a website into a locked-down app | [references/webapp-apk.md](references/webapp-apk.md) |
| NixOS: the clan service, a plain module, a version bump | [references/deploy-nixos.md](references/deploy-nixos.md) |
| Kubernetes: the chart in `assets/chart` | [references/deploy-kubernetes.md](references/deploy-kubernetes.md) |
| Any other deployment, or the proxy in front | "What every deployment must do" below |
| Tables, SQL, backup, restore, rollback | [references/data.md](references/data.md) |
| Change MDMesh's code, build it, extend it, send a PR | [references/develop.md](references/develop.md) |
| Something is broken | [references/debug.md](references/debug.md) |

`scripts/mdmesh-api.py` uploads an APK, assigns or unassigns it, grants
its permissions, sets the kiosk background, shows check-ins and installs
(`status`), makes an enrollment QR payload and queues commands. Use it
before writing REST calls or SQL by hand; `--help` lists them.

## How it works

```
browser, devices -> TLS proxy -> web (Caddy: console + routing, :8080)
                                   |-- /rest /files /agent/ws -> server :8080 -- PostgreSQL
                                   |                              (Tomcat)  \-- /opt/mdmesh
                                   '-- /update /recovery       -> supervisor :9000
```

- **Configuration** is the desired state: policies, kiosk, app list. A
  device has exactly one. Editing it changes every device on it.
- **The agent pulls.** It checks in about every 10 minutes; the server
  answers with commands. The WebSocket `/agent/ws/<device>` only says
  "check in now", so without it everything works, just late.
- **Commands are gated.** `requiresCapability` holds a command back until
  the agent advertises that token. A command that stays `pending` on an
  online device is usually this.
- **An app reaches a device** as `app.install` with a SHA-256. The server
  hashes files it hosts; for a link you must supply the hash.
- **Server first, then the agent.** Updating the server never updates
  agents; that is a separate canary rollout.

## What cannot be undone

- **The hostname** is inside every enrolled agent (`BASE_URL`, and the
  address the console was open at when the QR was made). Pick the final
  name before the first device; moving later has its own procedure
  (docs/OPERATIONS.md, "Moving to a new BASE_URL").
- **The agent's signing key.** An agent signed with another key cannot
  replace the installed one: every device needs a factory reset. Same for
  an app: the signature and package name are for life.
- **`device.wipe`** and removing a device. Show the owner the device
  number and wait for a yes.
- **Database migrations** go forward only. Going back is a restore of the
  backup from before, with the old release.

An enrollment QR is a secret while its token lives: whoever scans it gets
a managed device with that configuration.

## What every deployment must do

1. **Seed the database.** The server only creates the schema. Until
   `hmdm_init.en.sql` is loaded there is no `settings` row and no usable
   admin. Seed when `settings` and `devices` are both empty, refuse when
   only `settings` is, then run `post_seed.sql` after every start or
   upgrade. SQL and images come from the same release.
2. **Pin by digest** from the release's `manifest.json`, and move server,
   web, supervisor and seed SQL together.
3. **Name the services `server` and `supervisor`.** The web image's
   Caddyfile has both names built in.
4. **Say which proxy to believe**: `MDMESH_EXPOSURE=proxy`, with
   `EDGE_TRUSTED_PROXIES` as the proxy's addresses (IPv4 /8 or narrower,
   IPv6 /16 or narrower, no names). Empty: the container does not start.
   Wrong: every client has the proxy's address, or sign-in fails because
   the request looks like plain HTTP.
5. **Let long requests through the proxy**: Host unchanged,
   `X-Forwarded-For` and `-Proto`, bodies of 500 MB, uploads of up to 30
   minutes, WebSockets idle for over 60 s. Traefik v3 cuts a request at 60
   s: raise the entry point's `respondingTimeouts.readTimeout`.
6. **Keep** the database, `/opt/mdmesh` (APKs, `jwt.secret`), and the
   values of `DB_PASSWORD` and `HASH_SECRET`.
7. **One server process.** Wake sockets and sign-in limits live in its
   memory, and its start runs the migrations.
8. **Turn off self-update** outside upstream's compose install:
   `APPLY_SUPPORTED=0`, `AUTO_UPDATE=0`, no Docker socket. The
   supervisor still has to run: it serves `/update/agent.apk`, which every
   enrollment QR downloads.

## Sources of truth

- Clone upstream and read the docs **at the tag you run**; `main` is ahead
  of the release. Map: `README.md`, `STRUCTURE.md`; wire contract: `proto/endpoints.md`,
  `proto/registry.md`; version notes: `docs/UPGRADING.md`.
- What our service runs: `version` in
  `~/external-systems/clanServices/services/mdmesh/default.nix`.
- Run for this skill in December 2026: the chart and the API steps on
  0.6.5 with a scripted device, backup and restore, then an upgrade to
  0.7.0-rc.1. No real Android device was used.
