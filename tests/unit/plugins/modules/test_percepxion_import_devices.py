from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch

from ansible_collections.lantronix.oob.plugins.modules import percepxion_import_devices
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, OP2, run

SEARCH = "/v3/device/search"
ASSIGN = "/v3/device/assign"
UNIT = {"serial_num": "0080A3000001", "device_id": OP, "device_name": "slc-1"}
NONE = {SEARCH: {"search_results": []}}


def go(*devices, **kwargs):
    return run(percepxion_import_devices, {"devices": list(devices)}, kwargs.pop("answers", NONE), **kwargs)


def test_import():
    r = go(dict(UNIT, device_description="rack 4"))
    assert r["changed"] is True and r["registered"] == [OP] and r["unchanged"] == []
    assert r.sent(ASSIGN) == [dict(UNIT, device_description="rack 4")]


def test_a_known_device_is_skipped_by_serial_or_id():
    for known in ({"serial_num": "0080a3000001", "device_id": OP2}, {"serial_num": "x", "device_id": OP}):
        r = go(UNIT, answers={SEARCH: {"search_results": [known]}})
        assert r["changed"] is False and r["unchanged"] == ["0080A3000001"] and not r.writes


def test_a_partial_match_is_not_the_device():
    r = go(UNIT, answers={SEARCH: {"search_results": [{"serial_num": "0080A30000012", "device_id": OP2}]}})
    assert r["changed"] is True


def test_an_empty_value_fails_before_any_search():
    for key in ("serial_num", "device_id", "device_name"):
        r = go(dict(UNIT, **{key: " "}))
        assert r["failed"] and key in r["msg"] and not r.calls


def test_with_an_organization_the_device_joins_the_project_first():
    refused = (400, {"message": ["Device is not assigned to project"]})
    r = go(UNIT, tenant_id="org-1", answers=dict(NONE, **{ASSIGN: [refused, {"code": "SUCCESS"}, {"code": "SUCCESS"}]}))
    assert r["changed"] is True
    assert [body.get("tenant_id") for body in r.sent(ASSIGN)] == ["org-1", None, "org-1"]


def test_an_organization_that_refuses_is_reported():
    refused = (400, {"message": ["Device is not assigned to project"]})
    r = go(UNIT, tenant_id="org-1", answers=dict(NONE, **{ASSIGN: [refused, {}, (400, {"message": ["no such tenant"]})]}))
    assert r["failed"] and "in the project, but not in the organization" in r["msg"]


def test_a_failure_lists_what_was_imported_before_it():
    second = dict(UNIT, device_id=OP2, serial_num="2")
    r = go(UNIT, second, answers=dict(NONE, **{ASSIGN: [{}, (400, {"message": ["Invalid device_id or serial_num"]})]}))
    assert r["failed"] and r["changed"] is True and r["registered"] == [OP] and "Invalid device_id" in r["msg"]


def test_check_mode():
    r = go(UNIT, check_mode=True)
    assert r["changed"] is True and not r.writes


def test_device_key_is_accepted_and_not_sent():
    assert "device_key" not in go(dict(UNIT, device_key="k")).sent(ASSIGN)[0]


GET = "/v3/device/get"
NEVER = "0001-01-01T00:00:00Z"


def record(**changes):
    return {GET: {"result": [dict(dict(UNIT, tenant=[{"id": "org-1"}], registered_at=NEVER), **changes)]}}


def test_a_device_that_connects_later_gives_no_warning():
    assert not go(UNIT, tenant_id="org-1", answers=dict(NONE, **record())).warnings


def test_a_device_without_an_organization_gives_a_warning():
    r = go(UNIT, answers=dict(NONE, **record(tenant=[])))
    assert r["changed"] is True and "no organization" in r.warnings[0]


def test_a_device_that_connected_too_early_gives_a_warning():
    r = go(UNIT, tenant_id="org-1", answers=dict(NONE, **record(registered_at="2027-01-02T10:00:00Z")))
    assert r["changed"] is True and "restart its Percepxion client" in r.warnings[0]


