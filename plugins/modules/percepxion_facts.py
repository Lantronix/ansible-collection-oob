#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_facts
short_description: Gather facts from a Percepxion platform tenant
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns device count and summary information for the connected Percepxion tenant.
  - Limited to the project in C(percepxion_project_tag) when that is set in inventory.
notes:
  - Requires C(ansible_network_os=lantronix.oob.percepxion) and
    C(ansible_connection=ansible.netcommon.httpapi).
options:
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
- name: Gather Percepxion platform facts
  lantronix.oob.percepxion_facts:
  register: result

- name: Show total managed devices
  ansible.builtin.debug:
    msg: "Devices in fleet: {{ result.percepxion_facts.total_devices }}"
"""

RETURN = r"""
percepxion_facts:
  description: Summary information about the Percepxion tenant.
  returned: always
  type: dict
  contains:
    total_devices:
      description: Total number of devices visible in the current project scope.
      type: int
      sample: 42
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
        ),
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    token = connection.get_token()
    csrf = connection.get_csrf_token()
    host = connection.get_api_host()
    project_tag = module.params.get("project_tag") or connection.get_project_tag()
    tenant_id = module.params.get("tenant_id") or connection.get_tenant_id()

    client = PercepxionClient(
        host=host, token=token, csrf_token=csrf,
        project_tag=project_tag, tenant_id=tenant_id,
        verify_ssl=connection.get_verify(),
        renew=connection.renew_token,
    )

    try:
        search_result = client.search_devices(search_string=client.scoped_search(), limit=1)
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))
        return

    facts = {"total_devices": search_result.get("total_results", 0)}
    module.exit_json(changed=False, percepxion_facts=facts)


if __name__ == "__main__":
    main()
