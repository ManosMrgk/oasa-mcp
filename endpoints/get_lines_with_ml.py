from typing import Any, Dict, List, Optional, Union, cast
import requests

from endpoints.utils.call_utils import HEADERS, LineMlInfo


def web_get_lines_with_ml_info(
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> List[LineMlInfo]:
    """
    POST https://telematics.oasa.gr/api/?act=webGetLinesWithMLInfo

    Args:
        headers: HTTP headers to send with the request.
        cookies: Optional cookie dict.
        timeout: Request timeout in seconds.
        session: Optional requests.Session to reuse connections.

    Returns:
        Parsed JSON (dict or list). If response is not JSON, returns {"raw": "<text>"}.
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "webGetLinesWithMLInfo"}
    data = b""

    client = session or requests
    resp = client.post(url, params=params, headers=headers, cookies=cookies, data=data, timeout=timeout)
    resp.raise_for_status()
    # print(resp.json())
    try:
        payload: Any = resp.json()
    except ValueError as e:
        raise RuntimeError(f"Expected JSON from webGetLines, got non-JSON. Raw text: {resp.text[:200]!r}") from e

    if not isinstance(payload, list):
        raise TypeError(f"Expected a list from webGetLines, got {type(payload).__name__}")

    required = {"ml_code", "sdc_code", "line_code", "line_id", "line_descr", "line_descr_eng", "mld_master"}
    for i, item in enumerate(payload):
        if not isinstance(item, dict):
            raise TypeError(f"Item #{i} is not an object (got {type(item).__name__})")
        missing = required - item.keys()
        if missing:
            raise TypeError(f"Item #{i} is missing keys: {', '.join(sorted(missing))}")

    return cast(List[LineMlInfo], payload)


if __name__ == "__main__":
    print(web_get_lines_with_ml_info(headers=HEADERS, cookies=None))