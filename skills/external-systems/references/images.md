# NixOS images for cloud servers

Every server the org creates boots NixOS from its first second, so
`clan machines update` switches it in place: no installer, no kexec, no
disk wipe. The design: pkgs' docs page "Terranix design"; the image:
pkgs' docs page "NixOS cloud image".

## Per provider

| Provider | Image | How a stack picks it |
|---|---|---|
| Hetzner Cloud | the org image, built by Nix in external-systems/pkgs (`packages.<system>.nixos-image-hcloud`, x86_64 and aarch64) and uploaded as a snapshot | `infra.hcloud.orgImage = true;`: the project's newest snapshot labelled `org-image=nixos` for the machine's `arch` |
| AWS | the official NixOS AMI | by itself (`infra.aws.ami.release`, the machine's `arch`) |

A provider without an image route gets one in pkgs first.

## Rules

- An image holds no SSH host keys, no machine id, no user keys and no
  secrets. Treat it as public.
- The admin's SSH key reaches root at first boot from the provider's
  metadata (the key the server was created with), never from the image.
- A machine's NixOS config imports the module that matches its image's
  disk layout (pkgs' `nixosModules` for the org image; nixpkgs'
  `amazon-image.nix` on AWS), not a disko layout: the config must be
  able to switch the running system.
- Servers ignore image changes (`ignore_changes`): a new image never
  replaces a running server. New servers take the newest image.
- Hetzner snapshots belong to one project. Each project needs its own
  upload before its first apply.

## Upload (Hetzner)

```sh
image-upload <stack> [x86_64|aarch64]
```

It builds the image from the repo's pinned org-pkgs and runs
`hcloud-upload-image` with the stack's token: a temporary server in
rescue mode writes the image to its disk, a snapshot is taken, the
server is deleted. The snapshot stays and costs cents a month. Upload
again after an org-pkgs bump that changes the image.

Agents may upload to a test project its repo's `AGENTS.md` names;
any other project is the owner's.
