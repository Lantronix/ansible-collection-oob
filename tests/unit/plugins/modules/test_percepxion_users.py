from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_users
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import run

SEARCH = "/v2/user/search"
WRITE = "/v1/user"
NETOPS = {"id": "u-1", "username": "netops", "enabled": True, "email": "netops@example.com"}
CONTRACTOR = {"id": "u-2", "username": "contractor", "enabled": True, "email": "JDoe@Example.com"}
BREAKGLASS = {"id": "u-3", "username": "breakglass", "enabled": True, "email": "bg@example.com"}
PARKED = {"id": "u-4", "username": "parked", "enabled": False, "email": "parked@example.com"}
FLEET = {SEARCH: {"total": 4, "result": [NETOPS, CONTRACTOR, BREAKGLASS, PARKED]}}


def suspended(r):
    return sorted(u["user_id"] for body in r.sent(WRITE) for u in body["users"] if u["enable"] is False)


def test_present_when_the_user_exists():
    r = run(percepxion_users, {"username": "netops"}, FLEET)
    assert r["changed"] is False and not r.writes


def test_create():
    r = run(percepxion_users, {"username": "new", "role": "user", "password": "x"}, FLEET)
    assert r["changed"] is True
    assert r.sent("/v2/user/create") == [{"username": "new", "role": "user", "password": "x"}]


def test_create_not_served_says_to_invite():
    r = run(percepxion_users, {"username": "new"}, dict(FLEET, **{"/v2/user/create": (404, {"message": ["no"]})}))
    assert r["failed"] and "Invite" in r["msg"]


def test_absent():
    r = run(percepxion_users, {"username": "parked", "state": "absent"}, FLEET)
    assert r["changed"] is True and r.writes == [("DELETE", WRITE)] and r.sent(WRITE) == [{"users": [{"id": "u-4"}]}]


def test_suspend_and_enable_one():
    assert suspended(run(percepxion_users, {"username": "netops", "state": "suspended"}, FLEET)) == ["u-1"]
    r = run(percepxion_users, {"username": "parked", "state": "enabled"}, FLEET)
    assert r.sent(WRITE) == [{"users": [{"user_id": "u-4", "enable": True}]}]
    r = run(percepxion_users, {"username": "parked", "state": "suspended"}, FLEET)
    assert r["changed"] is False and not r.writes


def test_missing_user_reads_well():
    assert "cannot suspend user 'x'" in run(percepxion_users, {"username": "x", "state": "suspended"}, FLEET)["msg"]


def test_usernames_take_names_and_addresses():
    r = run(percepxion_users, {"usernames": ["netops", "jdoe@example.com", "parked"], "state": "suspended"}, FLEET)
    assert suspended(r) == ["u-1", "u-2"] and r["unchanged"] == ["parked"]


def test_unknown_name_in_a_list_changes_nobody():
    r = run(percepxion_users, {"usernames": ["netops", "ghost"], "state": "suspended"}, FLEET)
    assert r["failed"] and "ghost" in r["msg"] and not r.writes


def test_all_except_keeps_the_operator_by_name_and_by_address():
    for user in ("netops", "NetOps@example.com"):
        r = run(percepxion_users, {"all_except": ["breakglass"], "state": "suspended"}, FLEET, user=user)
        assert suspended(r) == ["u-2"], user


def test_all_except_without_a_known_operator_fails():
    r = run(percepxion_users, {"all_except": ["breakglass"], "state": "suspended"}, FLEET, user=None)
    assert r["failed"] and not r.writes


def test_all_except_reads_every_page_of_users():
    first = [{"id": "p{0}".format(n), "username": "user{0}".format(n), "enabled": False} for n in range(500)]
    r = run(percepxion_users, {"all_except": ["breakglass"], "state": "suspended"},
            {SEARCH: [{"result": first}, {"result": [NETOPS, CONTRACTOR, BREAKGLASS]}]}, user="netops")
    assert suspended(r) == ["u-2"]


def test_bulk_options_only_suspend_or_enable():
    assert run(percepxion_users, {"usernames": ["netops"], "state": "present"}, FLEET)["failed"]
    assert run(percepxion_users, {"all_except": ["netops"], "state": "enabled"}, FLEET)["failed"]


def test_check_mode():
    for params in ({"username": "new"}, {"username": "netops", "state": "absent"}, {"all_except": ["netops"], "state": "suspended"}):
        r = run(percepxion_users, params, FLEET, check_mode=True)
        assert r["changed"] is True and not r.writes


def test_query_lists_the_accounts():
    record = {"id": "u-9", "username": "jdoe", "email": "jdoe@example.com", "enabled": True, "role": "admin",
              "last_login_at": "2027-01-01T00:00:00Z", "project_id": "p"}
    r = run(percepxion_users, {"state": "query"}, {"/v2/user/search": {"result": [record]}})
    assert r["changed"] is False and not r.writes
    assert r["users"] == [{"username": "jdoe", "email": "jdoe@example.com", "firstname": "", "lastname": "", "role": "admin",
                           "last_login_at": "2027-01-01T00:00:00Z", "user_id": "u-9", "enabled": True}]
    assert run(percepxion_users, {"state": "query", "username": "x"}, {})["failed"]


def test_a_change_needs_a_user():
    r = run(percepxion_users, {"state": "suspended"}, {})
    assert r["failed"] and "username" in r["msg"]
