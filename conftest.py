"""Shared pytest fixtures for the plato-demo Python modules.

The demo scripts talk to a chat-completion HTTP API.  The fixtures here give
the tests a deterministic, network-free transport that records the outgoing
requests and replays canned responses.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeResponse:
    """Minimal stand-in for the object returned by ``urllib.request.urlopen``."""

    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class FakeTransport:
    """Records outgoing requests and replays canned chat-completion payloads.

    The last reply is repeated once the reply list is exhausted, so a test can
    ask for exactly as many replies as it needs.
    """

    def __init__(self, replies=None, usage=None, include_usage=True, raw_payload=None):
        self.replies = list(replies) if replies is not None else []
        self.usage = usage if usage is not None else {"total_tokens": 10}
        self.include_usage = include_usage
        self.raw_payload = raw_payload
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.raw_payload is not None:
            return FakeResponse(self.raw_payload)
        index = min(len(self.requests) - 1, len(self.replies) - 1) if self.replies else 0
        content = self.replies[index] if self.replies else f"reply-{len(self.requests)}"
        payload = {"choices": [{"message": {"role": "assistant", "content": content}}]}
        if self.include_usage:
            payload["usage"] = self.usage
        return FakeResponse(payload)

    def payloads(self):
        """Decoded JSON bodies of every recorded request, in order."""
        return [json.loads(request.data.decode()) for request in self.requests]

    def user_messages(self):
        """The user-role message content of every recorded request."""
        return [payload["messages"][1]["content"] for payload in self.payloads()]

    def system_messages(self):
        """The system-role message content of every recorded request."""
        return [payload["messages"][0]["content"] for payload in self.payloads()]


@pytest.fixture
def transport():
    """A :class:`FakeTransport` with the default canned replies."""
    return FakeTransport()


@pytest.fixture
def make_transport():
    """Factory fixture returning the :class:`FakeTransport` class."""
    return FakeTransport