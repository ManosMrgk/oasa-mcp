from typing import Any, Dict, List, Optional, Union
import requests
from endpoints.utils.call_utils import HEADERS, DailySchedule, DailyScheduleItem, SchedLineItem, SchedLinesResponse, Schedule, _parse_sched_item


def get_schedule_days_masterline(
    line_code: int | str,
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> List[Schedule]:
    """
    GET https://telematics.oasa.gr/api/?act=getScheduleDaysMasterline&p1=<line_code>

    Args:
        line_code: LineCode (e.g., 938). Accepts int or str.
        headers: HTTP headers to send.
        cookies: Optional cookie dict.
        timeout: Request timeout in seconds.
        session: Optional requests.Session for connection reuse.

    Returns:
        A list of Schedule records.
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "getScheduleDaysMasterline", "p1": str(line_code)}

    client = session or requests
    resp = client.get(url, params=params, headers=headers, cookies=cookies, timeout=timeout)
    resp.raise_for_status()

    data = resp.json()
    if not data:
        data = []

    result: List[Schedule] = []
    for item in data:
        result.append(
            Schedule(
                sdc_descr=str(item.get("sdc_descr", "")),
                sdc_descr_eng=str(item.get("sdc_descr_eng", "")),
                sdc_code=str(item.get("sdc_code", "")),
                flag=str(item.get("", "0")) if str(item.get("", "0")) in {"0", "1"} else "0",
            )
        )
    return result

def get_daily_schedule(
    line_code: Union[int, str],
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> DailySchedule:
    """
    GET https://telematics.oasa.gr/api/?act=getDailySchedule&line_code=<line_code>

    Args:
        line_code: e.g. 938 (LineCode).
        headers: HTTP headers to send.
        cookies: Optional cookie dict.
        timeout: Request timeout in seconds.
        session: Optional requests.Session for connection reuse.

    Returns:
        DailySchedule with typed items for "come" (and optional "go" if present).
    """
    url = "https://telematics.oasa.gr/api/"
    params = {"act": "getDailySchedule", "line_code": str(line_code)}

    client = session or requests
    resp = client.get(url, params=params, headers=headers, cookies=cookies, timeout=timeout)
    resp.raise_for_status()
    payload: Dict[str, Any] = resp.json()

    def _coerce_item(obj: Dict[str, Any]) -> DailyScheduleItem:
        return DailyScheduleItem(
            line_id=str(obj.get("line_id", "")),
            sdd_code=str(obj.get("sdd_code", "")),
            sdc_code=str(obj.get("sdc_code", "")),
            sds_code=str(obj.get("sds_code", "")),
            sdd_aa=str(obj.get("sdd_aa", "")),
            sdd_line1=obj.get("sdd_line1"),
            sdd_kp1=str(obj.get("sdd_kp1", "")),
            sdd_start1=obj.get("sdd_start1"),
            sde_start1=obj.get("sde_start1"),
            sde_end1=obj.get("sde_end1"),
            sdd_line2=str(obj.get("sdd_line2", "")),
            sdd_kp2=str(obj.get("sdd_kp2", "")),
            sde_start2=obj.get("sde_start2"),
            sde_end2=obj.get("sde_end2"),
            sdd_sort=str(obj.get("sdd_sort", "")),
            line_circle=str(obj.get("line_circle", "")),
            line_descr=str(obj.get("line_descr", "")),
            line_descr_eng=str(obj.get("line_descr_eng", "")),
            remarks=obj.get("remarks"),
        )

    come_list = [ _coerce_item(it) for it in payload.get("come", []) ]
    go_list_raw = payload.get("go")
    go_list = [ _coerce_item(it) for it in go_list_raw ] if isinstance(go_list_raw, list) else None

    return DailySchedule(come=come_list, go=go_list)

def get_sched_lines(
    master_line_code: str,
    line_code: str,
    sched_day_code: str,
    headers: Dict[str, str],
    cookies: Optional[Dict[str, str]] = None,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> SchedLinesResponse:
    """
    POST https://telematics.oasa.gr/api/?act=getSchedLines&p1=<master_line_code>&p2=<sched_day_code>&p3=<line_code>

    Args:
      p1=MasterLineCode, 
      p2=Selected Schedule Program eg. WINTER DAILY, 
      p3=LineCode

    Returns:
      SchedLinesResponse with 'come' and 'go' lists parsed to SchedLineItem.
    """

    url = "https://telematics.oasa.gr/api/"

    params = {
        "act": "getSchedLines",
        "p1": master_line_code,
        "p2": sched_day_code,
        "p3": line_code,
    }

    client = session or requests.Session()

    try:
        resp = client.post(url, params=params, headers=headers, cookies=cookies, data=b"", timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()

        come_raw = payload.get("come", []) or []
        go_raw = payload.get("go", []) or []

        come = [_parse_sched_item(item) for item in come_raw if isinstance(item, dict)]
        go = [_parse_sched_item(item) for item in go_raw if isinstance(item, dict)]

        return SchedLinesResponse(come=come, go=go)

    except requests.HTTPError as e:
        msg = f"getSchedLines HTTP {e.response.status_code if e.response else '??'}: {e}"
        raise RuntimeError(msg) from e
    except ValueError as e:
        raise RuntimeError(f"getSchedLines invalid JSON: {e}") from e
    except requests.RequestException as e:
        raise RuntimeError(f"getSchedLines request error: {e}") from e


if __name__ == "__main__":
    p1_master_line = "107"
    p2_day_code = "54"
    p3_line_code = "938"

    sched = get_sched_lines(
        p1_master_line,
        p2_day_code,
        p3_line_code,
        cookie=None,
    )

    print(f"come: {len(sched.come)} items, go: {len(sched.go)} items")

    def summarize(items: List[SchedLineItem], label: str, n: int = 3):
        print(f"\n{label}:")
        for it in items[:n]:
            print(
                f"- start1={it.sde_start1} end1={it.sde_end1} | "
                f"start2={it.sde_start2} end2={it.sde_end2} | line_id={it.line_id}"
            )
    summarize(sched.go, "GO")
    summarize(sched.come, "COME")

if __name__ == "__main__":
    schedules : List[Schedule] = get_schedule_days_masterline(
        line_code=938,
        headers=HEADERS,
        cookies=None,
    )
    for s in schedules:
        print(s)

    print("Daily schedule:")
    schedule = get_daily_schedule(938, headers=HEADERS, cookies=None)
    print(schedule)