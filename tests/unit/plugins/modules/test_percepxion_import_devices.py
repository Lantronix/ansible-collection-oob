from __future__ import absolute_import, division, print_function
__metaclass__ = type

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
    assert r["changed"] is True and r["registered"] == [OP] and r["skipped"] == []
    assert r.sent(ASSIGN) == [dict(UNIT, device_description="rack 4")]


def test_a_known_device_is_skipped_by_serial_or_id():
    for known in ({"serial_num": "0080a3000001", "device_id": OP2}, {"serial_num": "x", "device_id": OP}):
        r = go(UNIT, answers={SEARCH: {"search_results": [known]}})
        assert r["changed"] is False and r["skipped"] == ["0080A3000001"] and not r.writes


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
