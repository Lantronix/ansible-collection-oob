#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_event_rules
short_description: Manage event rules on the Percepxion platform
version_added: "1.1.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Creates, updates, deletes, or lists Percepxion event rules.
  - An event rule watches a telemetry condition on a device, smart group, or all
    devices, and fires when the condition matches. Percepxion events are entirely
    rule-driven; a state change generates no event unless a rule watches it.
  - Optionally attaches email or SMS notification actions to a rule on creation.
  - Matches an existing rule by name before acting, so runs are idempotent on the
    rule's enabled state.
options:
  name:
    description: Event rule name. Rules are identified and deleted by name.
    type: str
    required: true
  state:
    description:
      - C(present) creates the rule if missing and toggles its enabled state.
      - C(absent) deletes the rule by name.
      - C(query) returns all event rules without changing anything.
    type: str
    default: present
    choices: [present, absent, query]
  enable:
    description: Whether the rule is enabled.
    type: bool
    default: true
  conditions:
    description:
      - List of condition objects defining when the rule fires. Required when
        creating a new rule.
      - Each item takes C(attr_full_name), C(attr_path), C(operator), C(new_val),
        C(old_val), and C(next_logical) (C(AND)/C(OR) between conditions).
      - Conditions are applied at create time only; changing them on an existing
        rule requires recreating it (C(state=absent) then C(state=present)).
    type: list
    elements: dict
  device_id:
    description:
      - Device keys to target. Provide exactly one of C(device_id),
        C(smart_group_id), or C(device_search).
    type: list
    elements: str
  smart_group_id:
    description: Smart group IDs to target.
    type: list
    elements: str
  device_search:
    description: Set to C('*') to target all devices instead of an explicit list.
    type: str
  app_code:
    description: Application code the rule belongs to (e.g. C(lgm)).
    type: str
  actions:
    description:
      - Notification actions to attach to the rule on creation. Each item takes
        C(action_type) (C(email) or C(sms)), C(action) (the email address or
        phone number), C(enable), and C(reminder_interval) (minutes, from 1 to 10000, 10 when
        you leave it out).
      - Actions are added to a new rule, and to an existing rule that has none. The task warns
        when they differ from the ones of an existing rule, and doesn't change them.
    type: list
    elements: dict
  project_tag:
    description:
      - Not used. Percepxion takes the project from the account you sign in with.
      - Accepted so that playbooks that set it keep working.
    type: str
  tenant_id:
    description: Tenant ID for Project Admin authentication.
    type: str
"""

EXAMPLES = r"""
- name: Alert when port 1 disconnects on a specific device
  lantronix.oob.percepxion_event_rules:
    name: dp-1_disconnected
    device_id:
      - EXAMPLEDEVICEKEY0000000000000001
    conditions:
      - attr_full_name: "Port 1 Status"
        attr_path: "/dgm/telemetry/port:1/status_record/dp_info/status"
        operator: changed_with_val
        new_val: "disconnected"
        old_val: "connected"
        next_logical: ""
    actions:
      - action_type: email
        action: netops@example.com
        enable: true
        reminder_interval: 60
    state: present

- name: Disable a rule without deleting it
  lantronix.oob.percepxion_event_rules:
    name: dp-1_disconnected
    enable: false
    state: present

- name: Delete a rule
  lantronix.oob.percepxion_event_rules:
    name: dp-1_disconnected
    state: absent

- name: List all event rules
  lantronix.oob.percepxion_event_rules:
    name: unused
    state: query
  register: rules
"""

RETURN = r"""
name:
  description: The rule name that was acted on.
  returned: always
  type: str
rule_id:
  description: Rule ID from Percepxion, resolved from a post-create search.
  returned: when state is present and the rule exists
  type: str
rules:
  description: All event rules, returned for state=query.
  returned: when state is query
  type: list
  elements: dict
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


def _find_rule(client, name):
    for rule in client.search_all_event_rules():
        if rule.get("name") == name:
            return rule
    return None


