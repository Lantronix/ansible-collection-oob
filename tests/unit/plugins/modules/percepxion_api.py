"""Run a Percepxion module with its real client against a fake API.

The fake checks every request against the fields the Percepxion API documents, so a
renamed or invented field fails the test instead of reaching a customer.
"""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import contextlib
import json as jsonlib
from unittest.mock import MagicMock, patch

from ansible.module_utils import basic

OP = "00204A0000000000000000000000EXMP"
OP2 = "00204A0000000000000000000001EXMP"
PAGED = "offset limit sort order search_string"

# (method, path): (required fields, optional fields, item key of the answer). tenant_id is always allowed.
CONTRACT = {
    ("POST", "/v3/device/search"): ("", PAGED),
    ("POST", "/v3/device/get"): ("device_id", ""),
    ("POST", "/v3/device/assign"): ("serial_num device_id device_name", "device_description"),
    ("POST", "/v3/device/unassign"): ("device_id", ""),
    ("POST", "/v3/device/smartgroup/search"): ("", PAGED),
    ("POST", "/v3/device/smartgroup/create"): ("name", "description query_string device_id"),
    ("POST", "/v3/device/smartgroup/delete"): ("id", ""),
    ("POST", "/v3/content/search"): ("", PAGED + " type"),
    ("POST", "/v3/content/create"): ("name version type opcode", "description enable smart_group_id device_id"),
    ("PUT", "/v3/content/update"): ("id", "name description version type opcode enable smart_group_id"),
    ("POST", "/v3/content/delete"): ("id", ""),
    ("POST", "/v1/job/jobgroup/search"): ("", PAGED),
    ("POST", "/v1/job/jobgroup/create"): ("name operation type subtype op_code device_id", "description enable"),
    ("PUT", "/v1/job/jobgroup/enable"): ("job_group_id enable", ""),
    ("POST", "/v1/job/jobgroup/delete"): ("job_group_id", ""),
    ("POST", "/v1/job/job/search"): ("", "job_group_id device_id " + PAGED),
    ("POST", "/v1/telemetry/result/search"): ("type", "job_group_id device_id " + PAGED),
    ("POST", "/v1/telemetry/stat/view"): ("device_id", "selected"),
    ("POST", "/v1/telemetry/stat/edit"): ("device_id", ""),
    ("POST", "/v1/telemetry/stat/save"): ("device_id serial_num record_requested_refresh_rate items", ""),
    ("POST", "/v1/storage/telemetry/history"): ("device_id name from_date to_date", ""),
    ("POST", "/v1/storage/file/devicelog/download"): ("device_id", "log_level"),
    ("POST", "/v1/audit/search"): ("", "from_date to_date username " + PAGED),
    ("POST", "/v1/audit/user/search"): ("", PAGED),
    ("POST", "/v2/user/search"): ("offset limit sort order", "search_string"),
    ("POST", "/v2/user/create"): ("username role", "password"),
    ("PUT", "/v1/user"): ("users", ""),
    ("DELETE", "/v1/user"): ("users", ""),
    ("POST", "/v1/event/rule/search"): ("", PAGED),
    ("POST", "/v1/event/rule/create"): ("name conditions", "enable device_id smart_group_id device_search app_code"),
    ("PUT", "/v1/event/rule/update"): ("id name", "enable conditions device_id smart_group_id app_code"),
    ("POST", "/v1/event/rule/delete"): ("name", ""),
    ("POST", "/v1/event/action/get"): ("rule_name", ""),
    ("POST", "/v1/event/action/create"): ("rule_name details name", "description"),
    ("POST", "/v3/port/search"): ("search_string", "limit offset sort order search_after pagination parent_dev_names"),
    ("POST", "/v3/device/tag/view"): ("", ""),
    ("POST", "/v3/device/tag/create"): ("name color background_color", ""),
    ("POST", "/v3/device/tag/delete"): ("id", ""),
    ("POST", "/v3/device/tag/assign"): ("id device_id", ""),
    ("POST", "/v3/device/tag/unassign"): ("id device_id", ""),
}
# Fields the API takes as a list.
LISTS = {
    "/v3/device/get": "device_id", "/v3/device/unassign": "device_id", "/v3/device/smartgroup/delete": "id",
    "/v3/content/delete": "id", "/v1/job/jobgroup/create": "device_id", "/v1/job/jobgroup/enable": "job_group_id",
    "/v1/job/jobgroup/delete": "job_group_id", "/v1/telemetry/result/search": "job_group_id device_id",
    "/v1/storage/telemetry/history": "device_id", "/v1/telemetry/stat/edit": "device_id",
    "/v1/telemetry/stat/save": "device_id items", "/v3/device/tag/delete": "id", "/v3/device/tag/assign": "id device_id",
    "/v3/device/tag/unassign": "id device_id",
}


