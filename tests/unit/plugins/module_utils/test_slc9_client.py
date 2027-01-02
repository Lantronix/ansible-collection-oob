from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
from unittest.mock import patch
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import ConnectionDropped, SLC9Client, check_status
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import FakeAPI

answer = FakeAPI.response


def make_client():
    return SLC9Client(host="192.0.2.1", token="test-token-123", verify_ssl=False)


def test_build_url():
    client = make_client()
    assert client._url("/system/version") == "https://192.0.2.1/api/v2/system/version"


def test_get_asks_the_right_path():
    client = make_client()
    with patch.object(client.session, "get", return_value=answer(200, {"model": "SLC9032"})) as mock_get:
        assert client.get_system_version()["model"] == "SLC9032"
    assert mock_get.call_args[0][0] == "https://192.0.2.1/api/v2/system/version"


def test_get_raises_with_the_message_of_the_device():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError, AnsibleLantronixServerError
    client = make_client()
    with patch.object(client.session, "get", return_value=answer(403, {"message": ["no rights"]})):
        with pytest.raises(AnsibleLantronixError, match="no rights"):
            client.get_system_version()
    with patch.object(client.session, "get", return_value=answer(200, {"status": 500, "message": ["script failed"]})):
        with pytest.raises(AnsibleLantronixServerError, match="script failed"):
            client.get_system_version()


def test_a_connection_problem_is_an_error_of_the_collection():
    import requests as req
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    with patch.object(client.session, "get", side_effect=req.ConnectTimeout("timed out")):
        with pytest.raises(AnsibleLantronixError, match="timed out"):
            client.get_system_version()
    with patch("ansible_collections.lantronix.oob.plugins.module_utils.slc9_client.socket.create_connection", side_effect=OSError("no route")):
        with pytest.raises(AnsibleLantronixError, match="can't connect") as err:
            client.reboot()
    assert not isinstance(err.value, ConnectionDropped)


def test_api_error_message_with_none_response():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import api_error_message
    import requests as req
    exc = req.HTTPError("connection failed")
    exc.response = None
    result = api_error_message(exc)
    assert "connection failed" in result


def test_post_config_batch_connection_drop_verifies_success():
    """R21 drops the connection after applying commands that trigger a service
    restart. If the submitted commands show up in the running config afterward,
    treat it as success rather than raising."""
    client = make_client()
    commands = ["set ntp state enable sync poll poll local localserver1 pool.ntp.org"]
    get_response = answer(200, {"commands": commands})
    with patch("time.sleep"), \
         patch.object(client, "_send_one_record", side_effect=ConnectionDropped("reset")), \
         patch.object(client.session, "get", return_value=get_response):
        result = client.post_config_batch(commands)
        assert result["status"] == 200
        assert result["code"] == "SUCCESS"


def test_post_config_batch_connection_drop_raises_when_not_confirmed():
    """If the connection drops and the submitted commands are NOT present in
    the running config afterward, this is a genuine failure -- raise rather
    than silently returning as if it succeeded."""
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    commands = ["set ntp srcipaddr eth1"]
    get_response = answer(200, {"commands": ["set hostname slc9k-dc1"]})
    with patch("time.sleep"), \
         patch.object(client, "_send_one_record", side_effect=ConnectionDropped("timeout")), \
         patch.object(client.session, "get", return_value=get_response):
        with pytest.raises(AnsibleLantronixError, match="set ntp srcipaddr eth1"):
            client.post_config_batch(commands)


def test_404_raises_not_found_subclass():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixNotFoundError
    client = make_client()
    with patch.object(client.session, "get", return_value=answer(404, {"message": ["not found"]})):
        with pytest.raises(AnsibleLantronixNotFoundError):
            client.get_system_version()


@pytest.mark.parametrize("body", [{"status": 403, "error": "denied"}, {"status": "500"}, {"status": 404, "detail": "x"}])
def test_an_error_status_in_the_body_is_an_error_whatever_else_it_holds(body):
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    with pytest.raises(AnsibleLantronixError):
        check_status(200, body, "/x")


@pytest.mark.parametrize("body", [{}, None, [], {"status": "completed"}, {"status": 200}, {"status": True}, {"status": None}])
def test_other_bodies_are_not_errors(body):
    check_status(200, body, "/x")


def test_firmware_status_falls_back_on_404_only():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    found = answer(200, {"current_firmware_version": "9.7.0.2R1"})
    with patch.object(client.session, "get", side_effect=[answer(404, {}), found]) as mock_get:
        assert client.get_firmware_status()["current_firmware_version"] == "9.7.0.2R1"
    assert [c[0][0].rsplit("/", 1)[-1] for c in mock_get.call_args_list] == ["version", "status"]
    with patch.object(client.session, "get", return_value=answer(403, {"message": ["forbidden"]})) as mock_get:
        with pytest.raises(AnsibleLantronixError, match="forbidden"):
            client.get_firmware_status()
    assert mock_get.call_count == 1


def test_batch_unsupported_lines():
    from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import batch_unsupported_lines
    lines = ["set hostname a", "SET ntp x", "show px status", "admin banner login x", "admin reboot",
             "connect global y", "", "   "]
    assert batch_unsupported_lines(lines) == ["show px status", "admin reboot"]


def test_parse_network_port_states():
    from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import parse_network_port_states
    lines = [
        "set network port 1 state static ipaddr 192.0.2.5 mask 255.255.255.0",
        "set network port 2 state dhcp",
        "set network port 3 state disable",
        "set network port x state dhcp",
        "set network port 4 mtu 1500",
    ]
    ports = parse_network_port_states(lines)
    assert ports[1] == {"source": "static", "ipv4_address": "192.0.2.5", "netmask": "255.255.255.0"}
    assert ports[2]["source"] == "dhcp" and ports[2]["ipv4_address"] == ""
    assert ports[3]["source"] == "disable"
    assert 4 not in ports


