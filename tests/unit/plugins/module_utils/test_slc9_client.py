from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
from unittest.mock import patch, MagicMock
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client


def make_client():
    return SLC9Client(host="192.0.2.1", token="test-token-123", verify_ssl=False)


def test_build_url():
    client = make_client()
    assert client._url("/system/version") == "https://192.0.2.1/api/v2/system/version"


def test_get_system_version_returns_dict():
    client = make_client()
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "model": "SLC9032",
        "current_firmware_version": "9.7.0.0R8",
        "sw_python_version": "3.13.2",
    }
    mock_response.raise_for_status = MagicMock()
    with patch.object(client.session, "get", return_value=mock_response) as mock_get:
        result = client.get_system_version()
        mock_get.assert_called_once_with("https://192.0.2.1/api/v2/system/version")
        assert result["model"] == "SLC9032"


def test_get_system_status_returns_dict():
    client = make_client()
    mock_response = MagicMock()
    mock_response.json.return_value = {"uptime": 34060479, "temperature": 58}
    mock_response.raise_for_status = MagicMock()
    with patch.object(client.session, "get", return_value=mock_response):
        result = client.get_system_status()
        assert result["uptime"] == 34060479


def test_get_raises_ansible_lantronix_error_on_http_error():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    import requests as req
    client = make_client()
    err_resp = MagicMock()
    err_resp.status_code = 404
    err_resp.json.return_value = {"message": "not found"}
    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = req.HTTPError(response=err_resp)
    with patch.object(client.session, "get", return_value=mock_response):
        with pytest.raises(AnsibleLantronixError, match="not found"):
            client.get_system_version()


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
    get_response = MagicMock()
    get_response.json.return_value = {"commands": commands}
    get_response.raise_for_status = MagicMock()
    with patch("time.sleep"), \
         patch.object(client, "_post_one_record", side_effect=ConnectionResetError()), \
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
    get_response = MagicMock()
    get_response.json.return_value = {"commands": ["set hostname slc9k-dc1"]}
    get_response.raise_for_status = MagicMock()
    with patch("time.sleep"), \
         patch.object(client, "_post_one_record", side_effect=TimeoutError()), \
         patch.object(client.session, "get", return_value=get_response):
        with pytest.raises(AnsibleLantronixError, match="set ntp srcipaddr eth1"):
            client.post_config_batch(commands)


def _http_error(status, message):
    import requests as req
    err_resp = MagicMock()
    err_resp.status_code = status
    err_resp.json.return_value = {"message": message}
    return req.HTTPError(response=err_resp)


def test_404_raises_not_found_subclass():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixNotFoundError
    client = make_client()
    resp = MagicMock()
    resp.raise_for_status.side_effect = _http_error(404, "not found")
    with patch.object(client.session, "get", return_value=resp):
        with pytest.raises(AnsibleLantronixNotFoundError):
            client.get_system_version()


def test_firmware_status_reads_version_endpoint():
    client = make_client()
    ok = MagicMock()
    ok.json.return_value = {"current_firmware_version": "9.7.0.2R1"}
    with patch.object(client.session, "get", return_value=ok) as mock_get:
        assert client.get_firmware_status()["current_firmware_version"] == "9.7.0.2R1"
        mock_get.assert_called_once_with("https://192.0.2.1/api/v2/firmware/version")


def test_firmware_status_falls_back_on_404():
    client = make_client()
    missing = MagicMock()
    missing.raise_for_status.side_effect = _http_error(404, "not found")
    ok = MagicMock()
    ok.json.return_value = {"current_firmware_version": "9.7.0.0R10"}
    with patch.object(client.session, "get", side_effect=[missing, ok]) as mock_get:
        assert client.get_firmware_status()["current_firmware_version"] == "9.7.0.0R10"
        assert mock_get.call_args_list[1][0][0] == "https://192.0.2.1/api/v2/firmware/status"


def test_firmware_status_other_errors_do_not_fall_back():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    denied = MagicMock()
    denied.raise_for_status.side_effect = _http_error(403, "forbidden")
    with patch.object(client.session, "get", return_value=denied) as mock_get:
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
    with patch.object(client, "_post_one_record", return_value=(200, text)):
        with pytest.raises(AnsibleLantronixError, match="Unsupported command: show px status"):
            client.post_config_batch(["show px status"])


def test_batch_http_404_raises_not_found():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixNotFoundError
    client = make_client()
    with patch.object(client, "_post_one_record", return_value=(404, '{"message": ["API endpoint is invalid"]}')):
        with pytest.raises(AnsibleLantronixNotFoundError):
            client.post_config_batch(["set hostname a"])


def test_batch_non_json_reply_raises():
    from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
    client = make_client()
    with patch.object(client, "_post_one_record", return_value=(502, "<html>bad gateway</html>")):
        with pytest.raises(AnsibleLantronixError, match="Invalid JSON"):
            client.post_config_batch(["set hostname a"])


def _batch_reply(message):
    import json as _json
    client = SLC9Client(host="192.0.2.1", token="t")
    body = _json.dumps({"status": 200, "code": "SUCCESS", "message": message})
    with patch.object(client, "_post_one_record", return_value=(200, body)):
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
    resp = MagicMock()
    resp.json.side_effect = ValueError("bad json")
    resp.text = UNQUOTED
    with patch.object(client.session, "get", return_value=resp):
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
