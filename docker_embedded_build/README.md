# stm32-agent

Agent-oriented Docker image for **STM32 and RP2350/RP2040** embedded
development, based on [`uoohyo/stm32-cmake`](https://hub.docker.com/r/uoohyo/stm32-cmake)
(STM32CubeCLT: STM32CubeMX, STM32CubeProgrammer, GNU ARM GCC, CMake, Ninja, Git)
plus the Raspberry Pi pico-sdk toolchain.

On top of the base toolchain it adds six MCP servers so an AI agent can
build, flash, debug, and query knowledge end to end on STM32, RP2350/RP2040,
and Arduino boards.

## What's inside

### MCP servers

| MCP server | Target | Purpose |
|---|---|---|
| **embedded-debugger-mcp** (`stlink-debug`) | STM32 **and** RP2040/RP235x | SWD debug MCP (probe-rs): probe discovery, connect, halt/run/step/reset, breakpoints, memory R/W, flash program/verify, RTT + defmt logs, HardFault register triage and DWARF backtrace to source lines. Config at `/opt/stm32-agent/embedded-debugger.toml` has flash erase enabled. |
| **stm32-mcp** (`stm32-hardware`) | STM32 | Serial/VCP connect-send-read, timed `serial_sequence` tests, live variable monitoring over SWD, memory R/W by symbol (ELF), OpenOCD flash + board info, multi-board nicknames. |
| **stm32-docs** (`stm32-docs`) | STM32 | Semantic search over HAL docs, peripheral init sequences, register info, code examples, error troubleshooting. Vector DB **pre-downloaded** at image build. |
| **PicoMCP** (`pico-dev`) | RP2040 / RP2350 | `ninja_build` / `ninja_clean_build`, `picotool_load` (flash ELF over USB BOOTSEL), serial monitor sessions, `picotool_info`, `picotool_reboot` (incl. BOOTSEL force + ARM/RISC-V core select). |
| **picotool-mcp-server** (`picotool-info`) | RP2040 / RP2350 | Deep device info, **RP2350 partition tables**, UF2/ELF/BIN binary analysis, pin mapping, reboot-to-BOOTSEL with device filters (serial/VID/PID/bus). |
| **arduino-mcp-server** (`arduino`) | Official Arduino (AVR) + STM32 Arduino | Wraps `arduino-cli`: detect boards/ports, `compile_sketch`, `upload_sketch`, stateful serial sessions (`open`/`read`/`expect`/`write`), core/library management, electrical safety preflight, board pin reference. |

### Toolchains & tools

| Component | Purpose |
|---|---|
| STM32CubeCLT (base) | `arm-none-eabi-gcc`, `cmake`, `ninja`, `STM32_Programmer_CLI`, `STM32CubeMX` |
| **pico-sdk 2.3.1** | Cloned at `/opt/pico-sdk` (tinyusb, lwip, mbedtls, cyw43-driver, btstack submodules included); `PICO_SDK_PATH` is set in the image |
| **picotool 2.3.1** | Official RP2040/RP2350 flash/info CLI (`picotool load/info/reboot/partition`), also required by pico-sdk CMake |
| **gcc-riscv64-unknown-elf** | For RP2350 Hazard3 RISC-V builds (`PICO_RISCV=1`) |
| openocd, stlink-tools | `openocd`, `st-info`, `st-flash` for STM32 shell workflows |
| **arduino-cli** | Official Arduino CLI with cores pre-installed: `arduino:avr` (Uno/Nano/Mega…) and `STMicroelectronics:stm32` (Nucleo/Blue Pill…); cores live in `/opt/arduino` |
| **Node.js 22** | Runtime for the `arduino-mcp-server` MCP (`npm install -g`) |
| gdb-avr, avarice | `avr-gdb` + JTAGICE gdbserver for AVR debugging from the shell |

## Build

```bash
docker build -t stm32-agent:latest .
# or: docker compose build
```

Notes:

- Stage 1 compiles `embedded-debugger-mcp` from source (Rust + probe-rs);
  stage 2 compiles `picotool`. First build takes roughly 10–20 minutes.
- The build downloads the pre-built STM32 docs vector database
  (~hundreds of MB) so the docs MCP starts instantly at runtime.
- Expect a final image of roughly **14 GB uncompressed**: ~4.8 GB CubeCLT
  base, ~3.3 GB Arduino cores/toolchains (`/opt/arduino`), ~3 GB Python
  MCPs + docs vector DB + pico-sdk, the rest toolchains and debug MCP.
  Docker Hub's "1.7 GB" style figures for the base are compressed; a
  push/pull transfers roughly a third of the local size (≈4–5 GB for the
  full image).

## Deploy the image to another machine

**Option A — archive file (no registry needed):**

```bash
# On the build machine (~3-4 GB compressed):
docker save stm32-agent:latest | gzip > stm32-agent.tar.gz

# On the target machine (Docker installed):
gunzip -c stm32-agent.tar.gz | docker load
docker images stm32-agent   # should list stm32-agent:latest
```

**Option B — registry:**

```bash
docker tag stm32-agent:latest <registry>/stm32-agent:latest
docker push <registry>/stm32-agent:latest

# On the target machine:
docker pull <registry>/stm32-agent:latest
```

Deploying the *MCP wiring* to a project is just configuration: copy
[`.mcp.json.example`](.mcp.json.example) into the project as `.mcp.json`
(see [Register the MCPs](#register-the-mcps-with-your-agent) below) and make
sure `STM32_VOYAGE_API_KEY` is exported wherever the agent runs. No
rebuild is needed on the target machine — the image is self-contained
(toolchains, MCP servers, docs vector DB, pico-sdk, picotool).

## Docker Compose

[`docker-compose.yml`](docker-compose.yml) provides an interactive dev
container plus one ready-made service per MCP server.

```bash
# Interactive dev shell (workspace mounted, USB passthrough, root):
docker compose run --rm dev

# Or keep it running and exec into it:
docker compose up -d dev
docker compose exec dev bash
docker compose down

# Launch any MCP server over stdio (for an MCP client):
docker compose run --rm -i stlink-debug
docker compose run --rm -i stm32-hardware
docker compose run --rm -i stm32-docs
docker compose run --rm -i pico-dev
docker compose run --rm -i picotool-info
docker compose run --rm -i arduino
```

Configuration via a `.env` file next to the compose file (or plain shell
exports):

```bash
PROJECT_DIR=/path/to/your/project     # mounted at /workspace (default: .)
STM32_VOYAGE_API_KEY=pa-...           # required for stm32-docs
```

Notes:

- The `dev` service runs as **root** so USB debuggers work and the mounted
  workspace is writable (created files will be root-owned on the host).
  To match your host user instead, edit the commented `user:` line in the
  compose file — but then use the `stm32-docs` service for docs queries,
  since it must run as `stm32user` to write its vector DB.
- MCP services carry the `mcp` profile: plain `docker compose up` starts
  only `dev`; targeting an MCP service by name (as shown above) enables its
  profile automatically.
- The raw `docker run` commands in [`.mcp.json.example`](.mcp.json.example)
  remain valid — use either mechanism to wire MCP clients.

## Register the MCPs with your agent

Copy [`.mcp.json.example`](.mcp.json.example) into your project as
`.mcp.json` (or merge it into your agent's MCP config) and replace
`/path/to/your/project` with the absolute path of your project directory.

Six servers are registered:

1. **`stlink-debug`** — SWD debug MCP for STM32 *and* RP2040/RP235x
   (`--user root` + USB passthrough).
2. **`stm32-hardware`** — STM32 serial / live-memory / flash MCP.
3. **`stm32-docs`** — STM32 documentation search MCP.
4. **`pico-dev`** — Pico build/flash/serial MCP (USB passthrough).
5. **`picotool-info`** — Pico device/partition/binary analysis MCP.
6. **`arduino`** — Arduino compile/upload/serial MCP (AVR + STM32 cores).

### Required environment variable for stm32-docs

`stm32-docs` embeds queries via the **Voyage AI API** and refuses to start
without a key (their server requires it at startup). Export it on the host
so `docker run -e STM32_VOYAGE_API_KEY` passes it through:

```bash
export STM32_VOYAGE_API_KEY=pa-...   # https://www.voyageai.com
```

The reranker is disabled in the image (`STM32_ENABLE_RERANKING=false`)
because it otherwise shells out to the Claude Code CLI.

## STM32 workflow

1. **Build** in the shell (CMake/Ninja from the base image; add
   `-DCMAKE_TOOLCHAIN_FILE=<path>` if your project ships an ARM toolchain
   file):

   ```bash
   cmake -B build -G Ninja && cmake --build build
   ```

2. **Flash + debug** with `stlink-debug` MCP tools:
   `list_probes` → `connect` (pass your chip's probe-rs package name, e.g.
   `STM32F407VGTx`) → `flash_program` / `run_firmware` → `set_breakpoint`,
   `halt`, `step`, `read_memory` → after a crash: `diagnose_fault` +
   `unwind_exception` (needs the ELF built with debug info).

3. **Talk to the board** with `stm32-hardware` MCP tools:
   `serial_connect` / `serial_send` / `serial_sequence`, `live_memory_start`.

4. **Look up knowledge** with `stm32-docs` MCP tools:
   `search_stm32_docs`, `get_peripheral_docs`, `lookup_hal_function`, …

## RP2350 / RP2040 workflow

The image sets `PICO_SDK_PATH=/opt/pico-sdk`, so pico-sdk CMake projects
configure out of the box:

```bash
# Pico 2 (RP2350) — arm-none-eabi (Cortex-M33)
cmake -B build -G Ninja -DPICO_BOARD=pico2
cmake --build build

# RP2350 Hazard3 RISC-V core
cmake -B build-riscv -G Ninja -DPICO_BOARD=pico2 -DPICO_RISCV=1
cmake --build build-riscv
```

Two complementary flash/debug paths:

1. **USB BOOTSEL (no debug probe needed)** — `pico-dev` MCP:
   `ninja_build` → `picotool_load` (flashes the ELF, force-reboots into the
   app) → `start_serial_monitor` / `read_serial_output` → `picotool_reboot`
   when done. `picotool-info` adds partition tables and binary analysis.
   The board enters BOOTSEL automatically on first plug (hold BOOTSEL), and
   `picotool_info`/`picotool_reboot` can force a running device back into
   BOOTSEL from software.

2. **SWD debug probe (ST-Link / CMSIS-DAP)** — `stlink-debug` MCP, same as
   STM32: `connect` with chip name **`RP235x`** (or `RP2040`), then
   breakpoints, memory, RTT, flash. probe-rs ships RP235x flash algorithms,
   so `flash_program` works over SWD too.

## Arduino workflow (AVR + STM32 Arduino cores)

`arduino-cli` comes with two cores pre-installed (no network needed):

| Core | Boards | FQBN examples |
|---|---|---|
| `arduino:avr` | Uno, Nano, Mega, Pro Mini, … | `arduino:avr:uno`, `arduino:avr:nano`, `arduino:avr:mega` |
| `STMicroelectronics:stm32` | Nucleo, Blue Pill, DISCOVERY, … | find yours with `arduino-cli board listall` |

Shell usage inside the container:

```bash
arduino-cli board listall | grep -i nucleo     # find an FQBN
arduino-cli compile --fqbn arduino:avr:uno /workspace/Blink
arduino-cli upload  --fqbn arduino:avr:uno --port /dev/ttyACM0 /workspace/Blink
arduino-cli lib install "Arduino_BuiltIn"      # libraries work offline-cacheable too
```

Via the **`arduino` MCP** (`docker compose run --rm -i arduino`):

1. `detect_hardware` / `list_connected_boards` / `list_serial_ports` —
   find the board and infer its FQBN
2. `compile_sketch` — build for the target FQBN
3. `upload_sketch` or `upload_and_wait_ready` — flash over USB-serial
   (avrdude for AVR, the STM32 core's tools for Nucleo/DFU boards)
4. `serial_open_session` → `serial_expect` / `serial_read` / `serial_write`
   — stateful serial verification of the running sketch
5. `ensure_core_installed`, `safety_preflight`, `get_board_details` —
   cores, electrical guardrails, pin reference

### Debugging Arduino builds — what's actually available

- **STM32 Arduino boards (Nucleo, etc.)** — full MCP debugging through the
  existing **`stlink-debug`** MCP: SWD via probe-rs is framework-agnostic,
  so it debugs Arduino-framework firmware exactly like bare-metal
  (build with debug info, then `connect` → breakpoints → `diagnose_fault`).
- **Official AVR boards (Uno/Nano/Mega)** — **no AVR debug MCP exists**
  (researched; probe-rs does not support AVR, and no Arduino GDB MCP ships
  one). What you do get:
  - build/upload/serial over MCP (`arduino` server) — the full dev loop
    short of breakpoints;
  - `avr-gdb` + `avarice` in the shell for JTAGICE/Atmel-ICE/debugWire
    sessions;
  - `arduino-cli debug` (Arduino's own GDB integration) for boards and
    probes it supports.

## Test project & end-to-end smoke test

[`test_project/`](test_project/) is a working RP2350 demo — a Pico 2 driving
a **240×240 ST7789 TFT over SPI** and showing a generated test image — used
to validate the image and its MCP servers end to end (no hardware required
for the test itself):

```bash
python3 test_project/mcp_smoke.py
```

It runs four stages and prints `RESULT: ALL PASSED` on success:

1. **Configure** — `cmake -DPICO_BOARD=pico2` inside the `dev` container
2. **Build through the `pico-dev` MCP** — real `tools/call ninja_build`
3. **Analyze through the `picotool-info` MCP** — `picotool_info` on the
   produced UF2 (confirms family `rp2350-arm-s` / chip `RP2350`)
4. **Verify artifacts** — `.elf`/`.uf2` sizes + `arm-none-eabi-size`

See [`test_project/README.md`](test_project/README.md) for wiring (SPI0,
GP17–GP22), manual build commands, and flashing instructions.

## Caveats

- **`stm32-mcp`'s `stm32_build` tool needs STM32CubeIDE**, which is *not*
  part of CubeCLT — that one tool will report an error. Build with
  CMake/Ninja in the shell instead; flash/serial/live-memory tools all work.
- **USB hardware access** requires `--privileged -v /dev/bus/usb:/dev/bus/usb`
  (already in the example config). Without a probe/board the relevant MCPs
  simply report "no devices found".
- PicoMCP (`pico-dev`) is fetched from `sysreq/PicoMCP` at build time and
  patched for Linux (`picotool.exe` → `picotool`, `ninja.exe` → `ninja`).
  Its `picotool_load` accepts `.elf` files only (pico-sdk produces them).
- `picotool-info` is launched as `python -m picotool_mcp_server`: the
  upstream package's console script forgets to `asyncio.run()` its async
  entry point, so the `-m` form is the working invocation.
- `gcc-riscv64-unknown-elf` targets the Hazard3 core via pico-sdk's
  multilib support; the ARM cores are the default and best-tested path.
- The `STMicroelectronics:stm32` Arduino core bundles **its own** ARM GCC
  and flash tools (arduino-cli pins tool versions per core), so the image
  carries two ARM toolchains — the CubeCLT one for CMake projects and the
  core's copy for Arduino builds. Update cores with
  `arduino-cli core update-index && arduino-cli core install <pkg>`.
- Cores were installed at **image build time** under `/opt/arduino`
  (world-readable via `ARDUINO_DIRECTORIES_*`); library installs at runtime
  need the MCP/dev services, which run as root.
- **AVR debugging has no MCP server** (see the Arduino workflow section);
  the `arduino` MCP covers compile/upload/serial, and `avr-gdb`/`avarice`
  cover interactive debug from the shell.
- The image overrides the base entrypoint so its ASCII banner never corrupts
  the MCP stdio stream; the banner still appears for interactive `bash` shells.
- Serial devices (`/dev/ttyACM*`, `/dev/ttyUSB*`) are visible with the same
  `--privileged` flag.

## Quick manual test

For the full end-to-end check (configure → MCP build → MCP analyze →
artifacts), run `python3 test_project/mcp_smoke.py`. For quick spot checks:

```bash
# Debug MCP: list probes (empty list without hardware is fine)
docker run --rm -it --privileged --user root \
  -v /dev/bus/usb:/dev/bus/usb \
  stm32-agent:latest embedded-debugger-mcp probes list

# picotool + pico-sdk sanity
docker run --rm stm32-agent:latest picotool version
docker run --rm stm32-agent:latest bash -c 'ls $PICO_SDK_PATH/pico_sdk_init.cmake'

# Docs MCP: verify the prebuilt DB is present
docker run --rm stm32-agent:latest \
  ls /opt/stm32-mcp/venv/lib/python3*/site-packages/data/chroma_db

# Toolchain sanity
docker run --rm stm32-agent:latest arm-none-eabi-gcc --version
docker run --rm stm32-agent:latest riscv64-unknown-elf-gcc --version
docker run --rm stm32-agent:latest STM32_Programmer_CLI --version
```
