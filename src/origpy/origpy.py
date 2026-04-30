"""Backward-compatible re-export module.

Older scaffolded projects imported ``origpy.origpy``. Keep this module tiny so
that import path continues to work without becoming a second public surface.
"""

from . import *  # noqa: F401,F403
