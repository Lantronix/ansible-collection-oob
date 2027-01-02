#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_settings
short_description: Read and enforce settings on an SLC9000
version_added: "1.9.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Sets LDAP, RADIUS, TACACS+, SNMP, syslog, SSH, date and time, web server, device port and other settings.
  - Compares your values with the ones on the SLC and saves only the ones that differ. Settings you
    don't name stay as they are.
  - Checks names, allowed values, ranges and lengths against what the SLC reports, also in check mode,
    and reads the settings again after saving them.
  - To see which settings a group has, read it with O(groups).
notes:
  - The SLC saves each group on its own. When it refuses one group, the others are still saved. The task
    then fails, and RV(changes) lists what was saved.
  - The account needs Firmware and Configurations rights on the SLC.
  - Remote authentication can lock you out of the SLC. Keep a working local account while you change the
    C(ldap), C(radius) and C(tacacs) groups.
  - Use M(lantronix.oob.slc_network) to change the address of the interface you connect to.
options:
  settings:
    description:
      - The settings to enforce, as groups with their fields.
      - Common groups are C(ldap), C(radius), C(tacacs), C(snmp), C(servlog) (system log and syslog servers),
        C(servssh), C(servtelnet), C(date) and C(web).
      - Each device port has its own groups, such as C(dpgen3) (discovery and network access), C(dpdata3) (baud rate
        and other serial settings) and C(dplog3) (logging) for port 3. With O(ports), write C(dpgen), C(dpdata) or C(dplog).
      - Leave out the group name in a field name, so C(enablelogins) in C(servssh) instead of C(servssh_enablelogins).
        Both work.
      - Use C(true) and C(false) for a field that takes C(Enable) and C(Disable).
    type: dict
  secrets:
    description:
      - Passwords, shared secrets, SNMP communities and keys, written like O(settings). Ansible keeps these values
        out of its output and logs.
      - The SNMP communities are C(readonly), C(readwrite) and C(trap) in the C(snmp) group.
      - A field that holds a secret is refused in O(settings).
    type: dict
  ports:
    description: Device ports that get the C(dpgen), C(dpdata) and C(dplog) settings.
    type: list
    elements: int
  groups:
    description:
      - Return these groups with their values, labels and limits. Nothing is changed.
      - Secrets are left out of the result.
    type: list
    elements: str
"""

EXAMPLES = r"""
- name: See the SSH and syslog settings and their allowed values
  lantronix.oob.slc_settings:
    groups: [servssh, servlog]
  register: current

- name: Enforce TACACS+, syslog and SSH settings
  lantronix.oob.slc_settings:
    settings:
      tacacs:
        enabled: true
        server1: 192.0.2.10
        encrypt: true
      servlog:
        syslogserver1: 192.0.2.20
        authentication: Info
      servssh:
        legacyalgos: false
        minutes: 15
    secrets:
      tacacs:
        secret: "{{ vault_tacacs_secret }}"

- name: Use SNMPv3 only
  lantronix.oob.slc_settings:
    settings:
      snmp:
        enableagent: true
        enablev1: false
        enablev2: false
        enablev3: true
        security: Auth/Encrypt
        authwith: SHA2_256
        encryptwith: AES256
        v3rousername: monitoring
    secrets:
      snmp:
        v3ropass: "{{ vault_snmp_pass }}"
        v3rophrase: "{{ vault_snmp_phrase }}"

- name: Turn on discovery and local logging on ports 1 to 16
  lantronix.oob.slc_settings:
    ports: "{{ range(1, 17) | list }}"
    settings:
      dpgen:
        discovery: true
      dplog:
        locallogging: true
"""

RETURN = r"""
changes:
  description: Settings that were changed, or would be in check mode. The values of secrets are not shown.
  returned: when O(settings) or O(secrets) is set
  type: list
  elements: dict
  sample:
    - group: servssh
      field: minutes
      before: "5"
      after: "15"
settings:
  description:
    - The groups you asked for. Each field has its C(value) and C(label), and where they apply C(choices),
      C(minimum), C(maximum) and C(max_length).
    - A field with C(secret) set to true has no value, and C(is_set) tells whether it has one on the SLC.
  returned: when O(groups) is set
  type: dict
  sample:
    servssh:
      minutes:
        label: Timeout in Minutes
        value: "5"
        minimum: 0
        maximum: 30
