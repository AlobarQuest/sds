"""A time limit on one whole piece of work, however many waits it holds (rule 21).

A socket's own timeout is for each read, so a server that sends a byte at a time never meets it.
Here the work runs on a thread of its own and the caller waits for it, for the limit and no longer.
Past the limit the caller gets `TimeoutError`, and each thing the work said to stop is stopped, a
connection shut or a child process killed, so the work's thread ends soon after. The thread is a
daemon, so work that can't be stopped, such as a name lookup, never holds the process open.
"""

import contextlib
import socket
import threading
from collections.abc import Callable
from concurrent.futures import Future, wait


class TimeLimit:
    """For one `run`."""

    def __init__(self, limit: float) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._stops: list[Callable[[], None]] = []
        self._passed = False

    def stops(self, stop: Callable[[], None]) -> None:
        """Have `stop` called when the limit passes, or now if it has. The work calls this as it
        takes hold of each thing it can wait on."""
        with self._lock:
            if not self._passed:
                self._stops.append(stop)
                return
        stop()

    def run[T](self, work: Callable[[], T]) -> T:
        """`work`'s answer, or the error it raised. Raises `TimeoutError` past the limit."""
        ended: Future[T] = Future()

        def to_the_end() -> None:
            try:
                answer = work()
            except BaseException as error:
                # Not swallowed: the caller, if it's still waiting, raises it.
                ended.set_exception(error)
            else:
                ended.set_result(answer)

        threading.Thread(target=to_the_end, name="time-limited work", daemon=True).start()
        try:
            wait([ended], timeout=self._limit)
        finally:
            if not ended.done():
                self._pass()
        if self._passed:
            raise TimeoutError("the work ran past its time limit")
        return ended.result()

    def _pass(self) -> None:
        with self._lock:
            self._passed = True
        for stop in self._stops:
            stop()


def shut(connection: socket.socket) -> None:
    """End every wait on `connection`, from any thread."""
    # A connection that's closed already has nothing left to stop.
    with contextlib.suppress(OSError):
        # The plain socket's own: TLS's would take its state from under a read on another thread.
        socket.socket.shutdown(connection, socket.SHUT_RDWR)
