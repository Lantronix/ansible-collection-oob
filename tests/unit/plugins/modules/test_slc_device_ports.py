from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch, MagicMock

import pytest
from ansible_collections.lantronix.oob.plugins.modules import slc_device_ports

MOCK_PORTS = {
    "ports": [
        {"id": 1, "name": "Port-01", "type": "rj45", "status": "Idle", "discovery_state": "Managed"},
        {"id": 2, "name": "Port-02", "type": "rj45", "status": "Idle", "discovery_state": "Quarantine"},
        {"id": 12, "name": "Port-12", "type": "rj45", "status": "Idle", "discovery_state": "Error"},
    ]
}

MOCK_CONNECTIONS = {
    "list": [
        {"id": 2, "description": "Console Port to Command Line", "status": "connected (waiting)"},
    ]
}


def run_module(params, check_mode=False, ports=None):
    params = dict({"held_only": False}, **params)
    with patch("ansible_collections.lantronix.oob.plugins.modules.slc_device_ports.AnsibleModule") as mock_mod:
        with patch("ansible_collections.lantronix.oob.plugins.modules.slc_device_ports.Connection") as mock_conn_cls:
            with patch("ansible_collections.lantronix.oob.plugins.modules.slc_device_ports.SLC9Client") as mock_cls:
                instance = MagicMock()
                instance.get_ports.return_value = ports or MOCK_PORTS
                instance.get_connections.return_value = MOCK_CONNECTIONS
                mock_cls.return_value = instance

                mock_conn = MagicMock()
                mock_conn.get_token.return_value = "test-token"
                mock_conn.get_verify.return_value = False
                _conn_opts = {"host": "192.0.2.1", "validate_certs": False}
                mock_conn.get_option.side_effect = _conn_opts.get
                mock_conn_cls.return_value = mock_conn

                m = MagicMock()
                m.params = params
                m.check_mode = check_mode
                m._socket_path = "/tmp/fake-socket"
                mock_mod.return_value = m

                slc_device_ports.main()
                return m, instance, mock_cls


def test_returns_all_ports_when_no_filter():
    m, client, mock_cls = run_module({"port_id": None, "gather_connections": False})
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is False
    assert len(kwargs["ports"]) == 3
    client.get_ports.assert_called_once()


@pytest.mark.parametrize("port_id, expected", [("1", 1), ("port1", 1), ("Port-01", 1), ("12", 12)])
def test_filters_to_single_port(port_id, expected):
    m, client, mock_cls = run_module({"port_id": port_id, "gather_connections": False})
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is False
    assert [p["id"] for p in kwargs["ports"]] == [expected]


def test_held_only_keeps_ports_that_wait_for_a_review():
    m, client, mock_cls = run_module({"port_id": None, "gather_connections": False, "held_only": True})
    assert [p["id"] for p in m.exit_json.call_args[1]["ports"]] == [2, 12]


def test_held_only_names_the_firmware_it_needs():
    old = {"ports": [{"id": 1, "status": "Idle"}]}
    m, client, mock_cls = run_module(
        {"port_id": None, "gather_connections": False, "held_only": True}, ports=old)
    assert "9.8.0.0 or later" in m.fail_json.call_args[1]["msg"]
    m.exit_json.assert_not_called()


def _states(*states):
    return {"ports": [{"id": i, "discovery_state": s} for i, s in enumerate(states, 1)]}


def test_held_only_fails_when_every_state_stays_unknown():
    with patch("ansible_collections.lantronix.oob.plugins.modules.slc_device_ports.time.sleep") as sleep:
        m, client, mock_cls = run_module(
            {"port_id": None, "gather_connections": False, "held_only": True}, ports=_states("Unknown", "Unknown"))
    assert client.get_ports.call_count == 4
    assert sleep.call_count == 3
    assert "Try again" in m.fail_json.call_args[1]["msg"]
    m.exit_json.assert_not_called()


def test_held_only_warns_about_a_port_with_an_unknown_state():
    m, client, mock_cls = run_module(
        {"port_id": None, "gather_connections": False, "held_only": True}, ports=_states("Quarantine", "Unknown"))
    assert [p["id"] for p in m.exit_json.call_args[1]["ports"]] == [1]
    assert "2" in m.warn.call_args[0][0]


def test_unknown_states_are_returned_as_they_are_without_held_only():
    m, client, mock_cls = run_module({"port_id": None, "gather_connections": False}, ports=_states("Unknown"))
    assert client.get_ports.call_count == 1
    assert len(m.exit_json.call_args[1]["ports"]) == 1


def test_includes_connections_when_requested():
    m, client, mock_cls = run_module({"port_id": None, "gather_connections": True})
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is False
    assert "connections" in kwargs
    assert len(kwargs["connections"]) == 1
    client.get_connections.assert_called_once()


def test_no_connections_by_default():
    m, client, mock_cls = run_module({"port_id": None, "gather_connections": False})
    kwargs = m.exit_json.call_args[1]
    assert "connections" not in kwargs
    client.get_connections.assert_not_called()


def test_slc_device_ports_passes_validate_certs_to_client():
    m, _instance, mock_cls = run_module({"port_id": None, "gather_connections": False})
    call_kwargs = mock_cls.call_args[1]
    assert "verify_ssl" in call_kwargs
    assert call_kwargs["verify_ssl"] is False
