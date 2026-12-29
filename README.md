# cubelinux Subsystem Runtime

This project builds and publishes a Fedora bootc OCI image with the package set
used by cubelinux Subsystem. The Containerfile starts from Fedora's bootc 44
image, installs packages, and cleans the DNF cache. It includes cloud-init for
the local first-boot seed, Waypipe for host-window forwarding, and a small
VSOCK guest agent for app discovery, launch, and host-to-guest file copies. The
agent runs as the unprivileged `cubelinux` guest user. The host uses QEMU's
serial console and VSOCK; it does not need an SSH server in the VM.

The OCI image is also a bootable operating system image. The GitHub workflow
builds an x86_64 QCOW2 from the same local Buildx output, then publishes that
disk as a separate OCI artifact in GHCR.

## Packages

The Fedora 44 image adds:

- D-Bus: `dbus-broker`, `dbus-daemon` (`dbus-x11` is not installed)
- Network and shell utilities: `iputils`, `iproute`, `net-tools`, `ncurses`
- Flatpak and its KDE Discover backend: `flatpak`, `plasma-discover`,
  `plasma-discover-flatpak`
- Mesa OpenGL and Vulkan drivers
- Noto Sans CJK, Noto Sans Math, and Khmer sans and serif fonts
- User and privilege tools: `shadow-utils`, `sudo`
- VM first-boot provisioning: `cloud-init`
- Wayland app forwarding: `waypipe`
- `systemd`

The image enables `cubelinux-subsystem-guest-agent.service`. It accepts only
host-originated VSOCK connections, lists installed guest desktop entries,
launches them through Waypipe, and receives explicitly selected files into
`~/Downloads/Shared from cubelinux`. It does not expose a host filesystem mount
or an SSH service.

Discover's PackageKit/RPM, RPM-OSTree, Snap, KNewStuff, and offline-update
backends are excluded from the package transaction. Fedora's normal package
defaults remain in place. The VM host provisions the guest account and serial
auto-login from a local read-only seed disk.

## Build

Build the OCI image from this directory with Podman or Docker:

```sh
podman build -f Containerfile -t cubelinux-subsystem-runtime:44 .
```

## Published image

The GitHub Actions workflow builds and publishes the multi-architecture OCI
image to `ghcr.io/cubelinux/cubelinux-subsystem-runtime`. It uses the same tag
scheme as the main cubelinux image:

- The branch or Git ref name, such as `main`.
- A branch name containing `/` is normalized for Docker tag syntax by replacing
  slashes with hyphens. For example, `feat/subsystem-bootc-qcow2` publishes the
  branch tag `feat-subsystem-bootc-qcow2` after the workflow succeeds.
- Full and short commit tags, such as `sha-<full-commit>` and `sha-<short-commit>`.
- Unchunked bootc aliases, such as `bootc-main` or
  `bootc-feat-subsystem-bootc-qcow2`, for disk-image conversion.
- `latest` and `qcow2-latest` only on successful builds from the repository's
  default branch. Feature-branch builds keep their branch tags from replacing
  the default image.
- Semantic version tags, such as `v1.2.3`, also publish `1.2.3`, `1.2`, and `1`.

The workflow builds `amd64` and `arm64` images. Before publishing final tags,
it uses [Chunkah](https://github.com/coreos/chunkah) to split each image into
content-based OCI layers, then publishes them together as a multi-architecture
image. This lets clients reuse unchanged package layers when a new image is
pulled. The workflow also publishes a `bootc-<ref>` tag that points to the
original unchunked multi-architecture image. Use that tag when converting the
runtime into a disk image: Chunkah's content-based layers are intended for
registry reuse and do not preserve the original bootc layer layout required by
`image-builder`.

The workflow also publishes the x86_64 VM disk as an OCI artifact in the same
GHCR package as the runtime image, `ghcr.io/cubelinux/cubelinux-subsystem-runtime`.
QCOW2 tags use the `qcow2-` prefix to keep them separate from runtime image
tags. It builds the disk from a local OCI export of the same Buildx run, so it
does not pull the runtime image back from GHCR. Download the QCOW2 and its
metadata with ORAS:

```sh
oras pull ghcr.io/cubelinux/cubelinux-subsystem-runtime:qcow2-sha-<full-commit>
sha256sum -c SHA256SUMS
```

Each successful workflow run also uploads the `.qcow2`, `SHA256SUMS`, and
`build-info.txt` to that run's GitHub Actions artifacts. The artifact is named
`cubelinux-subsystem-qcow2-<commit>` and follows the repository's artifact
retention setting.

## License

cubelinux Subsystem Runtime project files are licensed under GPL-3.0-or-later.
See [LICENSE](LICENSE) and [COPYRIGHT](COPYRIGHT). Fedora and other software
included in the image retain their own licenses.
