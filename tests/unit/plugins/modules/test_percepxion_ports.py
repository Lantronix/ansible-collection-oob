from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_ports
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import OP, run

SEARCH = "/v3/port/search"


def port(number, state, device="slc-b"):
    return {"parent_device_id": OP, "parent_device_name": device, "port_number": number, "name": "p{0}".format(number),
            "connection": {"status": state, "event": "why"}, "status_info": {"last_seen_time": "2027-01-02T00:00:00Z"}}


PORTS = {"total": 4, "result": [port(10, "Managed"), port(2, "Quarantine"), port(1, "Error", "slc-c"), port(7, "Error", "slc-a")]}


def test_held_ports_sorted_by_device():
    r = run(percepxion_ports, {"held_only": True}, {SEARCH: PORTS}, tenant_id="t-1")
    assert r["changed"] is False and r["ports_searched"] == 4
    assert [(p["device_name"], p["port_number"]) for p in r["ports"]] == [("slc-a", 7), ("slc-b", 2), ("slc-c", 1)]
    assert r["ports"][1]["event"] == "why" and r["ports"][1]["last_seen_time"]
    assert r.sent(SEARCH)[0]["tenant_id"] == "t-1"


def test_states_and_device():
    r = run(percepxion_ports, {"states": ["managed"], "device_id": OP}, {SEARCH: PORTS})
    assert [p["port_number"] for p in r["ports"]] == [10]
    assert r.sent(SEARCH)[0]["search_string"] == "parent_device_id:" + OP


def test_no_filter_returns_every_port():
    assert len(run(percepxion_ports, {}, {SEARCH: PORTS})["ports"]) == 4


def test_reads_every_page_after_the_last_result():
    page = {"result": [port(n, "Managed") for n in range(500)], "sort_last": ["p499", "x"]}
    r = run(percepxion_ports, {}, {SEARCH: [page, PORTS]})
    assert r["ports_searched"] == 504
    assert r.sent(SEARCH)[1]["search_after"] == ["p499", "x"] and r.sent(SEARCH)[1]["pagination"] == "next"


def test_an_answer_without_ports_is_an_error():
    assert run(percepxion_ports, {"held_only": True}, {SEARCH: {}})["failed"]


def test_older_percepxion():
    r = run(percepxion_ports, {}, {SEARCH: (404, {"message": "page not found"})})
    assert r["failed"] and "6.13" in r["msg"]


def test_bad_options():
    assert run(percepxion_ports, {"device_id": "x OR *"}, {SEARCH: PORTS})["failed"]
    assert run(percepxion_ports, {"held_only": True, "states": ["Error"]}, {SEARCH: PORTS})["failed"]
