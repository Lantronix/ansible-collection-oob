#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_sessions
short_description: List or end user sessions on an SLC9000
version_added: "1.9.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Lists the web, web terminal and REST API sessions on an SLC9000, or ends some of them.
notes:
  - SSH and Telnet logins are not in this list, so this module can't end them.
options:
  state:
    description:
      - C(query) returns the sessions.
      - C(absent) ends the sessions that O(session_ids) or O(all_except) selects.
    type: str
    default: query
    choices: [query, absent]
  session_ids:
    description: IDs of the sessions to end.
    type: list
    elements: str
  all_except:
    description:
      - Users whose sessions stay open. The sessions of every other user are ended.
      - The sessions of C(ansible_user) always stay open, because one of them is the session of this task.
    type: list
    elements: str
"""

EXAMPLES = r"""
- name: See who is signed in
  lantronix.oob.slc_sessions:
  register: result

- name: End every session except the ones of two users
  lantronix.oob.slc_sessions:
    state: absent
    all_except:
      - secops-breakglass
      - netops-oncall
"""

RETURN = r"""
sessions:
  description: The sessions found before any was ended.
  returned: always
  type: list
  elements: dict
  sample:
    - id: 7
      session_type: Web
      username: jdoe
      login_time: "2027-01-02T07:16:16Z"
      remote_ip: 192.0.2.50
      idle_time: 12
terminated:
  description: The sessions that were ended, or would be in check mode.
  returned: when state is absent
  type: list
  elements: dict
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError, AnsibleLantronixNotFoundError


def main():
    module = AnsibleModule(
        argument_spec=dict(
            state=dict(type="str", default="query", choices=["query", "absent"]),
            session_ids=dict(type="list", elements="str"),
            all_except=dict(type="list", elements="str"),
        ),
        mutually_exclusive=[("session_ids", "all_except")],
        required_if=[("state", "absent", ("session_ids", "all_except"), True)],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        sessions = client.get_sessions()
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    if module.params["state"] == "query":
        module.exit_json(changed=False, sessions=sessions)

    if module.params["all_except"] is not None:
        operator = connection.get_option("remote_user")
        if not operator:
            module.fail_json(msg="all_except needs ansible_user, so that it doesn't end the session it runs in")
        keep = set(module.params["all_except"] + [operator])
        selected = [s for s in sessions if s.get("username") not in keep]
    else:
        selected = [s for s in sessions if str(s.get("id")) in module.params["session_ids"]]

    terminated, failed = [], []
    for session in selected:
        if not module.check_mode:
            try:
                client.delete_session(session["id"])
            except AnsibleLantronixNotFoundError:
                continue  # it ended on its own
            except AnsibleLantronixError as exc:
                failed.append("{0} ({1}): {2}".format(session.get("id"), session.get("username"), exc))
                continue
        terminated.append(session)

    result = dict(changed=bool(terminated), sessions=sessions, terminated=terminated)
    if failed:
        module.fail_json(msg="These sessions could not be ended: {0}".format("; ".join(failed)), **result)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
