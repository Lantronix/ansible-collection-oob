from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import slc_firmware
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.slc_api import run, writes_of

VERSION = {"current_boot_bank": 2, "current_firmware_version": "9.7.0.2R1", "alternate_firmware_version": "9.7.0.0R21",
           "firmware_update_date": "2026-11-20T14:02:11Z", "firmware_update_status": "SUCCESS"}
RELEASE = {"up_to_date": False, "latest_version": "9.8.0.0R19", "latest_version_url": "https://u/f.tgz", "latest_version_notes": "https://u/n.txt"}
OK = {"status": 200, "code": "SUCCESS"}
ANSWERS = {
    "GET /firmware/version": VERSION,
    "GET /firmware/update_status": {"status": "none", "message": ["No firmware update in process."]},
    "GET /firmware/check": RELEASE,
    "GET /firmware/log": {"logs": "Update Start: x\nUpdate End: y"},
    "POST /firmware/update": OK,
    "PUT /firmware/bootbank": OK,
}
UPDATE = {"state": "update", "url": "https://files.example.com/slc9update-9.8.0.0R19.tgz", "md5_key": "abc123", "description": "test"}


def test_check():
    r = run(slc_firmware, {"state": "check"}, ANSWERS)
    assert r["changed"] is False and not writes_of(r)
    assert r["firmware"] == {
        "current_firmware_version": "9.7.0.2R1", "alternate_firmware_version": "9.7.0.0R21", "active_bank": "bank2",
        "last_update_date": "2026-11-20T14:02:11Z", "last_update_result": "SUCCESS", "update_status": "none",
        "update_message": ["No firmware update in process."], "update_progress": 0}
    assert "release" not in r and "log" not in r and len(r.calls) == 2


def test_release_and_log_on_request():
    r = run(slc_firmware, {"state": "check", "gather_release": True, "gather_log": True}, ANSWERS)
    assert r["release"] == RELEASE and r["log"].startswith("Update Start")


def test_release_check_that_fails():
    unreachable = {"status": 400, "code": "HOST_UNREACHABLE", "message": ["Invalid host: update.lantronix.com"]}
    r = run(slc_firmware, {"state": "check", "gather_release": True}, dict(ANSWERS, **{"GET /firmware/check": unreachable}))
    assert r["failed"] and "update.lantronix.com" in r["msg"]


def test_update():
    for reboot in (False, True):
        r = run(slc_firmware, dict(UPDATE, reboot_after_update=reboot), ANSWERS)
        assert r["changed"] is True
        assert writes_of(r) == [("POST", "/firmware/update", {
            "file_url": UPDATE["url"], "key": "abc123", "reboot_after_update": reboot, "description": "test"})]


def test_update_needs_url_and_key():
    assert run(slc_firmware, {"state": "update"}, ANSWERS)["failed"]


def test_boot_bank():
    for bank, number in (("alternate", 1), ("current", 2), ("1", 1), ("2", 2)):
        r = run(slc_firmware, {"state": "boot_bank", "boot_bank": bank}, ANSWERS)
        assert r["changed"] is True and r["next_boot_bank"] == "bank{0}".format(number)
        assert writes_of(r) == [("PUT", "/firmware/bootbank", {"bank": number})]
    assert run(slc_firmware, {"state": "boot_bank"}, ANSWERS)["failed"]


def test_boot_bank_when_the_running_bank_is_unknown():
    answers = dict(ANSWERS, **{"GET /firmware/version": dict(VERSION, current_boot_bank="")})
    r = run(slc_firmware, {"state": "boot_bank", "boot_bank": "alternate"}, answers)
    assert r["failed"] and not writes_of(r)
    assert run(slc_firmware, {"state": "boot_bank", "boot_bank": "1"}, answers)["changed"] is True


def test_boot_bank_refused():
    refused = {"status": 400, "code": "ERROR", "message": ["Failed to set boot bank"]}
    r = run(slc_firmware, {"state": "boot_bank", "boot_bank": "1"}, dict(ANSWERS, **{"PUT /firmware/bootbank": refused}))
    assert r["failed"] and "Failed to set boot bank" in r["msg"]


def test_check_mode():
    for params in (UPDATE, {"state": "boot_bank", "boot_bank": "alternate"}):
        r = run(slc_firmware, params, ANSWERS, check_mode=True)
        assert r["changed"] is True and not writes_of(r)
