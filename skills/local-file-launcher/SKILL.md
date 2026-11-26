---
name: local-file-launcher
description: >-
  Reveal local files or folders in Windows File Explorer, open local documents
  with the default OS application (Word, PDF viewer, Excel, etc.), or render
  one-click interactive file launcher cards in chat and the side pane. Use
  whenever the user asks to open a local file/folder, locate a file in Explorer,
  or after creating deliverable files (.docx, .pdf, .xlsx, .pptx, archives, etc.).
---

# Local File Launcher

This plugin provides an MCP App server (`local-file-launcher_launcher`) with five tools:

- `show_file_cards(paths, title)`: Renders an interactive inline card list in the conversation where the user can click **打开文件夹** (reveal and highlight in Windows File Explorer), **打开文件** (open with default system app), or **复制路径**.
- `browse_local_files(directory)`: Opens an interactive local directory browser in the side pane (`+` menu -> **Local Files**) or left sidebar.
- `reveal_in_explorer(path)`: Immediately opens Windows File Explorer at the file's parent directory and selects the file (or opens the folder directly).
- `open_file(path)`: Immediately launches a non-executable document/file/folder with the default system application (`os.startfile` on Windows). Executable/script types (`.exe`, `.bat`, `.ps1`, etc.) are intentionally blocked from direct launch; use `reveal_in_explorer` for those.
- `list_directory` / `copy_path_to_clipboard`: App-only helpers invoked by the interactive UI.

## Usage guidelines

1. When the user explicitly asks to **open a folder** or **locate/reveal a file**, call `reveal_in_explorer` with the absolute path.
2. When the user explicitly asks to **open a document** (e.g., Word `.docx`, `.pdf`, `.xlsx`, `.pptx`, images), call `open_file` with the absolute path.
3. Whenever you finish generating or updating user-facing local deliverables (such as `.docx`, `.pdf`, `.pptx`, `.xlsx`, images, or export folders), call `show_file_cards` with the deliverable paths so the user has one-click **打开文件夹** and **打开文件** buttons right in the chat without copying paths manually.
