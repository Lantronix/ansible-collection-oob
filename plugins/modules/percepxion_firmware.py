#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_firmware
short_description: Check firmware versions or roll out firmware with Percepxion
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - When C(state=check), compares the firmware version each device in a smart group
    reports with the version you want. Changes nothing.
  - When C(state=update), assigns the firmware file of that version in your Percepxion
    content library to the smart group and enables it. Percepxion then updates the
    devices in the group as they check in.
notes:
  - C(state=update) needs the firmware file in the content library already, with its
    version filled in. Upload it in Percepxion first.
  - A smart group is a search, so a device that matches it later gets the firmware too,
    for as long as the file stays enabled.
  - C(state=update) never rolls out a downgrade, which can damage the configuration of an
    SLC. It fails when a device in the group reports a newer version, one that can't be
    compared, or none at all. Take such a device out of the group.
options:
  smart_group_id:
    description: Percepxion smart group ID to target.
    type: str
    required: true
  firmware_version:
    description: The firmware version you want, as the devices report it, for example C(9.8.0.0R19).
    type: str
    required: true
  state:
    description:
      - C(check) returns a compliance report without making changes.
      - C(update) rolls the firmware out to the smart group.
    type: str
    required: true
    choices: [check, update]
  project_tag:
    description:
      - Not used. Percepxion takes the project from the account you sign in with.
      - Accepted so that playbooks that set it keep working.
    type: str
  tenant_id:
    description:
      - Percepxion tenant ID for Project Admin operations.
      - Overrides the C(percepxion_tenant_id) inventory variable when set.
    type: str
"""

EXAMPLES = r"""
- name: Check firmware compliance across a fleet group
  lantronix.oob.percepxion_firmware:
    smart_group_id: 9975753e-eec5-4cfd-8aca-550128fa1730
    firmware_version: 9.8.0.0R19
    state: check
  register: result

- name: Roll the firmware out to the group
  lantronix.oob.percepxion_firmware:
    smart_group_id: 9975753e-eec5-4cfd-8aca-550128fa1730
    firmware_version: 9.8.0.0R19
    state: update
"""

RETURN = r"""
smart_group_name:
  description: Name of the smart group.
  returned: always
  type: str
compliant_devices:
  description: Devices that report the version you want.
  returned: always
  type: list
  elements: dict
  sample:
    - device_id: 00204A0000000000000000000000EXMP
      device_name: slc-datacenter-01
      serial_num: "0080A3000001"
      firmware_version: 9.8.0.0R19
non_compliant_devices:
  description: Devices that report another version.
  returned: always
  type: list
  elements: dict
unknown_devices:
  description: Devices that don't report a version, for example because they never connected.
  returned: always
  type: list
  elements: dict
content_id:
  description: ID of the firmware file in the content library.
  returned: when state is update and a device needs it
  type: str
"""

import re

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


def version_key(version):
    """9.8.0.0R19 as (9, 8, 0, 0, 19), or None for a version in another form."""
    match = re.match(r"^(\d+(?:\.\d+)*)R(\d+)$", version)
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split(".")) + (int(match.group(2)),)


def may_downgrade(current, target):
    """True when current is newer than target, or the two can't be compared."""
    a, b = version_key(current), version_key(target)
    return a is None or b is None or len(a) != len(b) or a > b


def classify(devices, target):
    """Sort devices into compliant, non-compliant and unknown by the version they report."""
    compliant, other, unknown = [], [], []
    for device in devices:
        version = (device.get("attributes") or {}).get("firmware_ver") or ""
        entry = {
            "device_id": device.get("device_id"),
            "device_name": device.get("device_name"),
            "serial_num": device.get("serial_num"),
            "firmware_version": version,
        }
        if not version:
            unknown.append(entry)
        elif version == target:
            compliant.append(entry)
        else:
            other.append(entry)
    return compliant, other, unknown


def roll_out(module, client, group_id, target, devices):
    """Assign the firmware file to the group and enable it. Returns (changed, content id)."""
    newer = [d for d in devices if may_downgrade(d["firmware_version"], target)]
    if newer:
        module.fail_json(msg="Not rolled out: {0} would be a downgrade, or can't be compared, for {1}. Change the smart group.".format(
            target, ", ".join("{0} ({1})".format(d["device_name"], d["firmware_version"] or "no version reported") for d in newer)))

    files = [c for c in client.search_all_content("firmware") if c.get("version") == target]
    # An SLC 8000 and an SLC 9000 file can have the same version, so the version alone must name one file.
    if len(files) != 1:
        found = ", ".join(str(c.get("name")) for c in files)
        module.fail_json(msg="Not rolled out: the content library has {0} with version {1}.{2}".format(
            "{0} firmware files ({1})".format(len(files), found) if files else "no firmware file", target,
            "" if files else " Upload it in Percepxion first."))
    content = files[0]
    groups = {g.get("id"): g.get("name") for g in content.get("smart_group") or []}
    if content.get("enable") and group_id in groups:
        return False, content["id"]
    others = [str(name) for gid, name in groups.items() if gid != group_id]
    if others and not content.get("enable"):
        # Enabling the file applies it to every group it's assigned to.
        module.fail_json(msg=(
            "Not rolled out: {0} is also assigned to {1}, and enabling it would update those devices too. "
            "Remove that assignment in Percepxion first.").format(content.get("name"), ", ".join(others)))
    if not module.check_mode:
        client.update_content(content, smart_group_id=sorted(set(groups) | set([group_id])), enable=True)
    return True, content["id"]


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            smart_group_id=dict(type="str", required=True),
            firmware_version=dict(type="str", required=True),
            state=dict(type="str", required=True, choices=["check", "update"]),
        ),
        supports_check_mode=True,
    )

    group_id = module.params["smart_group_id"].strip()
    target = module.params["firmware_version"].strip()
    if not group_id or not target:
        module.fail_json(msg="smart_group_id and firmware_version can't be empty")

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    try:
        group = client.get_smart_group(group_id)
        if group is None:
            module.fail_json(msg="No smart group has the ID {0}".format(group_id))
        query = (group.get("query_string") or "").strip()
        if not query:
            # An empty search would return every device the account sees.
            module.fail_json(msg="Smart group {0} has no search, so its devices can't be listed".format(group.get("name")))
        compliant, non_compliant, unknown = classify(client.search_all_devices(query), target)
        result = dict(
            changed=False,
            smart_group_name=group.get("name"),
            compliant_devices=compliant,
            non_compliant_devices=non_compliant,
            unknown_devices=unknown,
        )
        if module.params["state"] == "update" and (non_compliant or unknown):
            result["changed"], result["content_id"] = roll_out(module, client, group_id, target, non_compliant + unknown)
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    module.exit_json(**result)


if __name__ == "__main__":
    main()
