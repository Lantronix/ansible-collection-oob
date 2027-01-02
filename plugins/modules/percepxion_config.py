#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_config
short_description: Manage configuration content objects on Percepxion
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Uploads, replaces, or deletes configuration files and templates in the Percepxion
    content library.
  - Content is matched by name and type. A file this module uploaded is replaced when
    O(data) differs. Content that was uploaded another way is left as it is.
  - A replaced file gets a new content ID.
options:
  name:
    description: Content object name.
    type: str
    required: true
  content_type:
    description:
      - Type of content. C(state=present) uses C(config) when it is not set, and can't upload a C(certificate).
      - With C(state=absent), set it when the library has content of several types with this name.
    type: str
    choices: [config, template, certificate, other]
  data:
    description:
      - Content body as a string. Required when C(state=present).
      - Not shown in the task output, because a configuration can hold passwords.
    type: str
  state:
    description: Whether the content object should exist.
    type: str
    default: present
    choices: [present, absent]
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
- name: Push a baseline config template
  lantronix.oob.percepxion_config:
    name: baseline-config
    content_type: config
    data: "{{ lookup('file', 'templates/baseline.cfg') }}"
    state: present

- name: Remove a config object
  lantronix.oob.percepxion_config:
    name: old-config
    state: absent
"""

RETURN = r"""
name:
  description: Content object name.
  returned: always
  type: str
content_id:
  description: Percepxion content ID. Present after creation.
  returned: when changed and state is present
  type: str
"""

import hashlib

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError

_HASH_PREFIX = "sha256:"


def _content_hash(data):
    if not data:
        return ""
    return _HASH_PREFIX + hashlib.sha256(data.encode("utf-8")).hexdigest()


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
            content_type=dict(type="str", choices=["config", "template", "certificate", "other"]),
            data=dict(type="str", no_log=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
        ),
        required_if=[("state", "present", ["data"])],
        supports_check_mode=True,
    )

    name = module.params["name"]
    state = module.params["state"]
    content_type = module.params["content_type"]
    data = module.params["data"]
    if state == "present":
        content_type = content_type or "config"
        if content_type == "certificate":
            module.fail_json(msg="This module can't upload a certificate. Upload it in the Percepxion web interface.")
        if not data:
            module.fail_json(msg="data can't be empty when state is present")

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    try:
        existing = [c for c in client.search_all_content(content_type) if c.get("name") == name
                    and c.get("type") != "firmware"]
        if len(existing) > 1:
            module.fail_json(msg="The content library has {0} files named '{1}' ({2}). {3}".format(
                len(existing), name, ", ".join(sorted(str(c.get("type")) for c in existing)),
                "Delete the extra ones in Percepxion first." if content_type else "Set content_type."))
        current = existing[0] if existing else None
        result = dict(changed=False, name=name)

        if state == "absent":
            result["changed"] = current is not None
            if current and not module.check_mode:
                client.delete_content(current["id"])
        else:
            wanted = _content_hash(data)
            stored = (current or {}).get("description") or ""
            if current and not stored.startswith(_HASH_PREFIX):
                module.warn("'{0}' was not uploaded by this module, so it can't be compared with data and was left "
                            "as it is.".format(name))
            elif stored != wanted:
                result["changed"] = True
                if not module.check_mode:
                    if current:
                        client.delete_content(current["id"])
                    try:
                        result["content_id"] = client.create_content(
                            name, content_type, data, description=wanted).get("id")
                    except AnsibleLantronixError as exc:
                        module.fail_json(changed=current is not None, msg="{0}{1}".format(
                            "The old version was deleted, and the upload of the new one failed: " if current else "", exc))
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    module.exit_json(**result)


if __name__ == "__main__":
    main()
