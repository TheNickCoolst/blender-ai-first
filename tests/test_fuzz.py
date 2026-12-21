"""Throws malformed frames at the channel and checks the server stays alive.

    python3 tests/test_fuzz.py /path/to/blender       # or a Python with the bpy module

A client that talks to the channel directly can send anything: a length field that is too
big or zero, a frame that stops in the middle, bytes that are no UTF-8 and no JSON, a
request type the server does not know, a connection that opens and closes at once, many
connections at the same time. None of it may end Blender or leave it deaf: after every
piece of abuse a plain `ping` on a fresh connection must still come back `ok: true`.

The helpers of test_server.py are reused (start, stop, a raw request on its own socket).
"""
import json
import os
import socket
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402

# The channel refuses a request of more than this (server.py): the same number test_server
# uses, one byte over it here.
LIMIT = 16 * 1024 * 1024


def raw(session, request, timeout=30, payload=None, shutdown=None):
    """One request on a connection of its own, past the client. The request is a dict sent as
    JSON + newline, or `payload` the exact bytes. Returns (answer or None, what came back).
    The writing side is closed after a frame without a newline (the server waits for the end
    of the line), and when `shutdown` says so: a half-closed connection counts as a client
    that left, its step is not run."""
    with socket.create_connection(("127.0.0.1", session["port"]), timeout=timeout) as sock:
        body = payload if payload is not None else \
            json.dumps(request).encode("utf-8") + b"\n"
        sock.sendall(body)
        if shutdown is None:
            shutdown = not body.endswith(b"\n")
        if shutdown:
            sock.shutdown(socket.SHUT_WR)
        data = sock.makefile("rb").readline()
    try:
        return json.loads(data), data
    except ValueError:
        return None, data


def alive(session):
    """A plain ping on a fresh connection: (ok, answer). False when it does not come or is not
    a healthy answer: what every fuzzed frame must leave untouched."""
    try:
        answer, data = raw(session, {"token": session["token"], "type": "ping"})
    except (OSError, ValueError) as ex:
        return False, repr(ex)
    return bool(answer and answer.get("ok") is True
                and answer.get("result", {}).get("pid")), data[:120]


def abuse(name, session, make):
    """Send one malformed thing, then require the server still answers a ping: what happened
    to that one connection (an error, a close) is the frame's business, the server's is not."""
    try:
        detail = make()
    except (OSError, ValueError) as ex:
        detail = "the connection ended: " + repr(ex)
    check("{:s}: Blender still answers a ping".format(name), alive(session)[0], str(detail)[:160])


