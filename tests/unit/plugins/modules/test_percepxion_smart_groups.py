from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_smart_groups
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, run

SEARCH = "/v3/device/smartgroup/search"
CREATE = "/v3/device/smartgroup/create"
DELETE = "/v3/device/smartgroup/delete"
GROUP = {"id": "g-1", "name": "slc", "query_string": "device_name:SLC*"}
ANSWERS = {SEARCH: {"total_result": 1, "search_result": [GROUP]}, CREATE: {"id": "g-new"}}


def test_create():
    r = run(percepxion_smart_groups, {"name": "new", "query_string": "model:slc9"}, ANSWERS)
    assert r["changed"] is True and r["group_id"] == "g-new"
    assert r.sent(CREATE) == [{"name": "new", "query_string": "model:slc9"}]


def test_create_from_devices():
    r = run(percepxion_smart_groups, {"name": "new", "device_ids": [OP]}, ANSWERS)
    assert r.sent(CREATE) == [{"name": "new", "device_id": [OP]}]


def test_create_needs_members():
    r = run(percepxion_smart_groups, {"name": "new"}, ANSWERS)
    assert r["failed"] and not r.writes


def test_name_alone_never_replaces_a_group():
    r = run(percepxion_smart_groups, {"name": "slc"}, ANSWERS)
    assert r["changed"] is False and r["group_id"] == "g-1" and not r.writes


def test_device_ids_never_replace_a_group():
    r = run(percepxion_smart_groups, {"name": "slc", "device_ids": [OP]}, ANSWERS)
    assert r["changed"] is False and not r.writes and r.warnings


def test_same_query():
    r = run(percepxion_smart_groups, {"name": "slc", "query_string": "device_name:SLC*"}, ANSWERS)
    assert r["changed"] is False and not r.writes


def test_other_query_replaces_the_group():
    r = run(percepxion_smart_groups, {"name": "slc", "query_string": "model:slc9"}, ANSWERS)
    assert r["changed"] is True and r["group_id"] == "g-new"
    assert r.writes == [("POST", DELETE), ("POST", CREATE)]


def test_failed_replacement_says_that_the_group_is_gone():
    answers = dict(ANSWERS, **{CREATE: (400, {"message": ["bad query"]})})
    r = run(percepxion_smart_groups, {"name": "slc", "query_string": "model:slc9"}, answers)
    assert r["failed"] and r["changed"] is True and "old group was deleted" in r["msg"]


def test_absent():
    r = run(percepxion_smart_groups, {"name": "slc", "state": "absent"}, ANSWERS)
    assert r["changed"] is True and r.sent(DELETE) == [{"id": ["g-1"]}]
    assert run(percepxion_smart_groups, {"name": "gone", "state": "absent"}, ANSWERS)["changed"] is False


def test_check_mode():
    for params in ({"name": "slc", "state": "absent"}, {"name": "new", "query_string": "x"}, {"name": "slc", "query_string": "x"}):
        r = run(percepxion_smart_groups, params, ANSWERS, check_mode=True)
        assert r["changed"] is True and not r.writes
