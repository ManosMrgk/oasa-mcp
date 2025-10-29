from typing import Any, Dict, List, Optional, Tuple, Union, cast
import requests

from endpoints.get_lines import get_by_descr, get_by_line_id, web_get_lines
from endpoints.utils.call_utils import HEADERS, Line, Route, RouteDetailsAndStops, RoutePoint, Stop, WebRouteForStop, _normalize

JsonLike = Union[Dict[str, Any], List[Any]]

def get_routes_for_line(
    line_code: Union[int, str],
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> Union[JsonLike, List[Any]]:
    """
    POST https://telematics.oasa.gr/api/?act=getRoutesForLine&p1=<line_code>
    In OASA telematics, p1 corresponds to the numeric LineCode (e.g., 938) and not the LineId (e.g. The line 040 has a line_code of 938).

    Args:
        line_code: Value for p1. Accepts int or str.
        headers: HTTP headers to send.
        cookies: Optional cookie dict.
        timeout: Request timeout in seconds.
        session: Optional requests.Session for connection reuse.

    Returns:
        Parsed JSON (dict or list). If response is not JSON, returns {"raw": "<text>"}.
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "getRoutesForLine", "p1": str(line_code)}
    data = b""

    client = session or requests
    resp = client.post(url, params=params, headers=headers, cookies=cookies, data=data, timeout=timeout)
    resp.raise_for_status()

    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text}

def get_route_details_and_stops(
    route_code: Union[int, str],
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> RouteDetailsAndStops:
    """
    GET https://telematics.oasa.gr/api/?act=webGetRoutesDetailsAndStops&p1=<route_code>

    Returns:
        RouteDetailsAndStops: parsed polyline points ("details") and stop list ("stops").
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "webGetRoutesDetailsAndStops", "p1": str(route_code)}

    client = session or requests
    resp = client.get(url, params=params, headers=headers, cookies=cookies, timeout=timeout)
    resp.raise_for_status()

    try:
        payload: Any = resp.json()
    except ValueError as e:
        raise RuntimeError(
            "Expected JSON from webGetRoutesDetailsAndStops, got non-JSON. "
            f"Raw (first 200): {resp.text[:200]!r}"
        ) from e

    if not isinstance(payload, dict):
        raise TypeError(
            f"Expected an object with 'details' and 'stops', got {type(payload).__name__}: {payload}"
        )

    if "details" not in payload or "stops" not in payload:
        raise KeyError(
            f"Missing 'details'/'stops' keys in payload: keys={list(payload.keys())}"
        )

    details_raw = payload["details"]
    stops_raw = payload["stops"]

    if not isinstance(details_raw, list) or not isinstance(stops_raw, list):
        raise TypeError(
            f"'details' must be list and 'stops' must be list. "
            f"Got details={type(details_raw).__name__}, stops={type(stops_raw).__name__}"
        )

    details: List[RoutePoint] = []
    for i, d in enumerate(details_raw):
        if not isinstance(d, dict):
            raise TypeError(f"details[{i}] is not an object")
        try:
            details.append(cast(RoutePoint, d))
        except Exception as e:
            raise ValueError(f"Failed parsing details[{i}]: {d}") from e

    stops: List[Stop] = []
    for i, s in enumerate(stops_raw):
        if not isinstance(s, dict):
            raise TypeError(f"stops[{i}] is not an object")
        try:
            stops.append(cast(Stop, s))
        except Exception as e:
            raise ValueError(f"Failed parsing stops[{i}]: {s}") from e

    return RouteDetailsAndStops(details=details, stops=stops)

def get_stop_by_code(route_details: "RouteDetailsAndStops", stop_code: str) -> Optional["Stop"]:
    """Return the first stop matching StopCode (string compare)."""
    target = str(stop_code)
    for st in route_details.stops:
        if str(st.get("StopCode", "")) == target:
            return st
    return None

def get_stop_by_id(route_details: "RouteDetailsAndStops", stop_id: str) -> Optional["Stop"]:
    """Return the first stop matching StopID (string compare)."""
    target = str(stop_id)
    for st in route_details.stops:
        if str(st.get("StopID" "")) == target:
            return st
    return None