class Exit(Exception):
    """exit_json or fail_json was called."""


class Result(dict):
    """What the module returned, with its warnings and the requests it sent."""
    warnings = ()
    calls = ()

    def sent(self, path):
        return [body for dummy, called, body in self.calls if called == path]

    @property
    def writes(self):
        reads = ("/search", "/get", "/view", "/download", "/history", "/stat/edit")
        return [(method, path) for method, path, dummy in self.calls if not path.endswith(reads)]


class FakeAPI(object):
    """answers: {path: body, list of bodies used in turn, or function of the request body}. A tuple is (status, body)."""

    def __init__(self, answers):
        self.answers = dict((path, list(a) if isinstance(a, list) else a) for path, a in answers.items())
        self.calls = []

    def request(self, method, url, timeout=None, allow_redirects=True, json=None, files=None, headers=None):
        assert timeout, "a request needs a timeout"
        assert allow_redirects is False, "a redirect would send the tokens to another host"
        path = url.split("/api", 1)[1]
        body = jsonlib.loads(files["data"][1]) if files else dict(json or {})
        assert (method, path) in CONTRACT, "{0} {1} is not a call this collection documents".format(method, path)
        required, optional = [set(names.split()) for names in CONTRACT[(method, path)]]
        assert required <= set(body), "{0} needs {1}".format(path, sorted(required - set(body)))
        unknown = set(body) - required - optional - {"tenant_id"}
        assert not unknown, "{0} has no field {1}".format(path, sorted(unknown))
        for key in LISTS.get(path, "").split():
            assert key not in body or isinstance(body[key], list), "{0}: {1} is a list".format(path, key)
        self.calls.append((method, path, body))

        answer = self.answers.get(path, {})
        if callable(answer):
            answer = answer(body)
        elif isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        status, answer = answer if isinstance(answer, tuple) else (200, answer)
        resp = FakeAPI.response(status, answer)
        return resp

    @staticmethod
    def response(status, answer):
        import requests
        resp = requests.Response()
        resp.status_code = status
        resp._content = (answer if isinstance(answer, str) else jsonlib.dumps(answer)).encode("utf-8")
        return resp


@contextlib.contextmanager
def module_args(args):
    try:
        from ansible.module_utils.testing import patch_module_args
    except ImportError:
        with patch.object(basic, "_ANSIBLE_ARGS", jsonlib.dumps({"ANSIBLE_MODULE_ARGS": args}).encode("utf-8")):
            yield
    else:
        with patch_module_args(args):
            yield


def run(module, params, answers=None, check_mode=False, tenant_id=None, project_tag=None, user="operator"):
    """Run module.main(). Returns a Result; result["failed"] is True after fail_json."""
    api = FakeAPI(answers or {})
    out, warnings = Result(), []

    def finish(failed):
        def call(self, **kwargs):
            out.update(kwargs, failed=failed)
            raise Exit()
        return call

    conn = MagicMock()
    conn.get_api_host.return_value = "percepxion.example.com"
    conn.get_token.return_value = "token"
    conn.get_csrf_token.return_value = "csrf"
    conn.renew_token.return_value = ["token-2", "csrf-2"]
    conn.get_project_tag.return_value = project_tag
    conn.get_tenant_id.return_value = tenant_id
    conn.get_verify.return_value = "/etc/ssl/company.pem"
    conn.get_option.side_effect = {"remote_user": user}.get

    with module_args(dict(params, _ansible_check_mode=check_mode)), \
            patch.object(module, "Connection", return_value=conn), \
            patch.object(basic.AnsibleModule, "exit_json", finish(False)), \
            patch.object(basic.AnsibleModule, "fail_json", finish(True)), \
            patch.object(basic.AnsibleModule, "warn", lambda self, text, **kwargs: warnings.append(text)), \
            patch("requests.Session.request", side_effect=api.request):
        try:
            module.main()
        except Exit:
            pass
    out.warnings, out.calls = warnings, api.calls
    return out
