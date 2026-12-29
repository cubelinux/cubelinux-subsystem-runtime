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
        dbus-daemon \
        cloud-init \
        iputils \
        iproute \
        net-tools \
        ncurses \
        flatpak \
        waypipe \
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
    if rpm -q openssh-server >/dev/null 2>&1; then \
        dnf -y remove openssh-server; \
    fi && \
    ! rpm -q openssh-server && \
    dnf clean all && \
    rm -rf /var/cache/dnf && \
    systemctl --root=/ enable \
        cloud-init-local.service \
        cloud-init-main.service \
        cloud-config.service \
        cloud-final.service && \
    ! rpm -q xorg-x11-server-Xwayland

COPY guest/cubelinux-subsystem-guest-agent.py /usr/libexec/cubelinux-subsystem/guest-agent.py
COPY guest/cubelinux-subsystem-guest-agent.service /usr/lib/systemd/system/cubelinux-subsystem-guest-agent.service

RUN chmod 0755 /usr/libexec/cubelinux-subsystem/guest-agent.py && \
    systemctl --root=/ enable cubelinux-subsystem-guest-agent.service