"""

import re
import time

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import ConnectionDropped, SLC9Client
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError

PORT_GROUPS = ("dpgen", "dpdata", "dplog")
HIDDEN = "(secret)"
# Secrets that the SLC reports as plain text fields: SNMP communities, NTP keys and private key files.
SECRET_NAME = re.compile(r"^snmp_(readonly|readwrite|trap)$|password$|_server\d+key$|_(key|localkeyfile|keyfileforagent)$")
# Setting one of these starts an action. The SLC doesn't keep the value.
ACTIONS = re.compile(r"^dpgen\d+_zerocounters$|^out\d+_reboot$")


class SettingError(Exception):
    """A setting that the SLC doesn't have or wouldn't accept."""


def is_secret(field):
    return field.get("record_ui_control") == "password" or (
        not field.get("record_possible_values") and bool(SECRET_NAME.search(field["name"])))


def short_name(group, name):
    return name[len(group) + 1:] if name.startswith(group + "_") else name


def to_text(value, field, label):
    """The value as the SLC writes it. Raises SettingError when the SLC wouldn't accept it."""
    choices = field.get("record_possible_values") or []
    if isinstance(value, bool):
        # YAML reads an unquoted Off, On, Yes or No as true or false.
        names = ("Enable", "On", "Yes") if value else ("Disable", "Off", "No")
        text = next((name for name in names if name in choices), None)
        if text is None:
            raise SettingError("{0} doesn't take true or false".format(label))
        return text
    if isinstance(value, (dict, list)):
        raise SettingError("{0} takes one value, not a list or dictionary".format(label))
    text = "" if value is None else str(value)
    if choices and field.get("record_ui_control") != "checkbox":
        match = next((choice for choice in choices if choice.lower() == text.lower()), None)
        if match is None:
            raise SettingError("{0} takes one of: {1}".format(label, ", ".join(choices)))
        return match
    if field.get("record_type") == "integer":
        low, high = field.get("record_range_minimum"), field.get("record_range_maximum")
        if not re.match(r"^-?\d+$", text):
            raise SettingError("{0} takes a whole number".format(label))
        if low is not None and high is not None and not low <= int(text) <= high:
            raise SettingError("{0} takes a number from {1} to {2}".format(label, low, high))
        return str(int(text))
    if field.get("record_length") and len(text) > field["record_length"]:
        raise SettingError("{0} takes at most {1} characters".format(label, field["record_length"]))
    return text


def expand(settings, ports):
    """{group: fields} with dpgen, dpdata and dplog written out for each port."""
    found = {}
    for group, fields in (settings or {}).items():
        if not isinstance(fields, dict):
            raise SettingError("{0} needs a dictionary of fields".format(group))
        if group in PORT_GROUPS:
            if not ports:
                raise SettingError("{0} needs ports, or a port number in its name, such as {0}3".format(group))
            names = ["{0}{1}".format(group, port) for port in ports]
        else:
            names = [group]
        for name in names:
            found.setdefault(name, {}).update(fields)
    return found


def find_field(fields, group, name):
    for full in ("{0}_{1}".format(group, name), name):
        if full in fields:
            return fields[full]
    raise SettingError("{0} has no field {1}. It has: {2}".format(
        group, name, ", ".join(sorted(short_name(group, key) for key in fields))))


def wanted_values(current, settings, secrets):
    """{(group, field name): text} for everything that was asked for."""
    wanted = {}
    for source, secret_source in ((settings, False), (secrets, True)):
        for group, fields in source.items():
            for name, value in fields.items():
                field = find_field(current[group], group, name)
                label = "{0}.{1}".format(group, short_name(group, field["name"]))
                if is_secret(field) != secret_source:
                    raise SettingError("{0} holds a secret. Set it in secrets.".format(label) if not secret_source
                                       else "{0} doesn't hold a secret. Set it in settings.".format(label))
                if field.get("record_ui_control") == "label":
                    raise SettingError("{0} can only be read".format(label))
                if (group, field["name"]) in wanted:
                    raise SettingError("{0} is set twice".format(label))
                wanted[(group, field["name"])] = to_text(value, field, label)
    return wanted


def read_groups(client, groups):
    try:
        current = client.get_settings(groups)
    except AnsibleLantronixError as exc:
        unknown = re.search(r"invalid name '([^']*)'", str(exc))
        if unknown:
            raise SettingError("this SLC has no settings group named: {0}".format(unknown.group(1)))
        raise
    missing = [name for name in groups if name not in current]
    if missing:
        raise SettingError("this SLC has no settings group named: {0}".format(", ".join(missing)))
    return current


