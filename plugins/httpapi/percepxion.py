from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
name: percepxion
short_description: HttpApi plugin for Percepxion REST API (6.12+)
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - Manages authentication for Percepxion API (6.12+).
  - Login posts to POST /api/v2/user/login and stores both x-mystq-token and x-csrf-token.
  - The CSRF token is injected on all requests; the server ignores it on GETs.
  - Set C(ansible_host) to the hostname Ansible connects to (TCP target).
    Set C(percepxion_api_host) when the API URL hostname differs from the connection
    hostname (for example, on-premises split-DNS or load-balancer front ends).
    The C(/api) path prefix is consistent across all Percepxion deployment types.
options:
  percepxion_api_host:
    description:
      - Hostname used to construct the Percepxion API base URL
        (C(https://<percepxion_api_host>/api/...)).
      - Defaults to C(ansible_host) when not set.
      - Override when the TCP connection target (C(ansible_host)) differs from
        the hostname that should appear in API URLs, for example, an on-premises
        Percepxion server reachable by internal IP but requiring its public FQDN
        for SSL certificate validation.
    type: str
    required: false
    vars:
      - name: percepxion_api_host
  percepxion_project_tag:
    description: Project tag to scope all device operations. Set in inventory.
    type: str
    required: false
    vars:
      - name: percepxion_project_tag
  percepxion_tenant_id:
    description: Tenant ID for Project Admin multi-tenant operations. Set in inventory.
    type: str
    required: false
    vars:
      - name: percepxion_tenant_id
"""

import json
try:
    import requests as _requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    _requests = None  # type: ignore
from ansible.plugins.httpapi import HttpApiBase
from ansible.module_utils.connection import ConnectionError


# Percepxion ties a token to the User-Agent that signed in and answers "Invalid token" to any other.
# PercepxionClient sends the same value.
USER_AGENT = "lantronix.oob"


class HttpApi(HttpApiBase):
    """HttpApi plugin for Percepxion REST API (OpenAPI 3.0.1, v6.12+)."""

    def get_api_host(self):
        """Return the hostname used to build Percepxion API URLs.

        Uses percepxion_api_host when set; falls back to ansible_host.
        This allows the TCP connection target to differ from the API URL hostname
        (on-premises split-DNS or load-balancer front ends, for example).
        """
        api_host = self.get_option("percepxion_api_host")
        return api_host if api_host else self.connection.get_option("host")

    def get_verify(self):
        """True, False, or the path of the CA file in ansible_httpapi_ca_path."""
        if not self.connection.get_option("validate_certs"):
            return False
        try:
            return self.connection.get_option("ca_path") or True
        except KeyError:  # ansible.netcommon before 5.2.0 has no ca_path option
            return True

    def login(self, username, password):
        # Use requests directly, netcommon's send() injects an Authorization: Basic
        # header when _auth is None, which causes Percepxion to issue an invalid token.
        if not HAS_REQUESTS:
            raise ConnectionError("The requests Python library is required for this plugin.")
        host = self.get_api_host()
        verify = self.get_verify()
        url = "https://{0}/api/v2/user/login".format(host)
        try:
            resp = _requests.post(
                url,
                json={"username": username, "password": password},
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                verify=verify,
                timeout=30,
                # The password must not follow a redirect to another host.
                allow_redirects=False,
            )
            resp.raise_for_status()
            if 300 <= resp.status_code < 400:
                raise ValueError("{0} redirects the sign-in. Check the host name.".format(host))
            body = resp.json()
        except Exception as exc:
            raise ConnectionError("Percepxion login failed: {0}".format(str(exc)))

        token = body.get("token")
        csrf_token = body.get("csrf_token")
        if not token:
            raise ConnectionError("Percepxion login failed: no token in response")

        self.connection._auth = {
            "x-mystq-token": token,
            "x-csrf-token": csrf_token or "",
        }

    def logout(self):
        # Percepxion 6.12 has no logout endpoint; clear local auth state only.
        self.connection._auth = None

    def _ensure_logged_in(self):
        """Trigger _connect() → login() if not already authenticated.

        Calls _connect() directly to avoid send() injecting _auth headers into
        the trigger request, Percepxion's single-session model would invalidate
        the just-obtained token if a second request hits the login endpoint with it.
        """
        if self.connection._auth is None:
            self.connection._connect()

    def get_token(self):
        self._ensure_logged_in()
        return (self.connection._auth or {}).get("x-mystq-token")

    def renew_token(self):
        """Sign in again and return the new tokens. Percepxion ends a session when the same account signs in elsewhere."""
        self.login(self.connection.get_option("remote_user"), self.connection.get_option("password"))
        return [self.connection._auth["x-mystq-token"], self.connection._auth["x-csrf-token"]]

    def get_csrf_token(self):
        self._ensure_logged_in()
        return (self.connection._auth or {}).get("x-csrf-token")

    def get_tenant_id(self):
        return self.get_option("percepxion_tenant_id") or None

    def get_project_tag(self):
        return self.get_option("percepxion_project_tag") or None

    def handle_httperror(self, exc):
        if not hasattr(exc, "code"):
            return False
        if exc.code == 401:
            raise ConnectionError("Percepxion: authentication error (401). Check credentials.")
        if exc.code == 403:
            raise ConnectionError(
                "Percepxion: forbidden (403). Check that the user has the required role, "
                "or re-authenticate if the session has expired."
            )
        if exc.code == 404:
            raise ConnectionError(
                "Percepxion: endpoint not found (404). Verify Percepxion version is 6.12+."
            )
        return False

    def send_request(self, data, **message_kwargs):
        """Send an authenticated API request.

        ``data`` is the URL path (str), named ``data`` to match HttpApiBase.send_request
        signature and avoid a pylint arguments-renamed violation. Pass ``body``, ``method``,
        and ``headers`` as keyword arguments via ``message_kwargs``.
        """
        path = data
        method = message_kwargs.get("method", "GET")
        body = message_kwargs.get("body", None)
        extra_headers = message_kwargs.get("headers", None)

        req_headers = dict(self.connection._auth or {})
        req_headers["Content-Type"] = "application/json"
        req_headers["User-Agent"] = USER_AGENT
        if extra_headers:
            req_headers.update(extra_headers)

        response, response_data = self.connection.send(
            path, json.dumps(body) if body is not None else None, method=method, headers=req_headers
        )
        raw = response_data.read()
        try:
            return json.loads(raw)
        except Exception:
            raw_text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            raise ConnectionError(
                "Percepxion: unexpected non-JSON response from {0}: {1}".format(path, raw_text[:200])
            )
