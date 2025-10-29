from typing import Any, Dict, Iterable, List, Optional, Union, cast
import requests
from endpoints.utils.call_utils import HEADERS, Line, _normalize


def _pick_first(matches: Iterable[Line]) -> Optional[Line]:
    for m in matches:
        return m
    return None

def get_by_line_id(lines: List[Line], line_id: Union[int, str]) -> Optional[Line]:
    """
    Return the first entry whose LineID == line_id (string compare).
    Accepts numbers too (converted to str and stripped).
    """
    target = str(line_id).strip()
    for row in lines:
        if str(row.get("LineID", "")).strip() == target:
            return row
    return None

def get_by_descr(
    lines: List[Line],
    query: str,
    lang: str = "auto", # gr, en or auto
    exact: bool = False
) -> Optional[Line]:
    """
    Return the first entry matching description fields.

    - lang="gr"     -> match against LineDescr (Greek)
    - lang="en"     -> match against LineDescrEng (English)
    - lang="auto"   -> try Greek then English
    - exact=True    -> normalized equality; otherwise substring match
    """
    nq = _normalize(query)

    def match(field: str) -> bool:
        val = _normalize(field)
        return val == nq if exact else (nq in val)

    fields_order = (
        ["LineDescr", "LineDescrEng"] if lang == "auto"
        else ["LineDescr"] if lang == "gr"
        else ["LineDescrEng"]
    )

    for f in fields_order:
        m = _pick_first(
            row for row in lines
            if isinstance(row.get(f), str) and match(row[f])
        )
        if m:
            return m
    return None

def web_get_lines(
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> List[Line]:
    """
    POST https://telematics.oasa.gr/api/?act=webGetLines
    Sends an empty body with query params in the URL.

    Args:
        headers: HTTP headers to send (e.g., Accept, User-Agent, Referer, etc.).
        cookies: Optional cookie dict (e.g., GA cookies if needed by the endpoint).
        timeout: Request timeout in seconds.
        session: Optional requests.Session to reuse connections.

    Returns:
        Parsed JSON (dict or list). If response is not JSON, returns {"raw": "<text>"}.
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "webGetLines"}
    data = b""

    client = session or requests
    resp = client.post(url, params=params, headers=headers, cookies=cookies, data=data, timeout=timeout)
    resp.raise_for_status()

    try:
        payload: Any = resp.json()
    except ValueError as e:
        raise RuntimeError(f"Expected JSON from webGetLines, got non-JSON. Raw text: {resp.text[:200]!r}") from e

    if not isinstance(payload, list):
        raise TypeError(f"Expected a list from webGetLines, got {type(payload).__name__}")

    required = {"LineCode", "LineID", "LineDescr", "LineDescrEng"}
    for i, item in enumerate(payload):
        if not isinstance(item, dict):
            raise TypeError(f"Item #{i} is not an object (got {type(item).__name__})")
        missing = required - item.keys()
        if missing:
            raise TypeError(f"Item #{i} is missing keys: {', '.join(sorted(missing))}")

    return cast(List[Line], payload)


if __name__ == "__main__":
    lines: List[Line] = web_get_lines(headers=HEADERS, cookies=None)
    line_040: Optional[Line] = get_by_descr(lines, "PEIRAIAS - SINTAGMA", lang="en", exact=True)
    print(line_040)
    print("---")
    line_904: Optional[Line] = get_by_line_id(lines, 904)
    print(line_904)