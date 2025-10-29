from __future__ import annotations

import dataclasses
import datetime
import decimal
import enum
import logging
from typing import Optional, Dict, List, Union
import requests

from mcp.server.fastmcp import FastMCP, Context

from endpoints.get_lines_with_ml import web_get_lines_with_ml_info
from endpoints.get_routes import (
    get_routes_for_line,
    get_route_details_and_stops,
    web_routes_for_stop,
    get_stop,
    find_stops_by_descr,
)
from endpoints.get_scheduled import (
    get_schedule_days_masterline,
    get_sched_lines,
)
from endpoints.get_stop_arrivals import (
    get_stop_arrivals,
    get_stop_code_by_line_and_name,
    unify_routes_and_arrivals,
)
from endpoints.line_name_by_id import get_line_name
from endpoints.utils.call_utils import COOKIES, HEADERS
import os, sys

"""
OASA MCP – Key terms for tools:

- LineId: The *public bus number* users know and say out loud (e.g., "Β1", "040", "904").
          This is the short identifier printed on vehicles and timetables.
- line_code: The *internal OASA code* required by most endpoints. Must be resolved from LineId.
- master_line_code: Internal code used for schedule-day based departures.

Typical flow:
  User mentions LineId (e.g., "Β1" or "904") → get_lines → map to (line_code, master_line_code) → other tools.
"""

os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

logging.basicConfig(stream=sys.stderr, level=logging.INFO)

