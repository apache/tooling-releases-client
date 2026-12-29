# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

"""Signing in through the browser.

The client listens on a loopback port and sends the user's browser to ATR, where the user signs in
with their ASF account and approves. ATR then sends the browser to the loopback port with a one-time
code, which the client exchanges for a personal access token. The exchange needs the PKCE verifier,
which never leaves this process, so the code is of no use to anything else that sees it.
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import hmac
import http.server
import secrets
import time
import urllib.parse
from typing import Final

import atrclient.show as show

# The IP literal and not "localhost", as RFC 8252 section 8.3 recommends. ATR sends the browser here
CALLBACK_HOST: Final[str] = "127.0.0.1"
CALLBACK_PATH: Final[str] = "/callback"
# How long one connection to the listener may take to send its request. Without a limit, a connection
# that sends nothing would hold the listener, and the wait for the sign in would never time out
REQUEST_TIMEOUT: float = 5.0

_PAGE: Final[str] = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>atr</title></head>
<body><p>{message}</p></body>
</html>
"""


@dataclasses.dataclass(frozen=True)
class Attempt:
    """The secrets of one sign in. The state and the challenge go to ATR; the verifier stays here."""

    state: str
    verifier: str
    challenge: str


class Listener(http.server.HTTPServer):
    """Waits on a loopback port for the browser to bring the one-time code."""

    def __init__(self, attempt: Attempt) -> None:
        # Port 0 has the operating system choose a free port
        super().__init__((CALLBACK_HOST, 0), _Handler)
        self.attempt = attempt
        self.code: str | None = None


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        listener = self.server
        if not isinstance(listener, Listener):
            raise RuntimeError("The sign in handler only serves a sign in listener")
        # A page on another site can make the browser send a request here, so nothing is accepted
        # that does not carry the state, which only ATR's approval page was given
        parts = urllib.parse.urlsplit(self.path)
        if parts.path != CALLBACK_PATH:
            self._reply(404, "Not found.")
            return
        # The browser was sent to the IP address, so any other name is not the redirect from ATR
        if self.headers.get("Host") != f"{CALLBACK_HOST}:{listener.server_port}":
            self._reply(400, "This request was not sent to the atr client.")
            return
        query = urllib.parse.parse_qs(parts.query)
        state = query.get("state", [""])[0]
        code = query.get("code", [""])[0]
        if (not code) or (not hmac.compare_digest(state.encode(), listener.attempt.state.encode())):
            self._reply(400, "This is not the sign in that the atr client is waiting for.")
            return
        listener.code = code
        # The client still has to exchange the code, which can fail, so this does not say that it worked
        self._reply(200, "Your approval has reached the atr client. Go back to your terminal to see the result.")

    def setup(self) -> None:
        super().setup()
        # Reads of the request then give up, and the base class closes the connection
        self.connection.settimeout(REQUEST_TIMEOUT)

    def log_message(self, format: str, *args: object) -> None:
        # The default writes the request line to stderr, and the request line has the code in it
        pass

    def _reply(self, status: int, message: str) -> None:
        body = _PAGE.format(message=message).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)


def approval_url(host: str, port: int, attempt: Attempt, asf_uid: str | None = None) -> str:
    """The page on ATR where the user approves the sign in. With asf_uid, only that account can approve."""
    params: dict[str, str | int] = {"port": port, "state": attempt.state, "challenge": attempt.challenge}
    if asf_uid:
        params["uid"] = asf_uid
    return f"https://{host}/tokens/client?{urllib.parse.urlencode(params)}"


def attempt_new() -> Attempt:
    verifier = secrets.token_urlsafe(64)
    return Attempt(state=secrets.token_urlsafe(32), verifier=verifier, challenge=challenge(verifier))


def challenge(verifier: str) -> str:
    """The PKCE S256 challenge of a verifier, as in RFC 7636: BASE64URL(SHA256(verifier)) without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def code_wait(listener: Listener, timeout: float) -> str:
    """Serve requests until the browser brings the code for this sign in, and return it."""
    deadline = time.monotonic() + timeout
    while listener.code is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            show.error_and_exit("Timed out waiting for the sign in to be approved in the browser.")
        # One request at a time, so that a request that is not the right one does not end the wait
        # This is how long to wait for a connection. REQUEST_TIMEOUT limits each one that is made
        listener.timeout = min(remaining, 1.0)
        listener.handle_request()
    return listener.code