def read_back(client, groups, dropped):
    """The settings after a save. Saving some of them restarts a service, and the SLC is away for a moment."""
    for attempt in range(6 if dropped else 1):
        if dropped:
            time.sleep(5)
        try:
            return read_groups(client, groups)
        except AnsibleLantronixError as exc:
            error = exc
    raise error


def describe(current):
    """The groups as the module returns them."""
    result = {}
    for group, fields in current.items():
        result[group] = {}
        for name, field in fields.items():
            entry = {"label": field.get("record_name") or ""}
            if is_secret(field):
                entry.update(secret=True, is_set=bool(field.get("value")))
            else:
                entry["value"] = field.get("value")
            for key, source in (("choices", "record_possible_values"), ("minimum", "record_range_minimum"),
                                ("maximum", "record_range_maximum"), ("max_length", "record_length")):
                if field.get(source) is not None and not (key == "max_length" and "choices" in entry):
                    entry[key] = field[source]
            result[group][short_name(group, name)] = entry
    return result


def enforce(module, client):
    settings = expand(module.params["settings"], module.params["ports"])
    secrets = expand(module.params["secrets"], module.params["ports"])
    groups = sorted(set(settings) | set(secrets))
    if not groups:
        module.exit_json(changed=False, changes=[])
    current = read_groups(client, groups)
    wanted = wanted_values(current, settings, secrets)

    def value(state, key):
        return state[key[0]][key[1]].get("value") or ""

    def changes_in(keys, after):
        return [{"group": key[0], "field": short_name(*key),
                 "before": HIDDEN if is_secret(current[key[0]][key[1]]) else value(current, key),
                 "after": HIDDEN if is_secret(current[key[0]][key[1]]) else after(key)} for key in keys]

    different = [key for key in sorted(wanted) if value(current, key) != wanted[key]]
    changes = changes_in(different, wanted.get)
    if module.check_mode or not different:
        module.exit_json(changed=bool(different), changes=changes)

    records = [{"name": group, "field": [{"name": key[1], "value": wanted[key]} for key in different if key[0] == group]}
               for group in groups if any(key[0] == group for key in different)]
    refused, dropped = None, False
    try:
        client.save_config(records)
    except ConnectionDropped:
        dropped = True
    except AnsibleLantronixError as exc:
        refused = str(exc)

    try:
        after = read_back(client, sorted(set(key[0] for key in different)), dropped)
    except AnsibleLantronixError as exc:
        module.fail_json(changed=True, changes=changes, msg="{0} The settings can't be read back: {1}".format(
            "The SLC refused settings: {0}.".format(refused) if refused else "The SLC took the settings.", exc))

    saved = [key for key in different if value(after, key) != value(current, key)
             or (ACTIONS.match(key[1]) and not refused)]
    unsaved = [key for key in different if key not in saved]
    changes = changes_in(saved, lambda key: value(after, key))
    for key in saved:
        if value(after, key) != wanted[key] and not ACTIONS.match(key[1]):
            module.warn("The SLC saved {0}.{1} in another form than the one you gave, so this task reports a change "
                        "each time. Use the value that the SLC shows.".format(key[0], short_name(*key)))
    if refused or unsaved:
        names = ", ".join("{0}.{1}".format(key[0], short_name(*key)) for key in unsaved)
        module.fail_json(changed=bool(saved), changes=changes, msg="The SLC didn't save {0}. {1}".format(
            names or "all settings", refused or "It gave no reason.").strip())
    module.exit_json(changed=True, changes=changes)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            settings=dict(type="dict"),
            secrets=dict(type="dict", no_log=True),
            ports=dict(type="list", elements="int"),
            groups=dict(type="list", elements="str"),
        ),
        required_one_of=[("settings", "secrets", "groups")],
        mutually_exclusive=[("groups", "settings"), ("groups", "secrets"), ("groups", "ports")],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        if module.params["groups"]:
            module.exit_json(changed=False, settings=describe(read_groups(client, module.params["groups"])))
        enforce(module, client)
    except (SettingError, AnsibleLantronixError) as exc:
        module.fail_json(msg=str(exc))


if __name__ == "__main__":
    main()
