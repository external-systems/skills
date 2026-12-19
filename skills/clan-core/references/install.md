# Installing a machine with `clan machines install`

How a first install (or a wipe and reinstall) works, what it writes
back to the repo, and the procedure for a **physical machine booted
from a USB installer**. Source: clan-core
`pkgs/clan-cli/clan_lib/machines/install.py` (pinned in the home repo,
2026-12).

## What the command does, in order

1. **Generates missing vars** (`run_generators`): any var the machine
   declares but has not got yet is generated, encrypted and **committed**
   to the current branch. Vars with `neededFor = "partitioning"` and
   the activation/users/services vars are uploaded to the target.
2. **Runs nixos-anywhere one phase at a time.** With no `--phases`
   the phases are `kexec,disko,install,reboot`:

   | Phase | Does | Skip it when |
   |---|---|---|
   | `kexec` | boots a NixOS installer in RAM on the target (for targets running another OS) | the target already runs a NixOS installer (the clan USB installer) |
   | `disko` | wipes and partitions the disks from `machines/<m>/disko.nix` | never on a fresh install |
   | `install` | builds and installs the system closure, the bootloader and the vars | never |
   | `reboot` | reboots the target | the target would boot the USB stick again (physical machines) |

3. **`--update-hardware-config nixos-facter`** (optional, default
   `none`): rescans the hardware and **commits**
   `machines/<m>/facter.json`.
4. **Persists the install time** (on unless `--no-persist-state`):
   writes `machines.<m>.installedAt` (unix time) into the repo-root
   `inventory.json` and **commits** it ("update install time of <m>").

`--no-reboot` still works but is deprecated: list the phases instead.

## Never install from `main`

Steps 1, 3 and 4 commit to whatever branch is checked out, and `main`
takes PRs only. Run the install from the worktree of the PR that
changes the machine (or a new `install-<m>` branch), push afterwards,
and let the commits ride in that PR. In the home repo: the
`worktree` script, then `clan machines install` from that directory
(its devenv shell supplies the GitHub token for the private `secrets`
input and loads `SOPS_AGE_KEY` from 1Password through varlock: approve
the 1Password prompts, one for the age key, more if commits are signed
through 1Password).

## Physical machine from the USB installer

1. Boot the target from the clan installer USB stick. It shows the
   root password (and a QR code) on screen.
2. **Put an SSH key on it.** With an SSH agent holding many keys (the
   1Password agent), password login fails with "Too many authentication
   failures": every agent key is offered first and counts against
   sshd's `MaxAuthTries`. Copy one key with public-key auth off:

   ```sh
   ssh-copy-id -o PubkeyAuthentication=no \
     -o PreferredAuthentications=password,keyboard-interactive \
     -i ~/.ssh/<fleet-key>.pub root@<installer-ip>
   ```

   For later commands, offer only that key:
   `ssh -o IdentitiesOnly=yes -i ~/.ssh/<fleet-key>.pub ...`, or clear
   `SSH_AUTH_SOCK` and pass the private key with `-i`. `clan machines
   install` also takes `--password` (or `-j`/`-P` with the installer's
   JSON or QR) instead of a key.
3. Review what the wipe destroys (`lsblk`, mount the old root read-only
   if data must be copied off) and check the disk id in `disko.nix`
   matches `ls /dev/disk/by-id` on the installer.
4. Install **without kexec and without reboot**:

   ```sh
   clan machines install <m> --target-host root@<installer-ip> \
     --build-on local --phases disko,install \
     --yes --host-key-check accept-new
   ```

   - `--build-on local` (owner preference, every install): the closure is
     built where the command runs, with that machine's caches and remote
     builders, then copied. With the default `auto`, nixos-anywhere let
     the USB installer fetch from `cache.nixos.org` itself, and it could
     not reach the fleet's tailnet cache (euc-hel-0).
   - no `kexec`: the installer is already NixOS in RAM.
   - no `reboot`: the firmware would boot the USB stick again.
5. Check the result on the installer before it goes away: `lsblk -f`,
   `btrfs subvolume list`, `vgs`/`lvs`, whatever the layout promises.
6. **Power off** (`ssh root@<installer-ip> poweroff`), remove the USB
   stick, power on: the machine boots its own disk.
7. **Push** the branch (the `installedAt` commit, and any vars or
   `facter.json` commits) and merge the PR.
8. The machine has a new SSH host key: `ssh-keygen -R <ip>` before the
   next connection. Later changes go through `clan machines update <m>
   --build-host localhost` from `main` (see below).

## Updating an installed machine

`clan machines update <m>` builds **on the target** unless told
otherwise. A target has no GitHub token, so fetching a private input
(the home repo's `secrets`) fails with HTTP 404. Owner rule:

```sh
clan machines update <m> --build-host localhost
```

- `--build-host localhost` builds where the command runs (token, local
  caches, remote builders such as euc-hel-0) and copies the closure.
  It needs no `--upload-inputs`: with a local build host clan uploads
  no sources at all (`clan_lib/machines/update.py`: sources are uploaded
  only when the build host is a `Remote`).
- `--upload-inputs` is for a **remote** build host: it copies all flake
  inputs from here instead of letting that host download them.
- `--specialisation <name>`: switch the running system into that
  specialisation (use it when the machine is booted in one, so the live
  switch does not drop it). **It also makes the specialisation the GRUB
  default**: clan runs the specialisation's `switch-to-configuration`,
  which writes the boot menu from that system. The top entry then boots
  the specialisation, and the other entries move under "NixOS - All
  configurations" → "Configuration N" (Default, and each specialisation).
  If the machine should boot the default system next time, reset the boot
  menu afterwards, without touching the running system:

  ```sh
  ssh root@<ip> /nix/var/nix/profiles/system/bin/switch-to-configuration boot
  ```

  The top entry is then "NixOS - Default", with the specialisations
  listed after it. Seen on beelink 2026-12-19: updated with
  `--specialisation kde`, it rebooted into `kde` (Odoo off) until the
  reset above.
- `--target-host root@<ip>` overrides the inventory's deploy target,
  for example on the LAN.
- Updates run from `main` (nothing is committed), but only when the
  owner runs them or allows it in the session.

## Worked example: beelink (home repo, 2026-12-19)

Wipe and reinstall from home PR #103's worktree (btrfs subvolumes, swap,
a 250G LVM thin pool): `--phases disko,install`, about 5,000 log lines,
exit 0. Afterwards the installer showed the five partitions, VG `k8s`
with `pool0`, all btrfs subvolumes, and the PR branch had one new commit,
`inventory.json: update install time of beelink` (signed). Then
`systemctl poweroff`, USB out, power on.

## Gotchas

- `clan machines install` asks for confirmation unless `--yes`; with
  `--host-key-check ask` (default) it also stops on an unknown host key.
- The install builds the full system closure: large desktops take a
  while. With `--build-on local` the home repo's remote builder
  (euc-hel-0) and its cache take part as for any local build.
- Warnings "Cannot read ssh key '/etc/ssh/ssh_host_*_key'" during the
  install phase are harmless: the new system's host keys do not exist
  until its first boot.
- A layout change on an installed machine always means this whole
  procedure: `clan machines update` never repartitions (the `disko`
  skill).
