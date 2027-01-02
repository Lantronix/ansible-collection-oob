from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_jobs
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, OP2, run

SEARCH = "/v1/job/jobgroup/search"
CREATE = "/v1/job/jobgroup/create"
ENABLE = "/v1/job/jobgroup/enable"
DELETE = "/v1/job/jobgroup/delete"
JOBS = {"total_result": 3, "jobgroup": [
    {"id": "jg-old", "name": "sysconfig", "enable": False, "created_at": "2026-12-01T00:00:00Z"},
    {"id": "jg-new", "name": "sysconfig", "enable": True, "created_at": "2027-01-01T00:00:00Z"},
    {"id": "jg-other", "name": "sysconfig-2", "enable": True, "created_at": "2027-01-02T00:00:00Z"},
]}
NEW = {"name": "new", "command": "show sysconfig", "device_ids": [OP]}


def test_create_sends_the_cli_command():
    r = run(percepxion_jobs, NEW, {SEARCH: JOBS, CREATE: {"job": [{"job_group_id": "jg-1"}]}})
    assert r["changed"] is True and r["job_group_id"] == "jg-1"
    body = r.sent(CREATE)[0]
    assert (body["type"], body["subtype"], body["op_code"]) == ("command", "cli", "execute")
    assert body["operation"] == "show sysconfig" and body["device_id"] == [OP] and body["enable"] is True


def test_create_turned_off():
    r = run(percepxion_jobs, dict(NEW, enabled=False), {SEARCH: JOBS, CREATE: {"id": "jg-1"}})
    assert r.sent(CREATE)[0]["enable"] is False


def test_create_fails_when_percepxion_returns_no_job():
    assert run(percepxion_jobs, NEW, {SEARCH: JOBS, CREATE: {}})["failed"]


def test_create_needs_command_and_devices():
    r = run(percepxion_jobs, {"name": "new", "command": "show sysconfig", "device_ids": []}, {SEARCH: JOBS})
    assert r["failed"] and "device_ids" in r["msg"] and not r.writes


def test_a_quote_in_the_command_is_refused_in_check_mode_too():
    for check_mode in (True, False):
        r = run(percepxion_jobs, dict(NEW, command="show version'; id; '"), {SEARCH: JOBS}, check_mode=check_mode)
        assert r["failed"] and "single quote" in r["msg"] and not r.writes


def test_check_mode_creates_nothing():
    r = run(percepxion_jobs, NEW, {SEARCH: JOBS}, check_mode=True)
    assert r["changed"] is True and not r.writes


def test_the_newest_job_with_the_name_counts():
    r = run(percepxion_jobs, {"name": "sysconfig"}, {SEARCH: JOBS})
    assert r["changed"] is False and r["job_group_id"] == "jg-new" and not r.writes


def test_disable():
    r = run(percepxion_jobs, {"name": "sysconfig", "enabled": False}, {SEARCH: JOBS})
    assert r["changed"] is True
    assert r.sent(ENABLE) == [{"job_group_id": ["jg-new"], "enable": False}]


def test_absent_deletes_every_job_with_the_name():
    r = run(percepxion_jobs, {"name": "sysconfig", "state": "absent"}, {SEARCH: JOBS})
    assert r["changed"] is True
    assert r.sent(DELETE) == [{"job_group_id": ["jg-new", "jg-old"]}]


def test_absent_when_gone():
    r = run(percepxion_jobs, {"name": "none", "state": "absent"}, {SEARCH: JOBS})
    assert r["changed"] is False and not r.writes


def test_query_returns_the_state_per_device():
    r = run(percepxion_jobs, {"name": "sysconfig", "state": "query"},
            {SEARCH: JOBS, "/v1/job/job/search": {"job": [{"device_id": OP, "state": "Completed"}]}})
    assert r["job_group"]["id"] == "jg-new"
    assert r["job_logs"] == [{"device_id": OP, "state": "Completed"}]
    assert r.sent("/v1/job/job/search")[0]["job_group_id"] == "jg-new"


def test_query_returns_what_a_cli_command_printed():
    jobs = {"jobgroup": [{"id": "jg-1", "name": "ver", "subtype": "cli"}]}
    rows = [{"device_id": OP, "columns": ["Device ID", "Error", "Results"], "rows": [[OP, "No Error", "line 1\\nline 2"]]}]
    r = run(percepxion_jobs, {"name": "ver", "state": "query"},
            {SEARCH: jobs, "/v1/job/job/search": {"job": [{"device_id": OP}, {"device_id": OP2}]},
             "/v1/telemetry/result/search": {"measurements": rows}})
    assert [j["output"] for j in r["job_logs"]] == ["line 1\nline 2", None]
    assert r["job_logs"][0]["output_error"] == "No Error"


def test_query_without_a_job():
    r = run(percepxion_jobs, {"name": "none", "state": "query"}, {SEARCH: JOBS})
    assert r["job_group"] == {} and r["job_logs"] == []


def test_validation_error_text_reaches_the_user():
    answer = (400, {"status": 400, "code": "VALIDATION_ERROR", "fields": [{"field": "limit", "error": "limit is required"}]})
    r = run(percepxion_jobs, {"name": "x"}, {SEARCH: answer})
    assert r["failed"] and r["msg"] == "limit is required"