def find_stops_by_descr(
    route_details: "RouteDetailsAndStops",
    query: str,
    *,
    lang: str = "auto", # el, en or auto
    exact: bool = False, # exact normalized match vs substring
) -> List["Stop"]:
    """
    Find stops by StopDescr / StopDescrEng with accent and case insensitive matching.
    - lang="el": only StopDescr
      lang="en": only StopDescrEng
      lang="auto": tries both and merges unique results
    - exact=False: substring search on normalized text
      exact=True : full-string match on normalized text
    """
    q = _normalize(query)
    if not q:
        return []

    def _search_on(field_getter) -> List["Stop"]:
        results = []
        for st in route_details.stops:
            value = _normalize(field_getter(st))
            if exact:
                if value == q:
                    results.append(st)
            else:
                if q in value:
                    results.append(st)
        return results

    results: List["Stop"] = []
    if lang == "el":
        results = _search_on(lambda s: s.get("StopDescr",""))
    elif lang == "en":
        results = _search_on(lambda s: s.get("StopDescrEng",""))
    else:
        seen: set[Tuple[str, str]] = set()
        for st in _search_on(lambda s: s.get("StopDescr","")) + _search_on(lambda s: s.get("StopDescrEng","")):
            key = (str(st.get("StopCode","")), str(st.get("StopID","")))
            if key not in seen:
                seen.add(key)
                results.append(st)
    return results

def get_stop(
    route_details: "RouteDetailsAndStops",
    *,
    stop_code: Optional[str] = None,
    stop_id: Optional[str] = None,
    descr: Optional[str] = None,
    descr_eng: Optional[str] = None,
    exact_descr: bool = True,
) -> Optional["Stop"]:
    """
    One-call convenience:
      - If stop_code is provided -> exact StopCode match
      - elif stop_id is provided   -> exact StopID match
      - elif descr/descr_eng       -> description search (exact by default)
    Returns the first match (or None).
    """
    if stop_code is not None:
        return get_stop_by_code(route_details, stop_code)
    if stop_id is not None:
        return get_stop_by_id(route_details, stop_id)

    if descr:
        matches = find_stops_by_descr(route_details, descr, lang="el", exact=exact_descr)
        return matches[0] if matches else None
    if descr_eng:
        matches = find_stops_by_descr(route_details, descr_eng, lang="en", exact=exact_descr)
        return matches[0] if matches else None

    return None

def web_routes_for_stop(
    stop_code: Union[int, str],
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> List[WebRouteForStop]:
    """
    POST https://telematics.oasa.gr/api/?act=webRoutesForStop&p1=<stop_code>

    Args:
        stop_code: Stop code (e.g., 60810). Accepts int or str.
        headers: HTTP headers to send (see example below).
        cookies: Optional cookie dict.
        timeout: Request timeout in seconds.
        session: Optional requests.Session for connection reuse.

    Returns:
        A list of WebRouteForStop items.
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "webRoutesForStop", "p1": str(stop_code)}
    client = session or requests

    resp = client.post(
        url, params=params, data=b"", headers=headers, cookies=cookies, timeout=timeout
    )
    resp.raise_for_status()

    data = resp.json()

    if not data:
        data = []

    def _as_str(d: dict, key: str) -> str:
        return "" if d.get(key) is None else str(d.get(key))

    return [
        WebRouteForStop(
            RouteCode=_as_str(item, "RouteCode"),
            LineCode=_as_str(item, "LineCode"),
            hidden=_as_str(item, "hidden"),
            RouteDescr=_as_str(item, "RouteDescr"),
            RouteDescrEng=_as_str(item, "RouteDescrEng"),
            RouteType=_as_str(item, "RouteType"),
            RouteDistance=_as_str(item, "RouteDistance"),
            LineID=_as_str(item, "LineID"),
            LineDescr=_as_str(item, "LineDescr"),
            LineDescrEng=_as_str(item, "LineDescrEng"),
            MasterLineCode=_as_str(item, "MasterLineCode"),
        )
        for item in data
    ]

if __name__ == "__main__":
    lines: List[Line] = web_get_lines(headers=HEADERS, cookies=None)

    # ΠΕΙΡΑΙΑΣ - ΣΥΝΤΑΓΜΑ
    line_040: Optional[Line] = get_by_descr(lines, "PEIRAIAS - SINTAGMA", lang="en", exact=True)
    line_040_code = line_040.get('LineCode', '')
    print("Example 040 - Line code:", line_040_code)
    routes: List[Route] = get_routes_for_line(line_040_code, headers=HEADERS, cookies=None)
    print(routes)
    if len(routes) > 0:
        print("Route details:")
        first_route_code = routes[0].get('route_code', '')
        route_details = get_route_details_and_stops(route_code=first_route_code, headers=HEADERS)
        print(route_details)
        print("Stop by code: ", get_stop_by_code(route_details, "60814"))


    # Line name: 904
    line_904: Optional[Line] = get_by_line_id(lines, 904)
    line_904_code = line_904.get('LineCode', '')
    print("Example 904 - Line code:", line_904_code)
    print(get_routes_for_line(line_904_code, headers=HEADERS, cookies=None))