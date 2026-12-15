"""HTTP server for ContextCue (install with ``pip install 'contextcue[server]'``).

The core library never imports this package.
"""

from contextcue.server.app import create_app

__all__ = ["create_app"]
