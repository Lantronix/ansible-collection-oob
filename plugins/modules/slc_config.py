#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_config
short_description: Manage running configuration on SLC9000
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Provides four configuration actions on an SLC9000 device.
  - C(get) retrieves the current running configuration as CLI commands. Read-only.
  - C(compare) is deprecated. It calls GET /config/compare, which SLC9000 firmware does
    not serve, so it fails with a message saying so. It will be removed in 2.0.0.
  - C(save) has no effect on the configuration. The SLC stores each change as it is applied,
    so no separate save step is needed. The action calls POST /config/save with an empty list
    and always returns C(changed=True). It stays for playbooks that already use it.
  - C(batch) executes a list of CLI configuration commands. Always C(changed=True). Fails when
    the device refuses any of the commands, and lists them in C(failed_commands). The other
    commands in the batch still take effect.
notes:
  - C(save) and C(batch) are non-idempotent. Each invocation counts as a change
    regardless of whether the resulting configuration differs.
  - Use C(get) before C(batch) to inspect current state if idempotency matters
    for your use case.
  - C(commands) passed to C(batch) are sent as written. The module doesn't remove or
    rewrite any line; a playbook's C(commands) list is reviewed and version-controlled
    before it runs. Use C(--check) to preview which tasks would run C(batch) without
    applying anything.
  - Current SLC firmware accepts only C(set) commands and the C(admin banner), C(admin events),
    C(admin ftp), C(admin site), C(admin system), C(admin web) and C(connect global) commands
    in a batch, and rejects the whole batch when any line falls outside that list. Earlier
    firmware accepted other commands, including C(show). The module warns about lines outside
    the list and returns them in C(unsupported_commands), but still sends the batch, so the
    device decides.
  - Commands that prompt for input (for example a password or a confirmation) can't run in a
    batch.
options:
  action:
    description: Configuration action to perform.
    type: str
    required: true
    choices: [get, compare, save, batch]
  commands:
    description: List of CLI configuration commands to execute. Required when C(action=batch).
    type: list
    elements: str
"""

EXAMPLES = r"""
- name: Retrieve current running configuration
  lantronix.oob.slc_config:
    action: get
  register: result

- name: Apply a set of configuration commands
  lantronix.oob.slc_config:
    action: batch
    commands:
      - set network host slc9k-dc1
      - set ntp state enable sync poll poll local localserver1 192.0.2.10 localserver2 192.0.2.11
      - set services syslogserver1 192.0.2.20
"""

RETURN = r"""
commands:
  description: Running configuration as a list of CLI commands. Present when C(action=get).
  returned: when action is get
  type: list
  elements: str
diff:
  description: Diff output from the device. Only returned by firmware that serves GET /config/compare.
  returned: when action is compare
  type: str
unsupported_commands:
  description:
    - Lines from C(commands) that current SLC firmware rejects in a batch. When this is not
      empty, the module also warns.
  returned: when action is batch
  type: list
  elements: str
  sample: []
  version_added: "1.7.0"
failed_commands:
  description:
    - Commands the device refused, with the text it printed for each. The module fails when
      there are any. Needs firmware that returns one entry per command.
  returned: when action is batch and the device refused a command
  type: list
  elements: dict
  sample:
    - command: set ntp server 192.0.2.10
      output: "Unknown parameter: 'server'"
  version_added: "1.8.0"
result:
  description:
    - Raw API response from the batch operation. Present when C(action=batch)
      and the module did not run in check mode.
    - Contains C(status), C(code), and C(message). C(message) is a list of
      strings. Current firmware returns one entry per command, holding the text
      the command printed (empty for most C(set) commands). Earlier firmware
      returns a single confirmation message.
  returned: when action is batch and not check_mode
  type: dict
  sample:
    status: 200
    code: SUCCESS
    message:
      - Configuration updated successfully.
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import BatchCommandError, SLC9Client, batch_unsupported_lines
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError, AnsibleLantronixNotFoundError


def main():
    module = AnsibleModule(
        argument_spec=dict(
            action=dict(type="str", required=True, choices=["get", "compare", "save", "batch"]),
            commands=dict(type="list", elements="str"),
        ),
        required_if=[("action", "batch", ["commands"])],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    action = module.params["action"]

    if action == "get":
        try:
            result = client.get_config_commands()
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc))
        raw = result.get("commands", "")
        commands = raw.splitlines() if isinstance(raw, str) else list(raw)
        module.exit_json(changed=False, commands=commands)
        return

    if action == "compare":
        module.deprecate(
            "action=compare calls an endpoint SLC9000 firmware does not serve and will be removed",
            version="2.0.0",
            collection_name="lantronix.oob",
        )
        try:
            result = client.compare_config()
        except AnsibleLantronixNotFoundError:
            module.fail_json(
                msg="This SLC does not serve GET /config/compare. Use action=get to read the running "
                    "configuration and compare it with a saved copy."
            )
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc))
        module.exit_json(changed=False, diff=result.get("diff", ""))
        return

    if action == "save":
        if not module.check_mode:
            try:
                client.save_config()
            except AnsibleLantronixError as exc:
                module.fail_json(msg=str(exc))
        module.exit_json(changed=True)
        return

    unsupported = batch_unsupported_lines(module.params["commands"])
    if unsupported:
        module.warn(
            "Current SLC firmware rejects the whole batch when it contains any of these lines: {0}. "
            "Only set commands and the admin banner, events, ftp, site, system and web and "
            "connect global commands are accepted.".format("; ".join(unsupported))
        )
    exit_kwargs = {"changed": True, "unsupported_commands": unsupported}
    if not module.check_mode:
        try:
            exit_kwargs["result"] = client.post_config_batch(module.params["commands"])
        except BatchCommandError as exc:
            module.fail_json(msg=str(exc), changed=True, unsupported_commands=unsupported,
                             failed_commands=exc.failures, result=exc.result)
            return
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc), unsupported_commands=unsupported)
    module.exit_json(**exit_kwargs)


if __name__ == "__main__":
    main()
