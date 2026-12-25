# Escriba 1.7.4

The biggest update of the 1.7 series. Escriba no longer treats a cut-off AI response as complete, it can tell you what went wrong when something fails, custom actions get a brand-new editor, and Settings, the launcher and the image editor are easier to use, especially from the keyboard.

## What's new in Escriba 1.7.4

### Incomplete responses
- **Escriba now detects when the model stops before finishing** (length limit, content filter or a dropped connection), with Google Gemini and with OpenAI-compatible providers.
- The result window shows a warning and asks for confirmation before replacing your text or chaining another action.
- Actions with automatic replace no longer paste a cut-off response: they open the result window so you can review it.
- The launcher's inline answers and the AI history show the warning too.

### Error log and diagnostics
- Added a rotating error log, `escriba.log`, next to `config.json`. It records technical details only, **never your texts, AI responses or API keys**.
- Added **Settings → General → Copy diagnostics**, which copies your version, system, technical settings and recent errors, ready to paste into a bug report.
- On macOS and Linux, native crashes are saved to `crash.log`.

### New action editor
- **Settings → Actions → Open the action editor** opens a dedicated window with a large prompt area that grows with it, and a searchable list grouped by section.
- **Test** runs the prompt on sample text before you save.
- Escriba now asks before closing with unsaved changes and before deleting an action.
- **Open actions.json** and **Restore defaults** moved from the Assistant tab to the Actions tab.

### Settings
- **Test connection** buttons check your AI provider, model and key before you save, and errors when listing models now explain the cause.
- Added a setup guide on first run. You can reopen it from **Settings → General**.
- The window adapts to smaller screens, tabs scroll with the mouse wheel, and unsaved changes are indicated.

### Result window
- **Changes** now marks the exact words that changed instead of whole lines.
- The buttons always fit: **Chain** moved to the new **More** menu.
- Shows which app the result will be applied to, and whether it will replace or insert text.
- Added an optional confirmation before replacing selected text (**Settings → General**).
- If Escriba cannot return to the source app, it keeps your result and your clipboard instead of pasting in the wrong place.

### Launcher
- The footer shows only the keys that apply to the selected result.
- Added searchable built-in help (`F1`) that lists every command.
- An empty search or one without results now offers suggestions you can pick with the keyboard, and app indexing shows its progress.

### Image editor
- Tools, properties and zoom can be used from the keyboard, and controls have tooltips.
- The toolbar adapts to small windows, and the editor shows when there are unsaved changes, including after undo and redo.

### macOS and Linux
- **macOS:** global shortcuts now use the native Quartz event tap. Invalid or duplicate shortcuts show a warning instead of taking over `Ctrl+Cmd+E`, and a missing Input Monitoring permission is explained.
- **Linux:** copied images and files are detected in the clipboard, so they are not lost when you use the assistant. Launch at login handles paths with spaces or special characters.

### Security and stability
- The updater rejects archives with unsafe paths or links.
- Settings are only considered saved once they are on disk, and configuration files and their backups are restricted to your user on macOS and Linux.
- Update progress, AI status and shortcut warnings are always handled on the interface thread.

### Changed
- New installations start Escriba at login by default on all platforms. You can turn it off in **Settings → General**.

### Project
- Escriba is now distributed under the MIT License, with contribution and security guides in English and Spanish.

**Full changelog**: https://github.com/cgarciagl/escriba/compare/v1.7.3...v1.7.4
