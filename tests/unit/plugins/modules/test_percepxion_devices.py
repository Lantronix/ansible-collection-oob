from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_devices, percepxion_facts
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, run

SEARCH = "/v3/device/search"


def test_returns_devices_without_a_warning_when_all_fit():
    r = run(percepxion_devices, {"search_string": "slc"}, {SEARCH: {"total_results": 1, "search_results": [{"device_id": OP}]}})
    assert r["devices"] == [{"device_id": OP}] and r["total_results"] == 1 and not r.warnings
    assert r.sent(SEARCH) == [{"search_string": "slc", "limit": 100, "offset": 0}]


def test_warns_when_more_devices_match():
    r = run(percepxion_devices, {"limit": 1}, {SEARCH: {"total_results": 42, "search_results": [{"device_id": OP}]}})
    assert "42 devices match" in r.warnings[0]


def test_reads_several_pages():
    r = run(percepxion_devices, {"limit": 1200}, {SEARCH: {"total_results": 1200, "search_results": [{"device_id": OP}] * 500}})
    assert [(b["offset"], b["limit"]) for b in r.sent(SEARCH)][:3] == [(0, 500), (500, 500), (1000, 200)]


def test_project_tag_becomes_a_search_term():
    answers = {SEARCH: {"total_results": 7, "search_results": []}}
    r = run(percepxion_devices, {"search_string": "slc", "project_tag": "PT-1"}, answers)
    assert r.sent(SEARCH)[0]["search_string"] == "project_tag:PT-1 slc"
    r = run(percepxion_facts, {}, answers, project_tag="PT-2")
    assert r.sent(SEARCH)[0]["search_string"] == "project_tag:PT-2"
    assert r["percepxion_facts"] == {"total_devices": 7}


def test_a_redirect_is_an_error():
    assert "redirected" in run(percepxion_facts, {}, {SEARCH: (302, "")})["msg"]


def test_an_answer_that_is_not_json_is_an_error():
    assert "JSON" in run(percepxion_facts, {}, {SEARCH: "<html>"})["msg"]


def test_an_ended_session_is_renewed_once():
    ended = (401, {"status": 401, "message": ["Invalid token"]})
    r = run(percepxion_facts, {}, {SEARCH: [ended, {"total_results": 3}]})
    assert r["percepxion_facts"] == {"total_devices": 3}
    r = run(percepxion_facts, {}, {SEARCH: ended})
    assert r["failed"] and r["msg"] == "Invalid token" and len(r.calls) == 2


def test_a_project_admin_is_told_to_name_the_organization():
    refused = {SEARCH: (400, {"message": ["Invalid access to tenant."]})}
    assert "percepxion_tenant_id" in run(percepxion_facts, {}, refused)["msg"]
    assert run(percepxion_facts, {}, refused, tenant_id="org-1")["msg"] == "Invalid access to tenant."
