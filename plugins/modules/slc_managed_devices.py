#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_managed_devices
short_description: Query devices discovered on serial ports of an SLC9000
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns the list of devices discovered on SLC9000 serial ports via GET /managed_devices.
  - The list holds the SLC's managed device records, which can include devices that are no longer
    attached. M(lantronix.oob.slc_device_ports) shows what each port has now.
  - This is a read-only module. Device management state is controlled via the
    SLC9000 web UI or CLI.
options:
  filter_status:
    description:
      - Deprecated, and removed in a future major release.
      - Filters on a C(status) field in each device record. The SLC9000 API does not return
        that field, so any value returns an empty list and the module warns. Omit the option,
        or filter the returned list on the fields it does carry, such as C(port_id) or C(type).
      - Port state is reported per port by M(lantronix.oob.slc_device_ports).
    type: str
    choices: [managed, unmanaged, discovered]
"""

EXAMPLES = r"""
- name: List all devices on serial ports
  lantronix.oob.slc_managed_devices:
  register: result

- name: Devices on serial ports 1 to 8
  ansible.builtin.set_fact:
    first_eight: "{{ result.managed_devices | selectattr('port_id', 'le', 8) | list }}"
"""

RETURN = r"""
managed_devices:
  description: List of devices discovered on serial ports.
  returned: always
  type: list
  elements: dict
  contains:
    port_id:
      description: Serial port number the device is connected to.
      type: int
      sample: 1
    name:
      description: Port label assigned to the device.
      type: str
      sample: port-1
    connection_type:
      description: Connection method (serial, ethernet).
      type: str
      sample: serial
    type:
      description: Device OS type (e.g. C(Cisco ios)).
      type: str
      sample: Cisco ios
    model:
      description: Device hardware model string.
      type: str
      sample: C3560G
    management_ipv4:
      description: Management IPv4 address of the device.
      type: str
      sample: 192.0.2.59
    onboard_date:
      description: Timestamp when the device was onboarded (ISO 8601).
      type: str
      sample: "2026-05-25T03:35:29"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def main():
    module = AnsibleModule(
        argument_spec=dict(
            filter_status=dict(
                type="str",
                choices=["managed", "unmanaged", "discovered"],
                removed_in_version="2.0.0",
                removed_from_collection="lantronix.oob",
            ),
        ),
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        result = client.get_managed_devices()
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    devices = result.get("devices", [])

    filter_status = module.params.get("filter_status")
    if filter_status:
        if devices and not any("status" in d for d in devices):
            module.warn(
                "filter_status matched nothing: the device records this SLC returns carry no "
                "status field. Omit filter_status to get all {0} devices.".format(len(devices))
            )
        devices = [d for d in devices if d.get("status") == filter_status]

    module.exit_json(changed=False, managed_devices=devices)


if __name__ == "__main__":
    main()