def test_a_device_in_the_project_only_still_joins_the_organization():
    there = {SEARCH: {"search_results": [dict(UNIT, tenant=[])]}}
    r = go(UNIT, tenant_id="org-1", answers=dict(there, **record()))
    assert r["changed"] is True and r.sent(ASSIGN)[0]["tenant_id"] == "org-1"
    assert go(UNIT, answers=there)["unchanged"] == ["0080A3000001"]


def test_a_failed_check_after_the_import_is_a_warning():
    r = go(UNIT, answers=dict(NONE, **{GET: (500, {"message": "down"})}))
    assert r["changed"] is True and r["registered"] == [OP] and "could not be checked" in r.warnings[0]


EDIT = "/v1/telemetry/stat/edit"
SAVE = "/v1/telemetry/stat/save"
ONLINE = {"registered_at": "2027-01-02T10:00:00.5Z", "last_registered_at": "2027-01-02T10:00:00.5Z",
          "last_contacted": "2027-01-02T10:00:10.1Z"}
SIGNING_IN = {"registered_at": "2027-01-02T10:00:00.5Z", "last_registered_at": "2027-01-02T10:00:00.5Z",
              "last_contacted": "2027-01-02T10:00:00.5Z"}


def items(**on):
    return {"record_requested_refresh_rate": 60, "status_record": [
        {"items": [{"name": "telemetry/a", "selected": on.get("a", False)}, {"name": "telemetry/b"}]}]}


def enrol(answers, known=False, **params):
    search = {SEARCH: {"search_results": [dict(UNIT, tenant=[{"id": "org-1"}])] if known else []}}
    clock = iter(range(0, 10000, 10))
    with patch.object(percepxion_import_devices.time, "sleep"), \
            patch.object(percepxion_import_devices.time, "time", lambda: next(clock)):
        check_mode = params.pop("check_mode", False)
        return run(percepxion_import_devices, dict({"devices": [UNIT], "telemetry": True, "connect_timeout": 60}, **params),
                   dict(search, **answers), tenant_id="org-1", check_mode=check_mode)


def test_telemetry_waits_for_the_device_to_connect():
    offline, online = record()[GET], record(**ONLINE)[GET]
    signing_in = record(**SIGNING_IN)[GET]
    unsupported = (400, {"message": ["Device does not support telemetry"]})
    r = enrol({GET: [offline, offline, signing_in, online, online], EDIT: [unsupported, items()]})
    assert r["changed"] is True and r["telemetry_enabled"] == [OP] and not r["failed"]
    assert r.sent(SAVE) == [{
        "device_id": [OP], "serial_num": "0080A3000001", "record_requested_refresh_rate": 60, "tenant_id": "org-1",
        "items": [{"name": "telemetry/a", "selected": True}, {"name": "telemetry/b", "selected": True}]}]


def test_a_device_that_never_connects_fails_with_what_to_do():
    r = enrol(record())
    assert r["failed"] and r["changed"] is True and r["registered"] == [OP]
    assert OP in r["msg"] and "set px client disable, wait" in r["msg"] and not r.sent(SAVE)


def test_a_second_run_turns_on_what_the_first_could_not():
    r = enrol(dict(record(**ONLINE), **{EDIT: items()}), known=True)
    assert r["changed"] is True and r["registered"] == [] and r["telemetry_enabled"] == [OP]


def test_a_telemetry_selection_is_kept():
    r = enrol(dict(record(**ONLINE), **{EDIT: items(a=True)}), known=True)
    assert r["changed"] is False and r["telemetry_enabled"] == [] and not r.writes


def test_telemetry_needs_an_organization():
    r = enrol(record(tenant=[]))
    assert r["failed"] and "Set tenant_id" in r["msg"]


def test_telemetry_in_check_mode():
    r = enrol({}, check_mode=True)
    assert r["changed"] is True and r["telemetry_enabled"] == [OP] and not r.writes
    r = enrol(dict(record(**ONLINE), **{EDIT: items()}), known=True, check_mode=True)
    assert r["changed"] is True and r["telemetry_enabled"] == [OP] and not r.writes
