from __future__ import absolute_import, division, print_function
__metaclass__ = type

import itertools
import json as _json

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    requests = None

from ansible_collections.lantronix.oob.plugins.module_utils.common import (
    AnsibleLantronixError,
    api_error_message,
    raise_for_http_error,
)


DEFAULT_TIMEOUT = 60
PAGE = 500


def cli_command_problem(command):
    """Why Percepxion can't send this CLI command to a device, or None."""
    if "'" in command or any(ord(char) < 32 for char in command):
        return "a CLI command can't contain a single quote, a line break or a control character: {0!r}".format(command)
    return None


RESTART_CLIENT = ("restart its Percepxion client on the SLC command line: set px client disable, wait until show px status says "
                  "that the client is not running, then set px client enable")


def has_connected(device):
    """True when the device has connected to Percepxion since it was added."""
    return (device.get("registered_at") or "0001")[:4] != "0001"


def takes_changes(device):
    """True when the device has reported its status since it last signed in.

    It misses a change that Percepxion sends between the two, such as telemetry being turned on.
    """
    signed_in, contacted = [(device.get(key) or "0001")[:19] for key in ("last_registered_at", "last_contacted")]
    return has_connected(device) and contacted > signed_in


def organization_warning(device):
    """Why a device that was just added may send no telemetry, or None.

    An SLC reads its organization when it signs in to Percepxion. Without one it skips
    telemetry, and a later assignment doesn't start it.
    """
    name = device.get("device_name") or device.get("device_id")
    if not device.get("tenant"):
        return ("{0} is in the project, but in no organization. An SLC that connects like this sends no telemetry, also after "
                "it joins an organization, until its Percepxion client restarts. Set tenant_id to add it to one now.".format(name))
    if has_connected(device):
        return ("{0} had connected to Percepxion before it was in the organization, and may send no telemetry. "
                "If it's an SLC, {1}.".format(name, RESTART_CLIENT))
    return None


