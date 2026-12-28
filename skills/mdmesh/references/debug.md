# Debugging MDMesh

Find the broken hop first, from the outside in:

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://<host>/healthz             # proxy, web, server, database
curl -sS -o /dev/null -w '%{http_code}\n' https://<host>/healthz/supervisor  # updates, agent.apk
curl -sSI https://<host>/update/agent.apk | head -1                          # what a new device downloads
```

`/healthz` 503 with the console loading: web is fine, the server is
starting or down. Read the server's log. `initialized.txt` in
`/opt/mdmesh` says `OK` or the error of the last start.

Logs: `journalctl -u podman-mdmesh-server` (clan service), `kubectl -n
mdmesh logs deploy/mdmesh-server`, `docker compose logs server`.

| Symptom | Cause and check |
|---|---|
| web container exits at once | `EDGE_TRUSTED_PROXIES` empty, a name, or too wide; the log says which |
| API calls get **HTTP 200 with HTML**, "MDMesh — Recovery" | web cannot reach the server: starting, down, or the name `server` does not resolve on web's network. A client must check for JSON, not for the status |
| Sign-in works, then 403 on every call | Password reset pending; or plain HTTP, so the Secure cookie is not sent; or the proxy is not trusted |
| No admin password works on a new install | The database was never seeded: `SELECT count(*) FROM settings` is 0 |
| "Too many failed sign-ins" | Limits are in memory: wait, or restart the server. For everybody at once: all clients share the proxy's address, fix the trusted proxies |
| Server waits at start for a lock | A start was killed mid-migration. Make sure no other server runs, then clear `databasechangeloglock` |
| Upload stops after about 60 s | The proxy's read timeout |
| Supervisor listens on a strange port | Kubernetes service links ([deploy-kubernetes.md](deploy-kubernetes.md)) |

## A device

`configStatus`, `state` and `events` under
`/rest/private/agent/v1/devices/<id>/`, and the command's status:

| Status or symptom | Meaning |
|---|---|
| `pending`, device online | The agent does not advertise the required capability, or has not checked in |
| `delivered`, no result | The device got it: look on the device |
| "Sync now" says not connected | The wake socket is blocked: the proxy drops idle WebSockets. Check-ins still work |
| `inSync: false` for long | The document failed; retried after an hour, "Retry apply" forces it. The result names the setting |
| App never installs | No SHA-256 (a link), another signature, a lower versionCode, or three failed tries. Open the APK's URL from the device's network |
| Installs the old version | The configuration is pinned, or "latest" is by version name ([use.md](use.md)) |
| QR: "can't set up device" | Agent URL not reachable from the setup Wi-Fi, a private certificate, or a signature checksum of another build |
| Enrolls, then never checks in | `SERVER_URL` is the address the console was open at. Open it by its public name and make a new QR |
| Stuck in kiosk | End it from the console, or the PIN. `docs/KIOSK_PROBLEMS.md` |

With a cable: `adb logcat | grep -i mdmesh`, `adb shell dumpsys
device_policy | head -40` (is the agent Device Owner?), `adb shell cmd
package list packages -3`.

To split server from device, play the device with curl
(`scripts/agent-v1-e2e.sh` upstream, on a test server: it creates
devices). If the scripted device gets the right command, the fault is on
the device.

Upstream's pages: `docs/{INSTALL,CONFIGURATION,KIOSK}_PROBLEMS.md`,
`docs/OPERATIONS.md`. Search issues at the version you run.
