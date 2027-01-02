#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_users
short_description: List local users and manage the sysadmin account on SLC9000
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns sysadmin account attributes from the SLC9000.
  - Optionally changes the sysadmin password.
  - Optionally lists every local user with its group, rights and ports.
  - The SLC9000 REST API (v2) exposes only the sysadmin account; other local
    users must be managed via CLI or config/batch.
notes:
  - Requires C(ansible_network_os=lantronix.oob.slc9).
  - Password changes always report C(changed=true) because the API provides no
    way to verify whether the supplied password matches the current one.
options:
  new_password:
    description:
      - New password to set for the sysadmin account.
      - Omit to perform a read-only query of the account attributes.
    type: str
  gather_local_users:
    description:
      - Also return every local user, read from the running configuration. Password hashes are left out.
      - The account needs Firmware and Configurations rights for this.
    type: bool
    default: false
    version_added: "1.9.0"
"""

EXAMPLES = r"""
- name: Get sysadmin account attributes
  lantronix.oob.slc_users:
  register: result

- name: List who has a local account
  lantronix.oob.slc_users:
    gather_local_users: true
  register: result

- name: Change sysadmin password
  lantronix.oob.slc_users:
    new_password: "{{ vault_sysadmin_pass }}"

- name: Change sysadmin password (check mode)
  lantronix.oob.slc_users:
    new_password: "{{ vault_sysadmin_pass }}"
  check_mode: true
"""

RETURN = r"""
sysadmin:
  description: Current sysadmin account attributes from the device.
  returned: always
  type: dict
  contains:
    username:
      description: Login name.
      type: str
      sample: sysadmin
    group:
      description: Group membership.
      type: str
      sample: Administrators
    permissions:
      description: Comma-separated permission codes.
      type: str
      sample: ad,nt,sv
    status:
      description: Account status (Active, Locked).
      type: str
      sample: Active
local_users:
  description: The local users of the SLC, without their passwords.
  returned: when O(gather_local_users) is true
  type: list
  elements: dict
  sample:
    - username: jdoe
      group: Power Users
      permissions: dp,pc
      dataports: 1-16
      listenports: 1-16
      clearports: ""
"""

import re
import shlex

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def parse_local_users(commands):
    """The users in the 'set localusers add|edit' lines of a configuration export."""
    users = []
    for line in commands.splitlines() if isinstance(commands, str) else commands:
        if not re.match(r"set localusers (add|edit) ", line):
            continue
        words = shlex.split(line.split(" escapeseq ")[0])  # the rest is free text and isn't needed
        values = dict(zip(words[4::2], words[5::2]))
        users.append(dict([("username", words[3])] + [
            (key, values.get(key, "")) for key in ("group", "permissions", "dataports", "listenports", "clearports")]))
    return users


def main():
    module = AnsibleModule(
        argument_spec=dict(
            new_password=dict(type="str", no_log=True),
            gather_local_users=dict(type="bool", default=False),
        ),
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(
        host=connection.get_option("host"),
        token=connection.get_token(),
        verify_ssl=connection.get_verify(),
        renew=connection.renew_token,
    )

    try:
        sysadmin = client.get_sysadmin()
        extra = {}
        if module.params["gather_local_users"]:
            extra["local_users"] = parse_local_users(client.get_config_commands().get("commands") or "")
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    new_password = module.params.get("new_password")
    changed = False

    if new_password:
        changed = True
        if not module.check_mode:
            try:
                client.set_sysadmin_password(new_password)
            except AnsibleLantronixError as exc:
                module.fail_json(msg=str(exc))

    module.exit_json(changed=changed, sysadmin=sysadmin, **extra)


if __name__ == "__main__":
    main()
