FROM rust:1-bookworm

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        xserver-xorg-core \
        xserver-xorg-video-dummy \
        x11-xkb-utils \
        xkb-data \
        xfonts-base \
        x11-utils \
        x11-apps \
        libx11-dev \
        libdbus-1-dev \
        dbus \
        dbus-x11 \
        gcc \
        python3 \
        python3-evdev \
        python3-dbus \
        python3-gi \
        kmod \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
CMD ["python3", "/src/tools/docker/test_session.py"]
