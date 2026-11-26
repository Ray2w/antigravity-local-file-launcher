# Local File Launcher Rule

Whenever you finish creating or updating user-facing local deliverable files (such as `.docx`, `.pdf`, `.pptx`, `.xlsx`, `.csv`, `.zip`, or generated images) for the user, call the `local-file-launcher_launcher` MCP tool `show_file_cards` with their absolute paths so the user receives one-click buttons in chat to reveal each file in File Explorer or open it directly with its default application.

When the user directly asks to open a local file or jump to its folder in File Explorer, call `open_file` or `reveal_in_explorer` from `local-file-launcher_launcher` directly.
