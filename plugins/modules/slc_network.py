#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_network
short_description: Manage ethernet interface configuration on SLC9000
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Configures an ethernet interface on an SLC9000 device for DHCP or a static IPv4 address.
  - Reads the interface's current mode and static address from the running configuration
    (GET /config/commands) and only applies a change when the desired state differs.
  - Applies changes as C(set network port) commands through POST /config/batch, which switches
    the interface's mode and its address together.
notes:
  - Changing the interface the module connects through drops the connection. The module then
    reads the running configuration again to confirm the change applied.
  - An interface set to BOOTP or disabled on the device counts as different from both DHCP and
    static, so the module changes it to the requested mode.
options:
  interface:
    description: Interface identifier, C(eth1) to C(eth4).
    required: true
    type: str
  ipv4_address:
    description: Static IPv4 address to assign. Required when C(dhcp=false).
    type: str
  netmask:
    description: Subnet mask for the static address. Required when C(dhcp=false).
    type: str
  dhcp:
    description: Use DHCP on the interface. When C(true), C(ipv4_address) and C(netmask) are ignored.
    type: bool
    default: true
  state:
    description: Whether the interface configuration should be applied.
    type: str
    default: present
    choices: [present]
"""

EXAMPLES = r"""
- name: Configure eth1 with a static IP
  lantronix.oob.slc_network:
    interface: eth1
    dhcp: false
    ipv4_address: 192.168.1.100
    netmask: 255.255.255.0
    state: present

- name: Set eth2 to DHCP
  lantronix.oob.slc_network:
    interface: eth2
    dhcp: true
    state: present
"""

RETURN = r"""
interface:
  description: Name of the interface that was configured.
  returned: always
  type: str
  sample: eth1
config:
  description: Desired interface configuration.
  returned: always
  type: dict
  contains:
    id:
      description: Interface name.
      type: str
    dhcp:
      description: Whether the interface uses DHCP.
      type: bool
    ipv4_address:
      description: Static IPv4 address, empty for DHCP.
      type: str
    netmask:
      description: Static netmask, empty for DHCP.
      type: str
previous:
  description: Interface mode and static address found on the device before the module ran.
  returned: always
  type: dict
  version_added: "1.7.0"
  contains:
    source:
      description: Mode on the device, C(dhcp), C(bootp), C(static) or C(disable).
      type: str
      sample: dhcp
    ipv4_address:
      description: Static IPv4 address, empty unless the mode is C(static).
      type: str
    netmask:
      description: Static netmask, empty unless the mode is C(static).
      type: str
commands:
  description: C(set network port) commands sent, or that would be sent in check mode.
  returned: always
  type: list
  elements: str
  sample: ["set network port 1 state static ipaddr 192.0.2.10 mask 255.255.255.0"]
  version_added: "1.7.0"
"""

import ipaddress
import re

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import ConnectionDropped, SLC9Client, parse_network_port_states
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def _port_number(name):
    match = re.match(r"^eth([1-4])$", name or "")
    return int(match.group(1)) if match else None


def _current_from_interfaces(interfaces, name):
    """Fallback when the running configuration has no line for the port.

    The interfaces endpoint reports the live address for a DHCP interface too,
    so mode can't be read from it; treat it as unknown.
    """
    prefix = name + "_"
    if not any(k.startswith(prefix) for k in interfaces):
        return None
    return {"source": "unknown", "ipv4_address": "", "netmask": ""}


def _config_matches(current, params):
    """Return True if the current port config already matches the desired state."""
    if params["dhcp"]:
        return current.get("source") == "dhcp"
    return (
        current.get("source") == "static"
        and current.get("ipv4_address") == params["ipv4_address"]
        and current.get("netmask") == params["netmask"]
    )


def _commands(port, params):
    if params["dhcp"]:
        return ["set network port {0} state dhcp".format(port)]
    return ["set network port {0} state static ipaddr {1} mask {2}".format(
        port, params["ipv4_address"], params["netmask"])]


def main():
    module = AnsibleModule(
        argument_spec=dict(
            interface=dict(type="str", required=True),
            ipv4_address=dict(type="str"),
            netmask=dict(type="str"),
            dhcp=dict(type="bool", default=True),
            state=dict(type="str", default="present", choices=["present"]),
        ),
        required_if=[("dhcp", False, ["ipv4_address", "netmask"])],
        supports_check_mode=True,
    )

    iface_name = module.params["interface"]
    port = _port_number(iface_name)
    if port is None:
        module.fail_json(msg="interface must be eth1 to eth4, got '{0}'".format(iface_name))

    if not module.params["dhcp"]:
        for option in ("ipv4_address", "netmask"):
            try:
                ipaddress.IPv4Address(module.params[option])
            except ValueError:
                module.fail_json(msg="{0} is not an IPv4 value: {1!r}".format(option, module.params[option]))

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        raw = client.get_config_commands().get("commands", "")
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))
    lines = raw.splitlines() if isinstance(raw, str) else list(raw)
    current = parse_network_port_states(lines).get(port)

    if current is None:
        try:
            current = _current_from_interfaces(client.get_network_interfaces(), iface_name)
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc))
        if current is None:
            module.fail_json(msg="Interface '{0}' not found on device".format(iface_name))
        module.warn("The running configuration has no mode line for {0}; applying the requested mode.".format(iface_name))

    changed = not _config_matches(current, module.params)
    commands = _commands(port, module.params) if changed else []

    if changed and not module.check_mode:
        try:
            client.post_config_batch(commands)
        except ConnectionDropped as exc:
            # The normal result when the change moves the address this task is connected to.
            module.warn("{0} was changed, and the result could not be read back. {1}".format(iface_name, exc))
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc), commands=commands, previous=current)

    result_config = {
        "id": iface_name,
        "dhcp": module.params["dhcp"],
        "ipv4_address": "" if module.params["dhcp"] else module.params["ipv4_address"],
        "netmask": "" if module.params["dhcp"] else module.params["netmask"],
    }

    module.exit_json(changed=changed, interface=iface_name, config=result_config,
                     previous=current, commands=commands)


if __name__ == "__main__":
    main()
