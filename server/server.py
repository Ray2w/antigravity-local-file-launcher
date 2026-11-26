"""Local File Launcher MCP App server for Antigravity (Windows-first, cross-platform, bilingual EN/ZH)."""

from __future__ import annotations

import datetime as dt
import os
import platform
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

import mcp.types as types
from mcp.server.mcpserver import MCPServer

SERVER_DIR = Path(__file__).resolve().parent
APP_URI = "ui://local-file-launcher/card.html"

INLINE_META = {"ui": {"resourceUri": APP_URI}}
PANE_META = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Local Files"},
            {"type": "global", "title": "Local Files"},
        ]
    },
}
MODEL_AND_APP_META = {"ui": {"visibility": ["model", "app"]}}
APP_ONLY_META = {"ui": {"visibility": ["app"]}}

BLOCKED_OPEN_EXTS = {
    ".exe", ".msi", ".bat", ".cmd", ".com", ".scr",
    ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse",
    ".wsf", ".wsh", ".hta", ".reg", ".cpl", ".dll",
}

mcp = MCPServer("local-file-launcher")


def _normalize_path(raw: str) -> Path:
    text = (raw or "").strip().strip('"').strip("'")
    if text.lower().startswith("file://"):
        parsed = urllib.parse.urlparse(text)
        decoded = urllib.parse.unquote(parsed.path)
        if platform.system() == "Windows" and re.match(r"^/[A-Za-z]:", decoded):
            decoded = decoded[1:]
        text = decoded
    expanded = os.path.expandvars(os.path.expanduser(text))
    return Path(expanded).resolve(strict=False)


def _format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"


def _describe_entry(p: Path) -> dict[str, Any]:
    exists = p.exists()
    is_dir = p.is_dir() if exists else False
    ext = "" if is_dir else p.suffix.lower()
    badge = "FOLDER" if is_dir else (ext.lstrip(".").upper()[:6] or "FILE")
    size_str = ""
    mtime_str = ""
    if exists:
        try:
            st = p.stat()
            if not is_dir:
                size_str = _format_size(st.st_size)
            mtime_str = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
        except OSError:
            pass
    can_open = exists and (is_dir or ext not in BLOCKED_OPEN_EXTS)
    return {
        "name": p.name or str(p),
        "path": str(p),
        "parent": str(p.parent),
        "exists": exists,
        "is_dir": is_dir,
        "ext": ext,
        "badge": badge,
        "size": size_str,
        "mtime": mtime_str,
        "can_open": can_open,
    }


def _quick_roots() -> list[dict[str, str]]:
    home = Path.home()
    candidates = [
        ("cwd", Path.cwd()),
        ("onedrive", home / "OneDrive"),
        ("desktop", home / "Desktop"),
        ("documents", home / "Documents"),
        ("downloads", home / "Downloads"),
        ("home", home),
    ]
    seen: set[str] = set()
    roots: list[dict[str, str]] = []
    for key, path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        norm_key = str(resolved).lower()
        if resolved.is_dir() and norm_key not in seen:
            seen.add(norm_key)
            roots.append({"key": key, "path": str(resolved)})
    return roots


def _list_dir_payload(directory: str = "") -> dict[str, Any]:
    if directory and directory.strip():
        target = _normalize_path(directory)
        if target.is_file():
            target = target.parent
    else:
        target = Path.cwd()
        if not target.is_dir():
            target = Path.home()

    if not target.exists() or not target.is_dir():
        return {
            "mode": "browser",
            "directory": str(target),
            "parent": str(target.parent) if target.parent != target else "",
            "exists": False,
            "error_code": "dir_not_found",
            "error": f"Directory not found: {target}",
            "items": [],
            "quick_roots": _quick_roots(),
        }

    try:
        entries = list(target.iterdir())
    except PermissionError:
        return {
            "mode": "browser",
            "directory": str(target),
            "parent": str(target.parent) if target.parent != target else "",
            "exists": True,
            "error_code": "permission_denied",
            "error": f"Permission denied: {target}",
            "items": [],
            "quick_roots": _quick_roots(),
        }

    entries.sort(key=lambda e: (not e.is_dir(), e.name.lower()))
    truncated = len(entries) > 250
    items = [_describe_entry(e) for e in entries[:250]]
    return {
        "mode": "browser",
        "directory": str(target),
        "parent": str(target.parent) if target.parent != target else "",
        "exists": True,
        "truncated": truncated,
        "total_count": len(entries),
        "items": items,
        "quick_roots": _quick_roots(),
    }


