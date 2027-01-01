from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json
import re
import ssl
import time

import socket

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    requests = None

from ansible_collections.lantronix.oob.plugins.module_utils.common import (
    AnsibleLantronixError,
    AnsibleLantronixNotFoundError,
    raise_for_http_error,
)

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


# How the SLC command line starts a line that refuses a command.
CLI_ERROR = re.compile(
    r"^(Unknown parameter: |Missing value for parameter |Incomplete Command|Invalid |Error: )",
    re.MULTILINE,
)


class BatchCommandError(AnsibleLantronixError):
    """The device ran a batch, and one or more of its commands were refused.

    failures lists each refused command with the text the device printed for it.
    result is the device's whole response. The other commands took effect.
    """

    def __init__(self, failures, result):
        self.failures = failures
        self.result = result
        super(BatchCommandError, self).__init__(
            "The SLC refused {0} command(s) in the batch: {1}. The other commands in the batch "
            "took effect.".format(
                len(failures),
                "; ".join("'{0}': {1}".format(f["command"], f["output"]) for f in failures)))


def batch_command_failures(commands, result):
    """Commands the device refused, from a batch response that reports success overall.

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
        if isinstance(text, str) and CLI_ERROR.search(text)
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

    def __init__(self, host, token, verify_ssl=True):
        self.host = host
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "X-auth-token": token,
        })
        self.session.verify = verify_ssl

    def _url(self, path):
        return "https://{0}{1}{2}".format(self.host, self.BASE_PATH, path)

    def _get(self, path):
        try:
            resp = self.session.get(self._url(path))
            resp.raise_for_status()
            # strict=False accepts line breaks inside a text value. Firmware 9.8.0.0 puts one
            # in discovery_event for a port in Quarantine.
            return resp.json(strict=False)
        except requests.HTTPError as exc:
            raise_for_http_error(exc)
        except ValueError as exc:
            raise AnsibleLantronixError(
                "Invalid JSON from {0} (HTTP {1}): {2}, body: {3!r}".format(
                    path, resp.status_code, exc, resp.text[:200]
                )
            )

    def _post(self, path, data=None):
        try:
            kwargs = {"json": data} if data is not None else {}
            resp = self.session.post(self._url(path), **kwargs)
            resp.raise_for_status()
            return resp.json() if resp.content else {}
        except requests.HTTPError as exc:
            raise_for_http_error(exc)

    def _put(self, path, data=None):
        try:
            kwargs = {"json": data} if data is not None else {}
            resp = self.session.put(self._url(path), **kwargs)
            resp.raise_for_status()
            return resp.json() if resp.content else {}
        except requests.HTTPError as exc:
            raise_for_http_error(exc)

    def _patch(self, path, data=None):
        try:
            kwargs = {"json": data} if data is not None else {}
            resp = self.session.patch(self._url(path), **kwargs)
            resp.raise_for_status()
            return resp.json() if resp.content else {}
        except requests.HTTPError as exc:
            raise_for_http_error(exc)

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

        Current firmware requires rack_row, rack_cluster, and rack in every POST even when
        only setting hostname. Fetch current identity first and merge fields.

        It also wraps validation errors in HTTP 200 bodies (status: 400).
        Detect and raise those explicitly.

        The device reloads a subsystem after applying identity changes, which
        causes the HTTP connection to drop before a response is sent. We catch
        that ConnectionError and verify success with a follow-up GET.
        """
        current = self.get_system_identity()
        payload = {
            "rack_row": current.get("rack_row", "1"),
            "rack_cluster": current.get("rack_cluster", "1"),
            "rack": current.get("rack", "1"),
        }
        if hostname is not None:
            payload["hostname"] = hostname
        if description is not None:
            payload["site_tag"] = description
        try:
            resp = self.session.post(self._url("/system/identity"), json=payload, timeout=5)
            resp.raise_for_status()
            body = resp.json() if resp.content else {}
            if isinstance(body, dict) and int(body.get("status", 200)) >= 400:
                msg = body.get("message") or body.get("error") or "API error"
                if isinstance(msg, list):
                    msg = "; ".join(str(m) for m in msg)
                raise AnsibleLantronixError(msg)
            return body
        except requests.HTTPError as exc:
            raise_for_http_error(exc)
        except (requests.exceptions.ConnectionError, requests.exceptions.ReadTimeout):
            time.sleep(2)
            return self.get_system_identity()

    # --- Users ---

    def get_sysadmin(self):
        """GET /users/sysadmin -- return sysadmin user attributes."""
        return self._get("/users/sysadmin")

    def set_sysadmin_password(self, new_password):
        """PATCH /users/sysadmin -- change the sysadmin account password."""
        return self._patch("/users/sysadmin", {"new_password": new_password})

    # --- Network ---

    def get_network_interfaces(self):
        """GET /network/interfaces -- ethernet interface config."""
        return self._get("/network/interfaces")

    def set_network_interfaces(self, payload):
        """PUT /network/interfaces -- update interface config."""
        return self._put("/network/interfaces", payload)

    # --- Ports ---

    def get_ports(self):
        """GET /ports -- serial/device port list."""
        return self._get("/ports")

    def get_connections(self):
        """GET /connections -- active port connections."""
        return self._get("/connections")

    # --- Managed Devices ---

    def get_managed_devices(self):
        """GET /managed_devices -- devices discovered on serial ports."""
        return self._get("/managed_devices")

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
        try:
            resp = self.session.get(self._url("/firmware/update_status"))
            resp.raise_for_status()
        except requests.HTTPError as exc:
            raise_for_http_error(exc)
        try:
            return resp.json()
        except ValueError:
            return parse_update_status(resp.text)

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

    def save_config(self, config_record=None):
        """POST /config/save -- save one or more config groups to flash.

        Pass a list of config group dicts (see ConfigSaveRequest schema).
        An empty list is valid and returns 200 with 0 groups saved.
        """
        return self._post("/config/save", {"config_record": config_record or []})

    def _post_one_record(self, path, payload, timeout):
        """POST with the request line, headers and body in a single write.

        The SLC web server hands the request body to the batch handler from the
        first TLS record only. A client that writes headers and body separately
        (requests, and http.client on current Python) leaves the handler on some
        firmware waiting for the rest of the body until the request times out.
        The httpapi plugin's login uses the same single-write approach.

        Returns (HTTP status, response text).
        """
        host, _sep, port = self.host.partition(":")
        port = int(port) if port else 443
        if self.session.verify:
            ctx = ssl.create_default_context()
        else:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        request = (
            "POST {0}{1} HTTP/1.1\r\n"
            "Host: {2}\r\n"
            "Content-Type: application/json\r\n"
            "X-auth-token: {3}\r\n"
            "Content-Length: {4}\r\n"
            "Connection: close\r\n\r\n"
        ).format(self.BASE_PATH, path, self.host,
                 self.session.headers.get("X-auth-token", ""), len(body)).encode("utf-8") + body
        raw = socket.create_connection((host, port), timeout=timeout)
        try:
            tls = ctx.wrap_socket(raw, server_hostname=host)
            try:
                tls.sendall(request)
                chunks = []
                while True:
                    chunk = tls.recv(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
            finally:
                tls.close()
        finally:
            raw.close()
        # CGI output can end its headers with a bare LF, so split on the first blank line.
        pieces = re.split(b"\r?\n\r?\n", b"".join(chunks), maxsplit=1)
        head = pieces[0]
        text = pieces[1] if len(pieces) > 1 else b""
        status_line = head.splitlines()[0].decode("iso-8859-1") if head else ""
        parts = status_line.split(" ")
        if len(parts) < 2 or not parts[1].isdigit():
            raise AnsibleLantronixError("Malformed HTTP response from /config/batch: {0!r}".format(status_line[:80]))
        return int(parts[1]), text.decode("utf-8", "replace")

    def post_config_batch(self, commands):
        """POST /config/batch -- execute a list of CLI config commands.

        The API requires commands as a newline-separated string,
        not a JSON array, which it rejects with INVALID_JSON. The request goes out in one write (see _post_one_record).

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
        device refused inside a batch it reports as successful (BatchCommandError).
        """
        command_list = commands if isinstance(commands, list) else commands.splitlines()
        body = "\n".join(command_list)
        try:
            status, text = self._post_one_record("/config/batch", {"commands": body}, timeout=90)
        except OSError:
            return self._confirm_after_drop(command_list)
        try:
            result = json.loads(text) if text.strip() else {}
        except ValueError:
            raise AnsibleLantronixError(
                "Invalid JSON from /config/batch (HTTP {0}): {1!r}".format(status, text[:200]))
        code = status
        if isinstance(result, dict):
            try:
                code = max(status, int(result.get("status", status)))
            except (TypeError, ValueError):
                code = status
        if code >= 400:
            if isinstance(result, dict):
                msg = result.get("message") or result.get("error") or "HTTP {0}".format(code)
            else:
                msg = text[:200]
            if isinstance(msg, list):
                msg = "; ".join(str(m) for m in msg)
            if code == 404:
                raise AnsibleLantronixNotFoundError(msg)
            raise AnsibleLantronixError(msg)
        failures = batch_command_failures(command_list, result)
        if failures:
            raise BatchCommandError(failures, result)
        return result

    def _confirm_after_drop(self, command_list):
        time.sleep(5)
        raw = self.get_config_commands().get("commands", "")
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

    def factory_reset(self):
        """POST /config/factory_reset -- reset device to factory defaults."""
        return self._post("/config/factory_reset")

    # --- Security chip (TPM) ---

    def get_tpm_status(self):
        """GET /tpm/status -- security chip health and encrypted storage state."""
        return self._get("/tpm/status")

    # --- System actions ---

    def reboot(self):
        """POST /system/reboot -- reboot the device."""
        return self._post("/system/reboot")

    def get_system_ztp(self):
        """GET /system/ztp -- zero touch provisioning status and config."""
        return self._get("/system/ztp")