def to_jsonable(x):
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    if isinstance(x, (datetime.datetime, datetime.date, datetime.time)):
        return x.isoformat()
    if isinstance(x, decimal.Decimal):
        return float(x)
    if dataclasses.is_dataclass(x):
        return to_jsonable(dataclasses.asdict(x))
    if isinstance(x, enum.Enum):
        return to_jsonable(x.value)
    if isinstance(x, dict):
        return {str(k): to_jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [to_jsonable(v) for v in x]
    if hasattr(x, "__dict__"):
        return to_jsonable({k: v for k, v in vars(x).items() if not k.startswith("_")})
    return str(x)

mcp = FastMCP(
    name="oasa-mcp"
)

session = requests.Session()


@mcp.tool()
def get_lines(
    use_ml: bool = True,
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> List[dict]:
    """
    List all bus lines with both public and internal identifiers.

    What users know:
      • LineId = bus number printed on the bus (e.g., "Β1", "040", "90").

    What endpoints need:
      • line_code (internal) and often master_line_code (for schedules/departures).

    Use:
      1) Call get_lines.
      2) Find the line where LineId (or Greek/English description) matches the user's query.
      3) Extract line_code (+ master_line_code if you’ll query schedules/departures).

    Returns: List[dict] with at least:
      - "LineId" (public bus number)
      - "line_code" (internal)
      - "master_line_code" (internal, for schedules)
      - "line_descr" (Greek), "line_descr_eng" (English)
    """
    h = {**HEADERS, **(headers or {})}
    lines = web_get_lines_with_ml_info(h, cookies or COOKIES, timeout, session)
    return to_jsonable(lines)

@mcp.tool()
def get_bus_line_stops(
    line_code: Union[int, str],
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> dict:
    """
    Get all stops for a line identified by internal `line_code`.

    Reminder:
      • Users give LineId (e.g., "Β1"). Resolve LineId → line_code via get_lines first.

    Internals:
      • get_routes_for_line(line_code) → route variants
      • get_route_details_and_stops(route_code) → ordered stops per route

    Returns: { route_code: RouteDetailsAndStops-as-dict, ... }
    """
    h = {**HEADERS, **(headers or {})}
    routes = get_routes_for_line(line_code, h, cookies or COOKIES, timeout, session)
    out: Dict[str, dict] = {}
    for r in routes:
        route_code = str(r.get("route_code") or r.get("RouteCode") or r.get("routeCode"))
        details = get_route_details_and_stops(route_code, h, cookies or COOKIES, timeout, session)
        out[route_code] = details.__dict__ if hasattr(details, "__dict__") else dict(details)
    return to_jsonable(out)


@mcp.tool()
def get_bus_arrivals_on_stop(
    line_code: Union[int, str],
    stop: str,
    stop_is_code: bool = False,
    max_arrivals_per_route: int = 3,
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> List[dict]:
    """
    Live ETAs for a stop served by a given line.

    Reminder:
      • Resolve LineId (e.g., "Β1") → line_code with get_lines first.
      • `stop` can be a stop code (set stop_is_code=True) or a name (EL/EN),
        which will be resolved within one of the line’s routes.

    Internals:
      • web_routes_for_stop(stop_code) + get_stop_arrivals(stop_code)
      • unify_routes_and_arrivals(...) for a normalized per-route list

    Returns: List of per-route arrivals (up to max_arrivals_per_route each).
    """
    h = {**HEADERS, **(headers or {})}

    if stop_is_code:
        routes_for_stop = web_routes_for_stop(stop, h, cookies or COOKIES, timeout, session)
    else:
        routes = get_routes_for_line(line_code, h, cookies or COOKIES, timeout, session)
        if not routes:
            return []

        route_code = str(routes[0].get("route_code") or routes[0].get("RouteCode") or routes[0].get("routeCode"))
        details = get_route_details_and_stops(route_code, h, cookies or COOKIES, timeout, session)

        candidates = find_stops_by_descr(details, stop, lang="auto", exact=False)
        if not candidates:
            return []

        cand0 = candidates[0]
        stop_code = getattr(cand0, "stop_code", None)
        if stop_code is None and isinstance(cand0, dict):
            stop_code = cand0.get("stop_code") or cand0.get("StopCode") or cand0.get("code")

        if not stop_code:
            for c in candidates:
                sc = getattr(c, "stop_code", None) or (isinstance(c, dict) and (c.get("stop_code") or c.get("StopCode")))
                if not sc:
                    continue
                descr_el = getattr(c, "descr", None) or (isinstance(c, dict) and c.get("descr"))
                descr_en = getattr(c, "descr_eng", None) or (isinstance(c, dict) and c.get("descr_eng"))
                if (descr_el and stop.lower() in str(descr_el).lower()) or (descr_en and stop.lower() in str(descr_en).lower()):
                    stop_code = sc
                    break

        if not stop_code:
            return []

        stop = str(stop_code)
        routes_for_stop = web_routes_for_stop(stop, h, cookies or COOKIES, timeout, session)
    arrivals = get_stop_arrivals(stop, h, cookies or COOKIES, timeout, session)
    unified = unify_routes_and_arrivals(routes_for_stop, arrivals, max_arrivals_per_route=max_arrivals_per_route)
    return to_jsonable(unified)


@mcp.tool()
def get_bus_schedules(
    line_code: Union[int, str],
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> List[dict]:
    """
    Available schedule types (e.g., Winter Daily) for the line.

    Reminder:
      • Users give LineId (e.g., "Β1" or "904"). Resolve LineId → line_code via get_lines first.

    Returns: List of schedule-day entries (e.g., sdc_code="54" for WINTER DAILY).
    """
    h = {**HEADERS, **(headers or {})}
    schedules = get_schedule_days_masterline(line_code, h, cookies or COOKIES, timeout, session)
    return to_jsonable(schedules)


@mcp.tool()
def get_bus_departures(
    master_line_code: str,
    line_code: str,
    sched_day_code: str,
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> dict:
    """
    Planned departures for a specific schedule-day.

    Required identifiers (all resolved from the chosen LineId via get_lines):
      • master_line_code (internal)
      • line_code (internal)
      • sched_day_code (from get_bus_schedules)

    Returns: {"go": [...], "come": [...]} departure blocks.
    """
    h = {**HEADERS, **(headers or {})}
    resp = get_sched_lines(master_line_code, line_code, sched_day_code, h, cookies or COOKIES, timeout, session)
    return to_jsonable(resp)

@mcp.tool()
def get_routes_for_stop(
    stop: str,
    stop_is_code: bool = False,
    line_code: Optional[Union[int, str]] = None,
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> List[dict]:
    """
    Routes serving a specified stop.

    INPUTS
    - stop: a stop code (e.g., "60810") OR a stop name (EL/EN).
    - stop_is_code: set True if `stop` is already the numeric/code form.
    - line_code (optional): required when providing a stop *name*, so we can
      search that name inside a concrete line’s route(s) to resolve its code.

    FLOW (if stop_is_code=False):
      1) Requires line_code. Fetch one route for that line and its details.
      2) find_stops_by_descr(details, stop, lang="auto", exact=False) → pick best.
      3) Use the resolved stop_code.
      4) web_routes_for_stop(stop_code)

    RETURNS
    - List[dict]: each entry describes a route that serves the stop.
    """
    h = {**HEADERS, **(headers or {})}

    if not stop_is_code:
        if not line_code:
            return []
        routes = get_routes_for_line(line_code, h, cookies or COOKIES, timeout, session)
        if not routes:
            return []
        route_code = str(routes[0].get("route_code") or routes[0].get("RouteCode") or routes[0].get("routeCode"))
        details = get_route_details_and_stops(route_code, h, cookies or COOKIES, timeout, session)

        cands = find_stops_by_descr(details, stop, lang="auto", exact=False)
        if not cands:
            return []

        c0 = cands[0]
        stop_code = getattr(c0, "stop_code", None)
        if stop_code is None and isinstance(c0, dict):
            stop_code = c0.get("stop_code") or c0.get("StopCode") or c0.get("code")
        if not stop_code:
            return []

        stop = str(stop_code)

    routes_for_stop = web_routes_for_stop(stop, h, cookies or COOKIES, timeout, session)
    return to_jsonable(routes_for_stop)


@mcp.tool()
def get_arrivals_for_stop(
    stop: str,
    stop_is_code: bool = False,
    line_code: Optional[Union[int, str]] = None,
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> List[dict]:
    """
    Live ETAs for a specified stop.

    INPUTS
    - stop: a stop code (e.g., "60810") OR a stop name (EL/EN).
    - stop_is_code: set True if `stop` is already the numeric/code form.
    - line_code (optional): required when providing a stop *name*, so we can
      resolve the code via the line’s route(s).

    FLOW (if stop_is_code=False):
      1) Requires line_code. Fetch one route for that line and its details.
      2) find_stops_by_descr(details, stop, lang="auto", exact=False) → pick best.
      3) Use the resolved stop_code.
      4) get_stop_arrivals(stop_code)

    RETURNS
    - List[dict]: raw arrival entries (each typically includes route_code, veh_code, and minutes).
      If you need arrivals unified by route along with descriptors, call:
        unify_routes_and_arrivals(web_routes_for_stop(stop_code), arrivals)
      (or just use your existing `get_bus_arrivals_on_stop` tool).
    """
    h = {**HEADERS, **(headers or {})}

    if not stop_is_code:
        if not line_code:
            return []
        routes = get_routes_for_line(line_code, h, cookies or COOKIES, timeout, session)
        if not routes:
            return []
        route_code = str(routes[0].get("route_code") or routes[0].get("RouteCode") or routes[0].get("routeCode"))
        details = get_route_details_and_stops(route_code, h, cookies or COOKIES, timeout, session)

        cands = find_stops_by_descr(details, stop, lang="auto", exact=False)
        if not cands:
            return []

        c0 = cands[0]
        stop_code = getattr(c0, "stop_code", None)
        if stop_code is None and isinstance(c0, dict):
            stop_code = c0.get("stop_code") or c0.get("StopCode") or c0.get("code")
        if not stop_code:
            return []

        stop = str(stop_code)

    arrivals = get_stop_arrivals(stop, h, cookies or COOKIES, timeout, session)
    return to_jsonable(arrivals)


if __name__ == "__main__":
    mcp.run(transport="stdio")
