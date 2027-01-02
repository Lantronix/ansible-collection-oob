from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch

import pytest
import requests

from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient, cli_command_problem
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import FakeAPI

answer = FakeAPI.response


def make_client(**kwargs):
    return PercepxionClient(host="percepxion.example.com", token="test-token", csrf_token="test-csrf", **kwargs)


def test_auth_headers_set():
    headers = make_client().session.headers
    assert headers["x-mystq-token"] == "test-token" and headers["x-csrf-token"] == "test-csrf"


def test_every_request_has_a_timeout_and_follows_no_redirect():
    client = make_client(project_tag="PT-1")
    with patch.object(client.session, "request", return_value=answer(200, {})) as request:
        client.search_devices()
        client.create_content("n", "config", "data")
        client.download_device_log("d")
        client.set_users_enabled(["u"], False)
    for call in request.call_args_list:
        assert call[1]["timeout"] and call[1]["allow_redirects"] is False
        assert "project_tag" not in str(call)


def test_an_upload_sets_its_own_content_type():
    client = make_client(tenant_id="org-1")
    sent = []

    def send(request, **kwargs):
        sent.append(request)
        return answer(200, {"id": "c-1"})

    with patch.object(client.session, "send", side_effect=send):
        assert client.create_content("n", "config", "line")["id"] == "c-1"
    assert sent[0].headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert sent[0].headers["x-mystq-token"] == "test-token"
    assert b'name="tenant_id"' in sent[0].body


@pytest.mark.parametrize("problem", [requests.ConnectionError("refused"), requests.ReadTimeout("slow"), requests.TooManyRedirects("x")])
def test_connection_problems_become_errors_of_the_collection(problem):
    client = make_client()
    with patch.object(client.session, "request", side_effect=problem):
        for call in (client.search_devices, lambda: client.create_content("n", "config", "x"), lambda: client.download_device_log("d")):
            with pytest.raises(AnsibleLantronixError):
                call()


def test_error_text():
    client = make_client()
    for body, text in (({"error": "forbidden"}, "forbidden"), ({"message": ["a", "b"]}, "a; b"),
                       ({"code": "VALIDATION_ERROR", "fields": [{"field": "id", "error": "id is bad"}]}, "id is bad"),
                       ({"code": "SOME_CODE"}, "SOME_CODE")):
        with patch.object(client.session, "request", return_value=answer(400, body)):
            with pytest.raises(AnsibleLantronixError, match=text):
                client.search_devices()


def test_cli_command_problem():
    assert cli_command_problem('set groups edit ops custommenu "a"') is None
    for bad in ("show version'; id; '", "show a\nset b", "show\ta"):
        assert cli_command_problem(bad)
    with pytest.raises(AnsibleLantronixError, match="single quote"):
        make_client().create_cli_job(["d"], "a'b", "n")
