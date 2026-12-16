# syntax=docker/dockerfile:1
# =============================================================================
# stm32-agent — agent-oriented embedded development image (STM32 + RP2350)
#
# Base : uoohyo/stm32-cmake (STM32CubeCLT: CubeMX, CubeProgrammer, GNU ARM GCC,
#                            CMake, Ninja, Git) on Ubuntu 24.04
# Adds :
#   1. embedded-debugger-mcp — ST-Link/SWD debug MCP (probe-rs: STM32 + RP2040 +
#                              RP235x targets, halt/run/step, breakpoints, flash,
#                              RTT, HardFault triage)
#   2. stm32-mcp             — STM32 serial/VCP, live SWD memory, OpenOCD flash
#   3. stm32-docs            — STM32 HAL docs semantic search (Voyage API key)
#   4. pico-dev (PicoMCP)    — RP2040/RP2350 build (ninja), flash (picotool),
#                              serial monitor, device info/reboot
#   5. picotool-info         — RP2350 deep info, partitions, UF2/ELF analysis
#   6. arduino-mcp-server    — Arduino compile/upload/serial (arduino-cli:
#                              official AVR boards + STM32 Arduino cores)
#   7. playwright + Chromium — headless browser tests (/opt/playwright-venv)
#   + picotool 2.3.1, pico-sdk 2.3.1, openocd, stlink-tools,
#     gcc-riscv64-unknown-elf (RP2350 Hazard3 core), gdb-avr, avarice,
#     arduino-cli with arduino:avr + STMicroelectronics:stm32 cores
# =============================================================================

