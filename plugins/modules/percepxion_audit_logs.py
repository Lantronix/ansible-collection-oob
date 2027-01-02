#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_audit_logs
short_description: Query audit logs from the Percepxion platform
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Returns the device audit log, the user audit log, or the access log of one
    device from Percepxion. Read-only; always C(changed=False).
options:
  log_type:
    description:
      - C(device) returns platform-level device audit events.
      - C(user) returns user account audit events.
      - C(access) downloads the terminal access log for C(device_id).
    type: str
    required: true
    choices: [device, user, access]
  device_id:
    description: Device ID for access log download. Required when C(log_type=access).
    type: str
  start_time:
    description: Only entries from this ISO 8601 time on. Used when O(log_type) is C(device) or C(user).
    type: str
  end_time:
    description: Only entries up to this ISO 8601 time. Used when O(log_type) is C(device) or C(user).
    type: str
  limit:
    description: Maximum number of log entries to return, newest first.
    type: int
    default: 100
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
- name: Retrieve recent device audit events
  lantronix.oob.percepxion_audit_logs:
    log_type: device
    limit: 50
  register: result

- name: Retrieve user audit events in a time window
  lantronix.oob.percepxion_audit_logs:
    log_type: user
    start_time: "2026-04-01T00:00:00Z"
    end_time: "2026-04-30T23:59:59Z"

- name: Download access log for a device
  lantronix.oob.percepxion_audit_logs:
    log_type: access
    device_id: dev-001
  register: result
"""

RETURN = r"""
audit_logs:
  description: List of audit log entries. Present for C(log_type=device) and C(log_type=user).
  returned: when log_type is device or user
  type: list
  elements: dict
log_content:
  description: Raw access log text returned by the platform. Present for C(log_type=access).
  returned: when log_type is access
  type: str
"""

import datetime
import re

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError

# Percepxion refuses to page further than this.
USER_LOG_MAX = 10000


def _make_client(connection, module):
    tenant_id = module.params.get("tenant_id") or connection.get_tenant_id()
    project_tag = module.params.get("project_tag") or connection.get_project_tag()
    return PercepxionClient(
        host=connection.get_api_host(),
        token=connection.get_token(),
        csrf_token=connection.get_csrf_token(),
        project_tag=project_tag,
        tenant_id=tenant_id,
        verify_ssl=connection.get_verify(),
        renew=connection.renew_token,
    )


def _when(text, option=None):
    """An ISO 8601 time as a UTC datetime. A time without a zone counts as UTC."""
    match = re.match(r"^(\d{4}-\d\d-\d\d)(?:[T ](\d\d:\d\d)(?::(\d\d))?(?:\.\d+)?)?\s*(Z|[+-]\d\d:?\d\d)?$", text or "")
    if not match:
        raise ValueError("{0} is not an ISO 8601 time: {1!r}".format(option or "timestamp", text))
    day, minute, second, zone = match.groups()
    when = datetime.datetime.strptime("{0} {1}:{2}".format(day, minute or "00:00", second or "00"), "%Y-%m-%d %H:%M:%S")
    if zone and zone != "Z":
        digits = zone[1:].replace(":", "")
        offset = datetime.timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
        when = when - offset if zone[0] == "+" else when + offset
    return when


def _user_entries(module, client, start, end, limit):
    """User audit entries of the time window, newest first. The API can neither filter nor sort them by time."""
    entries = client.search_user_audit_logs(USER_LOG_MAX)
    if len(entries) >= USER_LOG_MAX:
        module.warn("The user audit log has more than {0} entries. Percepxion returned the first {0}, in no particular order, "
                    "so entries may be missing.".format(USER_LOG_MAX))
    dated = [(_when(entry.get("timestamp")), entry) for entry in entries]
    dated = [item for item in dated if not (start and item[0] < start) and not (end and item[0] > end)]
    dated.sort(key=lambda item: item[0], reverse=True)
    return [entry for dummy, entry in dated[:limit]]


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            log_type=dict(type="str", required=True, choices=["device", "user", "access"]),
            device_id=dict(type="str"),
            start_time=dict(type="str"),
            end_time=dict(type="str"),
            limit=dict(type="int", default=100),
        ),
        required_if=[("log_type", "access", ["device_id"])],
        supports_check_mode=True,
    )

    log_type = module.params["log_type"]
    limit = module.params["limit"]
    if limit < 1:
        module.fail_json(msg="limit must be 1 or more")

    window = {}
    for option in ("start_time", "end_time"):
        try:
            window[option] = _when(module.params[option], option) if module.params[option] else None
        except ValueError as exc:
            module.fail_json(msg=str(exc))

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    try:
        if log_type == "access":
            module.exit_json(changed=False, log_content=client.download_device_log(module.params["device_id"]) or "")
            return
        if log_type == "device":
            dates = dict((key, when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else None) for key, when in window.items())
            entries = client.search_audit_logs(limit=limit, **dates)
        else:
            entries = _user_entries(module, client, window["start_time"], window["end_time"], limit)
    except (AnsibleLantronixError, ValueError) as exc:
        module.fail_json(msg=str(exc))
        return
    module.exit_json(changed=False, audit_logs=entries)


if __name__ == "__main__":
    main()
