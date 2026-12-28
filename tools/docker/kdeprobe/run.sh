#!/bin/bash
set -euo pipefail
apt-get update >/dev/null 2>&1
apt-get install -y --no-install-recommends libdbus-1-dev dbus dbus-x11 >/dev/null 2>&1
cargo new /tmp/p >/dev/null 2>&1 || true
cp /src/tools/docker/kdeprobe/main.rs /tmp/p/src/main.rs
cd /tmp/p
cargo add dbus --features vendored >/dev/null 2>&1
cargo build --release 2>&1 | tail -30
dbus-run-session -- env XDG_RUNTIME_DIR=/tmp/p-run bash -c 'mkdir -p /tmp/p-run; /tmp/p/target/release/p'
