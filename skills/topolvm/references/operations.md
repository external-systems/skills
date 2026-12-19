# Operations

Sources: `docs/limitations.md`, `docs/node-maintenance.md`,
`docs/uninstall.md`, `docs/prometheus.md`, `docs/topolvm-node.md`,
`docs/topolvm-controller.md`, `docs/faq.md` (TopoLVM v0.43.0).

## Limitations

- **Volumes are node-local.** A pod with a TopoLVM PVC only runs on that
  node. Use apps that replicate themselves, or accept downtime with the
  node.
- **Create PVCs before pods.** The webhook does not block pods with missing
  PVCs; the extended scheduler cannot help them. StatefulSets with
  `volumeClaimTemplates` are the typical use.
- **topolvm-scheduler can overcommit** when many pods arrive at once: node
  annotations are not updated between decisions.
- **Snapshots, restores and clones:** thin only, same node
  ([snapshots.md](snapshots.md)).
- **`lvcreate-options` are unchecked.** raid1 doubles real use; tune
  `spare-gb`.
- **`physical-volumes`** is experimental: space is checked per VG, not
  per PV.
- **Old kernels:** the image's xfsprogs (Ubuntu based) can make xfs that
  old kernels cannot mount.
- **Leftover LVs:** deleting a PVC right after creation can leave the LV
  (external-provisioner bug). Delete stale `LogicalVolume` CRs with no
  PV.
- **`nodeName` in a pod spec** blocks binding with `WaitForFirstConsumer`;
  use node affinity (`docs/faq.md`).

## Node maintenance

Applies to PVC volumes, not generic ephemeral volumes.

- **Reboot, keep volumes:** `kubectl drain NODE --ignore-daemonsets=true`,
  reboot, `kubectl uncordon NODE`. Pods come back to the same node.
- **Retire a node:** drain, then `kubectl delete node NODE`. topolvm-node
  put the `topolvm.io/node` finalizer on the Node; topolvm-controller then
  deletes that node's PVCs and `LogicalVolume` CRs, and StatefulSets
  recreate pods and PVCs elsewhere. Data on the node is gone.
- With `controller.nodeFinalize.skipped: true` that cleanup is manual.

## Uninstall

Not reversible.

1. Delete every TopoLVM VolumeSnapshot and PVC.
2. If topolvm-scheduler was used, remove its extender from the
   kube-scheduler config (keep other extenders).
3. `helm uninstall --namespace=topolvm-system topolvm`.
4. Remove the namespace labels:
   `kubectl label namespace topolvm-system topolvm.io/webhook-` and the
   same for `kube-system` (legacy mode: `topolvm.cybozu.com/webhook-`).
5. systemd mode: `systemctl disable --now lvmd.service` on each node.

The VG and thin pool stay on the hosts; remove them with LVM (or the next
disko install) if wanted.

## Metrics

`/metrics` on topolvm-controller, topolvm-node, topolvm-scheduler and
lvmd (`lvmd.metrics.enabled`, default `:8080`). Pods carry
`prometheus.io/port: metrics`; PodMonitors are off unless
`*.prometheus.podMonitor.enabled`.

topolvm-node gauges, labels `node` and `device_class`:

| Metric | Meaning |
|---|---|
| `topolvm_volumegroup_available_bytes` | Free bytes in the VG (after `spare-gb`) |
| `topolvm_volumegroup_size_bytes` | VG size |
| `topolvm_thinpool_data_percent` | Thin pool data used, percent |
| `topolvm_thinpool_metadata_percent` | Thin pool metadata used, percent |
| `topolvm_thinpool_size_bytes` | Thin pool size |
| `topolvm_thinpool_overprovisioned_available` | Bytes still allocatable under `overprovision-ratio` |

Alert on data and metadata percent: a full thin pool stops writes in every
volume in it. Per-PV filesystem usage comes from kubelet
(`kubelet_volume_stats_*`), not from TopoLVM.

## Troubleshooting

| Symptom | Check |
|---|---|
| lvmd pod crash-loops at start | Logs: "volume group not found" or "Thin pool not found" (config vs `vgs`/`lvs` on the host); on NixOS an exec error for `/sbin/lvm` ([nixos.md](nixos.md)) |
| Thin pool does not activate after reboot | `thin_check` missing from lvm.conf; NixOS: `services.lvm.boot.thin.enable` |
| PVC Pending, no events from topolvm | `volumeBindingMode: WaitForFirstConsumer` waits for a pod; check the pod's scheduling events |
| Pod Pending "node(s) did not have enough free storage" | `kubectl get csistoragecapacities -A`, Node annotations `capacity.topolvm.io/*`, `spare-gb`, `overprovision-ratio` |
| Second controller replica Pending | Required anti-affinity on a one-node cluster: `controller.replicaCount: 1` |
| LV state stuck | `kubectl get logicalvolumes.topolvm.io` (`status.code`, `status.message`); topolvm-node logs on that node |
| Volume creation fails with status code 5 | Read-only `/etc/lvm` (docs suggest `LVM_SYSTEM_DIR`; not on NixOS, see [nixos.md](nixos.md)) |
| Snapshot stays not ready | Snapshot CRDs and snapshot-controller installed? device class thin? csi-snapshotter sidecar present (`snapshot.enabled`)? |
