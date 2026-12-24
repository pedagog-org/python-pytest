"""Messages between the grader and the runner server over a Unix socket:
``[u32 header length][u32 data length][header JSON][data]``, with any file
descriptors (``SCM_RIGHTS``) on the first bytes."""

from __future__ import annotations

import json
import socket
import struct
from collections.abc import Sequence
from typing import Any, Final

MAX_FDS: Final = 8
MAX_HEADER: Final = 1 << 20
MAX_DATA: Final = 256 << 20
_PREFIX: Final = struct.Struct("!II")


class ProtocolError(Exception):
    pass


def send(sock: socket.socket, header: dict[str, Any], data: bytes = b"", fds: Sequence[int] = ()) -> None:
    body = json.dumps(header).encode()
    prefix = _PREFIX.pack(len(body), len(data))
    if fds:
        socket.send_fds(sock, [prefix], list(fds))
    else:
        sock.sendall(prefix)
    sock.sendall(body)
    if data:
        sock.sendall(data)


def _exactly(sock: socket.socket, n: int) -> bytes:
    chunks = []
    while n:
        chunk = sock.recv(min(n, 1 << 20))
        if not chunk:
            raise ProtocolError("the connection closed mid-message")
        chunks.append(chunk)
        n -= len(chunk)
    return b"".join(chunks)


def recv(sock: socket.socket) -> tuple[dict[str, Any], bytes, list[int]] | None:
    """The next message, or ``None`` at a clean end of the connection."""
    first, fds, _, _ = socket.recv_fds(sock, _PREFIX.size, MAX_FDS)
    if not first:
        for fd in fds:
            socket.close(fd)
        return None
    prefix = first + _exactly(sock, _PREFIX.size - len(first))
    size, length = _PREFIX.unpack(prefix)
    if size > MAX_HEADER or length > MAX_DATA:
        raise ProtocolError(f"message too large ({size} + {length} bytes)")
    header = json.loads(_exactly(sock, size))
    if not isinstance(header, dict):
        raise ProtocolError("a message's header must be a JSON object")
    return header, _exactly(sock, length), fds