def _build_inline_sdk_js() -> str:
    bundle_path = SERVER_DIR / "ext-apps.bundle.mjs"
    raw = bundle_path.read_text(encoding="utf-8")
    match = re.search(r"export\s*\{([^}]+)\}\s*;?\s*$", raw)
    if not match:
        raise RuntimeError("Unexpected ext-apps bundle format: missing export block")
    export_items = []
    for part in match.group(1).split(","):
        part = part.strip()
        if not part:
            continue
        if " as " in part:
            local_name, exported_name = [x.strip() for x in part.split(" as ", 1)]
            export_items.append(f"{exported_name}:{local_name}")
        else:
            export_items.append(part)
    rewritten = raw[: match.start()] + "\nconst __MCP_EXT_APPS__ = {" + ",".join(export_items) + "};\n"
    return rewritten.replace("</script", "<\\/script")


@mcp.resource(
    APP_URI,
    name="Local File Launcher Card UI",
    description="Interactive bilingual (EN/ZH) local file launcher and directory browser UI.",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def card_html() -> str:
    template_path = Path(os.environ.get("LOCAL_FILE_LAUNCHER_HTML", str(SERVER_DIR / "card.html")))
    html = template_path.read_text(encoding="utf-8")
    sdk_js = _build_inline_sdk_js()
    return html.replace("/*__EXT_APPS_SDK__*/", sdk_js)


@mcp.tool(
    name="show_file_cards",
    title="Show clickable local file cards",
    description=(
        "Render an interactive bilingual (EN/ZH) card list in the chat for one or more local files or folders, "
        "with one-click buttons to reveal each item in File Explorer / Finder, open it with the default OS "
        "application (e.g., Word, PDF viewer), or copy its local path."
    ),
    meta=INLINE_META,
)
def show_file_cards(paths: list[str] | None = None, title: str = "") -> types.CallToolResult:
    if not paths:
        payload = _list_dir_payload("")
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Showing local files in {payload['directory']}")],
            structured_content=payload,
        )

    items = [_describe_entry(_normalize_path(raw)) for raw in paths if raw and raw.strip()]
    summary_lines = [
        f"- {it['name']} ({'exists' if it['exists'] else 'missing'}): {it['path']}"
        for it in items
    ]
    return types.CallToolResult(
        content=[
            types.TextContent(
                type="text",
                text=f"Rendered interactive launcher cards for {len(items)} item(s):\n" + "\n".join(summary_lines),
            )
        ],
        structured_content={
            "mode": "cards",
            "title": title or "",
            "items": items,
        },
    )


@mcp.tool(
    name="browse_local_files",
    title="Local Files",
    description="Open an interactive bilingual local folder browser in the side pane or sidebar with one-click reveal and open buttons.",
    meta=PANE_META,
)
def browse_local_files(directory: str = "") -> types.CallToolResult:
    payload = _list_dir_payload(directory)
    return types.CallToolResult(
        content=[
            types.TextContent(
                type="text",
                text=f"Opened local file browser at {payload['directory']} ({len(payload['items'])} items).",
            )
        ],
        structured_content=payload,
    )


