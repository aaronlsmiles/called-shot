"""A guard on name lookups: every host name a process resolves is logged, and any name outside the allowed set
raises before a connection can be made.

    with NetworkGuard({"api.anthropic.com"}) as guard:
        ...
    guard.save(path)

It wraps socket.getaddrinfo, which asyncio's resolver and the synchronous clients both go through, and
socket.create_connection. It cannot stop a connection made straight to an IP address with socket.connect, so it is
a tripwire on what a library would reach by name, not a firewall.
"""
import json
import socket
import threading
from pathlib import Path


class HostRefused(OSError):
    """A name outside the allowed set was looked up."""


def _name(host) -> str:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    return "" if host is None else str(host)


class NetworkGuard:
    def __init__(self, allowed=()):
        self.allowed = frozenset(allowed)
        self._log: list[tuple[str, bool]] = []
        self._lock = threading.Lock()
        self._saved = None

    # what was looked up ------------------------------------------------------------------------------------

    def _check(self, host) -> None:
        name = _name(host)
        ok = name in self.allowed
        with self._lock:
            self._log.append((name, ok))
        if not ok:
            raise HostRefused(f"host {name!r} is not allowed")

    @property
    def hosts(self) -> list[str]:
        """Every name looked up, once each, in first-seen order, allowed or not."""
        with self._lock:
            return list(dict.fromkeys(name for name, _ in self._log))

    @property
    def refused(self) -> list[str]:
        with self._lock:
            return list(dict.fromkeys(name for name, ok in self._log if not ok))

    def summary(self) -> dict:
        with self._lock:
            counts: dict[str, int] = {}
            for name, _ in self._log:
                counts[name] = counts.get(name, 0) + 1
        return {"allowed": sorted(self.allowed), "resolved": counts, "refused": self.refused}

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.summary(), indent=1) + "\n", encoding="utf-8")

    # the wrapping ------------------------------------------------------------------------------------------

    def __enter__(self):
        if self._saved is not None:
            raise RuntimeError("the guard is already active")
        self._saved = (socket.getaddrinfo, socket.create_connection)
        real_getaddrinfo, real_create_connection = self._saved

        def getaddrinfo(host, *args, **kwargs):
            self._check(host)
            return real_getaddrinfo(host, *args, **kwargs)

        def create_connection(address, *args, **kwargs):
            self._check(address[0])
            return real_create_connection(address, *args, **kwargs)

        socket.getaddrinfo, socket.create_connection = getaddrinfo, create_connection
        return self

    def __exit__(self, *exc):
        socket.getaddrinfo, socket.create_connection = self._saved
        self._saved = None
        return False
