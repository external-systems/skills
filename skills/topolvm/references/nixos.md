# TopoLVM on NixOS

The org runs Kubernetes (k3s or RKE2 through external-systems/clanServices)
on NixOS machines managed by clan. Four things differ from the Ubuntu
hosts TopoLVM is tested on. Each section says what to set and why.

## 1. The lvm path: `lvm-command-prefix`

lvmd (DaemonSet or embedded) runs every LVM command as

```text
/usr/bin/nsenter -m -u -i -n -p -t 1 /sbin/lvm <subcommand> ...
```

(`internal/lvmd/command/lvm_command.go:27`). `nsenter` comes from the
container image; `/sbin/lvm` is resolved **after** entering the host's
mount namespace, so it must exist on the host. NixOS has no `/sbin`, so
lvmd fails at startup on `ListVolumeGroups`.

How the setting composes (verified in code, v0.43.0):

- `lvm-command-prefix` (lvmd config, `cmd/lvmd/app/config.go`) **replaces
  the whole default list, `/sbin/lvm` included**. The command run is
  `prefix ++ [subcommand, args...]` (`slices.Concat` in `callLVMStreamed`).
  The code comment ("X /sbin/lvm lvcreate") reads as if the lvm path were
  appended; it is not. The prefix must end with the lvm binary.
