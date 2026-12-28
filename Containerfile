# syntax=docker/dockerfile:1

FROM quay.io/fedora/fedora-bootc:44

RUN dnf -y \
        --setopt=install_weak_deps=False \
        --exclude='PackageKit*' \
        --exclude='plasma-discover-kns*' \
        --exclude='plasma-discover-offline-updates*' \
        --exclude='plasma-discover-packagekit*' \
        --exclude='plasma-discover-rpm-ostree*' \
        --exclude='plasma-discover-snap*' \
        --exclude='rpm-ostree*' \
        install \
        dbus-broker \
        dbus-x11 \
        cloud-init \
        iputils \
        iproute \
        net-tools \
        ncurses \
        flatpak \
        mesa-dri-drivers \
        mesa-vulkan-drivers \
        google-noto-sans-cjk-vf-fonts \
        google-noto-sans-math-fonts \
        google-noto-sans-khmer-vf-fonts \
        google-noto-serif-khmer-vf-fonts \
        plasma-discover \
        plasma-discover-flatpak \
        shadow-utils \
        sudo \
        systemd && \
    dnf clean all && \
    rm -rf /var/cache/dnf && \
    systemctl --root=/ enable \
        cloud-init-local.service \
        cloud-init.service \
        cloud-config.service \
        cloud-final.service
