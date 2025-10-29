from typing import Dict, Iterable, List, Optional, Union
import requests
from endpoints.get_routes import get_route_details_and_stops, get_routes_for_line, web_routes_for_stop
from endpoints.get_lines import get_by_descr, web_get_lines
from endpoints.utils.call_utils import HEADERS, ArrivalInfo, Line, Route, Stop, StopArrival, UnifiedRouteArrival, WebRouteForStop, _normalize, _to_bool_str01, _to_float, _to_int


def get_stop_arrivals(
    stop_code: Union[int, str],
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> List[StopArrival]:
    """
    Python equivalent of:
      POST https://telematics.oasa.gr/api/?act=getStopArrivals&p1=<stop_code>

    Args:
        stop_code: Stop code (e.g., 60810). Accepts int or str.
        headers: HTTP headers to send.
        cookies: Optional cookie dict.
        timeout: Request timeout in seconds.
        session: Optional requests.Session for connection reuse.

    Returns:
        A list of StopArrival items (typed).
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "getStopArrivals", "p1": str(stop_code)}

    client = session or requests

    resp = client.post(
        url, params=params, data=b"", headers=headers, cookies=cookies, timeout=timeout
    )
    resp.raise_for_status()

    data = resp.json()
    if not data:
        return []
    
    return [
        StopArrival(
            route_code=str(item.get("route_code", "")),
            veh_code=str(item.get("veh_code", "")),
            btime2=str(item.get("btime2", "")),
        )
        for item in data
    ]

def get_stop_code_by_line_and_name(line: Line, stop_name: str) -> Optional[Stop]:
    line_code = line.get('LineCode', '')
    routes: List[Route] = get_routes_for_line(line_code, headers=HEADERS, cookies=None)
    for route in routes:
        route_code = route.get('route_code', '')
        route_details = get_route_details_and_stops(route_code=route_code, headers=HEADERS)
        stops = route_details.stops
        stop_norm = _normalize(stop_name)
        for s in stops:
            for desc in ['StopDescr', 'StopDescrEng']:
                norm_desc = _normalize(s.get(desc, ""))
                if ((stop_norm == norm_desc) or (stop_norm in norm_desc)):
                    return s

def unify_routes_and_arrivals(
    routes: Iterable[WebRouteForStop],
    arrivals: Iterable[StopArrival],
    *,
    max_arrivals_per_route: int = 3,
) -> List[UnifiedRouteArrival]:
    """
    Joins static route info (webRoutesForStop) with live ETA entries (getStopArrivals).

    Args:
        routes: list of WebRouteForStop objects (static listing for a stop).
        arrivals: list of StopArrival objects (live ETAs for the same stop).
        max_arrivals_per_route: keep at most N soonest arrivals per route.

    Returns:
        List[UnifiedRouteArrival], sorted by `next_minutes` (live first, then static).
    """

    arr_by_route: Dict[str, List[ArrivalInfo]] = {}
    for a in arrivals:
        mins = _to_int(a.btime2)
        info = ArrivalInfo(minutes=mins)
        arr_by_route.setdefault(str(a.route_code), []).append(info)

    for rc in arr_by_route:
        arr_by_route[rc].sort(key=lambda x: (x.minutes is None, x.minutes if x.minutes is not None else 1_000_000))
        if max_arrivals_per_route is not None and max_arrivals_per_route >= 0:
            arr_by_route[rc] = arr_by_route[rc][:max_arrivals_per_route]

    unified: List[UnifiedRouteArrival] = []

    seen_route_codes: set[str] = set()
    for r in routes:
        rc = str(r.RouteCode)
        if rc in seen_route_codes:
            continue
        seen_route_codes.add(rc)

        r_arrivals = arr_by_route.get(rc, [])
        has_live = len(r_arrivals) > 0
        next_minutes = r_arrivals[0].minutes if has_live else None

        item = UnifiedRouteArrival(
            route_code=rc,
            line_code=_to_int(r.LineCode),
            line_id=r.LineID,
            master_line_code=_to_int(r.MasterLineCode),
            route_descr=r.RouteDescr,
            route_descr_eng=r.RouteDescrEng,
            line_descr=r.LineDescr,
            line_descr_eng=r.LineDescrEng,
            route_type=_to_int(r.RouteType),
            route_distance_m=_to_float(r.RouteDistance),
            hidden=_to_bool_str01(r.hidden),
            arrivals=r_arrivals,
            next_minutes=next_minutes,
            has_live=has_live,
        )
        if has_live:
            unified.append(item)

    def _sort_key(u: UnifiedRouteArrival):
        if u.has_live and u.next_minutes is not None:
            return (0, u.next_minutes, u.route_code)
        if u.has_live:
            return (0, 1_000_000, u.route_code)
        return (1, 1_000_000, u.route_code)

    unified.sort(key=_sort_key)
    return unified
if __name__ == "__main__":
    wanted_stop = "ΠΛ . ΚΟΡΑΗ"
    lines: List[Line] = web_get_lines(headers=HEADERS, cookies=None)
    line_040: Optional[Line] = get_by_descr(lines, "PEIRAIAS - SINTAGMA", lang="en", exact=True)
    stop = get_stop_code_by_line_and_name(line_040, wanted_stop)
    stop_code = stop.get('StopCode', '')  
    arrivals = get_stop_arrivals(
        stop_code=stop_code,
        headers=HEADERS,
        cookies=None,
    )
    stop_routes = web_routes_for_stop(
        stop_code,
        headers = HEADERS,
    )
    unified = unify_routes_and_arrivals(stop_routes, arrivals, max_arrivals_per_route=2)
    for u in unified:
        print(f"Bus: {u.line_id} - {u.line_descr} arriving in {u.next_minutes} min")