def _plain(items, keys):
    """The given keys of each item as text, so that values from a playbook and from the API compare."""
    return [tuple("" if item.get(key) in (None, "null") else str(item.get(key)).lower() for key in keys) for item in items or []]


def _check_existing(module, client, rule):
    """Whether the rule still needs the actions, because it has none.

    Conditions and other actions are set when a rule is created. Warn when the playbook asks for others.
    """
    name = module.params["name"]
    keys = ("attr_path", "operator", "new_val", "old_val", "next_logical")
    wanted = module.params.get("conditions")
    differs = []
    if wanted and _plain(wanted, keys) != _plain(rule.get("conditions"), keys):
        differs.append("conditions")
    actions, found = module.params.get("actions"), None
    if actions:
        found = client.get_rule_actions(name)
        if found and sorted(_plain(actions, ("action_type", "action"))) != sorted(_plain(found, ("action_type", "action"))):
            differs.append("actions")
    if differs:
        module.warn("The {0} of event rule '{1}' differ from the ones in Percepxion and were not changed. To change "
                    "them, delete the rule with state=absent and create it again.".format(" and ".join(differs), name))
    return bool(actions) and not found


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent", "query"]),
            enable=dict(type="bool", default=True),
            conditions=dict(type="list", elements="dict"),
            device_id=dict(type="list", elements="str"),
            smart_group_id=dict(type="list", elements="str"),
            device_search=dict(type="str"),
            app_code=dict(type="str"),
            actions=dict(type="list", elements="dict"),
        ),
        supports_check_mode=True,
        mutually_exclusive=[["device_id", "smart_group_id", "device_search"]],
    )

    # Percepxion checks the actions after it created the rule, which would then notify nobody.
    for action in module.params["actions"] or []:
        action.setdefault("reminder_interval", 10)
        try:
            action["reminder_interval"] = int(action["reminder_interval"])
        except (TypeError, ValueError):
            action["reminder_interval"] = 0
        if not 1 <= action["reminder_interval"] <= 10000:
            module.fail_json(msg="reminder_interval of an action takes a number of minutes from 1 to 10000")

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    name = module.params["name"]
    state = module.params["state"]

    try:
        if state == "query":
            module.exit_json(changed=False, name=name, rules=client.search_all_event_rules())

        existing = _find_rule(client, name)
        changed = False
        rule_id = existing.get("id") if existing else None

        if state == "absent":
            if existing:
                changed = True
                if not module.check_mode:
                    client.delete_event_rule(name)
            module.exit_json(changed=changed, name=name)

        # state == present
        if not existing:
            if not module.params.get("conditions"):
                module.fail_json(msg="conditions is required when creating a new event rule")
            if not any(module.params.get(key) for key in ("device_id", "smart_group_id", "device_search")):
                module.fail_json(msg="Set device_id, smart_group_id or device_search when creating a new event rule, "
                                     "so that it watches something")
            changed = True
            if not module.check_mode:
                client.create_event_rule(
                    name=name,
                    conditions=module.params["conditions"],
                    enable=module.params["enable"],
                    device_id=module.params.get("device_id"),
                    smart_group_id=module.params.get("smart_group_id"),
                    device_search=module.params.get("device_search"),
                    app_code=module.params.get("app_code"),
                )
                created = _find_rule(client, name)
                rule_id = created.get("id") if created else None
                if module.params.get("actions"):
                    client.create_rule_action(rule_name=name, details=module.params["actions"])
        else:
            if _check_existing(module, client, existing):
                changed = True
                if not module.check_mode:
                    client.create_rule_action(rule_name=name, details=module.params["actions"])
            if bool(existing.get("enable")) != bool(module.params["enable"]):
                changed = True
                if not module.check_mode:
                    client.update_event_rule(
                        rule_id=existing["id"],
                        name=name,
                        enable=module.params["enable"],
                    )

        result = dict(changed=changed, name=name)
        if rule_id:
            result["rule_id"] = rule_id
        module.exit_json(**result)

    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))


if __name__ == "__main__":
    main()
