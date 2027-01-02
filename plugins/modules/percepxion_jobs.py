#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: percepxion_jobs
short_description: Run a CLI command on devices as a Percepxion job, and manage jobs
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Creates a Percepxion job that sends one CLI command to a list of devices, or turns on,
    turns off or deletes a job that exists.
  - C(state=query) returns the state and the output of the job on each device, without changing anything.
  - Jobs are matched by name. Percepxion allows several jobs with the same name. The newest
    one counts, and C(state=absent) deletes all of them.
options:
  name:
    description: Job name.
    type: str
    required: true
  job_type:
    description: Type of job to create.
    type: str
    default: command
    choices: [command]
  command:
    description:
      - CLI command to send. Required to create a job.
      - It can't contain a single quote.
    type: str
    version_added: "1.9.0"
  device_ids:
    description: Percepxion device IDs to send the command to. Required to create a job.
    type: list
    elements: str
    version_added: "1.9.0"
  description:
    description: Description of a new job.
    type: str
    version_added: "1.9.0"
  enabled:
    description: Whether the job is on. Devices run a job only while it's on.
    type: bool
    default: true
  state:
    description:
      - C(present) ensures that a job with this name exists and is on or off as O(enabled) says.
        The command and the devices of a job that exists are not changed.
      - C(absent) deletes the job.
      - C(query) returns the job, and its state and output on each device.
    type: str
    default: present
    choices: [present, absent, query]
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
- name: Read the configuration summary of two units
  lantronix.oob.percepxion_jobs:
    name: sysconfig-2027-01
    command: show sysconfig
    device_ids:
      - 00204A0000000000000000000000EXMP
      - 00204A0000000000000000000001EXMP

- name: Wait until both units have finished
  lantronix.oob.percepxion_jobs:
    name: sysconfig-2027-01
    state: query
  register: result
  until: result.job_group.status == "Completed"
  retries: 20
  delay: 30

- name: Show what each unit printed
  ansible.builtin.debug:
    msg: "{{ item.output }}"
  loop: "{{ result.job_logs }}"
  loop_control:
    label: "{{ item.device_name }}"

- name: Turn a job off
  lantronix.oob.percepxion_jobs:
    name: sysconfig-2027-01
    enabled: false
"""

RETURN = r"""
job_group_id:
  description: Job ID.
  returned: when the job exists or was created
  type: str
job_group:
  description: The job as Percepxion returns it. Empty when there is no job with this name.
  returned: when state is query
  type: dict
job_logs:
  description:
    - The state of the job on each device.
    - For a CLI command, C(output) is what the device printed, or null until the device has answered,
      and C(output_error) is C(No Error) or the reason the command could not run.
  returned: when state is query
  type: list
  elements: dict
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.percepxion_client import PercepxionClient, cli_command_problem
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError
from ansible_collections.lantronix.oob.plugins.module_utils.slc_groups import clean_output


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
            job_type=dict(type="str", default="command", choices=["command"]),
            command=dict(type="str"),
            device_ids=dict(type="list", elements="str"),
            description=dict(type="str"),
            enabled=dict(type="bool", default=True),
            state=dict(type="str", default="present", choices=["present", "absent", "query"]),
        ),
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = _make_client(connection, module)

    name = module.params["name"]
    state = module.params["state"]
    enabled = module.params["enabled"]

    try:
        groups = client.search_job_groups(name)
        ids = [g["id"] for g in groups]
        result = dict(changed=False)
        if ids:
            result["job_group_id"] = ids[0]

        if state == "query":
            result["job_group"] = groups[0] if groups else {}
            result["job_logs"] = client.search_jobs(ids[0]) if groups else []
            if result["job_logs"] and groups[0].get("subtype") == "cli":
                found = client.search_cli_results(ids[0], [job["device_id"] for job in result["job_logs"]])
                for job in result["job_logs"]:
                    answer = found.get(job["device_id"]) or {}
                    job["output"] = clean_output(answer.get("results")) if answer else None
                    job["output_error"] = answer.get("error")
        elif state == "absent":
            result["changed"] = bool(ids)
            if ids and not module.check_mode:
                client.delete_job_groups(ids)
        elif groups:
            result["changed"] = bool(groups[0].get("enable")) != enabled
            if result["changed"] and not module.check_mode:
                client.enable_job_groups(ids[:1], enabled=enabled)
        else:
            missing = [key for key in ("command", "device_ids") if not module.params[key]]
            if missing:
                module.fail_json(msg="There is no job named '{0}'. To create it, set {1}.".format(name, " and ".join(missing)))
            problem = cli_command_problem(module.params["command"])
            if problem:
                module.fail_json(msg=problem)
            result["changed"] = True
            if not module.check_mode:
                result["job_group_id"] = client.create_cli_job(
                    module.params["device_ids"], module.params["command"], name,
                    description=module.params["description"] or "", enable=enabled)
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    module.exit_json(**result)


if __name__ == "__main__":
    main()
