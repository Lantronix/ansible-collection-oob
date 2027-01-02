from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_projects
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, run

GET = "/v3/device/get"
ASSIGN = "/v3/device/assign"
UNASSIGN = "/v3/device/unassign"
DEVICE = {"device_id": OP, "serial_num": "0080A3000001", "device_name": "slc-1", "project_tag": "PT-1",
          "tenant": [{"id": "org-1", "name": "Ops"}]}
FOUND = {GET: {"total": 1, "result": [DEVICE]}}
NONE = {GET: {"total": 0, "result": []}}
PRESENT = {"device_id": OP, "project_tag": "PT-1"}


def test_in_the_project():
    r = run(percepxion_projects, PRESENT, FOUND)
    assert r["changed"] is False and r["project_tag"] == "PT-1" and not r.writes


def test_in_another_project_fails_and_changes_nothing():
    for state in ("present", "absent"):
        r = run(percepxion_projects, dict(PRESENT, project_tag="PT-2", state=state), FOUND)
        assert r["failed"] and "PT-1" in r["msg"] and not r.writes


def test_unknown_device():
    invalid = {GET: (400, {"status": 400, "code": "INVALID_INPUT", "message": ["Invalid device found"]})}
    assert "percepxion_import_devices" in run(percepxion_projects, PRESENT, invalid, tenant_id="org-1")["msg"]
    assert "percepxion_import_devices" in run(percepxion_projects, PRESENT, NONE)["msg"]
    r = run(percepxion_projects, dict(PRESENT, state="absent"), NONE)
    assert r["changed"] is False and r.warnings and not r.writes


def test_without_an_organization_it_joins_the_one_named():
    def get(body):
        found = [] if "tenant_id" in body else [dict(DEVICE, tenant=[], registered_at="2027-01-02T10:00:00Z")]
        return {"total": len(found), "result": found}
    r = run(percepxion_projects, dict(PRESENT, tenant_id="org-2"), {GET: get})
    assert r["changed"] is True and "restart its Percepxion client" in r.warnings[0]
    assert r.sent(ASSIGN) == [{"device_id": OP, "serial_num": "0080A3000001", "device_name": "slc-1", "tenant_id": "org-2"}]


def test_absent():
    r = run(percepxion_projects, {"device_id": OP, "state": "absent"}, FOUND)
    assert r["changed"] is True and r.sent(UNASSIGN) == [{"device_id": [OP]}]


def test_check_mode():
    r = run(percepxion_projects, {"device_id": OP, "state": "absent"}, FOUND, check_mode=True)
    assert r["changed"] is True and not r.writes


def test_absent_leaves_the_organization_before_the_project():
    refused = (400, {"message": ["Device is assigned to a organization"]})
    r = run(percepxion_projects, {"device_id": OP, "state": "absent"}, dict(FOUND, **{UNASSIGN: [refused, {}, {}]}), tenant_id="org-1")
    assert r["changed"] is True
    assert [body.get("tenant_id") for body in r.sent(UNASSIGN)] == [None, "org-1", None]


def test_absent_reports_another_refusal():
    r = run(percepxion_projects, {"device_id": OP, "state": "absent"}, dict(FOUND, **{UNASSIGN: (400, {"message": ["no"]})}))
    assert r["failed"] and len(r.sent(UNASSIGN)) == 1