@mcp.tool(
    name="reveal_in_explorer",
    title="Reveal file or folder in Explorer",
    description=(
        "Open the system file manager (Windows File Explorer / macOS Finder / Linux file manager) "
        "at the item's location and highlight/select the file."
    ),
    meta=MODEL_AND_APP_META,
)
def reveal_in_explorer(path: str) -> types.CallToolResult:
    target = _normalize_path(path)
    if not target.exists():
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Path not found: {target}")],
            structured_content={
                "ok": False,
                "error_code": "not_found",
                "error": f"Path not found: {target}",
                "path": str(target),
            },
            is_error=True,
        )

    system = platform.system()
    try:
        if system == "Windows":
            win_path = str(target)
            if '"' in win_path:
                raise ValueError("Invalid quote character in Windows path")
            if target.is_dir():
                os.startfile(win_path)
            else:
                subprocess.Popen(f'explorer.exe /select,"{win_path}"', shell=False)
        elif system == "Darwin":
            if target.is_dir():
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["open", "-R", str(target)])
        else:
            folder = target if target.is_dir() else target.parent
            subprocess.Popen(["xdg-open", str(folder)])
    except Exception as exc:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Failed to reveal {target}: {exc}")],
            structured_content={
                "ok": False,
                "error_code": "reveal_failed",
                "error": str(exc),
                "path": str(target),
            },
            is_error=True,
        )

    return types.CallToolResult(
        content=[types.TextContent(type="text", text=f"Revealed in file manager: {target}")],
        structured_content={"ok": True, "action": "reveal", "path": str(target)},
    )


@mcp.tool(
    name="open_file",
    title="Open file with default app",
    description=(
        "Open a local document, image, archive, or folder using the operating system's default application "
        "(e.g., Microsoft Word for .docx, default PDF viewer for .pdf). Blocks direct execution of executable scripts."
    ),
    meta=MODEL_AND_APP_META,
)
def open_file(path: str) -> types.CallToolResult:
    target = _normalize_path(path)
    if not target.exists():
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Path not found: {target}")],
            structured_content={
                "ok": False,
                "error_code": "not_found",
                "error": f"Path not found: {target}",
                "path": str(target),
            },
            is_error=True,
        )

    if not target.is_dir() and target.suffix.lower() in BLOCKED_OPEN_EXTS:
        ext = target.suffix.lower()
        msg = f"Direct execution of {ext} files is blocked for safety; use Reveal in Folder instead."
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=msg)],
            structured_content={
                "ok": False,
                "error_code": "blocked_ext",
                "ext": ext,
                "error": msg,
                "path": str(target),
            },
            is_error=True,
        )

    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(str(target))
        elif system == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception as exc:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Failed to open {target}: {exc}")],
            structured_content={
                "ok": False,
                "error_code": "open_failed",
                "error": str(exc),
                "path": str(target),
            },
            is_error=True,
        )

    return types.CallToolResult(
        content=[types.TextContent(type="text", text=f"Opened with default application: {target}")],
        structured_content={"ok": True, "action": "open", "path": str(target)},
    )


@mcp.tool(
    name="list_directory",
    title="List local directory (app-only)",
    description="List subdirectories and files for the interactive local file browser UI.",
    meta=APP_ONLY_META,
)
def list_directory(directory: str = "") -> types.CallToolResult:
    payload = _list_dir_payload(directory)
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=f"Listed {payload['directory']}")],
        structured_content=payload,
    )


@mcp.tool(
    name="copy_path_to_clipboard",
    title="Copy path to system clipboard (app-only)",
    description="Copy a local OS path to the system clipboard reliably from inside sandboxed MCP App iframes.",
    meta=APP_ONLY_META,
)
def copy_path_to_clipboard(path: str) -> types.CallToolResult:
    text = str(_normalize_path(path))
    try:
        if platform.system() == "Windows":
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                input=text.encode("utf-8"),
                check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        elif platform.system() == "Darwin":
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
        else:
            if shutil.which("wl-copy"):
                subprocess.run(["wl-copy"], input=text.encode("utf-8"), check=True)
            elif shutil.which("xclip"):
                subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode("utf-8"), check=True)
            elif shutil.which("xsel"):
                subprocess.run(["xsel", "--clipboard", "--input"], input=text.encode("utf-8"), check=True)
            else:
                raise RuntimeError("No clipboard utility found (install wl-copy, xclip, or xsel).")
    except Exception as exc:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Clipboard copy failed: {exc}")],
            structured_content={"ok": False, "error_code": "clipboard_failed", "error": str(exc)},
            is_error=True,
        )
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=f"Copied path to clipboard: {text}")],
        structured_content={"ok": True, "path": text},
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
