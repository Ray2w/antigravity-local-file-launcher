"""Automated stdio MCP protocol tests for antigravity-local-file-launcher."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = REPO_ROOT / "server" / "server.py"


def main() -> None:
    proc = subprocess.Popen(
        [sys.executable, str(SERVER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )

    def send(payload: dict) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()

    def recv() -> dict:
        assert proc.stdout is not None
        line = proc.stdout.readline()
        if not line:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"Server closed unexpectedly. stderr:\n{err}")
        return json.loads(line)

    try:
        # 1. Initialize handshake
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test-suite", "version": "1.0.0"},
                },
            }
        )
        init = recv()["result"]
        caps = init["capabilities"]
        assert "tools" in caps and "resources" in caps, f"Missing capabilities: {caps}"
        print("[PASS] 1. MCP initialize handshake")

        send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        # 2. Tool discovery & UI metadata
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = {t["name"]: t for t in recv()["result"]["tools"]}
        expected_tools = {
            "show_file_cards",
            "browse_local_files",
            "reveal_in_explorer",
            "open_file",
            "list_directory",
            "copy_path_to_clipboard",
        }
        assert expected_tools <= set(tools.keys()), f"Missing tools: {expected_tools - set(tools.keys())}"
        assert tools["show_file_cards"]["_meta"]["ui"]["resourceUri"] == "ui://local-file-launcher/card.html"
        assert tools["browse_local_files"]["_meta"]["com.google.antigravity/ui"]["entrypoints"]
        assert tools["list_directory"]["_meta"]["ui"]["visibility"] == ["app"]
        assert tools["copy_path_to_clipboard"]["_meta"]["ui"]["visibility"] == ["app"]
        print("[PASS] 2. tools/list & MCP App metadata")

        # 3. Resource discovery & self-contained HTML check
        send({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
        resources = recv()["result"]["resources"]
        assert resources[0]["uri"] == "ui://local-file-launcher/card.html"
        assert resources[0]["mimeType"] == "text/html;profile=mcp-app"

        send(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "resources/read",
                "params": {"uri": "ui://local-file-launcher/card.html"},
            }
        )
        html = recv()["result"]["contents"][0]["text"]
        assert "__MCP_EXT_APPS__" in html and "/*__EXT_APPS_SDK__*/" not in html
        assert "const I18N" in html and "Reveal in Folder" in html and "打开文件夹" in html
        assert len(html.encode("utf-8")) < 10 * 1024 * 1024
        print(f"[PASS] 3. ui:// HTML resource ({len(html):,} chars, SDK inlined, EN/ZH i18n)")

        # 4. show_file_cards tool call
        readme_path = str(REPO_ROOT / "README.md")
        send(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "show_file_cards",
                    "arguments": {"paths": [readme_path], "title": "Smoke Test"},
                },
            }
        )
        cards = recv()["result"]["structuredContent"]
        assert cards["mode"] == "cards" and len(cards["items"]) == 1 and cards["items"][0]["exists"]
        print("[PASS] 4. show_file_cards structured output")

        # 5. browse_local_files({}) entrypoint contract
        send(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "browse_local_files", "arguments": {}},
            }
        )
        browser = recv()["result"]["structuredContent"]
        assert browser["mode"] == "browser" and browser["exists"]
        print("[PASS] 5. browse_local_files({}) default entrypoint")

        # 6. Executable safety guardrail
        fake_exe = REPO_ROOT / "tests" / "_tmp_guard_check.bat"
        fake_exe.write_text("@echo off\n", encoding="utf-8")
        try:
            send(
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {"name": "open_file", "arguments": {"path": str(fake_exe)}},
                }
            )
            blocked = recv()["result"]
            assert blocked.get("isError") is True
            print("[PASS] 6. open_file safety block on .bat executable")
        finally:
            if fake_exe.exists():
                fake_exe.unlink()

        print("\nALL TESTS PASSED.")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
