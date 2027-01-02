from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_audit_logs
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, run

DEVICE = "/v1/audit/search"
USER = "/v1/audit/user/search"


def entries(key, *times):
    return {"total_result": len(times), key: [{"timestamp": t} for t in times]}


def test_device_log_sends_the_time_window_newest_first():
    r = run(percepxion_audit_logs, {"log_type": "device", "start_time": "2026-12-30T02:00:00+02:00", "end_time": "2026-12-31"},
            {DEVICE: entries("audit", "2026-12-30T10:00:00Z")})
    body = r.sent(DEVICE)[0]
    assert body["from_date"] == "2026-12-30T00:00:00Z" and body["to_date"] == "2026-12-31T00:00:00Z"
    assert body["order"] == "desc" and len(r["audit_logs"]) == 1


def test_limit_above_one_page():
    page = {"audit": [{"timestamp": "2026-12-30T10:00:00Z"}] * 500}
    r = run(percepxion_audit_logs, {"log_type": "device", "limit": 700}, {DEVICE: page})
    assert len(r["audit_logs"]) == 700 and [b["offset"] for b in r.sent(DEVICE)] == [0, 500]


def test_user_log_reads_audit_user_and_sorts_and_filters_it():
    times = ("2026-12-30T12:00:00Z", "2026-12-29T00:00:00Z", "2027-01-02T00:00:00Z", "2026-12-31T23:59:59.5Z")
    answers = {USER: entries("audit_user", *times)}
    window = {"start_time": "2026-12-30T00:00:00Z", "end_time": "2027-01-01T00:00:00Z"}
    r = run(percepxion_audit_logs, dict(window, log_type="user"), answers)
    assert [e["timestamp"] for e in r["audit_logs"]] == [times[3], times[0]]
    r = run(percepxion_audit_logs, {"log_type": "user", "limit": 1}, answers)
    assert [e["timestamp"] for e in r["audit_logs"]] == [times[2]]


def test_user_log_says_when_it_may_be_incomplete():
    page = entries("audit_user", *["2026-12-30T12:00:00Z"] * 500)
    r = run(percepxion_audit_logs, {"log_type": "user"}, {USER: page})
    assert len(r["audit_logs"]) == 100 and "10000" in r.warnings[0]


def test_access_log():
    r = run(percepxion_audit_logs, {"log_type": "access", "device_id": OP},
            {"/v1/storage/file/devicelog/download": "line 1\nline 2"})
    assert r["log_content"] == "line 1\nline 2"


def test_a_time_it_cannot_read_is_an_error():
    r = run(percepxion_audit_logs, {"log_type": "user", "start_time": "yesterday"})
    assert r["failed"] and "start_time" in r["msg"] and not r.calls


def test_access_needs_a_device():
    assert run(percepxion_audit_logs, {"log_type": "access"})["failed"]
