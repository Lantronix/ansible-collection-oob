#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_tpm_info
short_description: Read the security chip (TPM) state of an SLC9000
version_added: "1.8.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns the state of the SLC9000 security chip (TPM) via GET /tpm/status. This covers its
    health, whether the unit runs in degraded mode, and whether the configuration is stored
    encrypted.
  - This is a read-only module.
requirements:
  - SLC9000 firmware 9.8.0.0 or later
notes:
  - Requires C(ansible_network_os=lantronix.oob.slc9) and an administrator account.
  - A unit in degraded mode refuses firmware updates.
"""

EXAMPLES = r"""
- name: Read the TPM state
  lantronix.oob.slc_tpm_info:
  register: result

- name: Stop if the unit has a TPM problem
  ansible.builtin.assert:
    that:
      - result.tpm.health_ok
      - not result.tpm.degraded_mode
    fail_msg: "{{ result.tpm.degraded_notice or result.tpm.health_message }}"
"""

RETURN = r"""
tpm:
  description: State of the security chip.
  returned: always
  type: dict
  contains:
    present:
      description: Whether the unit has a security chip.
      type: bool
      sample: true
    firmware:
      description: Security chip firmware version.
      type: str
      sample: "10.257"
    manufacturer:
      description: Security chip manufacturer.
      type: str
      sample: STM
    model:
      description: Security chip model.
      type: str
      sample: ST33KTPM2I
    partition_state:
      description: State of the encrypted storage.
      type: str
      sample: Encrypted (ready)
    config_partition:
      description: Whether the configuration is stored encrypted, C(Encrypted) or C(Non-Encrypted).
      type: str
      sample: Encrypted
    health_ok:
      description: Whether the last health check passed.
      type: bool
      sample: true
    health_message:
      description: Result and time of the last health check.
      type: str
      sample: OK at 2026-12-31 14:06:57 - TPM incremental self-test passed.
    degraded_mode:
      description: Whether the unit runs in degraded mode because of a security chip problem.
      type: bool
      sample: false
    degraded_reason:
      description: Reason for degraded mode.
      type: str
    degraded_notice:
      description: What to do about degraded mode.
      type: str
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client, firmware_number
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError

MIN_FIRMWARE = "9.8.0.0"


def main():
    module = AnsibleModule(argument_spec=dict(), supports_check_mode=True)

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        current = client.get_firmware_status().get("current_firmware_version", "")
        if firmware_number(current) < firmware_number(MIN_FIRMWARE):
            module.fail_json(msg="slc_tpm_info requires SLC9000 firmware {0} or later; this unit runs {1}".format(
                MIN_FIRMWARE, current or "an unknown version"))
            return
        result = client.get_tpm_status()
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))
        return

    module.exit_json(changed=False, tpm=result.get("tpm", {}))


if __name__ == "__main__":
    main()
