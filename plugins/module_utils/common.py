from __future__ import absolute_import, division, print_function
__metaclass__ = type


class AnsibleLantronixError(Exception):
    """Base exception for lantronix.oob module errors."""
    pass


class AnsibleLantronixServerError(AnsibleLantronixError):
    """Raised when the device returns a 5xx response on a specific endpoint.

    Callers that want to tolerate partial API failures (e.g. slc_facts on
    firmware builds with broken CGI endpoints) can catch this subclass and
    continue with degraded output rather than failing the entire play.
    """
    pass


class AnsibleLantronixNotFoundError(AnsibleLantronixError):
    """Raised when the API answers 404 (the endpoint or object does not exist).

    Lets a module tell an endpoint this firmware or platform does not serve
    apart from other failures, for example to fall back to an older path.
    """
    pass


def raise_for_http_error(exc):
    """Re-raise a requests.HTTPError as the matching AnsibleLantronixError subclass."""
    status = getattr(exc.response, "status_code", None)
    if not isinstance(status, int):
        status = None
    if status == 404:
        raise AnsibleLantronixNotFoundError(api_error_message(exc))
    if status is not None and status >= 500:
        raise AnsibleLantronixServerError(api_error_message(exc))
    raise AnsibleLantronixError(api_error_message(exc))


def build_result(changed=False, data=None, diff=None):
    """Return a standardised result dict for module.exit_json()."""
    result = {"changed": changed}
    if data is not None:
        result.update(data)
    if diff is not None:
        result["diff"] = diff
    return result


def api_error_message(exc):
    """Extract a human-readable message from a requests.HTTPError."""
    try:
        body = exc.response.json()
        msg = body.get("message") or body.get("error")
        fields = body.get("fields")
        if not msg and isinstance(fields, list):
            # {"code": "VALIDATION_ERROR", "fields": [{"field": "id[0]", "error": "id[0] must be..."}]}
            msg = [f.get("error") or f.get("field") if isinstance(f, dict) else f for f in fields]
        if isinstance(msg, list):
            msg = "; ".join(str(m) for m in msg)
        return msg or body.get("code") or str(exc)
    except Exception:
        return str(exc)
