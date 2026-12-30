# -*- mode: python ; coding: utf-8 -*-
#
# Windows: dist\Escriba.exe (un solo archivo, sin consola)
# macOS:   dist/Escriba.app (bundle de barra de menús, sin ícono en el Dock)
# Linux:   dist/Escriba (ejecutable autónomo X11)
#
import os
import sys

SRC_DIR = os.path.join(os.path.abspath(SPECPATH), 'src')
ASSETS_DIR = os.path.join(os.path.abspath(SPECPATH), 'assets')
sys.path.insert(0, SRC_DIR)  # para importar escriba.core.constants
IS_MAC = sys.platform == 'darwin'
IS_LINUX = sys.platform.startswith('linux')

# Paquete `escriba` (src/escriba), agrupado por subpaquete.
COMMON_IMPORTS = [
    'escriba', 'escriba.app', 'escriba.app_modules',
    'escriba.core.constants', 'escriba.core.i18n', 'escriba.core.config',
    'escriba.core.history', 'escriba.core.log', 'escriba.core.updater',
    'escriba.plataforma', 'escriba.plataforma.apps', 'escriba.plataforma.clipboard',
    'escriba.plataforma.screen', 'escriba.plataforma.audio', 'escriba.plataforma.wallpaper',
    'escriba.assistant.actions', 'escriba.assistant.ai_clients',
    'escriba.assistant.menu', 'escriba.assistant.result',
    'escriba.assistant.transforms', 'escriba.assistant.dictation',
    'escriba.launcher.core', 'escriba.launcher.text', 'escriba.launcher.queries',
    'escriba.launcher.calc', 'escriba.launcher.search', 'escriba.launcher.storage',
    'escriba.launcher.inline_ai', 'escriba.launcher.window', 'escriba.launcher.web',
    'escriba.capture.engine', 'escriba.capture.overlay', 'escriba.capture.editor',
    'escriba.capture.editor_toolbar', 'escriba.capture.editor_canvas', 'escriba.capture.tools',
    'escriba.ui.windows', 'escriba.ui.common', 'escriba.ui.settings',
    'escriba.ui.settings_actions', 'escriba.ui.settings_ai', 'escriba.ui.settings_dialogs',
    'escriba.ui.settings_general', 'escriba.ui.settings_modules', 'escriba.ui.tray',
]
if IS_MAC:
    PLATFORM_IMPORTS = ['escriba.plataforma.macos', 'escriba.plataforma.wallpaper_gl', 'escriba.plataforma.wallpaper_mac',
                        'AppKit', 'Quartz', 'pystray._darwin']
elif IS_LINUX:
    PLATFORM_IMPORTS = ['escriba.plataforma.linux', 'escriba.plataforma.wallpaper_gl', 'escriba.plataforma.wallpaper_x11',
                        'pynput.keyboard._xorg', 'pynput.mouse._xorg',
                        'pystray._xorg', 'pystray._appindicator',
                        'PIL._tkinter_finder', 'PIL._imagingtk']
else:
    PLATFORM_IMPORTS = ['escriba.plataforma.hotkey', 'escriba.plataforma.startup', 'escriba.plataforma.wallpaper_win']


a = Analysis(
    [os.path.join(SRC_DIR, 'escriba', '__main__.py')],
    pathex=[SRC_DIR],
    binaries=[],
    datas=[(os.path.join(ASSETS_DIR, 'escriba.ico'), '.'), (os.path.join(ASSETS_DIR, 'escriba_logo.png'), '.')],
    hiddenimports=COMMON_IMPORTS + PLATFORM_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # científicos / datos
        'numpy', 'pandas', 'scipy', 'matplotlib', 'sklearn',
        'statsmodels', 'sympy', 'numba', 'numexpr', 'tables',
        # notebook / IPython
        'IPython', 'ipykernel', 'ipywidgets', 'notebook', 'jupyter',
        'nbformat', 'nbconvert', 'traitlets', 'tornado',
        # herramientas de desarrollo
        'pytest', 'unittest', 'doctest', 'pdb', 'cProfile',
        'sphinx', 'numpydoc',
        # multimedia / gráficos no utilizados
        'cv2', 'skimage', 'imageio', 'moviepy',
        # utilidades no requeridas
        'setuptools', 'pkg_resources',
        'pygments', 'colorama',
        'pydoc_fork', 'pydoc',
        'xmlrpc', 'ftplib', 'imaplib', 'smtplib', 'poplib',
        'sqlite3', 'bz2', 'lzma',
        # dependencias eliminadas del proyecto
        'pyautogui', 'mouseinfo', 'pyscreeze',
    ],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

if not IS_MAC:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name='Escriba',
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=None if IS_LINUX else [os.path.join(ASSETS_DIR, 'escriba.ico')],
    )
else:
    from escriba.core.constants import APP_VERSION

    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name='Escriba',
        debug=False,
        strip=False,
        upx=False,
        console=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,   # p. ej. "Developer ID Application: Tu Nombre (TEAMID)"
        entitlements_file=None,
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Escriba')
    app = BUNDLE(
        coll,
        name='Escriba.app',
        icon=os.path.join(ASSETS_DIR, 'escriba.ico'),   # PyInstaller lo convierte a .icns (requiere Pillow)
        bundle_identifier='com.cgarciagl.escriba',
        info_plist={
            'CFBundleName': 'Escriba',
            'CFBundleShortVersionString': APP_VERSION,
            'CFBundleVersion': APP_VERSION,
            'LSUIElement': True,             # sin ícono en el Dock
            'LSMinimumSystemVersion': '11.0',
            'NSHighResolutionCapable': True,
            # Sin esta clave macOS deniega el micrófono a la app y a sus procesos hijos
            # (ffmpeg/rec del dictado) sin mostrar el aviso, y la grabación sale en silencio.
            'NSMicrophoneUsageDescription': 'Escriba usa el micrófono para el dictado por voz.',
        },
    )
