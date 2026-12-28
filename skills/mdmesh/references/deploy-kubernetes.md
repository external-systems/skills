# MDMesh on Kubernetes

Upstream has no chart. `assets/chart` is ours: PostgreSQL, server, web and
supervisor, the seed Job, an Ingress. Copy it into the repo that deploys
it; it is a start to own, not a dependency.

```sh
cp -r <skill>/assets/chart ./mdmesh && chmod -R u+w ./mdmesh
./mdmesh/files/fetch.sh 0.6.5       # seed SQL, checked; prints the digests
kubectl create namespace mdmesh
# Secret `mdmesh`: DB_PASSWORD, HASH_SECRET, ADMIN_PASSWORD; letters and
# digits only. From the cluster's secret tooling, not from a file in git.
helm -n mdmesh install mdmesh ./mdmesh \
  --set hostname=mdm.example.com --set trustedProxies=<pod CIDR>
kubectl -n mdmesh wait --for=condition=complete job/mdmesh-seed-1 --timeout=10m
curl -fsS https://mdm.example.com/healthz
```

Then sign in as `admin` with `ADMIN_PASSWORD` and set a new one.

## Why the chart is the way it is

| Choice | Reason |
|---|---|
| Services are called `server`, `supervisor`, `web`, `postgres` | The first two are built into the web image. So: one release per namespace |
| `enableServiceLinks: false` | A Service `supervisor` injects `SUPERVISOR_PORT=tcp://...`, which the supervisor reads as its port |
| `replicas: 1`, `Recreate` | One server process only, and ReadWriteOnce volumes |
| `email-templates` init container | Docker fills a new volume from the image, Kubernetes mounts it empty |
| `startupProbe` of 30 minutes | A kill during a migration leaves Liquibase's lock behind |
| web is ready without the server | It shows a recovery page meanwhile |
| Seed is a plain Job per revision, not a hook | A hook would hold `helm` until the migrations end, and fail the release at its timeout. So `helm` returning is not the end: wait for the Job |
| PVCs have `resource-policy: keep` | `helm uninstall` must not delete the fleet |
| No `runAsNonRoot` or read-only root | server and web start as root, write their config, then drop privileges |

## The ingress controller

- `trustedProxies` is where the controller's pods connect *from*. With a
  host-network controller that is the node addresses, not the pod CIDR.
- Traefik: `respondingTimeouts.readTimeout` on the entry point (static
  configuration, not an annotation): `1800s`.
- ingress-nginx: annotations `proxy-body-size: 600m`,
  `proxy-read-timeout: "3600"`, `proxy-request-buffering: "off"`.
- Gateway API: set `ingress.enabled=false` and route `/` to Service `web`,
  port 8080. Keep it one route: MDMesh's edge does the paths.

## Upgrade

1. Read upstream's version notes, then back up ([data.md](data.md)).
2. `files/fetch.sh <new>`, the digests into `values.yaml`, `appVersion`
   in `Chart.yaml`.
3. Pull the new server image on the node first: with `Recreate` the
   server is down for as long as the pull takes.
4. `helm upgrade`, then wait for `job/mdmesh-seed-<revision>`.

`helm rollback` does not roll back the database: restore the backup.

## Production

- Use an operator (CloudNativePG) or a managed PostgreSQL 18 instead of
  the chart's: set `DB_HOST` on the server and seed Job and drop the
  Deployment. The chart makes no backups.
- Add NetworkPolicies: only web reaches server and supervisor, only server
  and the seed Job reach postgres.
- Argo CD renders with `helm template`, where the revision is always 1: the
  seed Job keeps its name and cannot be changed. Make it a sync hook there
  (`argocd.argoproj.io/hook: Sync`, delete policy
  `BeforeHookCreation`). Flux runs real Helm and needs nothing.
