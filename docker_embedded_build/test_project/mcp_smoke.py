#!/usr/bin/env python3
"""End-to-end smoke test for the stm32-agent image using the test_project.

Flow:
  1. Configure the pico-sdk project in the `dev` container (cmake + ninja)
  2. Build it through the **pico-dev** MCP server (ninja_build tool)
  3. Analyze the resulting UF2 through the **picotool-info** MCP server
  4. Verify artifacts on the host and print their sizes

Runs from anywhere; talks to docker compose in the parent directory.
Stdlib only.  Usage:  python3 mcp_smoke.py
"""

import json
import os
import select
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COMPOSE_DIR = os.path.dirname(HERE)
WS_PROJECT = "/workspace/test_project"
WS_BUILD = f"{WS_PROJECT}/build"
ELF = os.path.join(HERE, "build", "st7789_demo.elf")
UF2 = os.path.join(HERE, "build", "st7789_demo.uf2")

FAILURES: list[str] = []


def ok(msg: str) -> None:
    print(f"  [PASS] {msg}")


def fail(msg: str) -> None:
    print(f"  [FAIL] {msg}")
    FAILURES.append(msg)


def step(title: str) -> None:
    print(f"\n=== {title} ===")


def compose_run(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    cmd = ["docker", "compose", "run", "--rm", "-T", *args]
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(
        cmd, cwd=COMPOSE_DIR, capture_output=True, text=True, timeout=timeout
    )


class McpClient:
    """Minimal newline-delimited JSON-RPC client for a compose-run MCP service."""

    def __init__(self, service: str, timeout: int = 180):
        self.timeout = timeout
        self.proc = subprocess.Popen(
            ["docker", "compose", "run", "--rm", "-i", "-T", service],
            cwd=COMPOSE_DIR,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )

    def send(self, obj: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def recv(self, want_id: int, timeout: int | None = None) -> dict:
        deadline = time.monotonic() + (timeout or self.timeout)
        assert self.proc.stdout is not None
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            ready, _, _ = select.select([self.proc.stdout], [], [], min(remaining, 5.0))
            if not ready:
                continue
            line = self.proc.stdout.readline()
            if not line:
                break
            line = line.strip()
            if not line or not line.startswith("{"):
                continue  # compose noise / stray logs
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == want_id:
                return msg
        raise TimeoutError(f"no response with id={want_id} within timeout")

    def initialize(self) -> dict:
        self.send({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "stm32-agent-smoke", "version": "1.0"},
            },
        })
        resp = self.recv(1)
        if "error" in resp:
            raise RuntimeError(f"initialize failed: {resp['error']}")
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return resp["result"]

    def list_tools(self) -> list[str]:
        self.send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        resp = self.recv(2)
        return [t["name"] for t in resp["result"]["tools"]]

    def call_tool(self, name: str, args: dict, call_id: int = 3) -> str:
        self.send({
            "jsonrpc": "2.0", "id": call_id, "method": "tools/call",
            "params": {"name": name, "arguments": args},
        })
        resp = self.recv(call_id)
        if "error" in resp:
            raise RuntimeError(f"tool {name} error: {resp['error']}")
        result = resp["result"]
        if result.get("isError"):
            raise RuntimeError(f"tool {name} returned error: {result}")
        return "\n".join(
            c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"
        )

    def close(self) -> None:
        if self.proc.stdin:
            try:
                self.proc.stdin.close()
            except BrokenPipeError:
                pass
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def ensure_configured() -> None:
    step("1. Configure project (cmake in dev container)")
    ninja_file = os.path.join(HERE, "build", "build.ninja")
    if os.path.exists(ninja_file):
        ok("build.ninja already present — skipping configure")
        return
    proc = compose_run([
        "dev", "bash", "-c",
        f"cd {WS_PROJECT} && cmake -B build -G Ninja -DPICO_BOARD=pico2",
    ])
    if proc.returncode != 0:
        print(proc.stdout[-2000:])
        print(proc.stderr[-2000:], file=sys.stderr)
        fail(f"cmake configure failed (exit {proc.returncode})")
        sys.exit(1)
    ok("cmake configured (PICO_BOARD=pico2, Ninja generator)")


