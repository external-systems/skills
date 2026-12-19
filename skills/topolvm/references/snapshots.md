# Snapshots, restore and clone

Source: `docs/snapshot-and-restore.md`, `docs/limitations.md`,
`internal/driver/controller.go`, `internal/lvmd/lvservice.go` (TopoLVM
v0.43.0).

## Rules

- **Thin only.** lvmd answers `Unimplemented` ("Thick snapshots are not
  implemented yet") for a thick device class. Snapshots are LVM thin
  snapshots of the source LV.
- **Same node, same device class.** A restore or clone is created on the
  source volume's node; a different device class fails with
  "device class mismatch".
- **Size:** the new PVC must be at least the source size ("requested size
  is smaller than the size of the source").
- **Same StorageClass contents.** A restored or cloned PV whose
  StorageClass differs from the source's (for example another device
  class) can leave its pod unschedulable (`docs/limitations.md`).
- The controller advertises `CREATE_DELETE_SNAPSHOT` and `CLONE_VOLUME`
  (`controller.go`); PVC-to-PVC clones use `dataSource` kind
  `PersistentVolumeClaim` with the same rules.

## What the cluster needs

1. A thin pool on each node and a thin device class
   ([configuration.md](configuration.md); NixOS: [nixos.md](nixos.md)).
2. The **external-snapshotter CRDs**, `snapshot.storage.k8s.io/v1`:
   `VolumeSnapshotClass`, `VolumeSnapshotContent`, `VolumeSnapshot`.
3. The **snapshot-controller** (one per cluster, serves every CSI driver).
4. The **csi-snapshotter sidecar** in topolvm-controller: the chart adds it
   while `snapshot.enabled: true` (default). Its image comes from
   `topolvm-with-sidecar`; override with `image.csi.csiSnapshotter`.

Who ships 2 and 3:

- **RKE2** packages `rke2-snapshot-controller` (and its CRD chart) as
  default components (`rancher-kubernetes` skill, `references/rke2.md`).
- **k3s** does not (its packaged components are coredns, traefik,
  local-storage, metrics-server and servicelb); install them yourself.

## Installing CRDs and controller

TopoLVM v0.43.0 builds and e2e-tests against **external-snapshotter
v8.6.0** (`versions.mk` `EXTERNAL_SNAPSHOTTER_VERSION`, `go.mod`
`client/v8 v8.6.0`). The latest upstream release at the time of writing is
v8.7.1 (2026-11-23). Pin one tag and keep CRDs and controller on it.

What TopoLVM's e2e applies (`test/e2e/Makefile`), with `V=8.6.0`:

```sh
B=https://raw.githubusercontent.com/kubernetes-csi/external-snapshotter/v$V
kubectl apply -f $B/client/config/crd/snapshot.storage.k8s.io_volumesnapshotclasses.yaml
kubectl apply -f $B/client/config/crd/snapshot.storage.k8s.io_volumesnapshotcontents.yaml
kubectl apply -f $B/client/config/crd/snapshot.storage.k8s.io_volumesnapshots.yaml
kubectl apply -f $B/deploy/kubernetes/snapshot-controller/rbac-snapshot-controller.yaml
kubectl apply -f $B/deploy/kubernetes/snapshot-controller/setup-snapshot-controller.yaml
```

Upstream's own usage (README, https://github.com/kubernetes-csi/external-snapshotter#usage),
from a checkout of the tag:

```sh
kubectl kustomize client/config/crd | kubectl create -f -
kubectl -n kube-system kustomize deploy/kubernetes/snapshot-controller | kubectl create -f -
```

Checked at tag v8.6.0:

- The kustomize CRD set also installs the three VolumeGroupSnapshot CRDs
  (`groupsnapshot.storage.k8s.io`, versions v1, v1beta1, v1beta2).
  TopoLVM does not use group snapshots; the three per-file applies above
  skip them.
- `setup-snapshot-controller.yaml` deploys into `kube-system` and pins
  image `registry.k8s.io/sig-storage/snapshot-controller:v8.5.0`, not
  v8.6.0. Check the image tag of whatever tag you pin.

In a declarative cluster, ship the same tag's files through the cluster's
manifest path (k3s auto-deploy manifests, kubenix, Flux) rather than
`kubectl` by hand.

## Manifests

```yaml
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshotClass
metadata:
  name: topolvm-thin
driver: topolvm.io
deletionPolicy: Delete
---
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata:
  name: my-snapshot
spec:
  volumeSnapshotClassName: topolvm-thin
  source:
    persistentVolumeClaimName: my-pvc
---
kind: PersistentVolumeClaim     # restore
apiVersion: v1
metadata:
  name: my-pvc-restored
spec:
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi              # >= source size
  storageClassName: topolvm-thin   # same StorageClass as the source
  dataSourceRef:
    name: my-snapshot
    kind: VolumeSnapshot
    apiGroup: snapshot.storage.k8s.io
```

For a clone, set `dataSource: {kind: PersistentVolumeClaim, name: my-pvc}`.

## Capacity

Thin snapshots share blocks with their origin, but count against the
pool's virtual size, so they use up `overprovision-ratio` headroom. Watch
`topolvm_thinpool_data_percent` and `topolvm_thinpool_metadata_percent`
([operations.md](operations.md)): a full thin pool fails writes in every
volume of that pool.
