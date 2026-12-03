"""Vercel entry point.

Vercel does not look for `main.py`; it looks for a module exposing `app`. This
file is that module, and its only job is to re-export the application.

Se mantiene separado de `app/main.py` a proposito: si Vercel tuviera que importar
`app.main`, cada cambio en la composicion seria un cambio en el punto de entrada
del despliegue.
"""

from app.main import app

__all__ = ["app"]
