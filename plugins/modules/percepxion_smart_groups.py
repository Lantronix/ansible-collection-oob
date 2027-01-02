#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_smart_groups
short_description: Manage smart groups on the Percepxion platform
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Creates or deletes Percepxion smart groups.
  - A smart group is a search that Percepxion repeats, so its devices can change.
  - Groups are matched by name. A group with another O(query_string) is replaced, and the
    new group has a new ID.
options:
  name:
    description: Smart group name.
    type: str
    required: true
  query_string:
    description:
      - Filter expression defining group membership (e.g. C(device_name:SLC*)).
      - Terms with a space between them must all match. C(AND) and C(OR) are not operators.
      - Required to create a group unless C(device_ids) is provided.
    type: str
  device_ids:
    description:
      - List of device IDs to include in the smart group.
      - Used instead of C(query_string) for static group membership.
      - Percepxion doesn't return the devices of such a group, so a group that exists is left as it is.
    type: list
    elements: str
  project_tag:
    description:
      - Not used. Percepxion takes the project from the account you sign in with.
      - Accepted so that playbooks that set it keep working.
    type: str
  tenant_id:
    description: Tenant ID for Project Admin authentication.
    type: str
  state:
    description: Whether the smart group should exist.
    type: str
    default: present
    choices: [present, absent]
"""

EXAMPLES = r"""
- name: Create a smart group matching SLC devices
  lantronix.oob.percepxion_smart_groups:
    name: slc-devices
    query_string: "device_name:SLC*"
    state: present

- name: Remove a smart group
  lantronix.oob.percepxion_smart_groups:
    name: slc-devices
    state: absent
"""

RETURN = r"""
name:
  description: Smart group name.
  returned: always
  type: str
group_id:
  description: The ID of the smart group in Percepxion.
  returned: when state is present, except in check mode for a group that would be created
  type: str
  sample: ebcc77ae-b0f7-417e-b699-f63929d81ac2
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


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            name=dict(type="str", required=True),
            query_string=dict(type="str"),
            device_ids=dict(type="list", elements="str"),
            state=dict(type="str", default="present", choices=["present", "absent"]),
        ),
        mutually_exclusive=[("query_string", "device_ids")],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    name = module.params["name"]
    state = module.params["state"]
    query = module.params["query_string"]
    device_ids = module.params["device_ids"]

    try:
        group = next((g for g in client.search_all_smart_groups() if g.get("name") == name), None)
        changed = False
        group_id = group.get("id") if group else None

        if state == "absent":
            changed = group is not None
            if changed and not module.check_mode:
                client.delete_smart_group(group_id)
        elif group and query and (group.get("query_string") or "") != query:
            changed = True
            if not module.check_mode:
                client.delete_smart_group(group_id)
                try:
                    group_id = client.create_smart_group(name, query_string=query).get("id")
                except AnsibleLantronixError as exc:
                    module.fail_json(changed=True, msg="The old group was deleted, and the new one could not be "
                                                       "created: {0}".format(exc))
        elif group and device_ids:
            module.warn("Smart group '{0}' exists. Percepxion doesn't return its devices, so they were not compared "
                        "with device_ids.".format(name))
        elif not group:
            if not query and not device_ids:
                module.fail_json(msg="There is no smart group named '{0}'. To create it, set query_string or "
                                     "device_ids.".format(name))
            changed = True
            if not module.check_mode:
                group_id = client.create_smart_group(name, query_string=query, device_ids=device_ids).get("id")
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    result = dict(changed=changed, name=name)
    if group_id:
        result["group_id"] = group_id
    module.exit_json(**result)


if __name__ == "__main__":
    main()
