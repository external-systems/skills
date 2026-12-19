---
name: topolvm
description: "TopoLVM, the CSI driver topolvm.io for node-local LVM volumes on Kubernetes: components and the LogicalVolume CRD, Helm install, lvmd config (device classes thick and thin, thin pools, overprovision-ratio, spare-gb, lvcreate-option-classes), lvmd as DaemonSet, embedded or systemd, StorageClasses, capacity tracking, kube-scheduler StorageCapacityScoring vs topolvm-scheduler, VolumeSnapshot, restore and clone on thin pools, NixOS hosts (lvm path, thin_check, disko thin pool), small-node tuning, metrics, node removal, uninstall. Load for TopoLVM, topolvm.io, lvmd, LVM CSI or local PV on LVM, thin pool volumes for Kubernetes, or VolumeSnapshot with LVM."
---

# topolvm

[TopoLVM](https://github.com/topolvm/topolvm) is a CSI plugin that carves
Kubernetes volumes out of an LVM volume group on each node. Volumes are
node-local: no replication, and a pod follows its volume's node. CSI
driver name and StorageClass provisioner: `topolvm.io` (`useLegacy: true`
switches to the old `topolvm.cybozu.com`).

Written against **TopoLVM v0.43.0, Helm chart 17.4.0** (repo `main` of
2026-12-17). Supported: Kubernetes 1.34 to 1.36, lvm2 2.02.163 or later,
ext4, xfs and btrfs. Check the release notes before relying on a default
below for another version.

## Where the docs are

| Topic | Source |
|---|---|
| Docs index | https://github.com/topolvm/topolvm/tree/main/docs |
| Install | `docs/getting-started.md`, `docs/advanced-setup.md` |
| lvmd config | `docs/lvmd.md`, sample `deploy/lvmd-config/lvmd.yaml` |
| Chart values | `charts/topolvm/values.yaml` (helm repo https://topolvm.github.io/topolvm) |
| Snapshots | `docs/snapshot-and-restore.md` |
| Limitations | `docs/limitations.md` |
| Node removal, reboot | `docs/node-maintenance.md` |
| Uninstall | `docs/uninstall.md` |
| Metrics | `docs/prometheus.md`, `docs/topolvm-node.md` |
| Design, components | `docs/design.md`, `docs/topolvm-controller.md`, `docs/topolvm-node.md`, `docs/topolvm-scheduler.md`, `docs/logical-volume-crd.md` |
| Releases | https://github.com/topolvm/topolvm/releases |

Docs lag the code in places; this skill notes where (cert-manager, the
`--container` flag, `lvm-command-prefix`). Read the code when they
disagree.

## Route the task

| Task | Read |
|---|---|
| Running TopoLVM on NixOS hosts (k3s or RKE2 from clanServices): lvm path, thin pools, disko, values | [references/nixos.md](references/nixos.md) |
| VolumeSnapshot, restore, PVC clone; snapshot CRDs and controller | [references/snapshots.md](references/snapshots.md) |
| lvmd config fields, lvmd modes in detail, scheduler extender, StorageCapacityScoring, webhook TLS | [references/configuration.md](references/configuration.md) |
| Limitations, node maintenance, uninstall, metrics, troubleshooting | [references/operations.md](references/operations.md) |

## Components

| Component | Kind (chart) | Job |
|---|---|---|
| `topolvm-controller` | Deployment, 2 replicas | CSI controller (create, delete, expand, capacity, snapshots); sidecars csi-provisioner, csi-resizer, csi-snapshotter, liveness-probe; cleans up PVCs of deleted nodes |
| `topolvm-node` | DaemonSet | CSI node service (mkfs, mount, stats, expand); watches `LogicalVolume` CRs and asks lvmd to act; annotates its Node with `capacity.topolvm.io/<device-class>` |
| `lvmd` | DaemonSet (default), or inside topolvm-node, or host systemd | gRPC over a unix socket; runs `lvm` on the host |
| `topolvm-scheduler` | off by default | kube-scheduler extender; only needed instead of storage capacity tracking |

Provisioning: csi-provisioner calls the controller, the controller creates
a `LogicalVolume` CR (`topolvm.io/v1`) naming the node, topolvm-node on
that node creates the LV through lvmd and fills `status.volumeID`. Deleting
the CR (it has a finalizer) removes the LV.

## Install essentials

Prerequisite: the volume group (and thin pool, for thin classes) exists on
every node before lvmd starts. lvmd exits if a configured VG or thin pool is
missing (`cmd/lvmd/app/root.go`).

```sh
helm repo add topolvm https://topolvm.github.io/topolvm
helm install --namespace=topolvm-system --create-namespace topolvm topolvm/topolvm -f values.yaml
```

- **cert-manager is only needed for the pod mutating webhook.** The docs
  say the chart depends on it, but in chart 17.4.0 every certificate,
  issuer and the webhook itself sit behind
  `webhook.podMutatingWebhook.enabled` (default `false`); without it the
  controller runs `--enable-webhooks=false`. With the webhook on, either
  cert-manager (`webhook.certManager: true`, default) or your own TLS
  secret (`webhook.certManager: false`, `webhook.secretName`,
  `webhook.caBundle`). The bundled `cert-manager.enabled` subchart is
  deprecated.
- **Scheduling:** storage capacity tracking is the default
  (`controller.storageCapacityTracking.enabled: true`) and needs nothing
  else. To also score nodes by free space, prefer kube-scheduler's
  `StorageCapacityScoring` gate (alpha 1.33 to 1.36, on by default from
  1.37) over topolvm-scheduler, which needs the pod webhook (so
  cert-manager or own TLS) and a kube-scheduler config change. Thin
  classes report virtual free space; see
  [references/configuration.md](references/configuration.md).
- **Namespace:** a release outside `topolvm-system` must be listed in
  `webhook.podMutatingWebhook.ignoreNamespaces` (circular startup
  otherwise).
- **kubelet dir:** `node.kubeletWorkDirectory` (default `/var/lib/kubelet`,
  right for k3s and RKE2; microk8s differs).
- lvmd and topolvm-node pods are privileged and use `hostPID`; a namespace
  under Pod Security enforcement needs the `privileged` level.

## Device classes and StorageClasses

A **device class** maps a name to a VG (thick) or to a thin pool in a VG
(thin). Set them in `lvmd.deviceClasses`. Exactly one may be `default`.

```yaml
lvmd:
  deviceClasses:
    - name: ssd                 # thick: LVs straight from the VG
      volume-group: myvg1
      default: true
      spare-gb: 10              # GiB held back from reported free space (default 10)
    - name: thin                # thin: LVs in an existing thin pool
      volume-group: myvg1
      type: thin
      thin-pool:
        name: pool0             # TopoLVM never creates the pool
        overprovision-ratio: 5.0  # must be >= 1.0
storageClasses:
  - name: topolvm-thin
    storageClass:
      fsType: xfs               # ext4, xfs, btrfs (beta)
      isDefaultClass: false
      volumeBindingMode: WaitForFirstConsumer
      allowVolumeExpansion: true
      additionalParameters:
        '{{ include "topolvm.pluginName" . }}/device-class': "thin"
```

- Thin capacity reported to the scheduler is
  `overprovision-ratio × pool size − virtual size already allocated`
  (`internal/lvmd/command/lvm.go`, `ThinPoolUsage.FreeBytes`).
- StorageClass parameters: `topolvm.io/device-class` (omitted: the default
  class), `topolvm.io/lvcreate-option-class`, `csi.storage.k8s.io/fstype`.
- Keep `WaitForFirstConsumer`: with `Immediate` TopoLVM cannot place pods
  well.
- `reclaimPolicy: Retain` keeps the `LogicalVolume` and the LV after the PVC
  is gone; delete the `LogicalVolume` to free the LV.
- The chart's default class is `topolvm-provisioner` on device class `ssd`
  in VG `myvg1`; override both for real nodes.

## lvmd modes

| Mode | Values | Trade-off |
|---|---|---|
| DaemonSet (default) | `lvmd.managed: true` | Recommended; separate pod per node; only mode that supports `lvmd.additionalConfigs` (per-node-group configs) |
| Embedded in topolvm-node | `lvmd.managed: false`, `node.lvmdEmbedded: true` | One pod fewer per node; docs call it "very early stage"; never set both true (lvmd would start twice) |
| Host systemd service | `lvmd.managed: false`, lvmd binary plus `deploy/systemd/lvmd.service` on each host | For hosts where privileged `hostPID` pods are not allowed; you manage binary, config and upgrades per host |

The two pod modes run `lvm` on the host through `nsenter` into PID 1's
namespaces. Default command: `/usr/bin/nsenter -m -u -i -n -p -t 1 /sbin/lvm`
(`internal/lvmd/command/lvm_command.go`). NixOS has no `/sbin/lvm`: read
[references/nixos.md](references/nixos.md) before installing there.

## Small nodes

Every chart default below is from `charts/topolvm/values.yaml` 17.4.0.

- `resources.*` are all `{}`: no requests or limits on any container. Set
  them if the cluster needs requests for scheduling or QoS; the values file
  carries commented examples only (for example topolvm-node 100Mi/100m
  requests, 500Mi/500m limits), not measured needs.
- `controller.replicaCount: 2` with a required pod anti-affinity per
  hostname: on a single-node cluster the second replica stays Pending. Set
  `controller.replicaCount: 1` there.
- topolvm-scheduler is off and the pod webhook is off by default: keep both
  off with capacity tracking, and no cert-manager is needed.
- `snapshot.enabled: true` adds the csi-snapshotter sidecar; set it `false`
  when no class is thin or snapshots are unused.
- `node.lvmdEmbedded: true` (with `lvmd.managed: false`) saves the lvmd pod
  per node, at the cost of an early-stage mode.
- `node.volumeHealth: true` runs LVM commands for every volume on every
  stats request; `false` cuts that load (kubelet uses it only with the
  CSIVolumeHealth feature gate).
- Metrics stay on (`*.metrics.enabled`); PodMonitors are off by default.

## Snapshots in one paragraph

Snapshots, restores and PVC clones work only for **thin** device classes,
and the new volume lands on the **same node and device class** as its
source. The cluster also needs the external-snapshotter CRDs and the
snapshot-controller (RKE2 ships them; k3s does not). Details and install
commands: [references/snapshots.md](references/snapshots.md).

## TopoLVM vs OpenEBS LVM LocalPV

Both put PVs on node-local LVM. For the OpenEBS side load the `openebs`
skill. Differences that usually decide it:

- TopoLVM implements `CLONE_VOLUME` (thin); OpenEBS lvm-localpv does not
  (its `docs/csi_capability.md`).
- Both restore snapshots only from thin volumes; OpenEBS gained restore in
  lvm-localpv v1.8.0.
- TopoLVM uses one existing, named thin pool per device class; OpenEBS
  creates `VG_thinpool` itself.
- Neither needs cert-manager by default (TopoLVM: only with the pod
  webhook).
- TopoLVM can score nodes by free space (topolvm-scheduler); OpenEBS ships
  as part of a larger umbrella chart.
