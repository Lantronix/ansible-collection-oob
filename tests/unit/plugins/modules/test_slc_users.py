from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import slc_users
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.slc_api import run, writes_of

SYSADMIN = {"uid": "0", "username": "sysadmin", "group": "Administrators", "permissions": "ad,nt,sv", "status": "Active"}
CONFIG = "\n".join([
    "set network host slc",
    "set localusers edit sysadmin group 'admin' dataports 1-16 listenports 1-16 clearports 1-16 escapeseq \\x1bA",
    "set localusers password sysadmin enc $6$hash",
    "set localusers add jdoe group 'Power Users' permissions dp,pc dataports 1 listenports 2 clearports 3 escapeseq it's custommenu x",
    "set localusers state enable",
])
ANSWERS = {
    "GET /users/sysadmin": SYSADMIN,
    "PATCH /users/sysadmin": {"status": 200, "code": "SUCCESS"},
    "GET /config/commands": {"commands": CONFIG},
}


def test_read_only():
    r = run(slc_users, {}, ANSWERS)
    assert r["changed"] is False and r["sysadmin"] == SYSADMIN and not writes_of(r)
    assert "local_users" not in r


def test_password_change():
    r = run(slc_users, {"new_password": "NewPass123!"}, ANSWERS)
    assert r["changed"] is True
    assert writes_of(r) == [("PATCH", "/users/sysadmin", {"new_password": "NewPass123!"})]


def test_check_mode():
    r = run(slc_users, {"new_password": "NewPass123!"}, ANSWERS, check_mode=True)
    assert r["changed"] is True and not writes_of(r)


def test_refused_password():
    refused = {"status": 400, "message": ["too short"]}
    r = run(slc_users, {"new_password": "x"}, dict(ANSWERS, **{"PATCH /users/sysadmin": refused}))
    assert r["failed"] and "too short" in r["msg"]


def test_local_users_without_hashes():
    r = run(slc_users, {"gather_local_users": True}, ANSWERS)
    assert r["changed"] is False and "$6$" not in str(r)
    assert r["local_users"] == [
        {"username": "sysadmin", "group": "admin", "permissions": "", "dataports": "1-16", "listenports": "1-16", "clearports": "1-16"},
        {"username": "jdoe", "group": "Power Users", "permissions": "dp,pc", "dataports": "1", "listenports": "2", "clearports": "3"},
    ]
