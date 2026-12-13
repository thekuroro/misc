#!/bin/bash
# Quiet entrypoint for the stm32-agent image.
# The base image banner is suppressed for MCP stdio sessions because any
# non-JSON-RPC bytes on stdout would break the protocol; it is only shown
# for interactive shell sessions.
set -e

if { [ $# -eq 0 ] || [ "$1" = "bash" ]; } && [ -t 1 ]; then
    cat <<'BANNER'
stm32-agent — STM32CubeCLT + pico-sdk agent MCP servers
  embedded-debugger-mcp  SWD debug/flash/RTT/HardFault (probe-rs: STM32 + RP2040/RP235x)
  stm32-mcp              STM32 serial/VCP, live SWD memory, OpenOCD flash
  stm32-docs             STM32 HAL documentation search (needs STM32_VOYAGE_API_KEY)
  pico-dev               RP2040/RP2350 build/flash/serial (picotool + ninja)
  picotool-info          RP2350 device info, partitions, UF2/ELF analysis
  arduino                Arduino compile/upload/serial (AVR + STM32 cores)
  Workspace: /workspace  PICO_SDK_PATH: /opt/pico-sdk
BANNER
fi

exec "$@"
