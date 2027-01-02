#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_import_devices
short_description: Import devices into Percepxion
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Imports one or more devices by serial number and Device ID, as the Import Device
    screen in Percepxion does.
  - Looks each device up first, and skips one that your account already sees with the
    same serial number or Device ID.
  - With O(tenant_id), a device joins your project first and then that organization.
notes:
  - Sign in with a Project Admin account. Percepxion refuses an import by other roles.
  - Percepxion accepts only the serial number and Device ID of an actual Lantronix unit.
options:
  devices:
    description: List of devices to import.
    type: list
    elements: dict
    required: true
    suboptions:
      serial_num:
        description:
          - Hardware serial number of the device (the manufacturer serial ID).
          - Found on the device label or via C(show px) on the SLC CLI (shown as C(S/N)).
        type: str
        required: true
      device_id:
        description:
          - The unique 32-character Percepxion Device ID assigned by Lantronix.
          - Found via C(show px) on the SLC CLI (shown as C(Device ID)).
          - Not the hardware serial number.
        type: str
        required: true
      device_name:
        description: User-defined name for the device in Percepxion.
        type: str
        required: true
      device_description:
        description: Optional description of the device.
        type: str
      device_key:
        description:
          - Not used. The device supplies its own key when it connects to Percepxion.
          - Accepted so that playbooks that set it keep working.
        type: str
  project_tag:
    description:
      - Not used. Percepxion takes the project from the account you sign in with.
      - Accepted so that playbooks that set it keep working.
    type: str
  state:
    description: Only C(present) is supported. Devices are never deleted via this module.
    type: str
    default: present
    choices: [present]
  tenant_id:
    description:
      - Percepxion tenant ID for Project Admin operations.
      - Overrides the C(percepxion_tenant_id) inventory variable when set.
    type: str
"""

EXAMPLES = r"""
- name: Import SLC9000 devices into Percepxion
  lantronix.oob.percepxion_import_devices:
    devices:
      - serial_num: "SN123456"
        device_id: "00204A0000000000000000000000EXMP"
        device_name: "slc-datacenter-01"
    tenant_id: 11111111-1111-1111-1111-111111111111

# To find serial_num and device_id, run on the SLC CLI:
#   show px
# Output includes:
#   S/N: SN123456              <- use as serial_num
#   Device ID: 00204A...      <- use as device_id (32 chars)
"""

RETURN = r"""
registered:
  description: Device IDs of the devices imported in this run, or that would be in check mode.
  returned: always
  type: list
  elements: str
skipped:
  description: Serial numbers of the devices that were already in Percepxion.
  returned: always
  type: list
  elements: str
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient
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


def _find(results, serial, device_id):
    """The device with this serial number or Device ID. The search matches parts of a value too."""
    for found in results:
        if (found.get("serial_num") or "").lower() == serial.lower():
            return found
        if (found.get("device_id") or "").lower() == device_id.lower():
            return found
    return None


def main():
    module = AnsibleModule(
        argument_spec=dict(
            devices=dict(type="list", elements="dict", required=True, options=dict(
                serial_num=dict(type="str", required=True),
                device_id=dict(type="str", required=True),
                device_name=dict(type="str", required=True),
                device_description=dict(type="str"),
                device_key=dict(type="str", no_log=True),
            )),
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            state=dict(type="str", default="present", choices=["present"]),
        ),
        supports_check_mode=True,
    )

    # An empty value would match every device in the search below, and the device would count as already there.
    for number, device in enumerate(module.params["devices"], start=1):
        empty = [key for key in ("serial_num", "device_id", "device_name") if not device[key].strip()]
        if empty:
            module.fail_json(msg="Device {0} in the list has no {1}".format(number, ", ".join(empty)))

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    registered = []
    skipped = []

    for device in module.params["devices"]:
        serial = device["serial_num"].strip()
        device_id = device["device_id"].strip()
        try:
            found = None
            for value in (serial, device_id):
                found = found or _find(client.search_devices(search_string=value).get("search_results") or [], serial, device_id)
        except AnsibleLantronixError as exc:
            module.fail_json(msg="Error searching for device {0}: {1}".format(serial, exc))

        if found:
            skipped.append(serial)
            continue

        if not module.check_mode:
            try:
                client.import_device(device_id, serial, device["device_name"].strip(), device.get("device_description"))
            except AnsibleLantronixError as exc:
                module.fail_json(msg="Error importing device {0}: {1}".format(serial, exc),
                                 changed=bool(registered), registered=registered, skipped=skipped)
        registered.append(device_id)

    module.exit_json(changed=bool(registered), registered=registered, skipped=skipped)


if __name__ == "__main__":
    main()
