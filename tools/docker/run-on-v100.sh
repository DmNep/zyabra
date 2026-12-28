#!/bin/bash
# Isolated LXD run for the machine where Docker Desktop cannot start a VM.
set -euo pipefail
cd /home/dm/src/zyabra
mkdir -p tools/docker/out
# shellcheck disable=SC1091
source "$HOME/.cargo/env"

cargo test --locked > tools/docker/out/cargo-test.log 2>&1 &
cargo_pid=$!

if lxc info zyabra-test >/dev/null 2>&1; then
    lxc delete --force zyabra-test
fi

lxc launch ubuntu:26.04 zyabra-test -c security.privileged=true
lxc config device add zyabra-test uinput unix-char source=/dev/uinput path=/dev/uinput mode=0666
lxc config device add zyabra-test src disk source=/home/dm/src/zyabra path=/src
lxc config device add zyabra-test out disk source=/home/dm/src/zyabra/tools/docker/out path=/out

lxc exec zyabra-test -- bash -lc 'export DEBIAN_FRONTEND=noninteractive; apt-get update && apt-get install -y xvfb x11-xkb-utils xkb-data xfonts-base x11-utils x11-apps libx11-dev gcc python3 python3-evdev kmod'

set +e
wait "$cargo_pid"
cargo_status=$?
set -e
if [[ "$cargo_status" -ne 0 ]]; then
    echo "cargo test завершился с кодом $cargo_status" >&2
    tail -n 40 tools/docker/out/cargo-test.log >&2 || true
fi
cargo build --release --locked

set +e
lxc exec zyabra-test -- env ZYABRA_BIN=/src/target/release/zyabra python3 /src/tools/docker/test_session.py
status=$?
set -e
lxc delete --force zyabra-test
if [[ "$cargo_status" -ne 0 || "$status" -ne 0 ]]; then
    exit 1
fi
