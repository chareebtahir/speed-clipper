"""Multi-signal highlight detection."""

__all__ = ["score_windows", "select_candidates"]


def __getattr__(name: str):
    if name in {"score_windows", "select_candidates"}:
        from . import combine

        return getattr(combine, name)
    raise AttributeError(name)
