import logging


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    """Return a logger for `name` (pass `__name__` — module paths are
    already fully qualified now that packages are properly namespaced,
    e.g. `oscilon.domain.workflows.graph`, `shared.database.session`)."""
    return logging.getLogger(name)
