#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_devices
short_description: Query device inventory from Percepxion
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns a list of devices from the Percepxion platform.
  - Limited to the project in C(percepxion_project_tag) when that is set in inventory.
options:
  search_string:
    description:
      - Part of a name or identifier, or a search term such as C(firmware_ver:9.8.0.0*).
      - Terms with a space between them must all match.
    type: str
  limit:
    description: Maximum number of devices to return. The task warns when more devices match.
    type: int
    default: 100
  project_tag:
    description:
      - Only devices of this project. The value is the C(project_tag) that Percepxion returns for a device.
      - Overrides the C(percepxion_project_tag) inventory variable when set.
    type: str
  tenant_id:
    description:
      - Percepxion tenant ID for Project Admin operations.
      - Overrides the C(percepxion_tenant_id) inventory variable when set.
    type: str
"""

EXAMPLES = r"""
- name: List all devices in project
  lantronix.oob.percepxion_devices:
  register: result

- name: Find devices by name prefix
  lantronix.oob.percepxion_devices:
    search_string: slc9k-dc1
    limit: 50
  register: result

- name: Show total device count
  debug:
    msg: "Fleet size: {{ result.total_results }}"
"""

RETURN = r"""
devices:
  description: List of matching devices.
  returned: always
  type: list
  elements: dict
total_results:
  description: Total device count matching the query (may exceed C(limit)).
  returned: always
  type: int
  sample: 42
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PAGE, PercepxionClient
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            search_string=dict(type="str"),
            limit=dict(type="int", default=100),
        ),
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = PercepxionClient(
        host=connection.get_api_host(),
        token=connection.get_token(),
        csrf_token=connection.get_csrf_token(),
        project_tag=module.params.get("project_tag") or connection.get_project_tag(),
        tenant_id=module.params.get("tenant_id") or connection.get_tenant_id(),
        verify_ssl=connection.get_verify(),
        renew=connection.renew_token,
    )

    try:
        search = client.scoped_search(module.params["search_string"])
        devices, total, limit = [], 0, module.params["limit"]
        while len(devices) < limit:
            size = min(PAGE, limit - len(devices))
            result = client.search_devices(search_string=search, limit=size, offset=len(devices))
            page = result.get("search_results") or []
            total = result.get("total_results", 0)
            devices.extend(page)
            if len(page) < size:
                break
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    if total > len(devices):
        module.warn("{0} devices match, and this task returns {1}. Raise limit to get all of them.".format(total, len(devices)))
    module.exit_json(changed=False, devices=devices, total_results=total)


if __name__ == "__main__":
    main()
