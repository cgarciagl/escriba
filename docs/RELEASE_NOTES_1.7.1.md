# Escriba 1.7.1

## What's new in Escriba 1.7.1

### Fixes
- **Voice dictation:**
  - Added macOS microphone permission (`NSMicrophoneUsageDescription`) so recordings are no longer captured in silence.
  - Skipped OpenAI-compatible providers that do not support audio input and improved error messages when a model rejects image/audio attachments.
  - Prevented pasting over the selection or saving empty AI responses, showing a clear "No speech detected" notice during dictation.
  - Cleaned up temporary WAV files on Windows MCI failures and avoided unread `stderr` pipes in `AudioRecorder`.
- **Color picker:**
  - Fixed pixel sampling on macOS Retina displays by scaling captures to Tk points.
  - Prevented opening duplicate color picker overlays and showed a notice when the Capture module is disabled.
- **History with attachments:**
  - Marked image/audio entries so reopening them from history no longer offers Regenerate without the original attachment.
  - Stopped carrying attachments across entries when navigating with `◀`/`▶` in the result window.
- **Snippets manager:**
  - Added confirmation prompts before discarding unsaved changes (`Esc`/Close) or overwriting an existing snippet with the same name.
- **URL summarization (`sum <url>`) & local transforms:**
  - Fixed charset detection on streamed responses without a declared charset (BOM, `<meta charset>`, UTF-8, `charset_normalizer`, `cp1252`).
  - Preserved `\r\n` line endings and trailing newlines in local transforms, and improved Unicode word/slug handling across non-Latin alphabets.

### CI & Maintenance
- Automated GitHub Release notes from `docs/RELEASE_NOTES_*.md` or `CHANGELOG.md`, with tag and `APP_VERSION` validation.
- Stabilized Wayland and snippets manager UI tests.

**Full changelog**: https://github.com/cgarciagl/escriba/compare/v1.7.0...v1.7.1
