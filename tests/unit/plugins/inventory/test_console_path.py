from __future__ import absolute_import, division, print_function
__metaclass__ = type

import io
import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import pytest

from ansible.errors import AnsibleError, AnsibleParserError
from ansible.inventory.data import InventoryData
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
from ansible_collections.lantronix.oob.plugins.inventory import console_path as inv

SLC = {"id": 25, "name": "slc-01", "status": {"value": "active"}, "primary_ip": {"address": "192.0.2.10/24"}}
EDGE = {"id": 12, "name": "edge-sw-01", "status": {"value": "active"}, "platform": {"slug": "cisco-ios"},
        "site": {"slug": "branch-12"}, "role": {"slug": "access"}, "tags": [{"slug": "lab"}], "primary_ip": None}
LINK = {"device": {"id": 25}, "status": "active", "mgmt_ip": "192.0.2.99", "source": {"id": 1}, "ssh_ports": {"14": 3014}}


def nb_port(device_id=12, name="Console", slc_id=25, slc_port="Port-14", kind="dcim.consoleserverport"):
    return {"name": name, "device": {"id": device_id}, "link_peers_type": kind,
            "link_peers": [{"name": slc_port, "device": {"id": slc_id}}]}


def lister(data):
    calls = []

    def list_all(path, params):
        calls.append((path, params))
        return data[path]
    list_all.calls = calls
    return list_all


def netbox(ports=None, links=None, devices=None, base=3000):
    return lister({
        "dcim/console-ports/": [nb_port()] if ports is None else ports,
        "plugins/lantronix/links/": [LINK] if links is None else links,
        "plugins/lantronix/sources/": [{"id": 1, "ssh_base_port": base}],
        "dcim/devices/": [SLC, EDGE] if devices is None else devices,
    })


def make_plugin(**options):
    plugin = inv.InventoryModule()
    opts = {"source": "netbox", "url": None, "token": None, "validate_certs": True, "timeout": 30, "devices": [],
            "sites": [], "roles": [], "tags": [], "ssh_base_port": None, "network_os": {}, "host_name_suffix": "",
            "strict": False, "compose": {}, "groups": {}, "keyed_groups": []}
    opts.update(options)
    plugin.get_option = lambda name: opts[name]
    plugin.inventory = InventoryData()
    plugin.display = MagicMock()
    return plugin


def populated(paths, **options):
    plugin = make_plugin(**options)
    plugin._populate(paths)
    return plugin


def test_netbox_path():
    path = inv.netbox_paths(netbox())[0]
    assert (path["device"], path["slc"], path["slc_port"], path["host"], path["ssh_port"], path["reason"]) == (
        "edge-sw-01", "slc-01", "Port-14", "192.0.2.10", 3014, None)


def test_netbox_reads_only_cabled_ports_and_the_devices_they_name():
    read = netbox()
    inv.netbox_paths(read)
    assert read.calls[0] == ("dcim/console-ports/", [("cabled", "true")])
    assert read.calls[-1] == ("dcim/devices/", [("id", 12), ("id", 25)])


def test_netbox_without_console_cables_reads_nothing_else():
    read = netbox(ports=[nb_port(kind="dcim.frontport")])
    assert inv.netbox_paths(read) == []
    assert len(read.calls) == 1


def test_netbox_falls_back_to_percepxion_address_and_base_port():
    slc = dict(SLC, primary_ip=None)
    path = inv.netbox_paths(netbox(devices=[slc, EDGE], links=[dict(LINK, ssh_ports={})], base=4000))[0]
    assert (path["host"], path["ssh_port"]) == ("192.0.2.99", 4014)


@pytest.mark.parametrize("links,devices,ports,reason", [
    ([], None, None, "isn't synced"),
    ([dict(LINK, status="missing")], None, None, "isn't synced"),
    ([dict(LINK, mgmt_ip="")], [dict(SLC, primary_ip=None), EDGE], None, "no address"),
    ([dict(LINK, ssh_ports={"14": 0})], None, None, "SSH is off"),
    (None, None, [nb_port(slc_port="Modem")], "Port-N"),
])
def test_netbox_reasons(links, devices, ports, reason):
    assert reason in inv.netbox_paths(netbox(ports=ports, links=links, devices=devices))[0]["reason"]


def test_netbox_leaves_out_inactive_and_hidden_devices():
    offline = dict(EDGE, status={"value": "offline"})
    assert inv.netbox_paths(netbox(devices=[SLC, offline])) == []
    assert inv.netbox_paths(netbox(devices=[EDGE])) == []