# ---------- Stage 1: build the Rust debug MCP ----------
FROM rust:1-bookworm AS debug-mcp-builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        git pkg-config libusb-1.0-0-dev \
    && rm -rf /var/lib/apt/lists/*

# probe-rs 0.32 (pinned by this project) requires rustc >= 1.89;
# rust:1 tracks the latest stable toolchain.
ARG DEBUGGER_MCP_REF=v0.4.0
RUN git clone --depth 1 --branch "${DEBUGGER_MCP_REF}" \
        https://github.com/Adancurusul/embedded-debugger-mcp.git /src
WORKDIR /src
RUN cargo build --release

# ---------- Stage 2: build picotool (RP2040/RP2350 flash & info CLI) ----------
FROM ubuntu:24.04 AS picotool-builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        git ca-certificates cmake build-essential pkg-config libusb-1.0-0-dev \
    && rm -rf /var/lib/apt/lists/*

# picotool's CMake requires PICO_SDK_PATH (pico_sdk_import.cmake).
ARG PICO_SDK_REF=2.3.1
RUN git clone --depth 1 --branch "${PICO_SDK_REF}" \
        https://github.com/raspberrypi/pico-sdk.git /pico-sdk
ENV PICO_SDK_PATH=/pico-sdk

ARG PICOTOOL_REF=2.3.1
RUN git clone --depth 1 --branch "${PICOTOOL_REF}" \
        https://github.com/raspberrypi/picotool.git /src
WORKDIR /src
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build -j"$(nproc)"

# ---------- Stage 3: runtime ----------
FROM uoohyo/stm32-cmake:latest

# The base image switches to stm32user; become root for package installation.
USER root

# System packages:
#   python3/venv/pip          — Python MCP servers
#   openocd                   — flash backend for stm32-mcp
#   stlink-tools              — st-info / st-flash used by stm32-mcp
#   libgl1                    — runtime lib for opencv-python (stm32-mcp)
#   gcc-riscv64-unknown-elf   — RP2350 Hazard3 RISC-V core builds (PICO_RISCV=1)
#   xz-utils                  — extract the Node.js tarball
#   gdb-avr, avarice          — AVR debug stack (avr-gdb + JTAGICE gdbserver)
#   openssh-client            — git clone over SSH (git@host:... remotes)
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-pip \
        openocd \
        stlink-tools \
        libgl1 libgomp1 \
        gcc-riscv64-unknown-elf \
        xz-utils \
        gdb-avr \
        avarice \
        openssh-client \
    && rm -rf /var/lib/apt/lists/*

# --- Arduino support: Node.js + arduino-cli + board cores + MCP server ---
# arduino-cli stores cores/toolchains under ARDUINO_DIRECTORIES_*; pointing
# them at /opt/arduino keeps everything world-readable regardless of the
# runtime HOME (image USER is stm32user).
ENV ARDUINO_DIRECTORIES_DATA=/opt/arduino/data \
    ARDUINO_DIRECTORIES_DOWNLOADS=/opt/arduino/downloads \
    ARDUINO_DIRECTORIES_USER=/opt/arduino/user \
    ARDUINO_CLI_PATH=arduino-cli \
    ARDUINO_SKETCH_ROOT=/workspace

# Node.js (runtime for arduino-mcp-server) + arduino-cli (official installer).
# install.sh takes its target dir via the BINDIR env var (not a -b flag).
ARG NODE_VERSION=22.14.0
RUN curl -fsSL "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz" \
        | tar -xJ -C /usr/local --strip-components=1 \
    && node --version && npm --version \
    && curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh \
        | BINDIR=/usr/local/bin sh \
    && arduino-cli version

# Pre-install board cores so builds work offline:
#   arduino:avr              — official AVR boards (Uno / Nano / Mega / ...)
#   STMicroelectronics:stm32 — Arduino_Core_STM32 (Nucleo / Blue Pill / ...)
ARG STM32_BOARD_INDEX=https://github.com/stm32duino/BoardManagerFiles/raw/main/package_stmicroelectronics_index.json
RUN mkdir -p /opt/arduino && chmod 777 /opt/arduino \
    && arduino-cli core update-index --additional-urls "${STM32_BOARD_INDEX}" \
    && arduino-cli core install arduino:avr \
    && arduino-cli core install STMicroelectronics:stm32 \
        --additional-urls "${STM32_BOARD_INDEX}" \
    && arduino-cli core list

# Arduino MCP server — compile / upload / serial sessions / board detection.
RUN npm install -g arduino-mcp-server@0.2.8 \
    && command -v arduino-mcp-server

# --- Playwright + Chromium: headless browser tests (e.g. pqa_io_box web UI) ---
# Own venv so it never mixes with the MCP venv; browsers live in a shared,
# world-readable path so the runtime user (stm32user) can launch them.
# Run tests with /opt/playwright-venv/bin/python and pass the Chromium binary
# (find it with: ls -d /opt/playwright-browsers/chromium-*/chrome-linux*/chrome).
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright-browsers
ARG PLAYWRIGHT_VERSION=1.66.0
RUN python3 -m venv /opt/playwright-venv \
    && /opt/playwright-venv/bin/pip install --no-cache-dir "playwright==${PLAYWRIGHT_VERSION}" \
    && /opt/playwright-venv/bin/playwright install --with-deps chromium \
    && chmod -R a+rX /opt/playwright-browsers /opt/playwright-venv \
    && rm -rf /var/lib/apt/lists/*

# --- MCP 1: embedded-debugger-mcp (SWD debug via probe-rs) ---
# Covers STM32 *and* RP2040/RP235x (probe-rs built-in target registry).
COPY --from=debug-mcp-builder /src/target/release/embedded-debugger-mcp /usr/local/bin/embedded-debugger-mcp
COPY --from=debug-mcp-builder /src/skills/ /opt/stm32-agent/skills/

# Ship a config with flash erase enabled (memory writes are on by default).
RUN mkdir -p /opt/stm32-agent \
    && embedded-debugger-mcp config generate > /opt/stm32-agent/embedded-debugger.toml \
    && sed -i 's/allow_erase = false/allow_erase = true/' /opt/stm32-agent/embedded-debugger.toml \
    && sed -i 's/allow_flash_erase = false/allow_flash_erase = true/' /opt/stm32-agent/embedded-debugger.toml \
    && grep -q 'allow_erase = true' /opt/stm32-agent/embedded-debugger.toml \
    && grep -q 'allow_flash_erase = true' /opt/stm32-agent/embedded-debugger.toml \
    && embedded-debugger-mcp --config /opt/stm32-agent/embedded-debugger.toml config validate

# --- RP2350/RP2040 toolchain: picotool + pico-sdk ---
COPY --from=picotool-builder /src/build/picotool /usr/local/bin/picotool

ARG PICO_SDK_REF=2.3.1
RUN git clone --depth 1 --branch "${PICO_SDK_REF}" \
        https://github.com/raspberrypi/pico-sdk.git /opt/pico-sdk \
    && git -C /opt/pico-sdk submodule update --init --depth 1 \
        lib/tinyusb lib/cyw43-driver lib/lwip lib/mbedtls lib/btstack \
    && picotool version

# --- STM32Cube H5 firmware package (HAL, ThreadX, NetX Duo, FileX, USBX) ---
# pqa_io_box builds against this package. Its CMake default is
# $HOME/STM32Cube/Repository/STM32Cube_FW_H5_V<version>; the dev service runs as
# root, so that is /root/STM32Cube (mounted as a named volume in the compose
# file). Keep the version equal to cmake/versions.cmake in the project.
ARG STM32_CUBE_H5_VERSION=1.7.0
COPY scripts/fetch_stm32cube_h5.sh /usr/local/bin/fetch-stm32cube-h5
RUN chmod 755 /usr/local/bin/fetch-stm32cube-h5 \
    && mkdir -p /root/STM32Cube/Repository \
    && fetch-stm32cube-h5 "v${STM32_CUBE_H5_VERSION}" \
        "/root/STM32Cube/Repository/STM32Cube_FW_H5_V${STM32_CUBE_H5_VERSION}" \
    && rm -f /usr/local/bin/fetch-stm32cube-h5

# Prepare ownership BEFORE creating the venv so the python layers are written
# as stm32user directly — a post-hoc chown -R would duplicate ~1.3GB of venv
# and database content into an extra layer.
RUN mkdir -p /opt/stm32-mcp \
    && chown stm32user:stm32user /opt/stm32-mcp /opt/stm32-agent

USER stm32user

# --- MCPs 2+3+4+5: Python servers ---
#   stm32-mcp      — STM32 hardware workflow (serial, live memory, flash)
#   stm32-docs     — STM32 HAL documentation search
#   picotool-mcp-server — RP2350 info/partition/analysis (DavidMenting)
#   fastmcp        — runtime for PicoMCP (fetched below)
# mcp is pinned <2: stm32-mcp, stm32-docs and picotool-mcp-server all use the
# v1 API (mcp.server.fastmcp, Server.list_tools) removed in mcp 2.x.
RUN python3 -m venv /opt/stm32-mcp/venv \
    && /opt/stm32-mcp/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/stm32-mcp/venv/bin/pip install --no-cache-dir \
        "mcp<2" \
        "git+https://github.com/shieldyguy/stm32-mcp.git" \
        "git+https://github.com/creativec09/stm32.git" \
        "git+https://github.com/DavidMenting/picotool-mcp-server.git" \
        fastmcp

# PicoMCP (sysreq) — RP2040/RP2350 build/flash/serial MCP. Single-file server;
# upstream hardcodes Windows executable names, so patch them for Linux.
RUN mkdir -p /opt/stm32-mcp/picomcp \
    && curl -fsSL https://raw.githubusercontent.com/sysreq/PicoMCP/main/picotool_server.py \
        -o /opt/stm32-mcp/picomcp/picotool_server.py \
    && sed -i 's/picotool\.exe/picotool/; s/ninja\.exe/ninja/' \
        /opt/stm32-mcp/picomcp/picotool_server.py \
    && ! grep -q 'r"picotool\.exe"' /opt/stm32-mcp/picomcp/picotool_server.py \
    && ! grep -q 'r"ninja\.exe"' /opt/stm32-mcp/picomcp/picotool_server.py

# Pre-download the STM32 docs vector DB from the project's GitHub releases so
# the docs MCP starts instantly instead of spending minutes on first run.
COPY --chown=stm32user:stm32user prepare_docs_db.py /tmp/prepare_docs_db.py
RUN /opt/stm32-mcp/venv/bin/python /tmp/prepare_docs_db.py \
    && rm -f /tmp/prepare_docs_db.py

USER root

# Defaults tuned for MCP stdio usage inside containers:
#   - local mode: stdio only, no network port bound
#   - no file logs (site-packages may be read-only depending on user)
#   - reranker disabled: it shells out to the Claude Code CLI, unavailable here
ENV STM32_SERVER_MODE=local \
    STM32_LOG_TO_FILE=false \
    STM32_ENABLE_RERANKING=false \
    RUST_LOG=info \
    STM32_AGENT_HOME=/opt/stm32-agent \
    PICO_SDK_PATH=/opt/pico-sdk \
    LANG=C.UTF-8

COPY entrypoint.sh /usr/local/bin/stm32-agent-entrypoint
RUN chmod 755 /usr/local/bin/stm32-agent-entrypoint

USER stm32user
WORKDIR /workspace

# Overrides the base image entrypoint: its ASCII banner would corrupt the
# MCP stdio stream, so the banner only appears for interactive shells.
ENTRYPOINT ["/usr/local/bin/stm32-agent-entrypoint"]
CMD ["bash"]
