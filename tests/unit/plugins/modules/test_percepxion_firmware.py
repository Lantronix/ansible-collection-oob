from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_firmware
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, OP2, run

UPDATE = "/v3/content/update"
GROUP = {"id": "g-1", "name": "slc9000", "query_string": "model:slc9"}
WANTED = "9.8.0.0R19"
FILE = {"id": "c-1", "name": "slc9000-R19", "version": WANTED, "type": "firmware", "opcode": "download",
        "description": "", "enable": False, "smart_group": []}


def device(device_id, version):
    return {"device_id": device_id, "device_name": "slc", "serial_num": "1", "attributes": {"firmware_ver": version} if version else {}}


def answers(*versions, **kwargs):
    ids = (OP, OP2, "00204A0000000000000000000002EXMP")
    return {
        "/v3/device/smartgroup/search": {"search_result": [kwargs.get("group", GROUP)]},
        "/v3/device/search": {"search_results": [device(ids[n], v) for n, v in enumerate(versions)]},
        "/v3/content/search": {"result": kwargs.get("files", [FILE])},
    }


def go(state, api, **kwargs):
    options = dict({"smart_group_id": "g-1", "firmware_version": WANTED, "state": state}, **kwargs.pop("options", {}))
    return run(percepxion_firmware, options, api, **kwargs)


def test_check_sorts_devices_by_the_version_they_report():
    r = go("check", answers(WANTED, "9.7.0.2R1", None))
    assert r["changed"] is False and not r.writes
    assert [len(r[k]) for k in ("compliant_devices", "non_compliant_devices", "unknown_devices")] == [1, 1, 1]
    assert r["non_compliant_devices"][0]["firmware_version"] == "9.7.0.2R1"
    assert r.sent("/v3/device/search")[0]["search_string"] == "model:slc9"


def test_update_assigns_the_file_to_the_group():
    r = go("update", answers("9.7.0.2R1"))
    assert r["changed"] is True and r["content_id"] == "c-1"
    body = r.sent(UPDATE)[0]
    assert body["id"] == "c-1" and body["smart_group_id"] == ["g-1"] and body["enable"] is True


def test_update_when_every_device_has_it():
    r = go("update", answers(WANTED))
    assert r["changed"] is False and not r.writes


def test_update_refuses_a_downgrade():
    r = go("update", answers("9.9.0.0R1"))
    assert r["failed"] and not r.writes


def test_update_refuses_a_device_that_reports_no_version():
    r = go("update", answers("9.7.0.2R1", None))
    assert r["failed"] and "no version reported" in r["msg"] and not r.writes


def test_update_needs_exactly_one_file():
    assert go("update", answers("9.7.0.2R1", files=[]))["failed"]
    assert go("update", answers("9.7.0.2R1", files=[FILE, dict(FILE, id="c-2")]))["failed"]


def test_unknown_group_and_group_without_a_query():
    assert go("check", answers(WANTED, group=dict(GROUP, id="other")))["failed"]
    assert go("check", answers(WANTED, group=dict(GROUP, query_string="")))["failed"]


def test_check_mode():
    r = go("update", answers("9.7.0.2R1"), check_mode=True)
    assert r["changed"] is True and not r.writes
