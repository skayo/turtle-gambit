import threading
from contextlib import suppress
from typing import Never

import pytest

from server.threads import in_a_thread


async def test_work_that_never_returns_is_ended_at_its_limit():
    threads: list[threading.Thread] = []

    def never_return() -> Never:
        threads.append(threading.current_thread())
        while True:
            with suppress(Exception):
                sum(range(50))

    with pytest.raises(TimeoutError):
        await in_a_thread(never_return, 0.2)
    threads[0].join(timeout=5)
    assert not threads[0].is_alive()


async def test_what_work_returns_or_raises_comes_through():
    assert await in_a_thread(lambda: 3, 5) == 3
    with pytest.raises(ZeroDivisionError):
        await in_a_thread(lambda: 1 / 0, 5)
