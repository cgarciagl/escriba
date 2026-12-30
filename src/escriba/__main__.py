"""Punto de entrada de Escriba.

- Desarrollo: ``python src/escriba`` (o ``python -m escriba`` con ``src`` en ``PYTHONPATH``).
- PyInstaller: ``Escriba.spec`` usa este archivo como script principal con ``pathex=["src"]``.
"""
import os
import sys

if os.environ.get("ESCRIBA_FAULTHANDLER"):
    # Diagnóstico de caídas nativas (segfault) en la prueba de humo de la CI.
    import faulthandler

    faulthandler.enable(all_threads=True)

if not __package__ and not getattr(sys, "frozen", False):
    # Ejecutado como script (``python src/escriba``): sys.path[0] apunta a src/escriba;
    # se sustituye por src/ para que ``import escriba`` resuelva el paquete.
    # En el EXE (frozen) no se toca sys.path: ahí __file__ apunta a _MEIPASS, cuyo
    # importador de PyInstaller es el que sirve el paquete `escriba`.
    _pkg_dir = os.path.dirname(os.path.abspath(__file__))
    _src_dir = os.path.dirname(_pkg_dir)
    if os.path.isfile(os.path.join(_pkg_dir, "app.py")):
        sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _pkg_dir]
    if _src_dir not in sys.path:
        sys.path.insert(0, _src_dir)

if __name__ == "__main__":
    if sys.argv[1:2] == ["--fondo"]:
        # Fondo animado: proceso aparte, sin Tk ni bandeja.
        from escriba.plataforma.wallpaper import main as main_fondo

        sys.exit(main_fondo(sys.argv[2:]))
    from escriba.app import main

    main()
