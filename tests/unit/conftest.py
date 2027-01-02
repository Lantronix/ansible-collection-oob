from __future__ import absolute_import, division, print_function
__metaclass__ = type

import socket

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """A unit test that forgets to fake a request fails here instead of reaching a real host."""
    connect = socket.socket.connect

    def refuse(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError("a unit test tried to connect to {0!r}".format(address))
        return connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", refuse)
