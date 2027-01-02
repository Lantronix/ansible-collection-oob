from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch, MagicMock
from ansible_collections.lantronix.oob.plugins.modules import slc_network
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError

MOCK_EXPORT = {
    "commands": "\n".join([
        "set hostname slc-example",
        "set network port 1 state static ipaddr 192.168.1.100 mask 255.255.255.0",
        "set network port 2 state dhcp",
        "set network port 3 state bootp",
        "set network port 4 state disable",
    ])
}

MOCK_INTERFACES = {
    "eth1_ipv4": "192.168.1.100",
    "eth1_mask": "255.255.255.0",
    "eth2_ipv4": "198.51.100.7",
    "eth2_mask": "255.255.255.0",
}


def run_module(params, check_mode=False, export=None, interfaces=None, batch_error=None):
    with patch("ansible_collections.lantronix.oob.plugins.modules.slc_network.AnsibleModule") as mock_mod:
        with patch("ansible_collections.lantronix.oob.plugins.modules.slc_network.Connection") as mock_conn_cls:
            with patch("ansible_collections.lantronix.oob.plugins.modules.slc_network.SLC9Client") as mock_cls:
                instance = MagicMock()
                instance.get_config_commands.return_value = export if export is not None else MOCK_EXPORT
                instance.get_network_interfaces.return_value = interfaces if interfaces is not None else MOCK_INTERFACES
                if batch_error:
                    instance.post_config_batch.side_effect = AnsibleLantronixError(batch_error)
                else:
                    instance.post_config_batch.return_value = {"status": 200, "code": "SUCCESS", "message": [""]}
                mock_cls.return_value = instance

                mock_conn = MagicMock()
                mock_conn.get_token.return_value = "test-token"
                mock_conn.get_verify.return_value = False
                _conn_opts = {"host": "192.0.2.1", "validate_certs": False}
                mock_conn.get_option.side_effect = _conn_opts.get
                mock_conn_cls.return_value = mock_conn

                m = MagicMock()
                m.params = dict({"ipv4_address": None, "netmask": None, "dhcp": True, "state": "present"}, **params)
                m.check_mode = check_mode
                m._socket_path = "/tmp/fake-socket"
                m.fail_json.side_effect = SystemExit
                mock_mod.return_value = m

                try:
                    slc_network.main()
                except SystemExit:
                    pass
                return m, instance, mock_cls


def test_no_change_when_static_config_matches():
    m, client, mock_cls = run_module({
        "interface": "eth1", "ipv4_address": "192.168.1.100", "netmask": "255.255.255.0", "dhcp": False,
    })
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is False
    assert kwargs["commands"] == []
    assert kwargs["previous"]["source"] == "static"
    client.post_config_batch.assert_not_called()


def test_changed_when_ip_differs_sends_static_line():
    m, client, mock_cls = run_module({
        "interface": "eth1", "ipv4_address": "192.0.2.50", "netmask": "255.255.255.0", "dhcp": False,
    })
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is True
    expected = ["set network port 1 state static ipaddr 192.0.2.50 mask 255.255.255.0"]
    client.post_config_batch.assert_called_once_with(expected)
    assert kwargs["commands"] == expected


def test_dhcp_interface_to_static_switches_mode_in_one_line():
    m, client, mock_cls = run_module({
        "interface": "eth2", "ipv4_address": "192.0.2.60", "netmask": "255.255.255.0", "dhcp": False,
    })
    client.post_config_batch.assert_called_once_with(
        ["set network port 2 state static ipaddr 192.0.2.60 mask 255.255.255.0"])
    client.set_network_interfaces.assert_not_called()


def test_static_to_dhcp():
    m, client, mock_cls = run_module({"interface": "eth1", "dhcp": True})
    assert m.exit_json.call_args[1]["changed"] is True
    client.post_config_batch.assert_called_once_with(["set network port 1 state dhcp"])


def test_no_change_when_already_dhcp_even_with_live_address():
    # The interfaces endpoint reports eth2's DHCP lease; mode comes from the config export.
    m, client, mock_cls = run_module({"interface": "eth2", "dhcp": True})
    assert m.exit_json.call_args[1]["changed"] is False
    client.post_config_batch.assert_not_called()


def test_bootp_and_disabled_count_as_different():
    for iface in ("eth3", "eth4"):
        m, client, mock_cls = run_module({"interface": iface, "dhcp": True})
        assert m.exit_json.call_args[1]["changed"] is True


def test_check_mode_reports_commands_without_sending():
    m, client, mock_cls = run_module({"interface": "eth1", "dhcp": True}, check_mode=True)
    kwargs = m.exit_json.call_args[1]
    assert kwargs["changed"] is True
    assert kwargs["commands"] == ["set network port 1 state dhcp"]
    client.post_config_batch.assert_not_called()


def test_batch_error_fails_with_commands():
    m, client, mock_cls = run_module({"interface": "eth1", "dhcp": True}, batch_error="rejected")
    kwargs = m.fail_json.call_args[1]
    assert kwargs["msg"] == "rejected"
    assert kwargs["commands"] == ["set network port 1 state dhcp"]


def test_invalid_interface_name_fails():
    m, client, mock_cls = run_module({"interface": "eth9", "dhcp": True})
    assert "eth1 to eth4" in m.fail_json.call_args_list[0][1]["msg"]


def test_missing_mode_line_falls_back_and_warns():
    m, client, mock_cls = run_module({"interface": "eth1", "dhcp": True}, export={"commands": "set hostname x"})
    m.warn.assert_called_once()
    assert m.exit_json.call_args[1]["changed"] is True


def test_interface_absent_everywhere_fails():
    m, client, mock_cls = run_module(
        {"interface": "eth3", "dhcp": True}, export={"commands": ""}, interfaces={"eth1_ipv4": ""})
    assert "not found" in m.fail_json.call_args_list[0][1]["msg"]
