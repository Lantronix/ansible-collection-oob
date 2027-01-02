from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch, MagicMock
from ansible_collections.lantronix.oob.plugins.modules import percepxion_telemetry

_STATUS = "telemetry/cm/status_record/status/"
MOCK_STATS = {
    _STATUS + "resource_cpu": "12", _STATUS + "resource_memory": "64", _STATUS + "internal_temp": "55",
    _STATUS + "uptime": "900", "telemetry/port:3/status_record/dp_info/status": "Managed",
    "telemetry/port:3/status_record/dp_info/uptime": "1",
}
MOCK_HISTORY = {"history": [{"timestamp": "2026-04-01T00:00:00Z", "value": 55}]}


def run_module(params, stats=None):
    with patch("ansible_collections.lantronix.oob.plugins.modules.percepxion_telemetry.AnsibleModule") as mock_mod:
        with patch("ansible_collections.lantronix.oob.plugins.modules.percepxion_telemetry.Connection") as mock_conn_cls:
            with patch("ansible_collections.lantronix.oob.plugins.modules.percepxion_telemetry.PercepxionClient") as mock_cls:
                instance = MagicMock()
                instance.get_telemetry_stats.return_value = MOCK_STATS if stats is None else stats
                instance.get_telemetry_history.return_value = MOCK_HISTORY
                mock_cls.return_value = instance

                mock_conn = MagicMock()
                mock_conn.get_token.return_value = "test-token"
                mock_conn.get_verify.return_value = False
                mock_conn.get_csrf_token.return_value = "test-csrf"
                _conn_opts = {"host": "api.consoleflow.com", "validate_certs": False}
                mock_conn.get_option.side_effect = _conn_opts.get
                mock_conn_cls.return_value = mock_conn

                m = MagicMock()
                m.params = params
                m.check_mode = False
                m._socket_path = "/tmp/fake-socket"
                mock_mod.return_value = m

                percepxion_telemetry.main()
                return m, instance, mock_cls


def test_returns_stats_for_device():
    m, client, mock_cls = run_module({
        "device_id": "dev-001",
        "metrics": ["cpu", "memory", "temperature"],
        "start_time": None,
        "end_time": None,
    })
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is False
    assert kwargs["stats"] == {"cpu": "12", "memory": "64", "temperature": "55"}
    client.get_telemetry_stats.assert_called_once_with("dev-001")
    m.warn.assert_not_called()


def _current(metrics, stats=None):
    return run_module({"device_id": "dev-001", "metrics": metrics, "start_time": None, "end_time": None}, stats)[0]


def test_item_names_and_port_items():
    m = _current(["uptime", "port:3/status", _STATUS + "uptime", "nothing"])
    assert m.exit_json.call_args[1]["stats"] == {
        "uptime": "900", "port:3/status": "Managed", _STATUS + "uptime": "900"}
    assert "nothing" in m.warn.call_args[0][0]


def test_warns_when_no_telemetry_is_turned_on():
    m = _current(["cpu"], stats={})
    assert m.exit_json.call_args[1]["stats"] == {}
    assert "turned on" in m.warn.call_args[0][0]


def test_history_for_an_unknown_item_fails():
    m, client, mock_cls = run_module({
        "device_id": "dev-001", "metrics": ["nothing"], "start_time": "a", "end_time": "b"})
    assert "nothing" in m.fail_json.call_args[1]["msg"]
    client.get_telemetry_history.assert_not_called()


def test_returns_history_when_time_range_given():
    m, client, mock_cls = run_module({
        "device_id": "dev-001",
        "metrics": ["temperature"],
        "start_time": "2026-04-01T00:00:00Z",
        "end_time": "2026-04-02T00:00:00Z",
    })
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is False
    assert "history" in kwargs
    client.get_telemetry_history.assert_called_once_with(
        "dev-001", _STATUS + "internal_temp", "2026-04-01T00:00:00Z", "2026-04-02T00:00:00Z"
    )


def test_percepxion_telemetry_passes_validate_certs_to_client():
    m, _instance, mock_cls = run_module({"device_id": "dev-001", "metrics": ["cpu"], "start_time": None, "end_time": None})
    call_kwargs = mock_cls.call_args[1]
    assert "verify_ssl" in call_kwargs
    assert call_kwargs["verify_ssl"] is False
