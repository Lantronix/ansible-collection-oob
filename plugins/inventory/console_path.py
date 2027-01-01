from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
name: console_path
short_description: Reach devices through their SLC console ports, from NetBox or Nautobot console cables
version_added: "1.8.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Adds each active device whose console port is cabled, in NetBox or Nautobot, to a console server port on
    a Lantronix SLC. The host's address is the SLC's and its port is the SSH port of that console port, so
    playbooks reach the device's command line over its serial console, with no network path to the device.
  - Hosts are placed in C(console_paths), with the connection settings a console session needs, and in a
    group per platform such as C(console_path_cisco_ios).
  - Reads the console cables and the SLC details that the C(netbox-lantronix) plugin or the
    C(nautobot-app-ssot-lantronix) app keeps current from Percepxion. Nothing is written.
  - A cabled device is left out when its SLC isn't synced from Percepxion, when the SLC has no address, or
    when SSH to its console port is turned off. Run C(ansible-inventory -v) to see which devices and why.
  - Uses a YAML configuration file that ends in C(console_path.yml) or C(console_path.yaml).
  - Names from the source of truth are marked unsafe, so Ansible never evaluates them as templates.
notes:
  - C(ansible_user) and C(ansible_password) are the SLC login, which the SLC asks for on the console port's SSH
    port. Set them in group variables for C(console_paths). The plugin never reads or outputs them.
  - When a device asks for its own login on the console, set C(console_path_username) and
    C(console_path_password) as well. A console that is already logged in works with or without them.
  - Turn off Show Lines on Connecting on the SLC for each console port, for example
    C(set deviceport port 1-16 showlines disable). With it on, the SLC replays recent console output to each new
    session, and an old error in that output stops the play.
  - The device login must land in privileged mode. If the device needs an enable password, also set
    C(ansible_become=true), C(ansible_become_method=enable) and C(ansible_become_password).
  - Whoever can edit an SLC's address in the source of truth decides where the SLC login is sent. Keep SSH host
    key checking on and record each SLC's host key for the console SSH ports you use.
  - The inventory says where a console path is cabled, not whether it works now. Run the
    P(lantronix.oob.oob_coverage_gate#role) role before a change.
  - The collection for each device's platform, such as C(cisco.ios), must be installed.
extends_documentation_fragment:
  - ansible.builtin.constructed
  - ansible.builtin.inventory_cache
options:
  plugin:
    description: Marks this file as configuration for this plugin.
    type: str
    required: true
    choices: [lantronix.oob.console_path]
  source:
    description: Source of truth that holds the console cables.
    type: str
    default: netbox
    choices: [netbox, nautobot]
  url:
    description:
      - Base URL of NetBox or Nautobot. Defaults to the E(NETBOX_URL) or E(NAUTOBOT_URL) environment variable.
      - Redirects are refused, so the token is only sent to this address.
    type: str
  token:
    description:
      - API token. Defaults to the E(NETBOX_TOKEN) or E(NAUTOBOT_TOKEN) environment variable.
      - Needs view permission on devices, console ports, console server ports and cables. In NetBox, also on
        IP addresses and on the Lantronix plugin's Percepxion sources and device links.
    type: str
  validate_certs:
    description: Verify the TLS certificate of the source of truth.
    type: bool
    default: true
  timeout:
    description: Seconds to wait for each request.
    type: int
    default: 30
  devices:
    description: Only add devices with these names. Empty adds every device.
    type: list
    elements: str
    default: []
  sites:
    description: Only add devices in these NetBox sites (slugs) or Nautobot locations (names).
    type: list
    elements: str
    default: []
  roles:
    description: Only add devices with these roles (NetBox slugs, Nautobot names).
    type: list
    elements: str
    default: []
  tags:
    description: Only add devices with at least one of these tags (NetBox slugs, Nautobot names).
    type: list
    elements: str
    default: []
  ssh_base_port:
    description:
      - Base for a console port's SSH port, used when the source of truth has no SSH port recorded for it.
        Port 14 is then this number plus 14.
      - NetBox supplies its own base from the Percepxion source, unless you set this.
    type: int
  network_os:
    description:
      - Extra or replacement platform mappings, from a NetBox platform slug or Nautobot network driver to an
        C(ansible_network_os) value. Dashes and underscores are treated the same.
      - C(cisco_ios), C(cisco_xe), C(cisco_nxos), C(arista_eos), C(juniper_junos) and C(lantronix_itmgos) (SLC and
        EMG console managers) are mapped already.
    type: dict
    default: {}
  host_name_suffix:
    description:
      - Text added to each host name, for example C(-console). Use it when the same devices are also in an
        inventory that reaches them over the network, because this plugin changes C(ansible_host).
    type: str
    default: ""
"""

EXAMPLES = r"""
# console_path.yml, with NETBOX_URL and NETBOX_TOKEN set in the environment
plugin: lantronix.oob.console_path

# Nautobot, one location, next to an inventory that reaches the same devices in band
# plugin: lantronix.oob.console_path
# source: nautobot
# sites: [Branch 12]
# host_name_suffix: -console

# group_vars/console_paths.yml
# ansible_user: "{{ vault_slc_user }}"
# ansible_password: "{{ vault_slc_password }}"
# console_path_username: "{{ vault_device_user }}"        # only if the device asks for a login
# console_path_password: "{{ vault_device_password }}"
"""

import ipaddress
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit

from ansible.errors import AnsibleError, AnsibleParserError
from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.urls import open_url
from ansible.plugins.inventory import BaseInventoryPlugin, Cacheable, Constructable
from ansible.utils.unsafe_proxy import wrap_var

try:  # ansible-core 2.19 and later render only templates marked as trusted
    from ansible.template import trust_as_template
except ImportError:
    def trust_as_template(value):
        return value

ENV_NAMES = {"netbox": ("NETBOX_URL", "NETBOX_TOKEN"), "nautobot": ("NAUTOBOT_URL", "NAUTOBOT_TOKEN")}
DEFAULT_SSH_BASE_PORT = 3000
PAGE_SIZE = 200
ID_CHUNK = 50
MAX_PAGES = 2000
PORT_NAME = re.compile(r"^Port-0*([0-9]{1,3})$")
UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
RESERVED_HOST_NAMES = frozenset(("localhost", "localhost.localdomain", "127.0.0.1"))
GROUP = "console_paths"
NETWORK_OS = {
    "cisco_ios": "cisco.ios.ios",
    "cisco_xe": "cisco.ios.ios",
    "cisco_nxos": "cisco.nxos.nxos",
    "arista_eos": "arista.eos.eos",
    "juniper_junos": "junipernetworks.junos.junos",
    "lantronix_itmgos": "lantronix.oob.slc",
}

# An SLC console SSH session prints "Connected to port N." and then passes the serial line through. The device
# stays silent until it gets an Enter. Login prompts are matched only at the end of the output, because the SLC
# replays recent console output on connect and an old prompt in it must not be answered.
CONNECTED_PROMPT = "Connected to port [0-9A-Za-z]+"
USERNAME_PROMPT = "(?:username|login): *$"
PASSWORD_PROMPT = "password: *$"
GROUP_VARS = {
    "ansible_connection": "ansible.netcommon.network_cli",
    "ansible_terminal_initial_prompt":
        "{{ ['" + CONNECTED_PROMPT + "'] + (['" + USERNAME_PROMPT + "', '" + PASSWORD_PROMPT
        + "'] if console_path_username is defined else []) }}",
    "ansible_terminal_initial_answer":
        "{{ [''] + ([console_path_username, console_path_password] if console_path_username is defined else []) }}",
    "ansible_terminal_initial_prompt_checkall": True,
    "ansible_terminal_initial_prompt_newline": True,
    # A serial line is slow, and the SLC holds the session while one of its own jobs uses the port.
    "ansible_command_timeout": 180,
    "ansible_connect_timeout": 60,
    "ansible_buffer_read_timeout": 1,
}


def port_number(name):
    match = PORT_NAME.match(name or "")
    return int(match.group(1)) if match else None


def safe_host_name(value):
    """Inventory host name limited to letters, digits, dot, dash and underscore."""
    return UNSAFE_NAME_CHARS.sub("_", str(value or "")).strip("._-")


def safe_suffix(value):
    return UNSAFE_NAME_CHARS.sub("_", str(value or ""))


def safe_ip(value):
    """Plain IPv4 or IPv6 address without its prefix length, or None. IPv6 zone IDs are rejected."""
    text = str(value or "").split("/", maxsplit=1)[0].strip()
    if not text or "%" in text:
        return None
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return None


def valid_port(value):
    """A TCP port, 0 when SSH to the console port is off, or None when nothing usable is recorded."""
    if isinstance(value, bool):
        return None
    text = str(value if value is not None else "").strip().lower()
    if text == "off":
        return 0
    if not re.match(r"^[0-9]{1,5}$", text) or int(text) > 65535:
        return None
    return int(text)


def platform_key(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def nested(value, key):
    return value.get(key) if isinstance(value, dict) else None


def chunks(items, size=ID_CHUNK):
    items = list(items)
    return [items[i:i + size] for i in range(0, len(items), size)]


def make_path(target, console_port, slc, slc_port, recorded_port, base_port):
    """One console path, with the reason it can't be used, if any."""
    number = port_number(slc_port)
    recorded = valid_port(recorded_port)
    ssh_port = recorded if recorded is not None else (base_port + number if number else None)
    reason = None
    if not slc["synced"]:
        reason = "{0} isn't synced from Percepxion".format(slc["name"])
    elif not slc["host"]:
        reason = "{0} has no address".format(slc["name"])
    elif number is None:
        reason = "{0} port name {1} isn't in the form Port-N".format(slc["name"], slc_port)
    elif ssh_port == 0:
        reason = "SSH is off on {0} {1}".format(slc["name"], slc_port)
    elif not 1 <= ssh_port <= 65535:
        reason = "{0} {1} has no valid SSH port".format(slc["name"], slc_port)
    path = dict(target)
    path.update(console_port=console_port, slc=slc["name"], slc_id=slc["id"], slc_port=slc_port,
                slc_port_number=number, host=slc["host"], ssh_port=ssh_port, reason=reason)
    return path


def netbox_paths(list_all, base_port=None):
    """Console paths from NetBox. list_all(path, params) returns every result of a list endpoint."""
    ports = [p for p in list_all("dcim/console-ports/", [("cabled", "true")])
             if p.get("link_peers_type") == "dcim.consoleserverport" and p.get("link_peers")]
    if not ports:
        return []
    links = dict((nested(ln["device"], "id"), ln) for ln in list_all("plugins/lantronix/links/", [])
                 if ln.get("device"))
    bases = dict((s["id"], s.get("ssh_base_port")) for s in list_all("plugins/lantronix/sources/", []))
    wanted = set(p["device"]["id"] for p in ports) | set(p["link_peers"][0]["device"]["id"] for p in ports)
    devices = {}
    for ids in chunks(sorted(wanted)):
        for device in list_all("dcim/devices/", [("id", i) for i in ids]):
            devices[device["id"]] = device

    paths = []
    for port in sorted(ports, key=lambda p: (p["device"]["id"], p["name"])):
        device = devices.get(port["device"]["id"])
        peer = port["link_peers"][0]
        slc_device = devices.get(peer["device"]["id"])
        if device is None or slc_device is None or nested(device.get("status"), "value") != "active":
            continue
        link = links.get(slc_device["id"]) or {}
        status = link.get("status")
        slc = {
            "id": str(slc_device["id"]),
            "name": slc_device.get("name") or slc_device.get("display"),
            "synced": (nested(status, "value") or status) == "active",
            "host": safe_ip(nested(slc_device.get("primary_ip"), "address")) or safe_ip(link.get("mgmt_ip")),
        }
        ssh_ports = link.get("ssh_ports") if isinstance(link.get("ssh_ports"), dict) else {}
        source_base = bases.get(nested(link.get("source"), "id"))
        target = {
            "device": device.get("name") or device.get("display"),
            "device_id": str(device["id"]),
            "site": nested(device.get("site"), "slug"),
            "role": nested(device.get("role"), "slug"),
            "platform": nested(device.get("platform"), "slug"),
            "tags": [t.get("slug") for t in device.get("tags") or []],
        }
        paths.append(make_path(target, port["name"], slc, peer["name"], ssh_ports.get(str(port_number(peer["name"]))),
                               base_port or source_base or DEFAULT_SSH_BASE_PORT))
    return paths


def nautobot_paths(list_all, base_port=None):
    """Console paths from Nautobot. list_all(path, params) returns every result of a list endpoint."""
    ports = [p for p in list_all("dcim/console-ports/", [("has_cable", "true"), ("depth", 0)])
             if p.get("cable_peer_type") == "dcim.consoleserverport" and nested(p.get("cable_peer"), "id")]
    peers = {}
    for ids in chunks(sorted(set(p["cable_peer"]["id"] for p in ports))):
        for peer in list_all("dcim/console-server-ports/", [("id", i) for i in ids] + [("depth", 0)]):
            peers[peer["id"]] = peer
    wanted = set(p["device"]["id"] for p in ports) | set(p["device"]["id"] for p in peers.values())
    devices = {}
    for ids in chunks(sorted(wanted)):
        for device in list_all("dcim/devices/", [("id", i) for i in ids] + [("depth", 1)]):
            devices[device["id"]] = device

    paths = []
    for port in sorted(ports, key=lambda p: (p["device"]["id"], p["name"])):
        device = devices.get(port["device"]["id"])
        peer = peers.get(port["cable_peer"]["id"])
        slc_device = devices.get(peer["device"]["id"]) if peer else None
        if device is None or slc_device is None or nested(device.get("status"), "name") != "Active":
            continue
        fields = slc_device.get("custom_fields") or {}
        address = slc_device.get("primary_ip4") or slc_device.get("primary_ip6") or {}
        slc = {
            "id": slc_device["id"],
            "name": slc_device.get("name") or slc_device["id"],
            "synced": bool(fields.get("percepxion_device_id")),
            "host": safe_ip(address.get("host") or address.get("address")) or safe_ip(fields.get("lx_mgmt_ip")),
        }
        target = {
            "device": device.get("name") or device["id"],
            "device_id": device["id"],
            "site": nested(device.get("location"), "name"),
            "role": nested(device.get("role"), "name"),
            "platform": nested(device.get("platform"), "network_driver") or nested(device.get("platform"), "name"),
            "tags": [t.get("name") for t in device.get("tags") or []],
        }
        paths.append(make_path(target, port["name"], slc, peer["name"],
                               (peer.get("custom_fields") or {}).get("lx_ssh_port"), base_port or DEFAULT_SSH_BASE_PORT))
    return paths


class InventoryModule(BaseInventoryPlugin, Constructable, Cacheable):

    NAME = "lantronix.oob.console_path"

    def verify_file(self, path):
        return super(InventoryModule, self).verify_file(path) and path.endswith(
            ("console_path.yml", "console_path.yaml"))

    def _credentials(self):
        source = self.get_option("source")
        values = []
        for option, env_name in zip(("url", "token"), ENV_NAMES[source]):
            value = self.get_option(option) or os.environ.get(env_name)
            if not value:
                raise AnsibleParserError("Set the {0} option or the {1} environment variable.".format(option, env_name))
            values.append(value)
        url = re.sub(r"/+$", "", values[0])
        url = re.sub(r"/api$", "", url)
        if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).netloc:
            raise AnsibleParserError("{0} must be a full http or https URL.".format(ENV_NAMES[source][0]))
        return url, values[1]

    def _lister(self):
        source = self.get_option("source")
        url, token = self._credentials()
        scheme = "Bearer" if source == "netbox" and token.startswith("nbt_") else "Token"
        headers = {"Authorization": "{0} {1}".format(scheme, token), "Accept": "application/json"}

        def list_all(path, params):
            results = []
            for dummy in range(MAX_PAGES):
                query = list(params) + [("limit", PAGE_SIZE), ("offset", len(results))]
                page = self._get("{0}/api/{1}?{2}".format(url, path, urlencode(query)), path, headers)
                found = page.get("results") if isinstance(page, dict) else None
                if not isinstance(found, list):
                    raise AnsibleError("{0} answered {1} with something other than a result list".format(source, path))
                results.extend(found)
                # The next link's address is never followed, so the token can't be sent anywhere else.
                if not found or not page.get("next"):
                    return results
            raise AnsibleError("{0} returned more than {1} pages for {2}".format(source, MAX_PAGES, path))
        return list_all

    def _get(self, url, path, headers):
        source = self.get_option("source")
        try:
            resp = open_url(url, headers=headers, method="GET", follow_redirects="none",
                            validate_certs=self.get_option("validate_certs"), timeout=self.get_option("timeout"))
            return json.loads(resp.read() or b"{}")
        except HTTPError as exc:
            hint = ""
            if 300 <= exc.code < 400:
                hint = ". Set url to the address it redirects to, for example https instead of http"
            elif exc.code in (401, 403):
                hint = ". Check the token and its view permissions"
            elif exc.code == 404 and "plugins/lantronix" in path:
                hint = ". The netbox-lantronix plugin must be installed"
            raise AnsibleError("{0} request {1} failed: HTTP {2}{3}".format(source, path, exc.code, hint))
        except Exception as exc:
            raise AnsibleError("{0} request {1} failed: {2}".format(source, path, to_native(exc)))

    def _fetch_paths(self):
        reader = netbox_paths if self.get_option("source") == "netbox" else nautobot_paths
        return reader(self._lister(), self.get_option("ssh_base_port"))

    def _in_scope(self, path):
        for option, key in (("devices", "device"), ("sites", "site"), ("roles", "role")):
            if self.get_option(option) and path[key] not in self.get_option(option):
                return False
        return not self.get_option("tags") or bool(set(self.get_option("tags")) & set(path["tags"]))

    def _populate(self, paths):
        mapping = dict(NETWORK_OS)
        mapping.update((platform_key(k), v) for k, v in self.get_option("network_os").items())
        strict = self.get_option("strict")
        suffix = safe_suffix(self.get_option("host_name_suffix"))
        self.inventory.add_group(GROUP)
        for key, value in GROUP_VARS.items():
            self.inventory.set_variable(GROUP, key, trust_as_template(value) if isinstance(value, str) else value)
        self.inventory.set_variable(GROUP, "console_path_source", self.get_option("source"))

        in_scope = [p for p in paths if self._in_scope(p)]
        usable = {}
        for path in in_scope:
            if path["reason"] is None:
                usable.setdefault(path["device_id"], path)
        for path in in_scope:
            if path["device_id"] not in usable:
                self.display.v("console_path: {0} left out: {1}".format(path["device"], path["reason"]))
        if in_scope and not usable:
            self.display.warning("console_path: none of the {0} cabled console port(s) in scope can be used. "
                                 "Run ansible-inventory -v to see why.".format(len(in_scope)))

        unmapped = sorted(set(str(p["platform"]) for p in usable.values() if not mapping.get(platform_key(p["platform"]))))
        if unmapped:
            self.display.warning("console_path: no ansible_network_os for platform(s) {0}. Tasks can't connect to these "
                                 "devices until you map them with the network_os option.".format(", ".join(unmapped)))

        for path in usable.values():
            name = safe_host_name(path["device"]) or safe_host_name(path["device_id"])
            if name.lower() in RESERVED_HOST_NAMES or name + suffix in self.inventory.hosts:
                name = "{0}_{1}".format(name, safe_host_name(path["device_id"]))
            name += suffix
            platform = platform_key(path["platform"])
            variables = {"ansible_host": path["host"], "ansible_port": path["ssh_port"]}
            if mapping.get(platform):
                variables["ansible_network_os"] = mapping[platform]
            for key in ("device", "device_id", "site", "role", "platform", "tags", "console_port",
                        "slc", "slc_id", "slc_port", "slc_port_number"):
                # Values come from the source of truth, where users can edit names; never template them.
                variables["console_path_" + key] = wrap_var(path[key])
            self.inventory.add_host(name, group=GROUP)
            for key, value in variables.items():
                self.inventory.set_variable(name, key, value)
            if platform:
                group = self.inventory.add_group("console_path_" + platform)
                self.inventory.add_child(group, name)
            self._set_composite_vars(self.get_option("compose"), variables, name, strict=strict)
            self._add_host_to_composed_groups(self.get_option("groups"), variables, name, strict=strict)
            self._add_host_to_keyed_groups(self.get_option("keyed_groups"), variables, name, strict=strict)

    def parse(self, inventory, loader, path, cache=True):
        super(InventoryModule, self).parse(inventory, loader, path, cache)
        self._read_config_data(path)
        cache_key = self.get_cache_key(path)
        use_cache = self.get_option("cache") and cache
        update_cache = self.get_option("cache") and not cache
        paths = None
        if use_cache:
            try:
                paths = self._cache[cache_key]
            except KeyError:
                update_cache = True
        if paths is None:
            paths = self._fetch_paths()
        if update_cache:
            self._cache[cache_key] = paths
        try:
            self._populate(paths)
        except Exception as exc:
            raise AnsibleParserError("Failed to build the console path inventory: {0}".format(to_native(exc)))