def nautobot(ssh_port="3003", **slc_changes):
    slc = {"id": "s1", "name": "slc-01", "status": {"name": "Active"}, "primary_ip4": None,
           "custom_fields": {"percepxion_device_id": "DEV1", "lx_mgmt_ip": "192.0.2.76"}}
    slc.update(slc_changes)
    edge = {"id": "d1", "name": "edge-sw-01", "status": {"name": "Active"}, "location": {"name": "Branch 12"},
            "role": {"name": "Access"}, "platform": {"name": "Cisco IOS", "network_driver": "cisco_ios"}, "tags": []}
    return lister({
        "dcim/console-ports/": [
            {"name": "Console", "device": {"id": "d1"}, "cable_peer_type": "dcim.consoleserverport", "cable_peer": {"id": "p3"}}],
        "dcim/console-server-ports/": [
            {"id": "p3", "name": "Port-03", "device": {"id": "s1"}, "custom_fields": {"lx_ssh_port": ssh_port}}],
        "dcim/devices/": [slc, edge],
    })


def test_nautobot_path():
    read = nautobot()
    path = inv.nautobot_paths(read)[0]
    assert (path["device"], path["site"], path["platform"], path["slc"], path["host"], path["ssh_port"], path["reason"]) == (
        "edge-sw-01", "Branch 12", "cisco_ios", "slc-01", "192.0.2.76", 3003, None)
    assert read.calls[0] == ("dcim/console-ports/", [("has_cable", "true"), ("depth", 0)])


def test_nautobot_prefers_primary_ip():
    assert inv.nautobot_paths(nautobot(primary_ip4={"host": "192.0.2.10"}))[0]["host"] == "192.0.2.10"


def test_nautobot_reasons():
    assert "SSH is off" in inv.nautobot_paths(nautobot(ssh_port="off"))[0]["reason"]
    assert "isn't synced" in inv.nautobot_paths(nautobot(custom_fields={}))[0]["reason"]


@pytest.mark.parametrize("value,port", [
    (3014, 3014), ("3014", 3014), (0, 0), ("off", 0), (None, None), ("", None), (True, None), (70000, None), ("{{ 1 }}", None),
])
def test_valid_port(value, port):
    assert inv.valid_port(value) == port


@pytest.mark.parametrize("value,address", [
    ("192.0.2.1/24", "192.0.2.1"), ("2001:db8::1/64", "2001:db8::1"), ("fe80::1%eth0", None), ("{{ x }}", None), (None, None),
])
def test_safe_ip(value, address):
    assert inv.safe_ip(value) == address


def test_populate_host():
    inventory = populated(inv.netbox_paths(netbox())).inventory
    host = inventory.get_host("edge-sw-01")
    assert (host.vars["ansible_host"], host.vars["ansible_port"]) == ("192.0.2.10", 3014)
    assert host.vars["ansible_network_os"] == "cisco.ios.ios"
    assert host.vars["console_path_slc_port"] == "Port-14"
    assert [h.name for h in inventory.groups["console_path_cisco_ios"].hosts] == ["edge-sw-01"]


def test_group_variables_connect_and_log_in_only_when_asked():
    group = populated(inv.netbox_paths(netbox())).inventory.groups["console_paths"].vars
    assert group["ansible_connection"] == "ansible.netcommon.network_cli"
    assert group["console_path_source"] == "netbox"
    templar = Templar(loader=DataLoader(), variables={})
    assert templar.template(group["ansible_terminal_initial_prompt"]) == [inv.CONNECTED_PROMPT]
    assert templar.template(group["ansible_terminal_initial_answer"]) == [""]
    templar = Templar(loader=DataLoader(), variables={"console_path_username": "ops", "console_path_password": "example"})
    assert templar.template(group["ansible_terminal_initial_prompt"]) == [
        inv.CONNECTED_PROMPT, inv.USERNAME_PROMPT, inv.PASSWORD_PROMPT]
    assert templar.template(group["ansible_terminal_initial_answer"]) == ["", "ops", "example"]


@pytest.mark.parametrize("text,matches", [
    ("\r\nUsername: ", True), ("slc login: ", True), ("login: admin\r\nedge-sw-01#", False),
])
def test_login_prompt_matches_only_at_the_end(text, matches):
    import re
    assert bool(re.search(inv.USERNAME_PROMPT, text, re.I)) is matches


