from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import slc_sessions
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.slc_api import run, writes_of

SESSIONS = [{"id": n, "username": user, "session_type": "Web"} for n, user in ((1, "sysadmin"), (2, "jdoe"), (3, "ops"), (4, "jdoe"))]
OK = {"status": 200, "code": "SUCCESS"}
ANSWERS = dict({"GET /sessions": {"total_results": 4, "results": SESSIONS}},
               **dict(("DELETE /sessions/{0}".format(n), OK) for n in range(1, 5)))


def ended(result):
    return [path.rsplit("/", 1)[1] for dummy, path, dummy2 in writes_of(result)]


def test_query():
    r = run(slc_sessions, {}, ANSWERS)
    assert r["changed"] is False and r["sessions"] == SESSIONS and not writes_of(r)


def test_all_except_keeps_the_listed_users_and_the_operator():
    r = run(slc_sessions, {"state": "absent", "all_except": ["ops"]}, ANSWERS)
    assert r["changed"] is True and ended(r) == ["2", "4"]


def test_session_ids():
    assert ended(run(slc_sessions, {"state": "absent", "session_ids": ["3"]}, ANSWERS)) == ["3"]


def test_absent_needs_a_selection():
    assert run(slc_sessions, {"state": "absent"}, ANSWERS)["failed"]


def test_a_session_that_ended_on_its_own_is_fine_and_a_refusal_is_not():
    gone = (404, {"status": 404, "message": ["no such session"]})
    r = run(slc_sessions, {"state": "absent", "all_except": ["ops"]}, dict(ANSWERS, **{"DELETE /sessions/2": gone}))
    assert not r["failed"] and [s["id"] for s in r["terminated"]] == [4]
    refused = {"status": 400, "message": ["No rights"]}
    r = run(slc_sessions, {"state": "absent", "all_except": ["ops"]}, dict(ANSWERS, **{"DELETE /sessions/2": refused}))
    assert r["failed"] and "No rights" in r["msg"] and ended(r) == ["2", "4"]


def test_check_mode():
    r = run(slc_sessions, {"state": "absent", "all_except": []}, ANSWERS, check_mode=True)
    assert r["changed"] is True and len(r["terminated"]) == 3 and not writes_of(r)
