# Configuration reference

Sources: `docs/lvmd.md`, `docs/advanced-setup.md`,
`cmd/lvmd/app/config.go`, `pkg/lvmd/types/types.go`,
`internal/lvmd/device_class_manager.go`, `charts/topolvm/values.yaml`
(TopoLVM v0.43.0, chart 17.4.0).

## lvmd.yaml

Default path `/etc/topolvm/lvmd.yaml` (`--config`). The chart renders it
from `lvmd.*` into ConfigMap `topolvm-lvmd-N` (one per entry of
`[lvmd] + lvmd.additionalConfigs`).

| Key | Default | Notes |
|---|---|---|
| `socket-name` | `/run/topolvm/lvmd.sock` | Chart: `lvmd.socketName`; must match `node.lvmdSocket`. Omitted in embedded mode |
| `device-classes` | none | At least one; at most one `default: true` |
| `lvcreate-option-classes` | none | Picked by StorageClass parameter `topolvm.io/lvcreate-option-class` |
| `lvm-command-prefix` | `[/usr/bin/nsenter, -m, -u, -i, -n, -p, -t, "1", /sbin/lvm]` | Replaces the whole command prefix, lvm binary included. Not in `docs/lvmd.md`; chart: `lvmd.additionalLVMDYamlContent`. See [nixos.md](nixos.md) |
| `lvm-command-warning-threshold` | `5m` | Logs a warning while a state-changing LVM command runs longer; `0s` disables |

Device class fields:

| Field | Default | Notes |
|---|---|---|
| `name` | none | Qualified name, max 63 chars, unique |
| `volume-group` | none | Must exist when lvmd starts |
| `default` | `false` | Used when a StorageClass names no device class |
| `spare-gb` | `10` | GiB subtracted from the VG free space lvmd reports (thick) |
| `type` | `thick` | `thick` or `thin` |
| `thin-pool.name` | none | Required for `thin`; the pool must exist when lvmd starts |
| `thin-pool.overprovision-ratio` | none | Required for `thin`, `>= 1.0`; capacity = ratio × pool size − allocated virtual size |
| `stripe`, `stripe-size` | none | Do not also pass `--stripes` in `lvcreate-options` |
| `lvcreate-options` | none | Extra `lvcreate` args; unchecked, may change real capacity (raid1 doubles it) |

The VG plus thin pool pair must be unique across device classes; a thick
and a thin class may share one VG.

lvcreate-option-class fields: `name`, `options` (extra `lvcreate` args;
when a class is selected, the device class's `stripe`, `stripe-size` and
`lvcreate-options` are ignored), `physical-volumes` (experimental, thick
only: PV paths or `@tag`s appended after the VG; add `--alloc=cling` so
resizes stay on them).

lvmd reads its config once: restart the lvmd pods (or topolvm-node, when
embedded) after a ConfigMap change. Upstream suggests Reloader for that.

`docs/lvmd.md` still lists a `--container` flag; lvmd v0.43.0 has no such
flag (`cmd/lvmd/app/root.go`).

## lvmd modes in detail

- **DaemonSet** (`lvmd.managed: true`, default): privileged pod with
  `hostPID`. `lvmd.additionalConfigs` gives node groups their own config
  (each entry with non-overlapping `nodeSelector`); works only in this
  mode.
- **Embedded** (`lvmd.managed: false`, `node.lvmdEmbedded: true`):
  topolvm-node runs with `--embed-lvmd` and `hostPID`, and mounts the lvmd
  ConfigMap at `/etc/topolvm`. Upstream: "very early stage", aimed at edge
  and IoT.
- **systemd** (`lvmd.managed: false`, lvmd on the host): config at
  `/etc/topolvm/lvmd.yaml`, unit `deploy/systemd/lvmd.service`
  (`Wants`/`After` `lvm2-monitor.service`). topolvm-node reaches it at
  `node.lvmdSocket`. Prebuilt binaries are x86 only.
- **Moving systemd to DaemonSet:** install the chart with a temporary
  socket name in both `lvmd.socketName` and `node.lvmdSocket`, check PVCs,
  stop the host service, then switch both back and restart the lvmd pods
  (`docs/advanced-setup.md`).

## Scheduling: capacity tracking or topolvm-scheduler

| | Storage capacity tracking (default) | topolvm-scheduler |
|---|---|---|
| Values | `controller.storageCapacityTracking.enabled: true` | `scheduler.enabled: true`, `controller.storageCapacityTracking.enabled: false`, `webhook.podMutatingWebhook.enabled: true` |
| Extra parts | none | Pod webhook (TLS), extender DaemonSet on control-plane nodes or Deployment + Service, kube-scheduler `--config` with `deploy/scheduler-config/scheduler-config.yaml` |
| Behaviour | Filters nodes without room | Filters and scores by free space (`scheduler.schedulerOptions` divisors, extender `weight`) |

topolvm-node publishes free space as Node annotations
`capacity.topolvm.io/<device-class>` (plus `00default`). The extender only
handles pods that request the `topolvm.io/capacity` resource, which the pod
webhook adds. On k3s or RKE2 the kube-scheduler config is a server flag;
see the `rancher-kubernetes` skill.

## Webhook TLS

Only with `webhook.podMutatingWebhook.enabled: true`:

- cert-manager (default `webhook.certManager: true`): the chart creates a
  self-signed Issuer, a CA and the serving Certificate, or uses
  `webhook.existingCertManagerIssuer`.
- Own certificate: `webhook.certManager: false`, a `kubernetes.io/tls`
  secret named in `webhook.secretName`, valid for
  `topolvm-controller.topolvm-system.svc`, and the base64 PEM CA in
  `webhook.caBundle`.

## Other chart values worth knowing

| Value | Default | Use |
|---|---|---|
| `priorityClass.enabled`, `.value` | `true`, `1000000` | Creates PriorityClass `topolvm`; pods must opt in with `priorityClassName: topolvm` |
| `controller.nodeFinalize.skipped` | `false` | `true` stops automatic PVC cleanup for deleted nodes |
| `controller.leaderElection.enabled` | `true` | Turn off only with one replica and `Recreate` updates |
| `lvmd.env` | `[]` | Extra env; passed through to the host `lvm` |
| `storageClasses[].storageClass.reclaimPolicy` | unset (`Delete`) | `Retain` keeps the LV |
| `crd.annotations` | `{}` | For example `helm.sh/resource-policy: keep` |
