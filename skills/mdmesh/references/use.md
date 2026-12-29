# Using MDMesh

Upstream's user docs are good; this page is what they do not say, plus the
API. Console paths: `docs/ENROLL.md`, `CONFIGURATIONS.md`, `KIOSK.md`,
`REMOTE_ACTIONS.md`, `UPDATE_AGENT.md` in the MDMesh repo.

## From APK to device

```sh
export MDMESH_URL=https://mdm.example.com MDMESH_PASSWORD   # from a secret store
s=scripts/mdmesh-api.py
$s get /private/configurations/search | jq '.[]|{id,name}'
$s upload app.apk                        # the library
$s assign com.example.app 4 --kiosk      # the configuration
$s qr 4 --uses 10 --hours 48 | qrencode -t ansiutf8
$s status 4                              # check-ins, installs, kiosk apps
$s get /private/agent/v1/devices/<id>/configStatus
```

Also `unassign` (`--uninstall` takes the app off devices), `grant` and
`background`. On the owner's server use the wrapper,
`mdmesh-api <command>` in android-apk's devenv shell: it brings the password.

An upload changes no device. Devices move when the configuration's row
points at the new version: `assign` again, or let the configuration
follow the latest version.

### Versions: two rules that differ

- Android installs by **versionCode**: it must rise, and the signature
  must be the same.
- MDMesh picks its "latest" by **version name**: it strips non-digits from
  each dotted part and compares the first 10 digits of each. `1.10.0`
  beats `1.9.9`. `20261222145333-abc` counts only as `2026122214`, so two
  builds of the same hour tie. `v2` loses to any date.

So give apps dotted numeric names (`1.4.0`) when a configuration follows
the latest. The script picks by versionCode.

### Upload errors

| Error | Cause |
|---|---|
| `error.duplicate.file` | A file of that name is hosted already. Send a `fileName` per version, as the script does |
| `form.application.version.code.exists` | Same versionCode, other version name |
| `exists: true` in the answer | That version name is in the library |
| duplicate application | `PUT /applications/android` for a package that exists: use `PUT /applications/versions` |
| cut off after 60 s | The proxy's read timeout, not MDMesh |

An APK by link: `PUT /private/applications/android` with `url` and
`sha256` (64 hex); without the hash devices refuse it. Permission
settings show only for uploaded APKs, whose manifest the server can read.

## Configurations

- Policies have three states: not managed, allow, block. Not managed
  leaves the device as it is.
- `action` on an app: 0 hide, 1 install, 2 remove. Taking an app out of
  the list does **not** uninstall it.
- `mainAppId` and `usedVersionId` are ids of rows in
  `applicationVersions`, not app ids and not version codes.
- **A save replaces everything.** Load `/private/configurations/<id>`
  *and* its apps from `/private/configurations/applications/<id>` (keep
  the rows with `selected`), change them, send it all back. An app with
  several versions has a row for each; send one, or the save fails with
  `error.internal.server`. `applications: null` keeps the stored list,
  `[]` empties it.
- **A save answers OK to fields it ignores.** Read the configuration back
  and compare; the script does.
- Kiosk background: upload to `/private/web-ui-files/raw`, commit with
  `/private/web-ui-files/update`, then save with
  `backgroundImageAction: "replace"` *and* `backgroundImageFileId`. The id
  alone keeps the old image. MDMesh does not set the lock screen's.
- Permissions: `managedAppPermissions`, rows of `{applicationId,
  permission, state: grant|deny}`; `applicationId` is the app's id, and the
  app must be in the configuration.
- Kiosk: `kioskMode` plus `mainAppId`. When the main app is the only one
  with `showIcon`, the device gets `mode: single` and is pinned to it;
  otherwise it shows a launcher with the shown apps.
- Kiosk exit PIN: `password` on the configuration, 6 to 12 digits. The
  seeded configurations have one already. Without a PIN only the console
  ends the kiosk. Treat configuration JSON as secret because of it.

## Enrolling

A device must be factory reset. Tap the first setup screen six times,
scan the QR, join Wi-Fi. A token is for one device and 24 hours unless
`maxUses` (up to 1000) and `validHours` (up to 720) say otherwise. The
token names the configuration.

Reusing a used token gives `error.agent.token.used`. A removed or
restored-away device must enroll again.

Without a reset, for development only, on a device or emulator with no
accounts: `adb shell dpm set-device-owner
com.mdmesh.agent/com.mdmesh.agent.admin.AdminReceiver`.

## Commands and agent updates

`proto/registry.md` lists every command, payload and capability token.
Queue with `scripts/mdmesh-api.py command <id> <type> [--payload JSON]
[--capability TOKEN]`. Always pass the capability the registry names, or
an older agent gets a command it cannot do.

Agent update: Settings, Agent rollout: some canary devices, then promote.
One rollout at a time; no way back to an older agent.

## REST API

- Envelope `{status, message, data}`. Refusals are **HTTP 200** with
  `status: ERROR`; check the field. A server that is down answers 200
  too, with an HTML page.
- Sign in: `POST /rest/public/auth/login` (cookie) or
  `/rest/public/jwt/login` (`id_token`, sent as Bearer). `password` is the
  upper-case MD5 of the password. The cookie is Secure: plain HTTP to a
  port-forward signs in and then gets 403.
- First sign-in of a fresh install returns `passwordReset: true` and a
  `passwordResetToken`; everything private answers 403 until
  `POST /rest/public/passwordReset/reset` `{passwordResetToken,
  newPassword}` (MD5 again).
- Resources: `server/src/main/java/com/hmdm/rest/resource/`; the
  console's calls, typed, in `web/src/api/`: the quickest reference.
- Device side: `POST /rest/public/agent/v1/enroll` and `/checkin`.
  `scripts/agent-v1-e2e.sh` upstream plays a device with curl.
