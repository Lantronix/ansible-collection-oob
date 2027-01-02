from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_event_rules
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, run

SEARCH = "/v1/event/rule/search"
CREATE = "/v1/event/rule/create"
UPDATE = "/v1/event/rule/update"
CONDITION = {"attr_full_name": "Port 1 Status", "attr_path": "/dgm/telemetry/port:1/status", "operator": "changed_any", "next_logical": ""}
ACTION = {"action_type": "email", "action": "netops@example.com", "enable": True, "reminder_interval": 60}
RULE = {"id": "7", "name": "port-1", "enable": True, "conditions": [dict(CONDITION, next_logical="null")], "device_ids": [OP]}
ANSWERS = {SEARCH: {"total_results": 1, "rules": [RULE]}, "/v1/event/action/get": {"details": [ACTION]}}
NEW = {"name": "new", "conditions": [CONDITION], "device_id": [OP]}


def test_create_with_action():
    answers = {SEARCH: [{"rules": []}, {"rules": [dict(RULE, name="new")]}]}
    r = run(percepxion_event_rules, dict(NEW, actions=[ACTION]), answers)
    assert r["changed"] is True and r["rule_id"] == "7"
    assert r.sent(CREATE)[0]["device_id"] == [OP]
    assert r.sent("/v1/event/action/create") == [{"rule_name": "new", "name": "new", "details": [ACTION]}]


def test_create_needs_conditions_and_a_target():
    r = run(percepxion_event_rules, {"name": "new", "device_id": [OP]}, ANSWERS)
    assert r["failed"] and "conditions" in r["msg"]
    r = run(percepxion_event_rules, {"name": "new", "conditions": [CONDITION]}, ANSWERS, check_mode=True)
    assert r["failed"] and "device_search" in r["msg"] and not r.writes


def test_same_rule():
    r = run(percepxion_event_rules, {"name": "port-1", "conditions": [CONDITION], "actions": [ACTION], "device_id": [OP]}, ANSWERS)
    assert r["changed"] is False and not r.writes and not r.warnings


def test_other_conditions_and_actions_warn():
    r = run(percepxion_event_rules, {"name": "port-1", "conditions": [dict(CONDITION, operator="changed_with_val")],
                                     "actions": [dict(ACTION, action="other@example.com")]}, ANSWERS)
    assert r["changed"] is False and not r.writes
    assert "conditions and actions" in r.warnings[0]


def test_an_existing_rule_without_actions_gets_them():
    none = (400, {"message": "Failed to get action for rule 'port-1'"})
    r = run(percepxion_event_rules, {"name": "port-1", "actions": [ACTION]}, dict(ANSWERS, **{"/v1/event/action/get": none}))
    assert r["changed"] is True and not r.warnings
    assert r.writes == [("POST", "/v1/event/action/create")]


def test_reminder_interval():
    for value in (0, 10001, "soon"):
        r = run(percepxion_event_rules, dict(NEW, actions=[dict(ACTION, reminder_interval=value)]), {SEARCH: {"rules": []}})
        assert r["failed"] and "reminder_interval" in r["msg"] and not r.calls
    short = dict((k, v) for k, v in ACTION.items() if k != "reminder_interval")
    r = run(percepxion_event_rules, dict(NEW, actions=[short]), {SEARCH: {"rules": []}})
    assert r.sent("/v1/event/action/create")[0]["details"][0]["reminder_interval"] == 10


def test_disable():
    r = run(percepxion_event_rules, {"name": "port-1", "enable": False}, ANSWERS)
    assert r["changed"] is True and r.sent(UPDATE) == [{"id": "7", "name": "port-1", "enable": False}]


def test_absent():
    r = run(percepxion_event_rules, {"name": "port-1", "state": "absent"}, ANSWERS)
    assert r["changed"] is True and r.sent("/v1/event/rule/delete") == [{"name": "port-1"}]
    assert run(percepxion_event_rules, {"name": "gone", "state": "absent"}, ANSWERS)["changed"] is False


def test_query_reads_every_page():
    page = {"rules": [dict(RULE, id=str(n)) for n in range(500)]}
    r = run(percepxion_event_rules, {"name": "x", "state": "query"}, {SEARCH: [page, {"rules": [RULE]}]})
    assert len(r["rules"]) == 501


def test_check_mode():
    r = run(percepxion_event_rules, NEW, ANSWERS, check_mode=True)
    assert r["changed"] is True and not r.writes
