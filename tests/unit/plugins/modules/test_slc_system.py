from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import ConnectionDropped
from ansible_collections.lantronix.oob.plugins.modules import slc_system
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.slc_api import run, writes_of

ID = {"hostname": "slc-1", "site_tag": "rack 4", "device_id": "x", "serial_number": "y",
      "rack_row": "2", "rack_cluster": "3", "rack": "4"}
GET, POST = "GET /system/identity", "POST /system/identity"
OK = {"status": 200, "code": "SUCCESS"}


def test_hostname_alone_keeps_every_other_field():
    r = run(slc_system, {"hostname": "slc-2"}, {GET: ID, POST: OK})
    assert r["changed"] is True
    assert writes_of(r) == [("POST", "/system/identity", {
        "hostname": "slc-2", "site_tag": "rack 4", "rack_row": "2", "rack_cluster": "3", "rack": "4"})]


def test_description_alone_keeps_the_hostname():
    r = run(slc_system, {"description": "rack 5"}, {GET: ID, POST: OK})
    sent = writes_of(r)[0][2]
    assert sent["hostname"] == "slc-1" and sent["site_tag"] == "rack 5"


def test_an_empty_description_clears_it():
    assert writes_of(run(slc_system, {"description": ""}, {GET: ID, POST: OK}))[0][2]["site_tag"] == ""


def test_no_change():
    r = run(slc_system, {"hostname": "slc-1", "description": "rack 4"}, {GET: ID})
    assert r["changed"] is False and not writes_of(r)


def test_values_the_slc_would_refuse():
    assert "empty" in run(slc_system, {"hostname": ""}, {GET: ID})["msg"]
    assert "25" in run(slc_system, {"description": "x" * 26}, {GET: ID}, check_mode=True)["msg"]


def test_an_error_inside_an_http_200_answer_fails():
    r = run(slc_system, {"hostname": "bad name"}, {GET: ID, POST: {"status": 400, "message": ["Invalid hostname"]}})
    assert r["failed"] and r["msg"] == "Invalid hostname"


def test_a_dropped_connection_is_success_only_when_the_new_value_shows():
    after = dict(ID, hostname="slc-2")
    r = run(slc_system, {"hostname": "slc-2"}, {GET: [ID, ID, ID, after], POST: ConnectionDropped("gone")})
    assert r["changed"] is True and not r["failed"]
    r = run(slc_system, {"hostname": "slc-2"}, {GET: ID, POST: ConnectionDropped("gone")})
    assert r["failed"] and "doesn't show the new values" in r["msg"]


def test_reboot():
    r = run(slc_system, {"reboot": True}, {GET: ID, "POST /system/reboot": OK})
    assert r["changed"] is True and r["rebooted"] is True
    r = run(slc_system, {"reboot": True}, {GET: ID, "POST /system/reboot": ConnectionDropped("gone")})
    assert r["rebooted"] is True


def test_a_refused_reboot_fails():
    r = run(slc_system, {"reboot": True}, {GET: ID, "POST /system/reboot": {"status": 400, "message": ["No rights"]}})
    assert r["failed"] and r["msg"] == "No rights"


def test_check_mode():
    r = run(slc_system, {"hostname": "slc-2", "reboot": True}, {GET: ID}, check_mode=True)
    assert r["changed"] is True and r["rebooted"] is False and not writes_of(r)
