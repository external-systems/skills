# A website as a locked-down app

external-systems/android-apk (`~/external-systems/android-apk`) builds an
APK around one website, with Nix and no Gradle, x86_64-linux only. Read
its `AGENTS.md` first. `documentation/docs/build.md` holds the apps it
builds, every parameter of `android/package.nix`, the upload and the
tests; `lockdown.md`, `camera.md` and `tailscale.md` the rest.

It also builds a **Wi-Fi app** for kiosks (`apk-wifi`): joining a network
without showing Android's Settings.

## Two layers of lockdown

| Layer | Holds the user | Set in |
|---|---|---|
| The app | on the site: https only, no address bar, camera only for allowed hosts. Strict by default (only `allowedHosts` load); `anyResources` and `openLinks` open it up | `package.nix` parameters |
| MDMesh kiosk | in the app: no home, recents or other apps | the configuration |

The app alone does not stop anyone leaving it; the kiosk alone does not
stop a link leading off the site. Use both.

## A real app

Call `package.nix` with own values, as `flake-parts/apk.nix` does. Ask
the owner how strict it should be before choosing: a site behind a login
usually needs `anyResources` and `openLinks` to work whole.

- **Key:** `signing/demo-only.p12` is public; anyone can sign an update
  with it. A real app gets its own key from 1Password through varlock.
  Keep it: a new key means uninstalling the app everywhere.
- **appId:** permanent, never reused for another app.
- **versionCode:** must rise. The demo uses the commit time.
- **versionName:** the demo's timestamp name ties within the same hour in
  MDMesh ([use.md](use.md), "Versions"). For a configuration that follows
  the latest version, pass a dotted one.
- **Login pages:** a sign-in on another host needs that host in
  `allowedHosts`.
- **Photos:** a file input for images opens the camera, also in a kiosk;
  `newPhotosOnly` leaves out old photos.

## Onto devices

In that repo's devenv shell, with everything committed: `apk-test` (the
apps in an emulator's kiosk), then `mdmesh-upload [--assign
<configuration>] <app>`. For an APK from elsewhere,
`scripts/mdmesh-api.py upload` and `assign`.

With `assign --kiosk` the device gets `kiosk.mode: single`, `pinPackage: <appId>` and an
`app.install` with the hash.

Without the console: the clan service serves a directory at `/apks/`
(`apks.directory`); add it as a link with the first 64 characters of the
`.sha256` file. The repo's docs still describe an nginx option
`hostSpec.services.mdmesh.apks`; that module is gone.
