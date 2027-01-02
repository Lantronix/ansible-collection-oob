from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json
import re
import ssl
import socket
import time
from urllib.parse import quote

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    requests = None

from ansible_collections.lantronix.oob.plugins.module_utils.common import (
    AnsibleLantronixError,
    AnsibleLantronixNotFoundError,
    AnsibleLantronixServerError,
)

READ_TIMEOUT = 60
# Saving a setting can take the SLC up to two minutes.
WRITE_TIMEOUT = 130
IDENTITY_FIELDS = ("hostname", "site_tag", "rack_row", "rack_cluster", "rack")
SITE_TAG_MAX = 25

# Lines current SLC firmware accepts in a POST /config/batch. Firmware that
# enforces this list rejects the whole batch when any line falls outside it.
BATCH_ALLOWED_PATTERNS = (
    r"^set\s+",
    r"^admin\s+banner\s+",
    r"^admin\s+events\s+",
    r"^admin\s+ftp\s+",
    r"^admin\s+site\s+",
    r"^admin\s+system\s+",
    r"^admin\s+web\s+",
    r"^connect\s+global\s+",
)


def batch_unsupported_lines(commands):
    """Return the non-blank lines that firmware enforcing the batch allowlist rejects."""
    bad = []
    for line in commands:
        cmd = line.strip()
        if cmd and not any(re.match(p, cmd, re.IGNORECASE) for p in BATCH_ALLOWED_PATTERNS):
            bad.append(cmd)
    return bad


# What the SLC command line prints when it accepts a command: "NTP settings successfully updated."
CLI_ACCEPTED = re.compile(r"success|updated", re.IGNORECASE)
# How it starts a line that refuses one. Some refusals have other text, so CLI_ACCEPTED is checked too.
CLI_ERROR = re.compile(
    r"^(Unknown parameter: |Missing value for parameter |Incomplete Command|Invalid |Error: )",
    re.MULTILINE,
)


class ConnectionDropped(AnsibleLantronixError):
    """The SLC closed the connection, or didn't answer in time, after it got the request."""


def error_text(body, default):
    """The message of an API error body."""
    msg = body.get("message") or body.get("error") or default
    return "; ".join(str(m) for m in msg) if isinstance(msg, list) else str(msg)


def check_status(status, body, path):
    """Raise for an error, including one the SLC reports in the body of an HTTP 200 answer."""
    code = status
    if isinstance(body, dict):
        try:
            in_body = int(body.get("status"))
        except (TypeError, ValueError):  # no status, or a word such as "completed"
            in_body = 0
        if 400 <= in_body < 600:
            code = max(status, in_body)
    if 300 <= code < 400:
        raise AnsibleLantronixError("request to {0} was redirected, which the SLC API never does".format(path))
    if code < 400:
        return
    msg = error_text(body if isinstance(body, dict) else {}, "HTTP {0} from {1}".format(code, path))
    if code == 404:
        raise AnsibleLantronixNotFoundError(msg)
    if code >= 500:
        raise AnsibleLantronixServerError(msg)
    raise AnsibleLantronixError(msg)


class BatchCommandError(AnsibleLantronixError):
    """The device ran a batch, and refused or didn't confirm one or more of its commands.

    failures lists each refused command with the text the device printed for it.
    result is the device's whole response. The other commands took effect.
    """

    def __init__(self, failures, result):
        self.failures = failures
        self.result = result
        super(BatchCommandError, self).__init__(
            "The SLC did not accept {0} command(s) in the batch: {1}. The other commands in the batch "
            "took effect.".format(
                len(failures),
                "; ".join("'{0}': {1}".format(f["command"], f["output"]) for f in failures)))


