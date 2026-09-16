"""Shared FastAPI dependencies for the app."""

from __future__ import annotations

import threading

from oscilon.application.job_service import JobStore
from shared.config import get_settings

_store: JobStore | None = None
_store_lock = threading.Lock()


def get_store() -> JobStore:
    global _store
    with _store_lock:
        if _store is None:
            _store = JobStore(get_settings())
        return _store
