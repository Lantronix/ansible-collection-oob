from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lantronix.oob.plugins.modules import percepxion_config
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import run

SEARCH = "/v3/content/search"
CREATE = "/v3/content/create"
DELETE = "/v3/content/delete"
BASE = {"name": "baseline", "data": "set ntp state enable"}


def library(*items):
    return {SEARCH: {"total": len(items), "result": [dict(i) for i in items]}, CREATE: {"id": "c-new"}}


OURS = {"id": "c-1", "name": "baseline", "type": "config", "description": percepxion_config._content_hash(BASE["data"])}


def test_upload():
    r = run(percepxion_config, BASE, library())
    assert r["changed"] is True and r["content_id"] == "c-new"
    assert r.sent(CREATE)[0]["type"] == "config" and r.sent(SEARCH)[0]["type"] == "config"


def test_same_data_is_no_change():
    r = run(percepxion_config, BASE, library(OURS))
    assert r["changed"] is False and not r.writes


def test_other_data_replaces_the_file():
    r = run(percepxion_config, dict(BASE, data="set ntp state disable"), library(OURS))
    assert r["changed"] is True
    assert r.writes == [("POST", DELETE), ("POST", CREATE)]


def test_a_failed_replacement_says_that_the_old_file_is_gone():
    answers = dict(library(OURS), **{CREATE: (400, {"message": ["too large"]})})
    r = run(percepxion_config, dict(BASE, data="x"), answers)
    assert r["failed"] and r["changed"] is True and "old version was deleted" in r["msg"] and "too large" in r["msg"]


def test_a_file_from_elsewhere_is_left_alone_with_a_warning():
    r = run(percepxion_config, BASE, library(dict(OURS, description="made by hand")))
    assert r["changed"] is False and not r.writes and r.warnings


def test_absent_with_two_types_needs_a_type():
    items = (OURS, dict(OURS, id="c-2", type="template"))
    r = run(percepxion_config, {"name": "baseline", "state": "absent"}, library(*items))
    assert r["failed"] and "content_type" in r["msg"] and not r.writes


def test_absent_never_deletes_firmware():
    r = run(percepxion_config, {"name": "baseline", "state": "absent"}, library(dict(OURS, type="firmware")))
    assert r["changed"] is False and not r.writes


def test_absent():
    r = run(percepxion_config, {"name": "baseline", "state": "absent"}, library(OURS))
    assert r["changed"] is True and r.sent(DELETE) == [{"id": ["c-1"]}]


def test_present_needs_data():
    assert run(percepxion_config, {"name": "baseline"})["failed"]
    assert run(percepxion_config, {"name": "baseline", "data": ""})["failed"]


def test_certificate_upload_is_refused():
    assert "certificate" in run(percepxion_config, dict(BASE, content_type="certificate"))["msg"]


def test_check_mode():
    r = run(percepxion_config, dict(BASE, data="x"), library(OURS), check_mode=True)
    assert r["changed"] is True and not r.writes


def test_the_organization_goes_along():
    r = run(percepxion_config, BASE, library(), tenant_id="org-1")
    assert all(body["tenant_id"] == "org-1" for dummy, dummy2, body in r.calls)
