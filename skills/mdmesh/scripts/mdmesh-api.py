#!/usr/bin/env python3
"""Drive an MDMesh server through the REST API its console uses.

The password comes from MDMESH_PASSWORD, never from an argument. Every command
prints JSON. A server with a private certificate: SSL_CERT_FILE=<ca.pem>.

  export MDMESH_URL=https://mdm.example.com MDMESH_PASSWORD
  mdmesh-api.py get /private/configurations/search
  mdmesh-api.py upload app.apk                      # new app, or new version
  mdmesh-api.py assign com.example.app 4            # install it (configuration 4)
  mdmesh-api.py assign com.example.app 4 --kiosk    # and pin the device to it
  mdmesh-api.py qr 4 --uses 10 --hours 48           # enrollment QR payload
  mdmesh-api.py command <deviceId> device.lock
"""
import argparse
import hashlib
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

# Of the agent every release since 0.4.0 ships; `components.apk` in the
# release's manifest.json. An own agent build has its own.
AGENT_PACKAGE = "com.mdmesh.agent"
AGENT_CHECKSUM = "P0s1coXolfDwvZD-X6DNHVMM2tVaSM9oiAl9UIMCxfw"


class Api:
    def __init__(self, url, user, password):
        self.url = url.rstrip("/")
        jar = http.cookiejar.CookieJar()
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        digest = hashlib.md5(password.encode()).hexdigest().upper()
        me = self.call("POST", "/public/auth/login", {"login": user, "password": digest})
        if me.get("passwordReset"):
            sys.exit("this account must set a new password first: sign in to the console once")

    def send(self, method, path, data, content_type):
        request = urllib.request.Request(f"{self.url}/rest{path}", data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", content_type)
        try:
            with self.http.open(request, timeout=1800) as response:
                answer = json.load(response)
        except urllib.error.HTTPError as error:
            sys.exit(f"{method} {path}: HTTP {error.code} {error.read(300).decode(errors='replace')}")
        except json.JSONDecodeError:
            sys.exit(f"{method} {path}: no JSON came back, so the server is down or starting: see /healthz")
        if answer.get("status") != "OK":
            sys.exit(f"{method} {path}: {answer.get('message') or 'refused (wrong user or password?)'} {json.dumps(answer.get('data'))}")
        return answer.get("data")

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        return self.send(method, path, data, "application/json")

    def upload(self, file):
        boundary = uuid.uuid4().hex
        name = os.path.basename(file)
        with open(file, "rb") as handle:
            content = handle.read()
        head = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
        body = f"{head}Content-Type: application/octet-stream\r\n\r\n".encode() + content
        body += f"\r\n--{boundary}--\r\n".encode()
        return self.send("POST", "/private/web-ui-files", body, f"multipart/form-data; boundary={boundary}")


def find_app(api, pkg):
    rows = api.call("GET", f"/private/applications/search/{pkg}")
    return next((row for row in rows if row["pkg"] == pkg and row.get("type") != "web"), None)


def upload(api, args):
    """Three calls: parse the APK, host it, then record it in the library."""
    parsed = api.upload(args.apk)
    details = parsed.get("fileDetails") or sys.exit("the server read no package name: is it an .apk?")
    if parsed.get("exists"):
        sys.exit(f"{details['pkg']} {details['version']} is already in the library: raise its version")
    # Named per version: the server refuses a second file of the same name
    # (error.duplicate.file), and a build often writes the same one each time.
    name = f"{details['pkg']}-{details['versionCode']}.apk"
    hosted = api.call(
        "POST",
        "/private/web-ui-files/update",
        {"tmpPath": parsed["serverPath"], "fileName": name, "filePath": name, "external": False},
    )
    version = {"version": details["version"], "versionCode": details["versionCode"], "url": hosted["url"]}
    app = find_app(api, details["pkg"])
    if app:
        saved = api.call("PUT", "/private/applications/versions", {"applicationId": app["id"], **version})
        return {"applicationId": app["id"], "versionId": saved["id"], "new": False, **details}
    title = args.name or details.get("name") or details["pkg"]
    app = api.call("PUT", "/private/applications/android", {"name": title, "pkg": details["pkg"], **version})
    return {"applicationId": app["id"], "versionId": app["latestVersion"], "new": True, **details}


def assign(api, args):
    """A save replaces the whole configuration, so load all of it, change it, send it back."""
    config = api.call("GET", f"/private/configurations/{args.configuration}")
    rows = api.call("GET", f"/private/configurations/applications/{args.configuration}")
    # An app with several versions can have several rows, one of them selected.
    # Sending two makes the server fail (error.internal.server): keep one.
    own = [row for row in rows if row["pkg"] == args.pkg and row.get("type") != "web"]
    if not own:
        sys.exit(f"{args.pkg} is not in the library: upload it first")
    app = max(own, key=lambda row: bool(row.get("selected")))
    rows = [row for row in rows if row is app or row not in own]
    # By version code, as Android does. The server's own `latestVersion`
    # compares version names, and only 10 digits of each dotted part.
    versions = api.call("GET", f"/private/applications/{app['id']}/versions")
    latest = max(versions, key=lambda version: version["versionCode"])["id"]
    app.update(selected=True, action=1, showIcon=True, remove=False, usedVersionId=latest)
    if args.kiosk:
        config.update(kioskMode=True, mainAppId=latest)
        for row in rows:
            if row is not app:
                row["showIcon"] = False
    # Left out, the server keeps the extensions it has.
    config.pop("extensions", None)
    config["applications"] = [
        {key: value for key, value in row.items() if key != "selected"} for row in rows if row.get("selected")
    ]
    saved = api.call("PUT", "/private/configurations", config)
    return {key: saved.get(key) for key in ("id", "name", "kioskMode", "mainAppId")}


def qr(api, args):
    limits = {"configurationId": args.configuration, "maxUses": args.uses, "validHours": args.hours}
    token = api.call("POST", "/private/agent/v1/token", limits)["token"]
    extra = "android.app.extra.PROVISIONING_"
    return {
        f"{extra}DEVICE_ADMIN_COMPONENT_NAME": f"{AGENT_PACKAGE}/com.mdmesh.agent.admin.AdminReceiver",
        f"{extra}DEVICE_ADMIN_SIGNATURE_CHECKSUM": AGENT_CHECKSUM,
        f"{extra}DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION": f"{api.url}/update/agent.apk",
        f"{extra}SKIP_ENCRYPTION": True,
        f"{extra}LEAVE_ALL_SYSTEM_APPS_ENABLED": True,
        f"{extra}ADMIN_EXTRAS_BUNDLE": {
            "com.mdmesh.ENROLL_TOKEN": token,
            "com.mdmesh.SERVER_URL": api.url,
        },
    }


def command(api, args):
    body = {"type": args.type}
    if args.payload:
        json.loads(args.payload)
        body["payload"] = args.payload
    if args.capability:
        body["requiresCapability"] = args.capability
    return api.call("POST", f"/private/agent/v1/devices/{args.device}/commands", body)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--user", default=os.environ.get("MDMESH_USER", "admin"))
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("get", help="GET any /rest path")
    sub.add_argument("path")
    sub.set_defaults(run=lambda api, args: api.call("GET", args.path))
    sub = commands.add_parser("upload", help="put an APK in the library")
    sub.add_argument("apk")
    sub.add_argument("--name")
    sub.set_defaults(run=upload)
    sub = commands.add_parser("assign", help="install an app through a configuration")
    sub.add_argument("pkg")
    sub.add_argument("configuration", type=int)
    sub.add_argument("--kiosk", action="store_true", help="make it the only shown app, and the main one")
    sub.set_defaults(run=assign)
    sub = commands.add_parser("qr", help="mint an enrollment token; prints the QR payload, a secret")
    sub.add_argument("configuration", type=int)
    sub.add_argument("--uses", type=int, default=1)
    sub.add_argument("--hours", type=int, default=24)
    sub.set_defaults(run=qr)
    sub = commands.add_parser("command", help="queue one command for a device")
    sub.add_argument("device")
    sub.add_argument("type")
    sub.add_argument("--payload", help="a JSON object")
    sub.add_argument("--capability", help="held back until the agent reports it, e.g. app.install")
    sub.set_defaults(run=command)
    args = parser.parse_args()
    try:
        url, password = os.environ["MDMESH_URL"], os.environ["MDMESH_PASSWORD"]
    except KeyError as missing:
        sys.exit(f"set {missing.args[0]}")
    print(json.dumps(args.run(Api(url, args.user, password), args), indent=2))


if __name__ == "__main__":
    main()