def test_names_are_never_templated():
    paths = inv.netbox_paths(netbox(devices=[SLC, dict(EDGE, name="{{ lookup('pipe', 'id') }}")]))
    inventory = populated(paths).inventory
    host = list(inventory.hosts.values())[0]
    assert "{" not in host.name
    rendered = Templar(loader=DataLoader(), variables=host.vars).template(host.vars["console_path_device"])
    assert rendered == "{{ lookup('pipe', 'id') }}"


def test_reserved_and_duplicate_names_get_the_device_id():
    devices = [SLC, dict(EDGE, name="localhost"), dict(EDGE, id=13, name="sw"), dict(EDGE, id=14, name="sw")]
    ports = [nb_port(), nb_port(13), nb_port(14)]
    inventory = populated(inv.netbox_paths(netbox(ports=ports, devices=devices))).inventory
    assert sorted(inventory.hosts) == ["localhost_12", "sw", "sw_14"]


def test_host_name_suffix_and_extra_platform():
    paths = inv.netbox_paths(netbox(devices=[SLC, dict(EDGE, platform={"slug": "acme-os"})]))
    plugin = populated(paths, host_name_suffix="-console", network_os={"acme_os": "acme.net.os"})
    assert plugin.inventory.get_host("edge-sw-01-console").vars["ansible_network_os"] == "acme.net.os"
    assert not plugin.display.warning.called


def test_unmapped_platform_warns():
    plugin = populated(inv.netbox_paths(netbox(devices=[SLC, dict(EDGE, platform={"slug": "acme-os"})])))
    assert "acme-os" in plugin.display.warning.call_args[0][0]


def test_first_usable_console_port_wins():
    ports = [nb_port(name="Console A", slc_port="Modem"), nb_port(name="Console B")]
    host = populated(inv.netbox_paths(netbox(ports=ports))).inventory.get_host("edge-sw-01")
    assert host.vars["console_path_console_port"] == "Console B"


@pytest.mark.parametrize("options,found", [
    ({"sites": ["branch-12"]}, True), ({"sites": ["other"]}, False), ({"roles": ["access"]}, True), ({"tags": ["lab", "x"]}, True),
    ({"tags": ["x"]}, False), ({"devices": ["edge-sw-01"]}, True), ({"devices": ["edge"]}, False),
])
def test_filters(options, found):
    assert bool(populated(inv.netbox_paths(netbox()), **options).inventory.hosts) is found


def test_nothing_usable_warns_with_no_hosts():
    plugin = populated(inv.netbox_paths(netbox(links=[])))
    assert not plugin.inventory.hosts
    assert "none of the 1" in plugin.display.warning.call_args[0][0]


def response(body):
    return io.BytesIO(json.dumps(body).encode())


def test_paging_never_follows_the_next_link():
    plugin = make_plugin(url="https://netbox.example.com/api/", token="nbt_example")
    pages = [response({"results": [1, 2], "next": "https://elsewhere.example.com/?offset=2"}), response({"results": [3], "next": None})]
    with patch.object(inv, "open_url", side_effect=pages) as call:
        assert plugin._lister()("dcim/devices/", [("id", 1)]) == [1, 2, 3]
    urls = [c[0][0] for c in call.call_args_list]
    assert all(u.startswith("https://netbox.example.com/api/dcim/devices/?id=1&") for u in urls)
    assert "offset=2" in urls[1]
    assert call.call_args[1]["follow_redirects"] == "none"
    assert call.call_args[1]["headers"]["Authorization"] == "Bearer nbt_example"


@pytest.mark.parametrize("code,hint", [(301, "redirects"), (403, "token"), (404, "netbox-lantronix")])
def test_http_errors_explain_and_hide_the_token(code, hint):
    plugin = make_plugin(url="https://netbox.example.com", token="example-token")
    error = HTTPError("https://netbox.example.com", code, "x", {}, None)
    with patch.object(inv, "open_url", side_effect=error):
        with pytest.raises(AnsibleError) as exc:
            plugin._lister()("plugins/lantronix/links/", [])
    assert hint in str(exc.value)
    assert "example-token" not in str(exc.value)


def test_credentials_from_environment(monkeypatch):
    monkeypatch.setenv("NAUTOBOT_URL", "https://nautobot.example.com/")
    monkeypatch.setenv("NAUTOBOT_TOKEN", "example")
    assert make_plugin(source="nautobot")._credentials() == ("https://nautobot.example.com", "example")
    monkeypatch.delenv("NAUTOBOT_TOKEN")
    with pytest.raises(AnsibleParserError, match="NAUTOBOT_TOKEN"):
        make_plugin(source="nautobot")._credentials()
    with pytest.raises(AnsibleParserError, match="http or https"):
        make_plugin(url="netbox.example.com", token="example")._credentials()
