#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_device_ports
short_description: Query serial device port information on SLC9000
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns serial port configuration from an SLC9000 device via GET /ports.
  - Optionally fetches active port connections via GET /connections.
  - This is a read-only module. Port configuration changes are applied via
    C(slc_config) using batch CLI commands.
options:
  port_id:
    description:
      - Return only this port, by number, for example C(3). C(port3) also works.
      - When omitted, all ports are returned.
    type: str
  held_only:
    description:
      - When C(true), return only the ports that serial discovery holds in C(Quarantine) or
        C(Error). Those ports wait for someone to review them on the SLC.
      - Requires SLC9000 firmware 9.8.0.0 or later.
    type: bool
    default: false
    version_added: "1.8.0"
  gather_connections:
    description: When C(true), also return active port connections from GET /connections.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Gather all port information
  lantronix.oob.slc_device_ports:
  register: result

- name: Inspect a single port
  lantronix.oob.slc_device_ports:
    port_id: 1
  register: result

- name: List ports that wait for a review
  lantronix.oob.slc_device_ports:
    held_only: true
  register: held

- name: Gather ports and active connections
  lantronix.oob.slc_device_ports:
    gather_connections: true
  register: result

- name: Show active connections
  debug:
    var: result.connections
  when: result.connections is defined
"""

RETURN = r"""
ports:
  description:
    - List of ports with their signals, counters and status. Filtered to one entry when
      C(port_id) is set.
    - SLC9000 firmware 9.8.0.0 and later add the C(discovery_) fields. The device writes the
      text C(null) for a value it doesn't have.
  returned: always
  type: list
  elements: dict
  contains:
    id:
      description: Port number.
      type: int
      sample: 3
    name:
      description: Port name.
      type: str
      sample: edge-switch-01
    status:
      description: Current use of the port, for example C(Idle), C(Direct to SSH) or C(Managed).
      type: str
      sample: Idle
    discovery_state:
      description:
        - What serial discovery reports for the port, for example C(Disconnected), C(Identified),
          C(Unidentified), C(Managed), C(Quarantine) or C(Error). C(User Driven) means that
          discovery is off.
        - C(Unidentified) is normal for servers, PDUs and other devices that discovery does not
          classify.
      type: str
      sample: Managed
    discovery_event:
      description: Reason for a C(Authenticating), C(Quarantine) or C(Error) state.
      type: str
      sample: "null"
    md_name:
      description: Name of the managed device on the port.
      type: str
      sample: edge-switch-01
connections:
  description: List of active port connections. Only present when C(gather_connections=true).
  returned: when gather_connections is true
  type: list
  elements: dict
"""

import time

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


HELD_STATES = ("Quarantine", "Error")
HELD_ONLY_MIN_FIRMWARE = "9.8.0.0"
STATE_RETRIES = 3
STATE_RETRY_WAIT = 2


def _port_key(value):
    """'3', 'port3' and 3 all name port 3."""
    text = str(value).strip().lower()
    if text.startswith("port"):
        text = text[4:].lstrip("-_ ")
    return text.lstrip("0") or text


def _all_unknown(ports):
    """Whether no port that uses discovery has a state. A port with discovery off reports User Driven."""
    states = [p.get("discovery_state") for p in ports if p.get("discovery_state") != "User Driven"]
    return bool(states) and all(state == "Unknown" for state in states)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            port_id=dict(type="str"),
            held_only=dict(type="bool", default=False),
            gather_connections=dict(type="bool", default=False),
        ),
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        ports = client.get_ports().get("ports", [])
        # The SLC reports every state as Unknown when its discovery service doesn't answer it in
        # time. Held ports would then look like none.
        for attempt in range(STATE_RETRIES if module.params["held_only"] else 0):
            if not _all_unknown(ports):
                break
            time.sleep(STATE_RETRY_WAIT)
            ports = client.get_ports().get("ports", [])
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    port_id = module.params.get("port_id")
    if port_id:
        ports = [p for p in ports if _port_key(p.get("id")) == _port_key(port_id)]

    if module.params["held_only"]:
        if ports and not any("discovery_state" in p for p in ports):
            module.fail_json(msg="held_only requires SLC9000 firmware {0} or later; this unit reports no "
                                 "discovery state for its ports.".format(HELD_ONLY_MIN_FIRMWARE))
            return
        if _all_unknown(ports):
            module.fail_json(msg="The SLC could not read its discovery states (they show Unknown), "
                                 "so held ports can't be listed. Try again in a few seconds.")
            return
        unknown = [str(p.get("id")) for p in ports if p.get("discovery_state") == "Unknown"]
        if unknown:
            module.warn("The discovery state of these ports is Unknown, so they may be held too: {0}".format(", ".join(unknown)))
        ports = [p for p in ports if p.get("discovery_state") in HELD_STATES]

    result = dict(changed=False, ports=ports)

    if module.params["gather_connections"]:
        try:
            conn_result = client.get_connections()
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc))
        result["connections"] = conn_result.get("list", [])

    module.exit_json(**result)


if __name__ == "__main__":
    main()