class PercepxionClient:
    """REST client for the Percepxion API.

    Auth uses two tokens returned from POST /v2/user/login:
      - token       -> x-mystq-token header (all requests)
      - csrf_token  -> x-csrf-token header (all requests; server ignores on GETs)

    tenant_id names the organization when the account is a Project Admin.
    Percepxion takes the project from the account. project_tag only narrows
    device searches that use scoped_search.
    """

    def __init__(self, host, token, csrf_token, project_tag=None, tenant_id=None, verify_ssl=True,
                 timeout=None, renew=None):
        """renew: a function that signs in again and returns the new token and CSRF token."""
        self.host = host
        self.renew = renew
        self.project_tag = project_tag
        self.tenant_id = tenant_id
        self.timeout = timeout or DEFAULT_TIMEOUT
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            # Must equal USER_AGENT of the httpapi plugin, which signs in.
            "User-Agent": "lantronix.oob",
            "x-mystq-token": token,
            "x-csrf-token": csrf_token,
        })
        self.session.verify = verify_ssl

    def _url(self, path):
        return "https://{0}/api{1}".format(self.host, path)

    def _scope(self, extra=None):
        """A request body with the organization, when there is one."""
        payload = {}
        if self.tenant_id:
            payload["tenant_id"] = self.tenant_id
        if extra:
            payload.update(extra)
        return payload

    def _send(self, method, path, kwargs):
        return self.session.request(method, self._url(path), timeout=self.timeout, allow_redirects=False, **kwargs)

    def _request(self, method, path, **kwargs):
        """Send one request. A redirect is an error, so the tokens never go to another host."""
        try:
            resp = self._send(method, path, kwargs)
            if resp.status_code == 401 and self.renew:
                # Percepxion ended the session, for example because the account signed in elsewhere.
                token, csrf_token = self.renew()
                self.session.headers.update({"x-mystq-token": token, "x-csrf-token": csrf_token})
                resp = self._send(method, path, kwargs)
            resp.raise_for_status()
        except requests.HTTPError as exc:
            if not self.tenant_id and "invalid access to tenant" in api_error_message(exc).lower():
                raise AnsibleLantronixError(
                    "Percepxion needs an organization for this. Set percepxion_tenant_id or the tenant_id option to its ID.")
            raise_for_http_error(exc)
        except requests.RequestException as exc:
            raise AnsibleLantronixError("request to {0} failed: {1}".format(path, exc))
        if 300 <= resp.status_code < 400:
            raise AnsibleLantronixError("request to {0} was redirected. Check the Percepxion host name.".format(path))
        return resp

    def _json(self, method, path, **kwargs):
        resp = self._request(method, path, **kwargs)
        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError:
            raise AnsibleLantronixError("request to {0} returned something other than JSON".format(path))

    def _post(self, path, data=None):
        return self._json("POST", path, json=data)

    def _put(self, path, data=None):
        return self._json("PUT", path, json=data)

    def _delete(self, path, data=None):
        return self._json("DELETE", path, json=data)

    def _search_all(self, search, key):
        """Every result of a search method, page by page."""
        found = []
        while True:
            page = search(PAGE, len(found)).get(key) or []
            found.extend(page)
            if len(page) < PAGE:
                return found

    # --- Devices ---

    def search_devices(self, search_string=None, limit=100, offset=0):
        return self._post("/v3/device/search", self._scope(
            {"search_string": search_string or "", "limit": limit, "offset": offset}))

    def scoped_search(self, search_string=None):
        """search_string narrowed to project_tag. Terms with a space between them must all match."""
        tag = "project_tag:{0}".format(self.project_tag) if self.project_tag else ""
        return " ".join(part for part in (tag, search_string) if part)

    def search_all_devices(self, search_string):
        return self._search_all(
            lambda limit, offset: self.search_devices(search_string, limit=limit, offset=offset), "search_results")

    def get_device(self, device_id, in_tenant=True):
        """The device, or {}. With in_tenant=False, also one that is in the project but not in the organization."""
        # API expects device_id as an array; returns {"total": N, "result": [...]}
        payload = {"device_id": [device_id]}
        try:
            resp = self._post("/v3/device/get", self._scope(payload) if in_tenant else payload)
        except AnsibleLantronixError as exc:
            if "invalid device" in str(exc).lower():
                return {}
            raise
        results = resp.get("result", [])
        return results[0] if results else {}

    def get_devices(self, device_ids):
        """The devices with these IDs. Percepxion refuses the request when it doesn't know one of them."""
        return self._post("/v3/device/get", self._scope({"device_id": list(device_ids)})).get("result") or []

    def import_device(self, device_id, serial_num, device_name, device_description=None):
        """POST /v3/device/assign, the call behind the Import Device screen.

        Without tenant_id the device joins the account's project, or its
        organization when the account belongs to one. With tenant_id it joins
        that organization, which Percepxion refuses until the device is in the project.
        """
        payload = {"device_id": device_id, "serial_num": serial_num, "device_name": device_name}
        if device_description:
            payload["device_description"] = device_description
        try:
            return self._post("/v3/device/assign", self._scope(payload))
        except AnsibleLantronixError as exc:
            if not self.tenant_id or "not assigned to project" not in str(exc).lower():
                raise
        self._post("/v3/device/assign", payload)
        try:
            return self._post("/v3/device/assign", self._scope(payload))
        except AnsibleLantronixError as exc:
            raise AnsibleLantronixError("the device is now in the project, but not in the organization: {0}".format(exc))

    def remove_from_project(self, device):
        """POST /v3/device/unassign. Percepxion keeps a device in the project until it's out of its organizations."""
        payload = {"device_id": [device["device_id"]]}
        try:
            self._post("/v3/device/unassign", payload)
        except AnsibleLantronixError as exc:
            if not device.get("tenant") or "assigned to a" not in str(exc).lower():
                raise
            for tenant in device["tenant"]:
                self._post("/v3/device/unassign", dict(payload, tenant_id=tenant["id"]))
            self._post("/v3/device/unassign", payload)

    # --- Ports ---

    def search_all_ports(self, search_string="*"):
        """POST /v3/port/search, page by page. Percepxion 6.13 and later."""
        found = []
        query = {"search_string": search_string, "limit": PAGE, "sort": "name", "order": "asc", "parent_dev_names": True}
        while True:
            resp = self._post("/v3/port/search", self._scope(query))
            if not isinstance(resp.get("result"), list):
                raise AnsibleLantronixError("the port search returned no list of ports")
            found.extend(resp["result"])
            if len(resp["result"]) < PAGE:
                return found
            if resp.get("sort_last"):
                # An offset only reaches the first 10,000 ports.
                query.update(search_after=resp["sort_last"], pagination="next")
            else:
                query["offset"] = len(found)

    # --- Smart Groups ---

    def create_smart_group(self, name, query_string=None, device_ids=None):
        payload = self._scope({"name": name})
        if query_string:
            payload["query_string"] = query_string
        elif device_ids:
            payload["device_id"] = device_ids
        return self._post("/v3/device/smartgroup/create", payload)

    def search_all_smart_groups(self):
        # An empty search matches every group; "*" matches none.
        return self._search_all(
            lambda limit, offset: self._post("/v3/device/smartgroup/search", self._scope(
                {"search_string": "", "limit": limit, "offset": offset})), "search_result")

    def get_smart_group(self, group_id):
        """The smart group with this ID, or None. The API can only search groups by name."""
        return next((g for g in self.search_all_smart_groups() if g.get("id") == group_id), None)

    def delete_smart_group(self, group_id):
        return self._post("/v3/device/smartgroup/delete", self._scope({"id": [group_id]}))

    # --- Content (config files) ---

    def create_content(self, name, content_type, data, version="1.0", description=""):
        """Upload a content file as multipart/form-data (required by the API)."""
        metadata = _json.dumps(self._scope({
            "name": name,
            "type": content_type,
            "version": version,
            "opcode": "download",
            "description": description,
        }))
        files = {
            "file": (name + ".cfg", data.encode("utf-8"), "text/plain"),
            "data": (None, metadata, "application/json"),
        }
        if self.tenant_id:
            files["tenant_id"] = (None, self.tenant_id)
        # None removes the session's JSON Content-Type, so requests sets the multipart boundary.
        return self._json("POST", "/v3/content/create", files=files, headers={"Content-Type": None})

    def search_all_content(self, content_type=None):
        query = {"search_string": ""}
        if content_type:
            query["type"] = content_type
        return self._search_all(
            lambda limit, offset: self._post("/v3/content/search", self._scope(
                dict(query, limit=limit, offset=offset))), "result")

    def update_content(self, content, **updates):
        """PUT /v3/content/update for an item from a content search, with the fields to change."""
        payload = {key: content[key] for key in ("id", "name", "description", "version", "type", "opcode")
                   if content.get(key) is not None}
        payload.update(updates)
        return self._put("/v3/content/update", self._scope(payload))

    def delete_content(self, content_id):
        return self._post("/v3/content/delete", self._scope({"id": [content_id]}))

    # --- Jobs ---

    def create_job_group(self, payload):
        """POST /v1/job/jobgroup/create. Returns the job group ID."""
        resp = self._post("/v1/job/jobgroup/create", self._scope(payload))
        jobs = resp.get("job") or []
        job_group_id = (jobs[0].get("job_group_id") if jobs else None) or resp.get("id") or resp.get("job_group_id")
        if not job_group_id:
            raise AnsibleLantronixError("the job was not created: {0}".format(resp))
        return job_group_id

    def search_job_groups(self, name):
        """Job groups with exactly this name, newest first."""
        found = self._search_all(
            lambda limit, offset: self._post("/v1/job/jobgroup/search", self._scope(
                {"search_string": name, "limit": limit, "offset": offset})), "jobgroup")
        return sorted((g for g in found if g.get("name") == name),
                      key=lambda g: g.get("created_at") or "", reverse=True)

    def delete_job_groups(self, job_group_ids):
        return self._post("/v1/job/jobgroup/delete", self._scope({"job_group_id": job_group_ids}))

    def enable_job_groups(self, job_group_ids, enabled=True):
        return self._put("/v1/job/jobgroup/enable", self._scope({
            "job_group_id": job_group_ids,
            "enable": bool(enabled),
        }))

    def create_cli_job(self, device_ids, command, name, description="", enable=True):
        """Send one CLI command to every device in device_ids. Returns the job group ID.

        Status arrives asynchronously; read results with search_cli_results
        once each device has reported.
        """
        problem = cli_command_problem(command)
        if problem:
            raise AnsibleLantronixError(problem)
        return self.create_job_group({
            "name": name,
            "description": description,
            "enable": bool(enable),
            "type": "command",
            "subtype": "cli",
            "op_code": "execute",
            "operation": command,
            "device_id": list(device_ids),
        })

    def search_jobs(self, job_group_id):
        """POST /v1/job/job/search. The job of each device in the group."""
        return self._search_all(
            lambda limit, offset: self._post("/v1/job/job/search", self._scope(
                {"job_group_id": job_group_id, "limit": limit, "offset": offset})), "job")

    def search_job_states(self, job_group_id):
        """{device_id: state} for each job in the group."""
        return dict((job["device_id"], job.get("state") or job.get("status") or "")
                    for job in self.search_jobs(job_group_id) if job.get("device_id"))

    def search_cli_results(self, job_group_id, device_ids):
        """POST /v1/telemetry/result/search with type clicmd.

        Returns {device_id: {"error": str, "results": str}} for every device
        that has reported a result for the job group.
        """
        resp = self._post("/v1/telemetry/result/search", self._scope({
            "type": "clicmd",
            "job_group_id": [job_group_id],
            "device_id": list(device_ids),
            "offset": 0,
            "limit": max(len(device_ids), 1),
        }))
        found = {}
        for measurement in resp.get("measurements") or []:
            columns = measurement.get("columns") or []
            idx = {name: pos for pos, name in enumerate(columns)}
            for row in measurement.get("rows") or []:
                device = row[idx["Device ID"]] if "Device ID" in idx else measurement.get("device_id")
                if not device or device in found:
                    continue
                found[device] = {
                    "error": row[idx["Error"]] if "Error" in idx else "",
                    "results": row[idx["Results"]] if "Results" in idx else "",
                }
        return found

    # --- Audit Logs ---

    def _iter_audit(self, path, key, query=None):
        """Audit entries one by one, newest first."""
        offset = 0
        while True:
            page = self._post(path, self._scope(dict(
                query or {}, sort="timestamp", order="desc", limit=PAGE, offset=offset))).get(key) or []
            yield from page
            offset += len(page)
            if len(page) < PAGE:
                return

    def search_audit_logs(self, start_time=None, end_time=None, limit=100):
        query = {}
        if start_time:
            query["from_date"] = start_time
        if end_time:
            query["to_date"] = end_time
        return list(itertools.islice(self._iter_audit("/v1/audit/search", "audit", query), limit))

    def search_user_audit_logs(self, limit):
        # This search has no date filter and doesn't return entries in time order.
        return list(itertools.islice(self._iter_audit("/v1/audit/user/search", "audit_user"), limit))

    def download_device_log(self, device_id, log_level="info"):
        """POST /v1/storage/file/devicelog/download -- returns raw log text (text/plain)."""
        return self._request("POST", "/v1/storage/file/devicelog/download",
                             json=self._scope({"device_id": device_id, "log_level": log_level})).text

    # --- Telemetry ---

    def get_telemetry_stats(self, device_id):
        """The telemetry items turned on for the device. Returns {full item name: value}."""
        result = self._post("/v1/telemetry/stat/view", self._scope({
            "device_id": device_id,
            "selected": True,
        }))
        return {
            item["name"]: item.get("value")
            for group in result.get("status_record") or []
            for item in group.get("items") or []
            if item.get("name")
        }

    def get_telemetry_selection(self, device_id):
        """Every telemetry item the device has: ({full item name: turned on}, seconds between reports)."""
        result = self._post("/v1/telemetry/stat/edit", self._scope({"device_id": [device_id]}))
        return {
            item["name"]: bool(item.get("selected"))
            for group in result.get("status_record") or []
            for item in group.get("items") or []
            if item.get("name")
        }, result.get("record_requested_refresh_rate") or 60

    def save_telemetry_selection(self, device, selection, interval):
        return self._post("/v1/telemetry/stat/save", self._scope({
            "device_id": [device["device_id"]],
            "serial_num": device["serial_num"],
            "record_requested_refresh_rate": interval,
            "items": [{"name": name, "selected": on} for name, on in sorted(selection.items())],
        }))

    def get_telemetry_history(self, device_id, metric, start_time, end_time):
        return self._post("/v1/storage/telemetry/history", self._scope({
            "device_id": [device_id],
            "name": metric,
            "from_date": start_time,
            "to_date": end_time,
        }))

    # --- Users ---

    def search_all_users(self):
        # /v2/user/search requires offset, limit, sort and order.
        return self._search_all(
            lambda limit, offset: self._post("/v2/user/search", self._scope(
                {"offset": offset, "limit": limit, "sort": "username", "order": "asc"})), "result")

    def create_user(self, username, role, password=None):
        payload = self._scope({"username": username, "role": role})
        if password:
            payload["password"] = password
        return self._post("/v2/user/create", payload)

    def set_users_enabled(self, user_ids, enable):
        """PUT /v1/user, bulk suspend (enable=False) or resume (enable=True).

        Body is {users:[{user_id, enable}]}; tenant_id
        is added by _scope for project_admin.
        """
        users = [{"user_id": uid, "enable": bool(enable)} for uid in user_ids]
        return self._put("/v1/user", self._scope({"users": users}))

    def delete_users(self, user_ids):
        """DELETE /v1/user, bulk delete by id. Body is {users:[{id}]}."""
        users = [{"id": uid} for uid in user_ids]
        return self._delete("/v1/user", self._scope({"users": users}))

    # --- AOOB sessions, for the deprecated percepxion_aoob_session module ---

    def initiate_session(self, device_id):
        """POST /v3/device/connect, initiate an OOB terminal session."""
        return self._post("/v3/device/connect", self._scope({"device_id": device_id}))

    def terminate_session(self, session_id):
        """POST /v3/device/disconnect, terminate an active OOB session."""
        return self._post("/v3/device/disconnect", self._scope({"session_id": session_id}))

    # --- Event rules & actions ---

    def search_all_event_rules(self):
        return self._search_all(
            lambda limit, offset: self._post("/v1/event/rule/search", self._scope(
                {"offset": offset, "limit": limit})), "rules")

    def create_event_rule(self, name, conditions, enable=True, device_id=None,
                          smart_group_id=None, device_search=None, app_code=None):
        """POST /v1/event/rule/create. Target ONE of device_id (device_keys),
        smart_group_id, or device_search='*'. Returns {status, code, message[]}
        with no id; re-query rule/search for the id.
        """
        payload = self._scope({"name": name, "conditions": conditions, "enable": enable})
        if device_id:
            payload["device_id"] = device_id
        if smart_group_id:
            payload["smart_group_id"] = smart_group_id
        if device_search:
            payload["device_search"] = device_search
        if app_code:
            payload["app_code"] = app_code
        return self._post("/v1/event/rule/create", payload)

    def update_event_rule(self, rule_id, name, conditions=None, enable=None,
                          device_id=None, smart_group_id=None, app_code=None):
        """PUT /v1/event/rule/update. A rule bound to a group cannot be re-scoped
        to individual devices or another group (400 VALIDATION_ERROR).
        """
        payload = self._scope({"id": rule_id, "name": name})
        if conditions is not None:
            payload["conditions"] = conditions
        if enable is not None:
            payload["enable"] = enable
        if device_id:
            payload["device_id"] = device_id
        if smart_group_id:
            payload["smart_group_id"] = smart_group_id
        if app_code:
            payload["app_code"] = app_code
        return self._put("/v1/event/rule/update", payload)

    def delete_event_rule(self, name):
        """POST /v1/event/rule/delete. Deletes by rule NAME, not id."""
        return self._post("/v1/event/rule/delete", self._scope({"name": name}))

    def get_rule_actions(self, rule_name):
        """The notification actions of a rule. Percepxion answers with an error when it has none."""
        try:
            return self._post("/v1/event/action/get", self._scope({"rule_name": rule_name})).get("details") or []
        except AnsibleLantronixError as exc:
            if "failed to get action" in str(exc).lower():
                return []
            raise

    def create_rule_action(self, rule_name, details, description=None):
        """POST /v1/event/action/create. details is a list of
        {action_type: email|sms, action: <target>, enable, reminder_interval}.
        """
        # Percepxion refuses an action without a name of its own.
        payload = self._scope({"rule_name": rule_name, "name": rule_name, "details": details})
        if description:
            payload["description"] = description
        return self._post("/v1/event/action/create", payload)

    # --- Device tags ---

    def list_device_tags(self):
        """POST /v3/device/tag/view, returns {tag:[{id, name, color, background_color}]}."""
        return self._post("/v3/device/tag/view", self._scope())

    def create_device_tag(self, name, color, background_color):
        """POST /v3/device/tag/create. color and background_color are required HEX."""
        return self._post("/v3/device/tag/create", self._scope({
            "name": name, "color": color, "background_color": background_color,
        }))

    def delete_device_tag(self, tag_ids):
        """POST /v3/device/tag/delete. tag_ids is a list."""
        return self._post("/v3/device/tag/delete", self._scope({"id": tag_ids}))

    def assign_device_tag(self, tag_ids, device_ids):
        """POST /v3/device/tag/assign. {id:[tag_ids], device_id:[device_keys]}."""
        return self._post("/v3/device/tag/assign", self._scope({
            "id": tag_ids, "device_id": device_ids,
        }))

    def unassign_device_tag(self, tag_ids, device_ids):
        """POST /v3/device/tag/unassign. Same shape as assign."""
        return self._post("/v3/device/tag/unassign", self._scope({
            "id": tag_ids, "device_id": device_ids,
        }))
