"""Query strings never reach a log: the search box puts patient names in them."""

import logging


def _without_query(value):
    """An address cut at its "?"; anything else as it was."""
    if isinstance(value, str):
        path, mark, _ = value.partition("?")
        if mark and "/" in path:
            return path
    return value


class _CutQueries(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # the same number of arguments: uvicorn's access formatter unpacks them
        if isinstance(record.args, tuple):
            record.args = tuple(_without_query(a) for a in record.args)
        return True


_FILTER = _CutQueries()


def keep_queries_out_of_logs() -> None:
    # "uvicorn.error" logs the address of a websocket request
    for name in ("uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(_FILTER)