def batch_command_failures(commands, result):
    """Commands the device didn't accept, from a batch response that reports success overall.

    The response holds one entry of printed text per command. Firmware that returns a
    single confirmation instead gives nothing to check, so the list is empty.
    """
    sent = [c.strip() for c in commands if c.strip()]
    message = result.get("message") if isinstance(result, dict) else None
    if not isinstance(message, list) or len(message) != len(sent):
        return []
    return [
        {"command": cmd, "output": text.strip()}
        for cmd, text in zip(sent, message)
        if isinstance(text, str) and text.strip() and (CLI_ERROR.search(text) or not CLI_ACCEPTED.search(text))
    ]


def firmware_number(version):
    """A firmware version as a list of numbers, for comparing: 9.8.0.0R19 -> [9, 8, 0, 0, 19]."""
    return [int(n) for n in re.findall(r"\d+", version or "")]


def parse_update_status(text):
    """The /firmware/update_status body when it isn't valid JSON.

    While an update runs, and after it until the unit reboots, SLC firmware puts the update
    log lines in the message list without quotes.
    """
    status = re.search(r'"status"\s*:\s*"([^"]*)"', text)
    body = re.search(r'"message"\s*:\s*\[(.*)\]', text, re.DOTALL)
    lines = [line.strip().rstrip(",").strip('"') for line in (body.group(1).splitlines() if body else [])]
    return {
        "status": status.group(1) if status else "unknown",
        "message": [line for line in lines if line],
    }


def parse_network_port_states(commands):
    """Parse 'set network port N state ...' lines from a /config/commands export.

    Returns {N: {"source": "dhcp"|"bootp"|"static"|"disable", "ipv4_address", "netmask"}}.
    The address and mask are present only for static ports.
    """
    ports = {}
    for line in commands:
        words = line.split()
        if len(words) < 6 or words[:3] != ["set", "network", "port"] or words[4] != "state":
            continue
        try:
            port = int(words[3])
        except ValueError:
            continue
        entry = {"source": words[5], "ipv4_address": "", "netmask": ""}
        rest = words[6:]
        for key, field in (("ipaddr", "ipv4_address"), ("mask", "netmask")):
            if key in rest and rest.index(key) + 1 < len(rest):
                entry[field] = rest[rest.index(key) + 1]
        ports[port] = entry
    return ports


