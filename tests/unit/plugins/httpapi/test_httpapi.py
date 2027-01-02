from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import MagicMock, patch

import pytest
import requests
from ansible.module_utils.connection import ConnectionError

from ansible_collections.lantronix.oob.plugins.httpapi import percepxion, slc9
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient


def plugin(module, **options):
    connection = MagicMock()
    values = dict({"host": "host.example.com", "validate_certs": True, "ca_path": None, "remote_user": "u", "password": "p"}, **options)

    def get_option(name):
        if name == "ca_path" and values[name] == "missing":
            raise KeyError(name)
        return values[name]

    connection.get_option.side_effect = get_option
    api = module.HttpApi(connection)
    if module is percepxion:
        api.get_api_host = lambda: values["host"]
    return api, connection


def response(status, body):
    resp = requests.Response()
    resp.status_code = status
    resp._content = body
    return resp


@pytest.mark.parametrize("module", [percepxion, slc9])
def test_certificate_settings(module):
    assert plugin(module)[0].get_verify() is True
    assert plugin(module, validate_certs=False, ca_path="/ca.pem")[0].get_verify() is False
    assert plugin(module, ca_path="/ca.pem")[0].get_verify() == "/ca.pem"
    assert plugin(module, ca_path="missing")[0].get_verify() is True


def test_sign_in_and_requests_use_the_same_user_agent():
    api, connection = plugin(percepxion)
    with patch.object(percepxion._requests, "post", return_value=response(200, b'{"token": "t", "csrf_token": "c"}')) as post:
        assert api.renew_token() == ["t", "c"]
    assert post.call_args[1]["headers"]["User-Agent"] == PercepxionClient("h", "t", "c").session.headers["User-Agent"]
    assert post.call_args[1]["allow_redirects"] is False


def test_a_redirected_sign_in_fails():
    api, connection = plugin(percepxion)
    with patch.object(percepxion._requests, "post", return_value=response(307, b"")):
        with pytest.raises(ConnectionError, match="redirects"):
            api.login("u", "p")


def test_slc_sign_in_uses_the_ca_file():
    api, connection = plugin(slc9, ca_path="/ca.pem")
    with patch.object(slc9.ssl, "create_default_context") as context, patch.object(slc9.socket, "create_connection"):
        context.return_value.wrap_socket.return_value.recv.side_effect = [b'HTTP/1.1 200 OK\r\n\r\n{"token": "t"}', b""]
        assert api.renew_token() == "t"
    assert context.call_args[1]["cafile"] == "/ca.pem"
