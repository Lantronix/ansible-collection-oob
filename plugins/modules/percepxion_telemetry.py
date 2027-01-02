#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_telemetry
short_description: Read device telemetry from Percepxion, or turn it on and off
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - When C(start_time) and C(end_time) are provided, returns historical telemetry
    data for a single metric over the time range.
  - When no time range is provided, returns current telemetry stats for the listed
    metrics.
  - With C(state=enabled) or C(state=disabled), chooses which telemetry items Percepxion collects from the device.
    Items you don't name stay as they are.
notes:
  - Historical queries support only a single metric per call. When multiple metrics
    are listed and a time range is given, only the first metric is queried.
  - Percepxion has values only for the telemetry items turned on for the device, and a newly
    registered device has none. Turn them on with C(state=enabled).
options:
  device_id:
    description: Percepxion device ID to query.
    type: str
    required: true
  state:
    description:
      - C(query) returns values and changes nothing.
      - C(enabled) turns on the items in O(metrics), or every item the device has when O(metrics) is not set.
      - C(disabled) turns them off.
    type: str
    default: query
    choices: [query, enabled, disabled]
    version_added: "1.9.0"
  interval:
    description:
      - Seconds between two reports of the device, from 30 to 86400. Used with C(state=enabled).
      - Omit to keep the interval the device has.
    type: int
    version_added: "1.9.0"
  metrics:
    description:
      - Telemetry items to retrieve, or to turn on or off. Required when C(state=query).
      - C(cpu), C(memory) and C(temperature) stand for the device's C(resource_cpu),
        C(resource_memory) and C(internal_temp) items.
      - Any other device item goes by its own name, such as C(uptime) or C(eth1_link), and an item
        of a device port as C(port:3/status).
      - A full Percepxion item name, such as C(telemetry/cm/status_record/status/uptime), works too.
    type: list
    elements: str
  start_time:
    description: ISO 8601 start timestamp for historical queries.
    type: str
  end_time:
    description: ISO 8601 end timestamp for historical queries.
    type: str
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
- name: Get current telemetry stats
  lantronix.oob.percepxion_telemetry:
    device_id: dev-001
    metrics:
      - cpu
      - memory
      - temperature
  register: result

- name: Collect all telemetry from a device
  lantronix.oob.percepxion_telemetry:
    device_id: 00204A0000000000000000000000EXMP
    state: enabled

- name: Get temperature history for past 24 hours
  lantronix.oob.percepxion_telemetry:
    device_id: dev-001
    metrics:
      - temperature
    start_time: "2026-04-27T00:00:00Z"
    end_time: "2026-04-28T00:00:00Z"
  register: result
"""

RETURN = r"""
stats:
  description:
    - Current telemetry values, keyed by the names in O(metrics). Percepxion returns values as text.
    - A metric that has no value in Percepxion is left out, with a warning.
  returned: when start_time and end_time are not provided
  type: dict
history:
  description: >
    Historical telemetry object keyed by metric name. Contains C(name) and C(devices)
    where each device entry has a C(points) list of time-series data. Present when time range given.
  returned: when start_time and end_time are provided
  type: dict
items_changed:
  description: Names of the telemetry items that were turned on or off, or would be in check mode.
  returned: when state is enabled or disabled
  type: list
  elements: str
"""

import re

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient, takes_changes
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


ALIASES = {
    "cpu": "telemetry/cm/status_record/status/resource_cpu",
    "memory": "telemetry/cm/status_record/status/resource_memory",
    "temperature": "telemetry/cm/status_record/status/internal_temp",
}
PORT_ITEM = re.compile(r"^(port:\d+)/([^/]+)$")


def _full_name(metric, names=()):
    """The Percepxion item name for a metric, or None when it's in none of the names given."""
    if metric in ALIASES:
        return ALIASES[metric]
    if metric.startswith("telemetry/"):
        return metric
    port = PORT_ITEM.match(metric)
    if port:
        return "telemetry/{0}/status_record/dp_info/{1}".format(*port.groups())
    for name in names:
        if name.startswith("telemetry/cm/") and name.rsplit("/", 1)[-1] == metric:
            return name
    return None


def choose_items(module, client, device_id):
    """Turn telemetry items on or off. Returns what the module returns."""
    turn_on = module.params["state"] == "enabled"
    interval = module.params["interval"]
    if interval is not None and not 30 <= interval <= 86400:
        module.fail_json(msg="interval takes a number of seconds from 30 to 86400")
    device = client.get_device(device_id)
    if not device:
        module.fail_json(msg="Your Percepxion account sees no device with the ID {0}.".format(device_id))
    if not takes_changes(device):
        module.fail_json(msg="{0} has to connect to Percepxion first, and report its status once. Try again in a few minutes."
                         .format(device.get("device_name") or device_id))
    selection, current_interval = client.get_telemetry_selection(device_id)
    if not selection:
        module.fail_json(msg="Percepxion lists no telemetry items for {0}.".format(device.get("device_name") or device_id))

    names = list(selection)
    if module.params["metrics"] is not None:
        names = [_full_name(metric, selection) for metric in module.params["metrics"]]
        unknown = [metric for metric, name in zip(module.params["metrics"], names) if name not in selection]
        if unknown:
            module.fail_json(msg="This device has no telemetry item named: {0}".format(", ".join(unknown)))
    changes = sorted(name for name in set(names) if selection[name] != turn_on)
    interval = interval if interval is not None and turn_on else current_interval
    changed = bool(changes) or interval != current_interval
    if changed and not module.check_mode:
        client.save_telemetry_selection(device, dict(selection, **dict.fromkeys(changes, turn_on)), interval)
    return dict(changed=changed, items_changed=changes)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            project_tag=dict(type="str"),
            tenant_id=dict(type="str"),
            device_id=dict(type="str", required=True),
            state=dict(type="str", default="query", choices=["query", "enabled", "disabled"]),
            interval=dict(type="int"),
            metrics=dict(type="list", elements="str"),
            start_time=dict(type="str"),
            end_time=dict(type="str"),
        ),
        required_together=[("start_time", "end_time")],
        required_if=[("state", "query", ["metrics"])],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    device_id = module.params["device_id"]
    metrics = module.params["metrics"]
    start_time = module.params.get("start_time")
    end_time = module.params.get("end_time")

    try:
        if module.params["state"] != "query":
            module.exit_json(**choose_items(module, client, device_id))
            return
        if start_time and end_time:
            name = _full_name(metrics[0]) or _full_name(metrics[0], client.get_telemetry_stats(device_id))
            if name is None:
                module.fail_json(msg="Percepxion has no telemetry item named {0} for this device. Check that the item "
                                     "is turned on for the device in Percepxion.".format(metrics[0]))
                return
            result = client.get_telemetry_history(device_id, name, start_time, end_time)
            module.exit_json(changed=False, history=result.get("history", {}))
            return
        values = client.get_telemetry_stats(device_id)
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))
        return

    found = {metric: _full_name(metric, values) for metric in metrics}
    stats = {metric: values[name] for metric, name in found.items() if name in values}
    missing = [metric for metric in metrics if metric not in stats]
    if not values:
        module.warn("No telemetry is turned on for this device in Percepxion, so there are no values. Use state=enabled to turn it on.")
    elif missing:
        module.warn("Percepxion has no value for: {0}".format(", ".join(missing)))
    module.exit_json(changed=False, stats=stats)


if __name__ == "__main__":
    main()
