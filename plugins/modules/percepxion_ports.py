#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_ports
short_description: Find console ports across the fleet on Percepxion
version_added: "1.9.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Lists the console ports of every device your account can see, with the state that serial discovery
    reports and the device on the port.
  - With O(held_only), lists the ports that wait for someone to review them.
  - Read-only; always C(changed=False).
requirements:
  - Percepxion 6.13 or later
notes:
  - Port states need SLC9000 firmware 9.8.0.0 or later.
  - Percepxion shows the state that the SLC sent last. Check RV(ports[].last_seen_time). To be sure about one SLC,
    read its ports with M(lantronix.oob.slc_device_ports).
  - A held port is released on the SLC, not in Percepxion.
options:
  held_only:
    description:
      - Return only the ports that serial discovery holds in C(Quarantine) or C(Error).
      - A port goes into C(Quarantine) when the device on it changed, and into C(Error) when discovery failed.
    type: bool
    default: false
  states:
    description: Return only the ports in these states, such as C(Managed) or C(Disconnected).
    type: list
    elements: str
  device_id:
    description: Return only the ports of this Percepxion device.
    type: str
  tenant_id:
    description:
      - Percepxion tenant ID for Project Admin operations.
      - Overrides the C(percepxion_tenant_id) inventory variable when set.
    type: str
"""

EXAMPLES = r"""
- name: Find every port that waits for a review
  lantronix.oob.percepxion_ports:
    held_only: true
  register: held

- name: Stop a change while ports are held
  ansible.builtin.assert:
    that: held.ports | length == 0
    fail_msg: "{{ held.ports | length }} ports wait for a review"

- name: List the managed devices of one SLC
  lantronix.oob.percepxion_ports:
    device_id: 00204A0000000000000000000000EXMP
    states: [Managed]
"""

RETURN = r"""
ports:
  description: The ports that match, sorted by device name and port number.
  returned: always
  type: list
  elements: dict
  contains:
    device_id:
      description: Percepxion ID of the device that has the port.
      type: str
      sample: 00204A0000000000000000000000EXMP
    device_name:
      description: Name of the device that has the port.
      type: str
      sample: slc9k-dc1-rack3
    port_number:
      description: Port number.
      type: int
      sample: 3
    port_name:
      description: Port name.
      type: str
      sample: edge-switch-01
    state:
      description: What serial discovery reports for the port.
      type: str
      sample: Quarantine
    event:
      description: Latest discovery event on the port.
      type: str
      sample: Serial number changed
    last_seen_time:
      description: When Percepxion last heard from the port.
      type: str
      sample: "2027-01-02T08:24:09+00:00"
    hardware:
      description: Make, model, serial number and operating system of the device on the port, when known.
      type: dict
ports_searched:
  description: Number of ports the account can see, before the filters.
  returned: always
  type: int
  sample: 121
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError, AnsibleLantronixNotFoundError

MIN_PERCEPXION = "6.13"
HELD_STATES = ("quarantine", "error")


def describe(port):
    parent = port.get("parent_device") or {}
    connection = port.get("connection") or {}
    return {
        "device_id": port.get("parent_device_id") or parent.get("device_id") or "",
        "device_name": port.get("parent_device_name") or parent.get("device_name") or "",
        "port_number": port.get("port_number"),
        "port_name": port.get("name") or "",
        "state": connection.get("status") or "",
        "event": connection.get("event") or "",
        "last_seen_time": (port.get("status_info") or {}).get("last_seen_time") or "",
        "hardware": port.get("hardware") or {},
    }


def main():
    module = AnsibleModule(
        argument_spec=dict(
            held_only=dict(type="bool", default=False),
            states=dict(type="list", elements="str"),
            device_id=dict(type="str"),
            tenant_id=dict(type="str"),
        ),
        supports_check_mode=True,
    )
    device_id = module.params["device_id"]
    if device_id is not None and not device_id.isalnum():
        module.fail_json(msg="device_id can only have letters and digits")
    if module.params["held_only"] and module.params["states"] is not None:
        module.fail_json(msg="use held_only or states, not both")

    connection = Connection(module._socket_path)
    client = PercepxionClient(
        host=connection.get_api_host(),
        token=connection.get_token(),
        csrf_token=connection.get_csrf_token(),
        tenant_id=module.params["tenant_id"] or connection.get_tenant_id(),
        verify_ssl=connection.get_verify(),
        renew=connection.renew_token,
    )

    try:
        found = client.search_all_ports("parent_device_id:{0}".format(device_id) if device_id else "*")
    except AnsibleLantronixNotFoundError:
        module.fail_json(msg="percepxion_ports requires Percepxion {0} or later; this instance has no port search".format(MIN_PERCEPXION))
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    ports = [describe(port) for port in found]
    wanted = HELD_STATES if module.params["held_only"] else [s.lower() for s in module.params["states"] or []]
    if wanted:
        ports = [port for port in ports if port["state"].lower() in wanted]
    ports.sort(key=lambda port: (port["device_name"], port["device_id"], int(port["port_number"] or 0)))
    module.exit_json(changed=False, ports=ports, ports_searched=len(found))


if __name__ == "__main__":
    main()
