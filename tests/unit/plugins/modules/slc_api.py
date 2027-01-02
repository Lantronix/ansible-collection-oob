"""Run an SLC module with its real client against a fake SLC9000."""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json as jsonlib
from unittest.mock import MagicMock, patch

from ansible.module_utils import basic
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client
from ansible_collections.lantronix.oob.tests.unit.plugins.modules.percepxion_api import Exit, FakeAPI, Result, module_args


class FakeSLC(object):
    """answers: {"GET /ports": body, (status, body), list of those used in turn, or an exception to raise}."""

    def __init__(self, answers):
        self.answers = dict((key, list(a) if isinstance(a, list) else a) for key, a in answers.items())
        self.calls = []

    def _answer(self, key):
        answer = self.answers.get(key, (404, {"status": 404, "code": "INVALID_URI", "message": ["API endpoint is invalid"]}))
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, tuple) else (200, answer)

    def get(self, url, timeout=None, allow_redirects=True):
        assert timeout and allow_redirects is False
        path = url.split("/api/v2", 1)[1]
        self.calls.append(("GET", path, None))
        return FakeAPI.response(*self._answer("GET " + path))

    def write(self, method, path, payload, timeout):
        assert timeout
        self.calls.append((method, path, payload))
        status, body = self._answer("{0} {1}".format(method, path))
        return status, body if isinstance(body, str) else jsonlib.dumps(body)

    def patched(self):
        return (patch("requests.Session.get", side_effect=self.get),
                patch.object(SLC9Client, "_send_one_record", side_effect=self.write),
                patch("time.sleep"))


def run(module, params, answers, check_mode=False):
    """Run module.main(). Returns a Result; result["failed"] is True after fail_json."""
    slc = FakeSLC(answers)
    out, warnings = Result(), []

    def finish(failed):
        def call(self, **kwargs):
            out.update(kwargs, failed=failed)
            raise Exit()
        return call

    conn = MagicMock()
    conn.get_token.return_value = "token"
    conn.renew_token.return_value = "token-2"
    conn.get_verify.return_value = True
    conn.get_option.side_effect = {"host": "192.0.2.1", "remote_user": "sysadmin"}.get
    reads, writes, sleep = slc.patched()
    with module_args(dict(params, _ansible_check_mode=check_mode)), reads, writes, sleep, \
            patch.object(module, "Connection", return_value=conn), \
            patch.object(basic.AnsibleModule, "exit_json", finish(False)), \
            patch.object(basic.AnsibleModule, "fail_json", finish(True)), \
            patch.object(basic.AnsibleModule, "warn", lambda self, text, **kwargs: warnings.append(text)):
        try:
            module.main()
        except Exit:
            pass
    out.warnings, out.calls = warnings, slc.calls
    return out


def writes_of(result):
    return [call for call in result.calls if call[0] != "GET"]
