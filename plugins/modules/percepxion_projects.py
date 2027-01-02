#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_projects
short_description: Keep a device in your Percepxion project, or remove it
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Checks that a device is in the project you name, adds it to an organization of that
    project, or removes it from the project.
  - Percepxion takes the project from the account you sign in with, so this module can't
    move a device to another project. To bring a new device into your project, use
    M(lantronix.oob.percepxion_import_devices).
options:
  device_id:
    description: Percepxion device ID to manage.
    type: str
    required: true
  project_tag:
    description:
      - The C(project_tag) that Percepxion returns for a device of the project. Required when C(state=present).
      - The task fails when the device is in another project, and changes nothing.
    type: str
  state:
    description:
      - C(present) ensures that the device is in the project and, when O(tenant_id) is set and the
        device has no organization yet, adds it to that organization.
      - C(absent) removes the device from its organization and from the project. Percepxion then forgets its settings,
        such as the telemetry turned on for it.
    type: str
    default: present
    choices: [present, absent]
  tenant_id:
    description:
      - Percepxion tenant ID for Project Admin operations.
      - Overrides the C(percepxion_tenant_id) inventory variable when set.
    type: str
"""

EXAMPLES = r"""
- name: Ensure that a device of your project is in an organization
  lantronix.oob.percepxion_projects:
    device_id: 00204A0000000000000000000000EXMP
    project_tag: MYSTQ_PT_00000000-0000-0000-0000-000000000000
    tenant_id: 11111111-1111-1111-1111-111111111111
    state: present

- name: Remove a device from your project
  lantronix.oob.percepxion_projects:
    device_id: 00204A0000000000000000000000EXMP
    state: absent
"""

RETURN = r"""
device_id:
  description: The device ID that was acted on.
  returned: always
  type: str
project_tag:
  description: The project of the device before the task ran.
  returned: when the device was found
  type: str
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient, organization_warning
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def _make_client(connection, module):
    return PercepxionClient(
        host=connection.get_api_host(),
        token=connection.get_token(),
        csrf_token=connection.get_csrf_token(),
        project_tag=module.params.get("project_tag") or connection.get_project_tag(),
        tenant_id=module.params.get("tenant_id") or connection.get_tenant_id(),
        verify_ssl=connection.get_verify(),
        renew=connection.renew_token,
    )


def main():
    module = AnsibleModule(
        argument_spec=dict(
            device_id=dict(type="str", required=True),
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            state=dict(type="str", default="present", choices=["present", "absent"]),
        ),
        required_if=[("state", "present", ["project_tag"])],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    device_id = module.params["device_id"]
    wanted = module.params["project_tag"]
    present = module.params["state"] == "present"
    changed = False

    try:
        device = client.get_device(device_id)
        if not device and client.tenant_id:
            device = client.get_device(device_id, in_tenant=False)
        if not device:
            text = "Your Percepxion account sees no device with the ID {0}.".format(device_id)
            if present:
                module.fail_json(msg=text + " To add a new device, use percepxion_import_devices.")
            module.warn(text + " It may be gone already, or the ID may be wrong.")
            module.exit_json(changed=False, device_id=device_id)
            return

        current = device.get("project_tag")
        if wanted and current != wanted:
            module.fail_json(msg="Device {0} is in project {1}, not in {2}. Nothing was changed.".format(
                device_id, current or "(none)", wanted))
        if present:
            changed = bool(client.tenant_id) and not device.get("tenant")
            if changed and not module.check_mode:
                client.import_device(device["device_id"], device["serial_num"], device["device_name"],
                                     device.get("device_description"))
                warning = organization_warning(dict(device, tenant=[client.tenant_id]))
                if warning:
                    module.warn(warning)
        else:
            changed = True
            if not module.check_mode:
                client.remove_from_project(device)
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))
        return

    module.exit_json(changed=changed, device_id=device_id, project_tag=current)


if __name__ == "__main__":
    main()