def test_fuzz(session, directory):
    token = session["token"]

    abuse("a length field of more than 16 MB", session, lambda: raw(
        session, None, payload=b"x" * (LIMIT + 10) + b"\n")[1])
    abuse("a frame of exactly the limit plus a byte", session, lambda: raw(
        session, None, payload=b"y" * (LIMIT + 1) + b"\n")[1])
    def empty():
        sock = socket.create_connection(("127.0.0.1", session["port"]), timeout=30)
        sock.close()
        return "opened and closed at once"
    abuse("a connection that opens and closes at once", session, empty)
    abuse("a newline and no request", session, lambda: raw(session, None, payload=b"\n")[1])
    abuse("a frame of only whitespace", session, lambda: raw(
        session, None, payload=b"   \t  \n")[1])
    abuse("a truncated frame (the writer closes in the middle)", session, lambda: raw(
        session, None, payload=b'{"token": "%s", "type": "pi' % token.encode())[1])
    abuse("bytes that are not UTF-8", session, lambda: raw(
        session, None, payload=b"\xff\xfe\x00\x01\x80\n")[1])
    abuse("bytes that are UTF-8 but not JSON", session, lambda: raw(
        session, None, payload=b"this is not a request at all\n")[1])
    abuse("JSON that is not an object", session, lambda: raw(
        session, None, payload=b"[1, 2, 3]\n")[1])
    abuse("JSON that is a bare number", session, lambda: raw(
        session, None, payload=b"42\n")[1])
    abuse("an empty JSON object (no token, no type)", session, lambda: raw(
        session, None, payload=b"{}\n")[1])
    abuse("a request type the server does not know", session, lambda: raw(
        session, {"token": token, "type": "do-the-thing"})[1])
    abuse("a token of the wrong type (a number)", session, lambda: raw(
        session, None, payload=b'{"token": 12, "type": "ping"}\n')[1])
    abuse("a code field that is not a string", session, lambda: raw(
        session, {"token": token, "type": "exec", "code": {"not": "code"}})[1])
    abuse("a cwd that does not exist", session, lambda: raw(
        session, {"token": token, "code": "x = 1", "cwd": "/no/such/folder/anywhere"})[1])

    def many():
        socks = [socket.create_connection(("127.0.0.1", session["port"]), timeout=30)
                 for _ in range(40)]
        try:
            time.sleep(0.3)
            detail = "{:d} connections at once".format(len(socks))
        finally:
            for sock in socks:
                sock.close()
        # The server needs a moment to reap the connections just closed (32 open, the rest
        # refused); on a slow machine a ping right after the close hits "Too many
        # connections". Poll until it answers again, at most 5 s.
        end = time.monotonic() + 5.0
        while not alive(session)[0] and time.monotonic() < end:
            time.sleep(0.05)
        return detail
    abuse("40 connections at once", session, many)

    # The server needs a moment to reap the connections just closed; pinging too soon can hit
    # the "Too many connections" refusal and look like a failure the frame did not cause.
    time.sleep(0.3)

    # A client that closes its writing side after the request (a half-close) counts as gone:
    # the step is not run, and its connection must be closed, not left waiting for an answer.
    began = time.monotonic()
    half, half_data = None, b""
    try:
        half, half_data = raw(session, {"token": token, "type": "exec", "code": "result = 1"},
                              timeout=10, shutdown=True)
        half_error = ""
    except (OSError, ValueError) as ex:
        half_error = repr(ex)
    took = time.monotonic() - began
    check("a client that half-closes after its request is not left hanging",
          not half_error and took < 5 and (half is None or half.get("ok") is False),
          "{:.1f} s {}".format(took, half_error or half_data[:120]))

    # A half-closed request is stopped before its step writes anything: the step polls
    # _cancelled() (the server's client-gone check) instead of writing at once, so the check
    # does not race the moment the server sees the close (Windows CI failed it once).
    marker = os.path.join(directory, "half-close-ran.txt")
    half2 = "no answer"
    step = ("import time\n"
            "for _ in range(50):\n"
            "    if _aif['_cancelled']():\n"
            "        break\n"
            "    time.sleep(0.05)\n"
            "else:\n"
            "    open(%r, 'w').write('ran')" % marker)
    try:
        half2, _ = raw(session, {"token": token, "type": "exec", "cwd": directory,
                                 "code": step}, timeout=10, shutdown=True)
    except (OSError, ValueError) as ex:
        half2 = repr(ex)
    check("a half-closed request is stopped, its step writes nothing",
          not os.path.exists(marker) and (half2 is None or
                                          (isinstance(half2, dict) and half2.get("ok") is False)),
          "marker: {} answer: {}".format(os.path.exists(marker), str(half2)[:100]))

    # After all of it one real request still runs and returns its value.
    answer, _data = raw(session, {"token": token, "type": "exec", "code": "result = 6 * 7"})
    check("after all the abuse, a normal step still runs",
          answer and answer.get("ok") is True and answer.get("result") == 42, str(answer)[:120])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        directory = os.path.join(base, "session")
        os.makedirs(directory, mode=0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, session = start(blender, directory)
        try:
            test_fuzz(session, directory)
        except (RuntimeError, OSError, ValueError, KeyError, IndexError) as ex:
            check("the fuzz test got its answers", False, repr(ex))
        finally:
            stop(process)
    check("no Blender of the test is left running", process.poll() is not None)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
