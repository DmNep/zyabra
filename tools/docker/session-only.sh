#!/bin/bash
# Build the current tree and run the live keyboard session. Not a release.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    build-essential pkg-config libx11-dev curl ca-certificates \
    python3 python3-evdev \
    xserver-xorg-core xserver-xorg-video-dummy \
    x11-xkb-utils xkb-data xfonts-base x11-utils x11-apps kmod

modprobe evdev || true
modprobe uinput || true

if ! command -v cargo >/dev/null 2>&1; then
    curl --proto '=https' --tlsv1.2 -fsSL https://sh.rustup.rs | \
        sh -s -- -y --default-toolchain stable --profile minimal
fi
# shellcheck disable=SC1091
source "$HOME/.cargo/env"
unset ZYABRA_BIN
python3 /src/tools/docker/test_session.py
