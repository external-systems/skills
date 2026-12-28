# A website as a locked-down app

external-systems/android-apk (`~/external-systems/android-apk`) builds an
APK that shows one website and nothing else, with Nix and no Gradle. Its
docs: `documentation/docs/{build,lockdown,camera,tailscale}.md`. The app
is one file, `MainActivity.java`; the build is `android/package.nix`,
x86_64-linux only.

## Two layers of lockdown

| Layer | Holds the user | Set in |
|---|---|---|
| The app | on the site: only `allowedHosts` load (others 403), https only, no new windows, downloads, file access or geolocation; camera only for allowed hosts | `package.nix` parameters |
| MDMesh kiosk | in the app: no home, recents or other apps | the configuration |

The app alone does not stop anyone leaving it; the kiosk alone does not
stop a link leading off the site. Use both.

## A real app

Call `package.nix` with own values: `pname`, `appId`, `appName`,
`startUrl` (https), `allowedHosts`, `imageHosts`, `versionCode`,
`versionName`, `keystore`, `keystorePassword`, `keyAlias`. The demo's call
is `flake-parts/apk.nix`.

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
- **Photos:** a file input may not open a camera in kiosk; have the site
  use `getUserMedia`.

## Onto devices

```sh
nix build .#apk
scripts/mdmesh-api.py upload result/*.apk
scripts/mdmesh-api.py assign <appId> <configuration> --kiosk
```

The device then gets `kiosk.mode: single`, `pinPackage: <appId>` and an
`app.install` with the hash.

Without the console: the clan service serves a directory at `/apks/`
(`apks.directory`); add it as a link with the first 64 characters of the
`.sha256` file. The repo's docs still describe an nginx option
`hostSpec.services.mdmesh.apks`; that module is gone.
