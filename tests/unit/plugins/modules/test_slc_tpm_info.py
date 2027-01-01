from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch, MagicMock

import pytest
from ansible_collections.lantronix.oob.plugins.modules import slc_tpm_info
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError

BASE = "ansible_collections.lantronix.oob.plugins.modules.slc_tpm_info."
TPM = {"present": True, "health_ok": True, "degraded_mode": False, "config_partition": "Encrypted"}


def run_module(version, error=None):
    with patch(BASE + "AnsibleModule") as mock_mod, patch(BASE + "Connection"), \
            patch(BASE + "SLC9Client") as mock_cls:
        client = mock_cls.return_value
        client.get_firmware_status.return_value = {"current_firmware_version": version}
        client.get_tpm_status.return_value = {"status": 200, "code": "SUCCESS", "tpm": TPM}
        client.get_tpm_status.side_effect = error
        m = MagicMock()
        m._socket_path = "/tmp/fake-socket"
        mock_mod.return_value = m
        slc_tpm_info.main()
        return m, client


@pytest.mark.parametrize("version", ["9.8.0.0R19", "9.8.0.0", "9.10.0.0R1"])
def test_returns_tpm_state(version):
    m, client = run_module(version)
    assert m.exit_json.call_args[1] == {"changed": False, "tpm": TPM}


@pytest.mark.parametrize("version", ["9.7.0.2R1", ""])
def test_older_firmware_fails_before_the_call(version):
    m, client = run_module(version)
    msg = m.fail_json.call_args[1]["msg"]
    assert "9.8.0.0 or later" in msg
    client.get_tpm_status.assert_not_called()
    m.exit_json.assert_not_called()


def test_api_error_fails():
    m, client = run_module("9.8.0.0R19", AnsibleLantronixError("Cannot read TPM status"))
    assert m.fail_json.call_args[1]["msg"] == "Cannot read TPM status"
    m.exit_json.assert_not_called()