- `--lvm-path` (deprecated flag on lvmd and topolvm-node) replaces only the
  last element (`/sbin/lvm`). Setting both is an error ("cannot set both
  --lvm-path and lvm-command-prefix").
- Embedded mode reads the same `lvm-command-prefix` from the lvmd config
  (`cmd/topolvm-node/app/run.go`).

Chart values (DaemonSet or embedded mode; the chart copies
`lvmd.additionalLVMDYamlContent` into `lvmd.yaml` verbatim):

```yaml
lvmd:
  additionalLVMDYamlContent:
    lvm-command-prefix:
      - /usr/bin/nsenter
      - -m
      - -u
      - -i
      - -n
      - -p
      - -t
      - "1"
      - /run/current-system/sw/bin/lvm
```

`/run/current-system/sw/bin/lvm` exists when `services.lvm.enable` is on
(the NixOS default puts lvm2 in `environment.systemPackages`). It follows
the running system generation, so lvm upgrades with the host.

Alternatives:

- `lvmd.args: ["--lvm-path=/run/current-system/sw/bin/lvm"]` (or
  `node.args` in embedded mode): shorter, but the flag is deprecated.
- A host symlink, leaving TopoLVM at its defaults:

  ```nix
  # TopoLVM's lvmd runs /sbin/lvm in the host's mount namespace.
  systemd.tmpfiles.settings.topolvm."/sbin/lvm"."L+".argument =
    "/run/current-system/sw/bin/lvm";
  ```

  This adds an FHS path to the host; the prefix setting keeps the fix in
  the cluster config instead.
- lvmd as a **host systemd service**: there is no container, and
  `/usr/bin/nsenter` does not exist on NixOS either. Set the prefix to the
  lvm binary alone, for example `lvm-command-prefix:
  ["/run/current-system/sw/bin/lvm"]`, and write the unit as a NixOS
  `systemd.services.lvmd` (upstream `deploy/systemd/lvmd.service` uses
  `/bin/mkdir` and `/opt/sbin/lvmd`). No lvmd package is in nixpkgs as far
  as this skill knows; check before packaging one (packages belong in
  external-systems/pkgs).

Do not copy the docs' `LVM_SYSTEM_DIR=/tmp` workaround (`lvmd.env`) to
NixOS: lvmd passes its environment to the host `lvm`
(`cmd.Env = os.Environ()`), so lvm would skip `/etc/lvm/lvm.conf` and lose
the `thin_check` paths below. This is inferred from the code, not tested.

## 2. Thin pools need `services.lvm.boot.thin.enable`

LVM refuses to activate a thin pool without `thin_check`. NixOS writes
`global/thin_check_executable` (and `thin_dump`, `thin_repair`, the
`cache_*` tools) into `/etc/lvm/lvm.conf` only when
`services.lvm.boot.thin.enable = true` (nixpkgs
`nixos/modules/tasks/lvm.nix`). The option's name says boot, but it also
installs `thin-provisioning-tools` and the lvm.conf lines for the running
system; the initrd part is unused when root is not on a thin LV.

```nix
services.lvm = {
  boot.thin.enable = true;   # thin_check in lvm.conf: thin pools activate
  dmeventd.enable = true;    # optional: lvm2-monitor + dmeventd watch the pool
};
```

- `dmeventd.enable` switches the package to `lvm2_dmeventd`, enables the
  `dm-event` socket and `lvm2-monitor`. It monitors thin pools (warnings as
  they fill). Auto-extending a pool also needs
  `activation/thin_pool_autoextend_threshold` in lvm.conf and free extents
  in the VG.
- Because lvmd's `lvm` runs in the host mount namespace, the store paths
  in `/etc/lvm/lvm.conf` resolve.

## 3. Declare the VG and thin pool with disko

disko creates the PV, VG and pool at install time; TopoLVM never creates a
pool. A thin pool on a dedicated partition:

```nix
disko.devices = {
  disk.main.content.partitions.k8s = {
    size = "250G";
    content = {
      type = "lvm_pv";
      vg = "k8s";
    };
  };
  lvm_vg.k8s = {
    type = "lvm_vg";
    lvs.pool0 = {
      size = "95%";          # disko runs lvcreate -l 95%FREE
      lvm_type = "thin-pool";
    };
  };
};
```

- disko turns a size ending in `%` into `-l <n>%FREE` and adds
  `--type=thin-pool` (disko `lib/types/lvm_vg.nix`). It also adds
  `dm-thin-pool` and `dm-snapshot` to `boot.initrd.kernelModules`.
- Leave free extents (95%, not 100%): the pool's metadata LV can then grow,
  and LVM keeps a spare metadata LV for repairs.
- Changing `disko.nix` on a deployed machine means a wipe. Add a pool to a
  running machine by hand (`lvcreate --type thin-pool -l 95%FREE -n pool0
  k8s`) and mirror it in `disko.nix` for the next install.
- Load the `disko` skill for the rest of the devices tree.

## 4. kubelet directory

k3s and RKE2 both use `/var/lib/kubelet`, the chart default
(`node.kubeletWorkDirectory`). Change it only if a distro or
`--kubelet-arg=root-dir=...` moves it; a wrong path fails mounts with no
clear error.

## Worked example: beelink (external-systems/home)

home PR #103 ("beelink: btrfs with zstd, subvolumes, swap and a TopoLVM
thin pool") gives beelink, a single-node k3s dev machine:

- a 250G partition as LVM PV, VG `k8s`, thin pool `pool0` at 95%
  (`machines/beelink/disko.nix`);
- `services.lvm.boot.thin.enable` and `services.lvm.dmeventd.enable`
  (`machines/beelink/configuration.nix`);
- the host's own data on btrfs.

Matching chart values for one node:

```yaml
controller:
  replicaCount: 1            # anti-affinity: a second replica never schedules
lvmd:
  deviceClasses:
    - name: thin
      volume-group: k8s
      default: true
      type: thin
      thin-pool:
        name: pool0
        overprovision-ratio: 2.0   # pick per workload; must be >= 1.0
  additionalLVMDYamlContent:
    lvm-command-prefix: [/usr/bin/nsenter, -m, -u, -i, -n, -p, -t, "1", /run/current-system/sw/bin/lvm]
storageClasses:
  - name: topolvm-thin
    storageClass:
      fsType: xfs
      isDefaultClass: false
      volumeBindingMode: WaitForFirstConsumer
      allowVolumeExpansion: true
      additionalParameters:
        '{{ include "topolvm.pluginName" . }}/device-class': "thin"
```

How the chart reaches the cluster (k3s/RKE2 `HelmChart` manifests,
kubenix, Flux) is the cluster repo's choice: see the `rancher-kubernetes`
and `kubenix` skills. Snapshots on k3s also need the snapshot CRDs and
controller ([snapshots.md](snapshots.md)).