def test_batch_sends_headers_and_body_in_one_write():
    client = make_client()
    reply = (b"HTTP/1.0 200 OK\nContent-Type: application/json\n\n"
             b'{"status": 200, "code": "SUCCESS", "message": ["", ""]}')
    mod = "ansible_collections.lantronix.oob.plugins.module_utils.slc9_client"
    with patch(mod + ".socket.create_connection") as create, patch(mod + ".ssl.create_default_context") as mkctx:
        tls = mkctx.return_value.wrap_socket.return_value
        tls.recv.side_effect = [reply, b""]
        result = client.post_config_batch(["set hostname a", "set ntp state enable"])
    assert result["code"] == "SUCCESS"
    assert create.call_args[0][0] == ("192.0.2.1", 443)
    assert tls.sendall.call_count == 1
    sent = tls.sendall.call_args[0][0]
    assert sent.startswith(b"POST /api/v2/config/batch HTTP/1.1\r\n")
    assert b"X-auth-token: test-token-123\r\n" in sent
    assert sent.endswith(b'{"commands":"set hostname a\\nset ntp state enable"}')
    assert mkctx.return_value.verify_mode == 0  # verify_ssl=False


def test_batch_reply_with_crlf_headers_parses():
    client = make_client()
    reply = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"status": 200, "code": "SUCCESS", "message": []}'
    mod = "ansible_collections.lantronix.oob.plugins.module_utils.slc9_client"
    with patch(mod + ".socket.create_connection"), patch(mod + ".ssl.create_default_context") as mkctx:
        mkctx.return_value.wrap_socket.return_value.recv.side_effect = [reply[:20], reply[20:], b""]
        assert client.post_config_batch(["set hostname a"])["code"] == "SUCCESS"


def test_batch_body_status_error_raises_with_device_message():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    text = '{"status": 400, "code": "INVALID_COMMAND", "message": ["Unsupported command: show px status"]}'
    with patch.object(client, "_send_one_record", return_value=(200, text)):
        with pytest.raises(AnsibleLantronixError, match="Unsupported command: show px status"):
            client.post_config_batch(["show px status"])


def test_batch_http_404_raises_not_found():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixNotFoundError
    client = make_client()
    with patch.object(client, "_send_one_record", return_value=(404, '{"message": ["API endpoint is invalid"]}')):
        with pytest.raises(AnsibleLantronixNotFoundError):
            client.post_config_batch(["set hostname a"])


def test_batch_non_json_reply_raises():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    with patch.object(client, "_send_one_record", return_value=(502, "<html>bad gateway</html>")):
        with pytest.raises(AnsibleLantronixError, match="HTTP 502"):
            client.post_config_batch(["set hostname a"])


def _batch_reply(message):
    import json as _json
    client = SLC9Client(host="192.0.2.1", token="t")
    body = _json.dumps({"status": 200, "code": "SUCCESS", "message": message})
    with patch.object(client, "_send_one_record", return_value=(200, body)):
        return client.post_config_batch(["set ntp server 192.0.2.10", "", "set network host slc-1"])


def test_batch_raises_when_the_device_refuses_a_command():
    from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import BatchCommandError
    with pytest.raises(BatchCommandError) as err:
        _batch_reply(["Unknown parameter: 'server'", ""])
    assert err.value.failures == [
        {"command": "set ntp server 192.0.2.10", "output": "Unknown parameter: 'server'"}]
    assert "set network host" not in str(err.value)
    assert err.value.result["code"] == "SUCCESS"


@pytest.mark.parametrize("message", [
    ["", ""],
    ["NTP settings successfully updated.", "Host settings successfully updated."],
    ["Configuration updated successfully."],   # one confirmation for the whole batch
    "Unknown parameter: 'x'",                  # not a list, nothing to match to a command
])
def test_batch_passes_when_nothing_was_refused(message):
    assert _batch_reply(message)["code"] == "SUCCESS"


UNQUOTED = """{
"status": "completed",
"message": [
Update Start: Thu Dec 31 2026
Copying configuration, please wait,
Firmware Upgrade Successful
]
}
"""


def test_update_status_with_unquoted_log_lines():
    client = SLC9Client(host="192.0.2.1", token="t")
    with patch.object(client.session, "get", return_value=answer(200, UNQUOTED)):
        result = client.get_firmware_update_status()
    assert result["status"] == "completed"
    assert result["message"][-1] == "Firmware Upgrade Successful"
    assert len(result["message"]) == 3


def test_update_status_with_nothing_readable():
    from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import parse_update_status
    assert parse_update_status("") == {"status": "unknown", "message": []}


def test_firmware_number_orders_versions():
    from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import firmware_number as n
    assert n("9.7.0.2R1") < n("9.8.0.0") <= n("9.8.0.0R19")
    assert n("9.8.0.0R2") < n("9.8.0.0R19") < n("9.10.0.0R1")


def test_get_accepts_a_line_break_inside_a_value():
    import requests as req
    client = make_client()
    resp = req.Response()
    resp.status_code = 200
    resp._content = (
        b'{"total_ports": 1, "ports": [{"id": 7, "discovery_state": "Quarantine", '
        b'"discovery_event": "Quarantine Reason: Repeated device authentication failures (3)\n"}]}'
    )
    with patch.object(client.session, "get", return_value=resp):
        result = client._get("/ports")
    assert result["ports"][0]["discovery_state"] == "Quarantine"
    assert result["ports"][0]["discovery_event"].endswith("(3)\n")
