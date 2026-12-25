"""What never reaches a log, because it can hold a patient's name: the query strings of the
search box, and the text of a crash."""

import logging
import traceback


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


def crash_without_text(exc: BaseException) -> str:
    """The kinds of error and where they happened, the first cause first, never their words."""
    chain = []
    while exc is not None and exc not in chain:
        chain.append(exc)
        exc = exc.__cause__ or exc.__context__
    return "\n".join(
        "".join(traceback.format_tb(error.__traceback__)) + type(error).__qualname__
        for error in reversed(chain))


class _CutCrashText(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[1] is not None:
            # a formatter prints exc_text as it is when there is no exc_info
            record.exc_text = crash_without_text(record.exc_info[1])
            record.exc_info = None
        return True


_CRASH_FILTER = _CutCrashText()


def keep_crash_text_out_of_logs() -> None:
    """The app logs a crash itself, and the web server logs it again."""
    for name in ("app.main", "uvicorn.error"):
        logging.getLogger(name).addFilter(_CRASH_FILTER)