class SLC9Client:
    """Thin REST client for SLC9000 API v2.

    Instantiate with host and token obtained from the httpapi plugin.
    Modules never import requests directly -- they call methods on this class.
    """

    BASE_PATH = "/api/v2"

    def __init__(self, host, token, verify_ssl=True, renew=None):
        """verify_ssl: True, False, or the path of a CA file.

        renew: a function that signs in again and returns a new token. The SLC
        ends a session 30 minutes after sign-in by default, even when it's in use.
        """
        self.host = host
        self.renew = renew
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "User-Agent": "lantronix.oob",
            "X-auth-token": token,
        })
        self.session.verify = verify_ssl

    def _url(self, path):
        return "https://{0}{1}{2}".format(self.host, self.BASE_PATH, path)

    def _sign_in_again(self, status):
        """True when the session had ended and there is a new one."""
        if status != 401 or self.renew is None:
            return False
        self.session.headers["X-auth-token"] = self.renew()
        return True

    def _fetch(self, path):
        """GET. Returns (HTTP status, text)."""
        for first in (True, False):
            try:
                resp = self.session.get(self._url(path), timeout=READ_TIMEOUT, allow_redirects=False)
            except requests.RequestException as exc:
                raise AnsibleLantronixError("request to {0} failed: {1}".format(path, exc))
            if not (first and self._sign_in_again(resp.status_code)):
                break
        return resp.status_code, resp.text

    def _decode(self, status, text, path):
        if text.lstrip().startswith('"config_record"'):
            text = "{" + text + "}"  # SLC9000 firmware leaves the outer braces out of a /config/edit answer
        try:
            # strict=False accepts line breaks inside a text value. Firmware 9.8.0.0 puts one
            # in discovery_event for a port in Quarantine.
            body = json.loads(text, strict=False) if text.strip() else {}
        except ValueError as exc:
            check_status(status, None, path)
            raise AnsibleLantronixError("Invalid JSON from {0} (HTTP {1}): {2}, body: {3!r}".format(
                path, status, exc, text[:200]))
        check_status(status, body, path)
        return body

    def _get(self, path):
        return self._decode(*(self._fetch(path) + (path,)))

    def _send(self, method, path, data=None, timeout=WRITE_TIMEOUT):
        """A request that changes something, in one write (see _send_one_record)."""
        for first in (True, False):
            status, text = self._send_one_record(method, path, data, timeout)
            if not (first and self._sign_in_again(status)):
                break
        return self._decode(status, text, path)

    def _post(self, path, data=None):
        return self._send("POST", path, data)

    # --- System ---

    def get_system_version(self):
        """GET /system/version -- hardware/software version info."""
        return self._get("/system/version")

    def get_system_status(self):
        """GET /system/status -- uptime, link states, power supplies, temp."""
        return self._get("/system/status")

    def get_system_identity(self):
        """GET /system/identity -- hostname and description."""
        return self._get("/system/identity")

    def set_system_identity(self, hostname=None, description=None):
        """POST /system/identity -- update hostname or description.

        The SLC clears every field that is missing from the request, so the
        current values go along with the new ones.

        Applying a new identity can close the connection before the answer is
        sent. The identity is then read back until it shows the new values.
        """
        current = self.get_system_identity()
        payload = dict((key, current.get(key) or "") for key in IDENTITY_FIELDS)
        for key in ("rack_row", "rack_cluster", "rack"):
            payload[key] = payload[key] or "1"
        if hostname is not None:
            payload["hostname"] = hostname
        if description is not None:
            payload["site_tag"] = description
        try:
            return self._post("/system/identity", payload)
        except ConnectionDropped:
            return self._confirm_identity(payload)

    def _confirm_identity(self, wanted):
        for _attempt in range(12):
            time.sleep(5)
            try:
                found = self.get_system_identity()
            except AnsibleLantronixError:
                continue
            if all((found.get(key) or "") == wanted[key] for key in ("hostname", "site_tag")):
                return found
        raise AnsibleLantronixError(
            "The SLC closed the connection while it saved the identity, and doesn't show the new values.")

    # --- Users ---

    def get_sysadmin(self):
        """GET /users/sysadmin -- return sysadmin user attributes."""
        return self._get("/users/sysadmin")

    def set_sysadmin_password(self, new_password):
        """PATCH /users/sysadmin -- change the sysadmin account password."""
        return self._send("PATCH", "/users/sysadmin", {"new_password": new_password})

    # --- Sessions ---

    def get_sessions(self):
        """GET /sessions -- web, web terminal and REST API sessions."""
        return self._get("/sessions").get("results") or []

    def delete_session(self, session_id):
        """DELETE /sessions/{id} -- end one session."""
        return self._send("DELETE", "/sessions/{0}".format(quote(str(session_id), safe="")))

    # --- Network ---

    def get_network_interfaces(self):
        """GET /network/interfaces -- ethernet interface config."""
        return self._get("/network/interfaces")

    # --- Ports ---

    def get_ports(self):
        """GET /ports -- serial/device port list."""
        return self._get("/ports")

    def get_connections(self):
        """GET /connections -- active port connections."""
        return self._get("/connections")

    # --- Managed Devices ---

    def get_managed_devices(self):
        """GET /managed_devices -- devices discovered on serial ports.

        SLC9000 firmware leaves the port with the highest number out of the
        list, so that port is read on its own.
        """
        result = self._get("/managed_devices")
        devices = result.get("devices") or []
        last = max([int(p["id"]) for p in self.get_ports().get("ports") or [] if str(p.get("id", "")).isdigit()] or [0])
        if last and not any(str(d.get("port_id")) == str(last) for d in devices):
            try:
                devices = devices + (self._get("/managed_devices/{0}/status".format(last)).get("devices") or [])
            except AnsibleLantronixNotFoundError:
                pass  # no managed device on that port
        return dict(result, devices=devices)

    # --- Firmware ---

    def get_firmware_status(self):
        """Current and alternate boot bank versions and the last update result.

        Reads GET /firmware/version. Builds before the endpoint took that name
        served it as /firmware/status, so a 404 falls back to the old path.
        """
        try:
            return self._get("/firmware/version")
        except AnsibleLantronixNotFoundError:
            return self._get("/firmware/status")

    def get_firmware_update_status(self):
        """GET /firmware/update_status -- ongoing update progress."""
        status, text = self._fetch("/firmware/update_status")
        check_status(status, None, "/firmware/update_status")
        try:
            return json.loads(text)
        except ValueError:
            return parse_update_status(text)

    def check_firmware_release(self):
        """GET /firmware/check -- newest release on the Lantronix update site. The SLC needs internet access."""
        return self._get("/firmware/check")

    def get_firmware_log(self):
        """GET /firmware/log -- log of the last finished update, as text."""
        return self._get("/firmware/log").get("logs") or ""

    def set_boot_bank(self, bank):
        """PUT /firmware/bootbank -- the bank the SLC starts from at its next reboot."""
        return self._send("PUT", "/firmware/bootbank", {"bank": bank})

    def trigger_firmware_update(self, file_url, md5_key, reboot_after_update=False, description=""):
        """POST /firmware/update -- start a firmware update from URL.

        Despite the OpenAPI spec listing multipart/form-data, the SLC accepts
        plain JSON. Firmware is always written to the alternate boot bank.
        """
        payload = {
            "file_url": file_url,
            "key": md5_key,
            "reboot_after_update": reboot_after_update,
            "description": description,
        }
        return self._post("/firmware/update", payload)

    # --- Config ---

    def get_config_commands(self):
        """GET /config/commands -- current running config as CLI commands."""
        return self._get("/config/commands")

    def compare_config(self):
        """GET /config/compare -- diff running vs saved config."""
        return self._get("/config/compare")

    def get_settings(self, groups):
        """POST /config/edit -- {group: {field name: field}}, where a field has its value and its limits."""
        result = self._post("/config/edit", {"selected_config_groups": [{"name": name} for name in groups]})
        return dict((record["name"], dict((field["name"], field) for field in record.get("field") or []))
                    for record in result.get("config_record") or [])

    def save_config(self, config_record=None):
        """POST /config/save -- save one or more config groups to flash.

        Pass a list of config group dicts (see ConfigSaveRequest schema).
        An empty list is valid and returns 200 with 0 groups saved.
        """
        return self._post("/config/save", {"config_record": config_record or []})

    def _send_one_record(self, method, path, payload, timeout):
        """Send the request line, headers and body in a single write.

        The SLC web server hands the request body to its handlers from the
        first TLS record only. A client that writes headers and body separately
        (requests, and http.client on current Python) leaves the handler on some
        firmware waiting for the rest of the body until the request times out.
        The httpapi plugin's login uses the same single-write approach.

        Returns (HTTP status, response text). Raises ConnectionDropped when the
        connection ends after the request went out.
        """
        host, _sep, port = self.host.partition(":")
        port = int(port) if port else 443
        if self.session.verify:
            ctx = ssl.create_default_context(cafile=self.session.verify if isinstance(self.session.verify, str) else None)
        else:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        body = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
        request = (
            "{5} {0}{1} HTTP/1.1\r\n"
            "Host: {2}\r\n"
            "Content-Type: application/json\r\n"
            "X-auth-token: {3}\r\n"
            "Content-Length: {4}\r\n"
            "Connection: close\r\n\r\n"
        ).format(self.BASE_PATH, path, self.host,
                 self.session.headers.get("X-auth-token", ""), len(body), method).encode("utf-8") + body
        try:
            raw = socket.create_connection((host, port), timeout=min(timeout, 30))
        except OSError as exc:
            raise AnsibleLantronixError("can't connect to the SLC at {0}: {1}".format(self.host, exc))
        try:
            try:
                tls = ctx.wrap_socket(raw, server_hostname=host)
            except OSError as exc:
                raise AnsibleLantronixError("can't connect to the SLC at {0}: {1}".format(self.host, exc))
            tls.settimeout(timeout)
            chunks = []
            try:
                tls.sendall(request)
                while True:
                    chunk = tls.recv(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
            except OSError as exc:
                raise ConnectionDropped("the SLC closed the connection or didn't answer {0}: {1}".format(path, exc))
            finally:
                tls.close()
        finally:
            raw.close()
        if not chunks:
            raise ConnectionDropped("the SLC closed the connection without an answer to {0}".format(path))
        # CGI output can end its headers with a bare LF, so split on the first blank line.
        pieces = re.split(b"\r?\n\r?\n", b"".join(chunks), maxsplit=1)
        head = pieces[0]
        text = pieces[1] if len(pieces) > 1 else b""
        status_line = head.splitlines()[0].decode("iso-8859-1") if head else ""
        parts = status_line.split(" ")
        if len(parts) < 2 or not parts[1].isdigit():
            raise AnsibleLantronixError("Malformed HTTP response from {0}: {1!r}".format(path, status_line[:80]))
        return int(parts[1]), text.decode("utf-8", "replace")

    def post_config_batch(self, commands):
        """POST /config/batch -- execute a list of CLI config commands.

        The API requires commands as a newline-separated string,
        not a JSON array, which it rejects with INVALID_JSON.

        Some commands restart a device service and close the HTTP connection
        (e.g. port name changes, or a mode change on the interface in use). That
        is expected and not itself an error, but a dropped connection is also
        what a genuine timeout or failed command looks like. To tell the two
        apart we re-fetch the running config via get_config_commands() and check
        whether the submitted command lines are present in it. This is a
        best-effort line membership check -- some command types may not echo
        back verbatim in the export, so a false negative (raising when the
        command did apply) is possible for those. It will not silently report
        success when a command demonstrably never applied.

        Also detect body-embedded errors (HTTP 200 with status >= 400 in the
        body), which the firmware uses for validation failures, and commands the
        device didn't accept inside a batch it reports as successful (BatchCommandError).
        """
        command_list = commands if isinstance(commands, list) else commands.splitlines()
        body = "\n".join(command_list)
        try:
            result = self._post("/config/batch", {"commands": body})
        except ConnectionDropped:
            return self._confirm_after_drop(command_list)
        failures = batch_command_failures(command_list, result)
        if failures:
            raise BatchCommandError(failures, result)
        return result

    def _confirm_after_drop(self, command_list):
        time.sleep(5)
        try:
            raw = self.get_config_commands().get("commands", "")
        except AnsibleLantronixError as exc:
            raise ConnectionDropped(
                "The SLC closed the connection while it applied the commands, and can't be reached at {0} to check them: "
                "{1}. If the commands changed the address of this interface, connect to the new address.".format(self.host, exc))
        current_lines = raw.splitlines() if isinstance(raw, str) else list(raw)
        missing = [c for c in command_list if c.strip() and c.strip() not in current_lines]
        if missing:
            raise AnsibleLantronixError(
                "Connection dropped while applying batch commands and the following "
                "could not be confirmed in the running configuration: {0}. This may mean "
                "they failed to apply, or the device does not echo them verbatim in "
                "show-running-config output. Verify manually with action=get.".format(
                    "; ".join(missing)
                )
            )
        return {
            "status": 200,
            "code": "SUCCESS",
            "message": [
                "Connection dropped after applying commands (likely a device service "
                "restart); verified all submitted commands are present in the running "
                "configuration."
            ],
        }

    # --- Security chip (TPM) ---

    def get_tpm_status(self):
        """GET /tpm/status -- security chip health and encrypted storage state."""
        return self._get("/tpm/status")

    # --- System actions ---

    def reboot(self):
        """POST /system/reboot -- reboot the device. It can go down before it answers."""
        try:
            return self._post("/system/reboot")
        except ConnectionDropped:
            return {}
