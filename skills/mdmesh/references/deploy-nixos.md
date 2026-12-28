# MDMesh on NixOS

## The clan service (use this)

`services/mdmesh/` in external-systems/clanServices, behind the
`ingress` service (Traefik). It is built for **tests and demos: it makes
no backups** ([data.md](data.md) has the commands). Read its `README.md`
for options, `specs/mdmesh.md` for the reasons, and the repo's `AGENTS.md` before a change.

```nix
# inventory.instances
mdmesh = {
  module = {
    name = "mdmesh";
    input = "clanServices";
  };
  roles.server.machines.<machine>.settings = {
    hostname = "mdm.example.com";
    ingress.instance = "public"; # or ingress.tag, exactly one
  };
};
# on that ingress instance, or evaluation fails:
#   limits.timeouts.read = 1800;
```

What it does that you would otherwise get wrong:

- Podman containers on their own network, with aliases `server`,
  `supervisor`, `postgres`, and `--no-hosts` so the host's `/etc/hosts`
  cannot shadow them. The bridge needs port 53 open for container DNS.
- `mdmesh-seed.service` waits for `/opt/mdmesh/initialized.txt` to read
  `OK`, then seeds as SKILL.md describes.
- The service exports itself to the ingress (`ingress_backend`), so the
  ingress needs no `backend` role for it, and it opens its port to the
  entry machines only.
- First admin password: `clan vars get <machine>
  mdmesh-<instance>/admin-password`: for the owner to run, it prints a
  secret. `mdmesh-reset --yes` deletes everything.

### Bump the version

1. `docs/UPGRADING.md` upstream, every release passed. 0.7 needs
   PostgreSQL 18; the service has it already.
2. `version` and the three image digests, from the release's
   `manifest.json` (`components.images`).
3. The two seed SQL URLs (they contain the tag) and hashes (`files` in
   the manifest). 0.6.4 and 0.6.5 have identical SQL.
4. The image hashes in the VM test.
5. `vm-test --check mdmesh`, then `vm-test mdmesh --remote --quiet`.

## A plain NixOS module

There was one, `hostSpec.services.mdmesh` behind nginx, in
external-systems/modules until PR #90. It is the best start for a machine
outside a clan:

```sh
cd ~/external-systems/modules
git show 9b1109a^:flake-parts/nixosModules/mdmesh.nix
git show 9b1109a^:vm-tests/mdmesh.nix
```

Take fixes from the clan service, which is newer. nginx needs
`client_max_body_size 600m`, `proxy_request_buffering off`,
`proxy_read_timeout 3600s` and the WebSocket headers. For production add
what both lack: a timer for the backup in [data.md](data.md), sent off
the machine, and a tested restore.

Upstream's `setup.sh --native` writes to `/opt` and systemd by hand; it
does not fit NixOS.
