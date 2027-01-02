from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json

import pytest

from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import ConnectionDropped
from ansible_collections.lantronix.oob.plugins.modules import slc_settings
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.slc_api import run, writes_of

EDIT, SAVE = "POST /config/edit", "POST /config/save"
OK = {"status": 200, "code": "SUCCESS", "message": ["1 out of 1 total groups saved"]}
ON_OFF = {"record_type": "string", "record_possible_values": ["Enable", "Disable"], "record_ui_control": "checkbox_excl"}


def field(name, value, **extra):
    return dict({"name": name, "record_name": name.title(), "record_type": "string", "record_ui_control": "text", "value": value}, **extra)


def device(**changed):
    """What /config/edit answers, in the form SLC firmware sends it: without the outer braces."""
    values = dict({"minutes": "5", "legacy": "Enable", "level": "Info", "secret": "old", "community": "public", "disc3": "Disable",
                   "disc4": "Enable", "syslog": ""}, **changed)
    records = [
        {"name": "servssh", "field": [
            field("servssh_minutes", values["minutes"], record_type="integer", record_range_minimum=0, record_range_maximum=30),
            field("servssh_legacyalgos", values["legacy"], **ON_OFF),
            field("servssh_optmacs", "hmac", record_ui_control="label")]},
        {"name": "servlog", "field": [
            field("servlog_general", values["level"], record_possible_values=["Off", "Info", "Debug"], record_ui_control="dropdown"),
            field("servlog_syslogserver1", values["syslog"], record_length=20)]},
        {"name": "tacacs", "field": [field("tacacs_secret", values["secret"], record_ui_control="password", record_length=10)]},
        {"name": "snmp", "field": [field("snmp_readonly", values["community"])]},
        {"name": "dpgen3", "field": [field("dpgen3_discovery", values["disc3"], **ON_OFF), field("dpgen3_zerocounters", "Disable", **ON_OFF)]},
        {"name": "dpgen4", "field": [field("dpgen4_discovery", values["disc4"], **ON_OFF)]},
    ]
    return '"config_record": ' + json.dumps(records)


def go(params, before=None, after=None, save=None, **kwargs):
    before = before or device()
    return run(slc_settings, params, {EDIT: [before, after or before], SAVE: save or OK}, **kwargs)


def saved(result):
    return [body["config_record"] for dummy, path, body in writes_of(result) if path == "/config/save"]


def test_only_differences_are_saved():
    r = go({"settings": {"servssh": {"minutes": 15, "legacyalgos": True}, "servlog": {"servlog_general": "info"}}}, after=device(minutes="15"))
    assert r["changed"] is True
    assert saved(r) == [[{"name": "servssh", "field": [{"name": "servssh_minutes", "value": "15"}]}]]
    assert r["changes"] == [{"group": "servssh", "field": "minutes", "before": "5", "after": "15"}]


def test_same_settings():
    r = go({"settings": {"servssh": {"minutes": "5"}}, "secrets": {"tacacs": {"secret": "old"}}})
    assert r["changed"] is False and r["changes"] == [] and not saved(r)


def test_yaml_booleans():
    r = go({"settings": {"servssh": {"legacyalgos": False}, "servlog": {"general": False}}}, after=device(legacy="Disable", level="Off"))
    assert [f["value"] for group in saved(r)[0] for f in group["field"]] == ["Off", "Disable"]


def test_ports():
    r = go({"ports": [3, 4], "settings": {"dpgen": {"discovery": True}}}, after=device(disc3="Enable"))
    assert saved(r) == [[{"name": "dpgen3", "field": [{"name": "dpgen3_discovery", "value": "Enable"}]}]]


def test_check_mode():
    r = go({"settings": {"servssh": {"minutes": 15}}}, check_mode=True)
    assert r["changed"] is True and r["changes"][0]["after"] == "15" and not saved(r)


def test_secrets_are_hidden():
    r = go({"secrets": {"tacacs": {"secret": "brand-new"}, "snmp": {"readonly": "private"}}}, after=device(secret="brand-new", community="private"))
    assert r["changed"] is True and len(saved(r)[0]) == 2
    assert "brand-new" not in str(r) and "private" not in str(r) and "old" not in str(r)


