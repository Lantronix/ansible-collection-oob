from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_device_tags
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, OP2, run

VIEW = "/v3/device/tag/view"
TAG = {"id": "t-1", "name": "prod", "color": "#FFFFFF", "background_color": "#DC2626"}
GET = "/v3/device/get"
ANSWERS = {VIEW: {"tag": [TAG]}, "/v3/device/tag/create": {"id": "t-new"},
           GET: lambda body: {"result": [dict({"device_id": d}, **({"tag": [TAG]} if d == OP else {})) for d in body["device_id"]]}}
COLORS = {"color": "#FFFFFF", "background_color": "#000000"}


def test_create_and_assign():
    r = run(percepxion_device_tags, dict(COLORS, name="new", device_ids=[OP]), ANSWERS)
    assert r["changed"] is True and r["tag_id"] == "t-new"
    assert r.sent("/v3/device/tag/assign") == [{"id": ["t-new"], "device_id": [OP]}]


def test_create_needs_colors():
    assert run(percepxion_device_tags, {"name": "new"}, ANSWERS)["failed"]


def test_exists():
    r = run(percepxion_device_tags, {"name": "prod"}, ANSWERS)
    assert r["changed"] is False and not r.writes


def test_only_devices_without_the_tag_are_assigned():
    r = run(percepxion_device_tags, {"name": "prod", "device_ids": [OP, OP2]}, ANSWERS)
    assert r["changed"] is True and r.sent("/v3/device/tag/assign") == [{"id": ["t-1"], "device_id": [OP2]}]
    r = run(percepxion_device_tags, {"name": "prod", "device_ids": [OP]}, ANSWERS)
    assert r["changed"] is False and not r.writes


def test_only_devices_with_the_tag_are_unassigned():
    r = run(percepxion_device_tags, {"name": "prod", "state": "absent", "device_ids": [OP, OP2]}, ANSWERS)
    assert r.sent("/v3/device/tag/unassign") == [{"id": ["t-1"], "device_id": [OP]}]
    r = run(percepxion_device_tags, {"name": "prod", "state": "absent", "device_ids": [OP2]}, ANSWERS)
    assert r["changed"] is False and not r.writes


def test_unassign_keeps_the_tag():
    r = run(percepxion_device_tags, {"name": "prod", "state": "absent", "device_ids": [OP]}, ANSWERS)
    assert r.writes == [("POST", "/v3/device/tag/unassign")]


def test_an_empty_device_list_never_deletes_the_tag():
    r = run(percepxion_device_tags, {"name": "prod", "state": "absent", "device_ids": []}, ANSWERS)
    assert r["changed"] is False and not r.writes and r.warnings


def test_delete():
    r = run(percepxion_device_tags, {"name": "prod", "state": "absent"}, ANSWERS)
    assert r["changed"] is True and r.sent("/v3/device/tag/delete") == [{"id": ["t-1"]}]


def test_query():
    assert run(percepxion_device_tags, {"name": "x", "state": "query"}, ANSWERS)["tags"] == [TAG]


def test_check_mode():
    r = run(percepxion_device_tags, dict(COLORS, name="new", device_ids=[OP]), ANSWERS, check_mode=True)
    assert r["changed"] is True and not r.writes
