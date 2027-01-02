from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import ConnectionDropped
from ansible_collections.lantronix.oob.plugins.modules import slc_config, slc_device_ports, slc_managed_devices, slc_network, slc_users
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.slc_api import run, writes_of

BATCH = "POST /config/batch"
EXPORT = "GET /config/commands"
STATIC = {"interface": "eth1", "dhcp": False, "ipv4_address": "192.0.2.20", "netmask": "255.255.255.0"}


def batch(*messages):
    return {"status": 200, "code": "SUCCESS", "message": list(messages)}


def test_a_refusal_with_any_wording_fails_the_batch():
    r = run(slc_config, {"action": "batch", "commands": ["set services syslogserver1 192.0.2.9", "set ntp state enable"]},
            {BATCH: batch("Remote syslog is not supported in FIPS mode.", "NTP settings successfully updated.")})
    assert r["failed"] and "FIPS" in r["msg"]
    assert [f["command"] for f in r["failed_commands"]] == ["set services syslogserver1 192.0.2.9"]


def test_an_error_inside_an_http_200_answer_is_not_an_empty_backup():
    r = run(slc_config, {"action": "get"}, {EXPORT: {"status": 400, "code": "ERROR", "message": ["No rights"]}})
    assert r["failed"] and r["msg"] == "No rights"


def test_an_ended_session_is_renewed_once():
    expired = (401, {"status": 401, "message": ["expired authentication tokens"]})
    r = run(slc_config, {"action": "get"}, {EXPORT: [expired, {"commands": ["set ntp state enable"]}]})
    assert r["commands"] == ["set ntp state enable"]
    r = run(slc_users, {"new_password": "x"}, {"GET /users/sysadmin": {"username": "sysadmin"}, "PATCH /users/sysadmin": [expired, batch()]})
    assert r["changed"] is True and len(writes_of(r)) == 2
    assert run(slc_config, {"action": "get"}, {EXPORT: expired})["failed"]


def test_network_change_that_moves_the_address_warns():
    answers = {EXPORT: [{"commands": ["set network port 1 state dhcp"]}, (500, {"message": ["gone"]})], BATCH: ConnectionDropped("gone")}
    r = run(slc_network, STATIC, answers)
    assert r["changed"] is True and not r["failed"] and "new address" in r.warnings[0]


def test_network_refusal_fails():
    r = run(slc_network, STATIC, {EXPORT: {"commands": ["set network port 1 state dhcp"]},
                                  BATCH: batch("Bonding is enabled for Eth1.")})
    assert r["failed"] and "Bonding" in r["msg"]


def test_network_takes_only_addresses():
    for key in ("ipv4_address", "netmask"):
        r = run(slc_network, dict(STATIC, **{key: "192.0.2.1\nset localusers add x"}), {})
        assert r["failed"] and key in r["msg"] and not r.calls


def test_the_port_the_firmware_leaves_out_is_read_on_its_own():
    answers = {"GET /managed_devices": {"total_devices": 1, "devices": [{"port_id": 1, "name": "a"}]},
               "GET /ports": {"ports": [{"id": 1}, {"id": 16}]},
               "GET /managed_devices/16/status": {"devices": [{"port_id": 16, "name": "b"}]}}
    assert [d["name"] for d in run(slc_managed_devices, {}, answers)["managed_devices"]] == ["a", "b"]
    answers["GET /managed_devices/16/status"] = (404, {"status": 404, "code": "NOT_FOUND", "message": ["no device"]})
    assert [d["name"] for d in run(slc_managed_devices, {}, answers)["managed_devices"]] == ["a"]


def test_held_only_ignores_ports_with_discovery_off_when_all_others_are_unknown():
    ports = [{"id": 1, "discovery_state": "User Driven"}, {"id": 2, "discovery_state": "Unknown"}]
    assert run(slc_device_ports, {"held_only": True}, {"GET /ports": {"ports": ports}})["failed"]
    r = run(slc_device_ports, {"held_only": True}, {"GET /ports": {"ports": ports[:1]}})
    assert r["ports"] == [] and not r["failed"]
