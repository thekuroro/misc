# test_project — RP2350 ST7789 demo (stm32-agent smoke test)

A minimal Pico 2 (RP2350) project that drives a **240×240 ST7789 TFT over SPI**
and displays a generated 96×96 test image (rainbow gradient + white ring).
It exists to exercise the `stm32-agent` Docker image and its MCP servers
end-to-end, with or without hardware attached.

## Layout

| File | Purpose |
|---|---|
| `CMakeLists.txt` | pico-sdk project, `PICO_BOARD=pico2`, Ninja |
| `main.c` | init panel → fill black → blit image → idle |
| `st7789.c/h` | minimal ST7789 driver (SPI0, blocking16-bit writes) |
| `image.h` | generated96×96 RGB565 image (`tools/gen_image.py`) |
| `mcp_smoke.py` | end-to-end test: configure → **MCP build** → **MCP analyze** → verify |
| `tools/gen_image.py` | regenerates `image.h` (stdlib only) |

## Default wiring (Pico 2 ↔ ST7789)

| ST7789 pin | Pico GPIO | Function |
|---|---|---|
| SCL/SCK | GP18 | SPI0 SCK |
| SDA/MOSI | GP19 | SPI0 MOSI |
| CS | GP17 | chip select |
| DC/RS | GP20 | data/command |
| RST | GP21 | reset |
| BLK | GP22 | backlight |
| VCC | 3V3 | **not 5V** |
| GND | GND | common ground |

Override any pin at compile time with `-DST7789_PIN_x=N` target defines.

## Build (inside the image)

```bash
# via compose, from the repository root (folder with docker-compose.yml):
docker compose run --rm dev bash -c "cd /workspace/test_project && \
  cmake -B build -G Ninja -DPICO_BOARD=pico2 && cmake --build build"
```

Artifacts land in `build/`: `st7789_demo.elf`, `.uf2`, `.bin`, `.hex`, `.map`.

## One-shot MCP smoke test

From this folder (needs the image built and Docker running):

```bash
python3 mcp_smoke.py
```

What it does:

1. **dev container** — `cmake` configure (`PICO_BOARD=pico2`, Ninja)
2. **pico-dev MCP** — `initialize` → `tools/list` → `tools/call ninja_build`
   (the actual compile happens through the MCP server)
3. **picotool-info MCP** — `tools/call picotool_info` on the produced `.uf2`
   (offline binary analysis — works with no board attached)
4. Verifies `.elf`/`.uf2` on the host and prints `arm-none-eabi-size` output

Exit code0 + `RESULT: ALL PASSED` means the image, toolchain, and both Pico
MCP servers work together.

## Flashing (hardware required)

Two paths:

```bash
# USB BOOTSEL — no debug probe needed (pico-dev MCP):
docker compose run --rm -i pico-dev
#   → tools/call: ninja_build, picotool_load (elf_path=/workspace/test_project/build/st7789_demo.elf),
#     start_serial_monitor, picotool_reboot

# or simply copy the UF2 onto the BOOTSEL mass-storage drive:
cp build/st7789_demo.uf2 /media/$USER/RPI-RP2/
```

Serial log (UART0 on GP0/GP1,115200) prints:

```
ST7789 demo starting (240x240 panel, image 96x96)
Image displayed at (72,72) — done, idling
```
