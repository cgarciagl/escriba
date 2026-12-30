# Escriba 1.8.0

## What's new in Escriba 1.8.0

### Animated wallpaper (experimental)
- **Animates the wallpaper your system is already showing**, behind your desktop icons, without modifying or replacing your image. When your wallpaper changes (manually or via a slideshow), the animation cross-fades to the new one.
- **Four built-in effects:** **Water**, **Rain**, **Depth** and **Fireflies**.
- **Configurable from Settings and the tray:** choose an effect or disable it in **Settings → General** or directly from the system tray menu. It starts with Escriba, switches live, and stops automatically when you quit.
- **Power-aware:** automatically pauses when a maximized or full-screen window covers the monitor, and holds still on battery (pass `--siempre` to keep it running).
- **Standalone CLI mode:** run `Escriba --fondo agua|lluvia|profundidad|luciernagas` or `Escriba --fondo detener`.
- **Cross-platform support:**
  - **Windows 10/11** (Direct3D).
  - **macOS** (OpenGL + AppKit) with still images and dynamic wallpapers.
  - **Linux (X11)** (OpenGL + Xlib/GLX) on GNOME, Cinnamon, window managers using `feh`/`nitrogen`, and Xfce (without desktop icons). Unsupported environments (Wayland, KDE Plasma, MATE) show a clear explanation in Settings.

### CI & Maintenance
- Added automated desktop smoke tests for the animated wallpaper across Windows, macOS and Linux in GitHub Actions, plus updated General settings screenshots (`es` and `en`).

**Full changelog**: https://github.com/cgarciagl/escriba/compare/v1.7.4...v1.8.0
