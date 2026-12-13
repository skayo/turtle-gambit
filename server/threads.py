"""Threads for code that may never return, such as a script or a goal in an endless loop."""

import asyncio
import concurrent.futures
import ctypes
import threading
from collections.abc import Callable


class Interrupted(BaseException):
    """Raised inside a thread to end it. An `except Exception` there does not catch it."""


def interrupt(thread: threading.Thread) -> None:
    if thread.ident is not None and thread.is_alive():
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread.ident), ctypes.py_object(Interrupted))


async def in_a_thread[T](work: Callable[[], T], limit: float) -> T:
    """Runs work in a thread of its own. After `limit` seconds it interrupts the thread and raises TimeoutError."""
    result: concurrent.futures.Future[T] = concurrent.futures.Future()
    result.set_running_or_notify_cancel()

    def run() -> None:
        try:
            result.set_result(work())
        except BaseException as problem:  # noqa: BLE001, since whoever waits for the result gets it
            result.set_exception(problem)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        async with asyncio.timeout(limit):
            return await asyncio.wrap_future(result)
    except TimeoutError:
        interrupt(thread)
        raise