@pytest.mark.parametrize("params, text", [
    ({"settings": {"servssh": {"minutes": 31}}}, "from 0 to 30"),
    ({"settings": {"servssh": {"minutes": "soon"}}}, "whole number"),
    ({"settings": {"servssh": {"minutes": True}}}, "true or false"),
    ({"settings": {"servssh": {"minutes": [1]}}}, "one value"),
    ({"settings": {"servssh": {"optmacs": "x"}}}, "only be read"),
    ({"settings": {"servssh": {"nosuch": 1}}}, "no field nosuch"),
    ({"settings": {"servssh": {"minutes": 1, "servssh_minutes": 2}}}, "set twice"),
    ({"settings": {"servssh": "x"}}, "dictionary"),
    ({"settings": {"servlog": {"general": "Loud"}}}, "one of: Off, Info, Debug"),
    ({"settings": {"servlog": {"syslogserver1": "x" * 21}}}, "20 characters"),
    ({"settings": {"tacacs": {"secret": "x"}}}, "Set it in secrets"),
    ({"settings": {"snmp": {"readonly": "x"}}}, "Set it in secrets"),
    ({"secrets": {"servssh": {"minutes": 1}}}, "Set it in settings"),
    ({"settings": {"dpgen": {"discovery": True}}}, "needs ports"),
    ({"settings": {"nosuch": {"x": 1}}}, "no settings group"),
    ({}, "required"),
])
def test_refused_before_anything_is_saved(params, text):
    r = go(params)
    assert r["failed"] and text in r["msg"] and not saved(r)


def test_unknown_group_as_the_slc_reports_it():
    answer = (400, {"status": 400, "message": ["failed to parse json string (invalid name 'nosuch')"]})
    r = run(slc_settings, {"groups": ["nosuch"]}, {EDIT: answer})
    assert r["failed"] and "no settings group named: nosuch" in r["msg"]


def test_one_group_refused():
    refused = (400, {"status": 400, "message": ["Group servlog not saved: bad host"]})
    r = go({"settings": {"servssh": {"minutes": 15}, "servlog": {"syslogserver1": "bad host"}}}, after=device(minutes="15"), save=refused)
    assert r["failed"] and r["changed"] is True
    assert "servlog.syslogserver1" in r["msg"] and "bad host" in r["msg"] and "servssh" not in r["msg"]
    assert [c["group"] for c in r["changes"]] == ["servssh"]


def test_an_accepted_setting_that_did_not_change_is_a_failure():
    r = go({"settings": {"servssh": {"minutes": 15}}})
    assert r["failed"] and r["changed"] is False and "servssh.minutes" in r["msg"]


def test_a_value_the_slc_rewrites_gives_a_warning():
    r = go({"settings": {"servlog": {"syslogserver1": "HOST"}}}, after=device(syslog="host"))
    assert r["changed"] is True and "another form" in r.warnings[0]


def test_an_action_has_no_value_to_read_back():
    assert go({"settings": {"dpgen3": {"zerocounters": True}}})["changed"] is True


def test_dropped_connection_is_checked():
    params = {"settings": {"servssh": {"minutes": 15}}}
    assert go(params, after=device(minutes="15"), save=ConnectionDropped("gone"))["changed"] is True
    assert go(params, save=ConnectionDropped("gone"))["failed"]
    r = run(slc_settings, params, {EDIT: [device(), ConnectionDropped("gone")], SAVE: ConnectionDropped("gone")})
    assert r["failed"] and "can't be read back" in r["msg"]


def test_query_leaves_secrets_out():
    r = run(slc_settings, {"groups": ["servssh", "servlog", "tacacs", "snmp", "dpgen3", "dpgen4"]}, {EDIT: device()})
    assert r["changed"] is False
    assert r["settings"]["servssh"]["minutes"] == {"label": "Servssh_Minutes", "value": "5", "minimum": 0, "maximum": 30}
    assert r["settings"]["tacacs"]["secret"] == {"label": "Tacacs_Secret", "secret": True, "is_set": True, "max_length": 10}
    assert "old" not in str(r) and "public" not in str(r)
