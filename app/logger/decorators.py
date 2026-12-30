import functools
import inspect
import logging
import time
from collections.abc import Callable

type NamedValues = dict[str, object]


def log_debug[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    logger: logging.Logger = logger_of(function=function)
    name: str = function.__qualname__
    signature: inspect.Signature = inspect.signature(obj=function)

    @functools.wraps(wrapped=function)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        if not logger.isEnabledFor(level=logging.DEBUG):
            return function(*args, **kwargs)
        logger.debug(msg=f"{name} called with {signature.bind(*args, **kwargs).arguments!r}")
        started: float = time.perf_counter()
        try:
            result: R = function(*args, **kwargs)
        except Exception as error:
            log_end(logger=logger, text=f"{name} raised {error!r}", started=started)
            raise
        log_end(logger=logger, text=f"{name} returned {result!r}", started=started)
        return result

    return wrapper


def log_end(*, logger: logging.Logger, text: str, started: float) -> None:
    took: float = elapsed_ms(started=started)
    logger.debug(msg=f"{text} in {took} ms", extra={"duration_ms": took})


def log_info[**P, R](
    *, inputs: tuple[str, ...] = (), outputs: tuple[str, ...] = ()
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        signature: inspect.Signature = inspect.signature(obj=function)

        @functools.wraps(wrapped=function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            shown: NamedValues = read_paths(source=signature.bind(*args, **kwargs).arguments, paths=inputs)
            started: float = time.perf_counter()
            try:
                result: R = function(*args, **kwargs)
            except Exception as error:
                failed: str = type(error).__name__
                log_step(
                    function=function,
                    shown=shown,
                    outcome={"error": failed},
                    started=started,
                    extra={"error": failed},
                )
                raise
            picked: NamedValues = read_paths(source=result, paths=outputs)
            log_step(
                function=function, shown=shown, outcome=picked, started=started, extra={"outputs": picked}
            )
            return result

        return wrapper

    return decorate


def log_step(
    *,
    function: Callable[..., object],
    shown: NamedValues,
    outcome: NamedValues,
    started: float,
    extra: NamedValues,
) -> None:
    took: float = elapsed_ms(started=started)
    line: list[object] = [function.__qualname__, *shown.values()]
    line += ["->", *outcome.values()] if outcome else []
    logger_of(function=function).info(
        msg=" ".join(map(str, [*line, f"in {took} ms"])),
        extra={"inputs": shown, "duration_ms": took, **extra},
    )


def logger_of(*, function: object) -> logging.Logger:
    return logging.getLogger(name=function.__module__)


def read_paths(*, source: object, paths: tuple[str, ...]) -> NamedValues:
    return {path: functools.reduce(read_step, path.split(sep="."), source) for path in paths}


def read_step(source: object, name: str) -> object:
    if isinstance(source, dict):
        return source.get(name)  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
    return getattr(source, name, None)


def elapsed_ms(*, started: float) -> float:
    return round(number=(time.perf_counter() - started) * 1000, ndigits=1)
