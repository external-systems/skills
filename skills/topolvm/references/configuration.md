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

## StorageCapacityScoring: scoring without the extender

Stock kube-scheduler can score nodes by free storage itself, so capacity
tracking plus this gate replaces topolvm-scheduler's one advantage.

| | |
|---|---|
| Design | KEP-4049 (kubernetes/enhancements `keps/sig-storage/4049-storage-capacity-scoring-of-nodes-for-dynamic-provisioning`) |
| Feature gate | `StorageCapacityScoring`, kube-scheduler only. Replaces `VolumeCapacityPriority` (static PVs only) |
| Stages | alpha 1.33 to 1.36 (off by default), beta 1.37 (on by default) |

How the VolumeBinding plugin uses it (kubernetes `pkg/scheduler/framework/plugins/volumebinding`):

- **Filter (always):** a node passes if a `CSIStorageCapacity` for the
  PVC's StorageClass and the node's topology has room. It prefers
  `maximumVolumeSize`, else `capacity` (`binder.go`, `volumeLimit`).
  Needs `WaitForFirstConsumer` and `CSIDriver.storageCapacity: true`.
- **Score (with the gate):** `utilization = requested / capacity × 100`,
  mapped through `VolumeBindingArgs.shape` (`scorer.go`). With no shape set
  and the gate on, the default is utilization 0 → score 10, 100 → 0
  (`apis/config/v1/defaults.go`): **prefer the node with the most free
  space** (room to expand). Invert the points to pack instead. Several
  StorageClasses in one pod average with equal weight.
- Only pods whose volumes are **all dynamically provisioned** get this
  score; any static binding falls back to the static scoring.
- VolumeBinding's score weight is 1 among the default plugins
  (TaintToleration 3; NodeAffinity, PodTopologySpread, InterPodAffinity 2):
  storage nudges placement, it does not override the rest.

With TopoLVM (verified against v0.43.0):

- **Works as-is** with the chart default: `CSIDriver.storageCapacity: true`
  and the provisioner's `--enable-capacity`
  (`templates/controller/csidriver.yaml`, `deployment.yaml`). TopoLVM's
  topology is one node, so the provisioner publishes one
  `CSIStorageCapacity` per node per StorageClass; `GetCapacity` reads the
  class's `topolvm.io/device-class`, so thick and thin classes score
  separately. No extender, webhook or TLS.
- **Thin classes report virtual free space:**
  `overprovision-ratio × pool size − sum of thin LV sizes`
  (`internal/lvmd/command/lvm.go`, `FreeBytes`). The score tracks
  allocation, not data written (`data_percent`). At ratio 1.0 the
  scheduler never over-commits; above 1.0 a node can score well while its
  pool is physically near full, so alert on pool data and metadata use.
  Thin snapshots are thin LVs too, so they likely count toward allocation.
- **No `maximumVolumeSize`:** TopoLVM reports total available only. On a
  thick class whose VG spans several PVs, a volume larger than any single
  PV's free space may pass the filter and fail to create.
- **`spare-gb`** (default 10) is already subtracted from what is reported.
- **Stale numbers:** free space flows node annotation → controller →
  `CSIStorageCapacity` on a poll, so a burst of PVCs sees the same value
  and some retry. The extender has the same race (`docs/limitations.md`).
- **Single node:** nothing to rank; only the filter matters.

Turning it on (k3s or RKE2 before 1.37):

```text
--kube-scheduler-arg=feature-gates=StorageCapacityScoring=true
```

The default shape applies without a config file. A custom shape (packing)
needs a `KubeSchedulerConfiguration` with `VolumeBindingArgs.shape`, passed
with `--kube-scheduler-arg=config=<path>`. From 1.37 it is on by default.
Keep `topolvm-scheduler` and the pod webhook off.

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