def mcp_build() -> None:
    step("2. Build via pico-dev MCP (ninja_build)")
    client = McpClient("pico-dev")
    try:
        info = client.initialize()
        name = info.get("serverInfo", {}).get("name")
        ok(f"initialize → serverInfo.name={name!r}")

        tools = client.list_tools()
        if "ninja_build" in tools:
            ok(f"tools/list → {len(tools)} tools, ninja_build present")
        else:
            fail(f"ninja_build missing from tools: {tools}")
            return

        t0 = time.monotonic()
        out = client.call_tool("ninja_build", {"build_dir": WS_BUILD})
        dt = time.monotonic() - t0
        if "Build failed" in out or out.startswith("Error:"):
            fail(f"ninja_build failed:\n{out}")
            return
        ok(f"ninja_build finished in {dt:.1f}s")
        tail = "\n".join(out.strip().splitlines()[-4:])
        print(f"         build output tail:\n{indent(tail)}")
    finally:
        client.close()


def mcp_analyze() -> None:
    step("3. Analyze UF2 via picotool-info MCP (picotool_info)")
    client = McpClient("picotool-info")
    try:
        info = client.initialize()
        ok(f"initialize → serverInfo.name={info.get('serverInfo', {}).get('name')!r}")

        tools = client.list_tools()
        if "picotool_info" in tools:
            ok(f"tools/list → {len(tools)} tools, picotool_info present")
        else:
            fail(f"picotool_info missing: {tools}")
            return

        out = client.call_tool(
            "picotool_info",
            {"target": f"{WS_BUILD}/st7789_demo.uf2", "all": True},
        )
        if not out.strip():
            fail("picotool_info returned empty output")
            return
        ok("picotool_info analyzed the UF2 (offline, no hardware needed)")
        # Show the interesting lines: program info / target chip
        interesting = [
            l for l in out.splitlines()
            if any(k in l.lower() for k in
                   ("target chip", "image type", "program information",
                    "name:", "file", "size"))
        ][:8]
        if interesting:
            print("         " + "\n         ".join(interesting))
    finally:
        client.close()


def verify_artifacts() -> None:
    step("4. Verify artifacts on host")
    for path, label in ((ELF, "ELF"), (UF2, "UF2")):
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            ok(f"{label}: {os.path.relpath(path, HERE)} "
               f"({os.path.getsize(path):,} bytes)")
        else:
            fail(f"{label} missing or empty: {path}")

    # Section sizes from the container toolchain
    proc = compose_run([
        "dev", "arm-none-eabi-size", f"{WS_BUILD}/st7789_demo.elf",
    ], timeout=60)
    if proc.returncode == 0 and proc.stdout.strip():
        print("         arm-none-eabi-size:")
        for line in proc.stdout.strip().splitlines():
            print(f"           {line}")
    else:
        fail(f"arm-none-eabi-size failed: {proc.stderr[-300:]}")


def indent(text: str, prefix: str = "           ") -> str:
    return "\n".join(prefix + l for l in text.splitlines())


def main() -> int:
    print("stm32-agent smoke test — RP2350 ST7789 demo")
    print(f"compose dir: {COMPOSE_DIR}")

    ensure_configured()
    mcp_build()
    mcp_analyze()
    verify_artifacts()

    print("\n" + "=" * 60)
    if FAILURES:
        print(f"RESULT: FAILED ({len(FAILURES)} problem(s))")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    print("RESULT: ALL PASSED")
    print("Flash with hardware attached:")
    print("  docker compose run --rm -i pico-dev   # then use picotool_load")
    print("  (or copy build/st7789_demo.uf2 to the Pico 2's BOOTSEL drive)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
