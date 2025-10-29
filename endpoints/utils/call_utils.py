from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional, TypedDict
import unicodedata


HEADERS = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "el-GR,el;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Origin": "https://telematics.oasa.gr",
        "Referer": "https://telematics.oasa.gr/en/",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/141.0.0.0 Safari/537.36"),
        "sec-ch-ua": '"Google Chrome";v="141", "Not?A_Brand";v="8", "Chromium";v="141"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
    }

COOKIES = None

@dataclass
class Line(TypedDict):
    LineCode: str
    LineID: str
    LineDescr: str
    LineDescrEng: str

@dataclass
class LineMlInfo:
    ml_code: str
    sdc_code: str
    line_code: str
    line_id: str
    line_descr: str
    line_descr_eng: str
    mld_master: str

@dataclass
class Route(TypedDict):
    route_code: str 
    route_id: str
    route_descr: str
    route_active: str
    route_descr_eng: str

@dataclass
class RoutePoint:
    x: float  # longitude
    y: float  # latitude
    order: int

@dataclass
class Stop:
    code: str
    id: str
    descr: str
    descr_eng: Optional[str]
    street: Optional[str]
    street_eng: Optional[str]
    heading: Optional[int]
    lat: float
    lng: float
    route_order: int
    stop_type: Optional[int]
    stop_amea: Optional[int]

@dataclass
class RouteDetailsAndStops:
    details: List[RoutePoint]
    stops: List[Stop]

@dataclass
class Schedule:
    """
    Typed shape inferred from the sample response of getScheduleDaysMasterline.

    Example JSON item:
    {
      "sdc_descr": "ΧΕΙΜΕΡΙΝΟ ΚΑΘΗΜΕΡΙΝΗ",
      "sdc_descr_eng": "WINTER DAILY",
      "sdc_code": "54",
      "": "0" # Odd key
    }

    Notes:
    - The API includes an odd key "" (empty string) with "0"/"1".
      We surface this as `flag` (string literal type).
    """
    sdc_descr: str
    sdc_descr_eng: str
    sdc_code: str
    flag: Literal["0", "1"]  # from the JSON key ""

@dataclass
class DailyScheduleItem:
    line_id: str
    sdd_code: str
    sdc_code: str
    sds_code: str
    sdd_aa: str
    sdd_line1: Optional[str]
    sdd_kp1: str
    sdd_start1: Optional[str]
    sde_start1: Optional[str]
    sde_end1: Optional[str]
    sdd_line2: str
    sdd_kp2: str
    sde_start2: Optional[str]
    sde_end2: Optional[str]
    sdd_sort: str
    line_circle: str
    line_descr: str
    line_descr_eng: str
    remarks: Optional[str]

@dataclass
class DailySchedule:
    come: List[DailyScheduleItem]
    go: Optional[List[DailyScheduleItem]] = None

@dataclass(frozen=True)
class SchedLineItem:
    line_id: str
    sde_code: str
    sdc_code: str
    sds_code: str
    sde_aa: str
    sde_line1: Optional[str]
    sde_kp1: str
    sde_start1: Optional[str]
    sde_end1: Optional[str]
    sde_line2: Optional[str]
    sde_kp2: str
    sde_start2: Optional[str]
    sde_end2: Optional[str]
    sde_sort: str
    sde_descr1: Optional[str] = None
    sde_descr2: Optional[str] = None
    line_circle: str = "0"
    line_descr: Optional[str] = None
    line_descr_eng: Optional[str] = None

@dataclass(frozen=True)
class SchedLinesResponse:
    come: List[SchedLineItem]
    go: List[SchedLineItem]
    
@dataclass
class StopArrival:
    route_code: str
    veh_code: str
    btime2: str 

@dataclass
class WebRouteForStop:
    RouteCode: str
    LineCode: str
    hidden: str
    RouteDescr: str
    RouteDescrEng: str
    RouteType: str
    RouteDistance: str
    LineID: str
    LineDescr: str
    LineDescrEng: str
    MasterLineCode: str

@dataclass
class ArrivalInfo:
    minutes: Optional[int]

@dataclass
class UnifiedRouteArrival:
    # Identity
    route_code: str
    line_code: Optional[int]
    line_id: str
    master_line_code: Optional[int]

    # Descriptions
    route_descr: str
    route_descr_eng: str
    line_descr: str
    line_descr_eng: str

    # Attributes
    route_type: Optional[int]
    route_distance_m: Optional[float]
    hidden: bool

    # Live arrivals
    arrivals: List[ArrivalInfo] = field(default_factory=list)

    # Convenience fields
    next_minutes: Optional[int] = None
    has_live: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

def _to_float(v: Any) -> float:
    if v is None:
        raise ValueError("Numeric field is None")
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).strip())

def _to_int(v: Any) -> int:
    if v is None:
        raise ValueError("Numeric field is None")
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return int(v)
    return int(str(v).strip())

def _opt_int(v: Any) -> Optional[int]:
    if v in (None, "", "null", "None"):
        return None
    try:
        return _to_int(v)
    except Exception:
        return None

def _opt_str(v: Any) -> Optional[str]:
    return None if v in (None, "null", "None", "") else str(v)

def _to_bool_str01(s: Optional[str]) -> bool:
    return str(s).strip() == "1"

def _normalize(s: Optional[str]) -> str:
    """
    Casefold + strip diacritics + collapse whitespace.
    Returns "" for None.
    """
    if not s:
        return ""

    s_norm = unicodedata.normalize("NFKD", s)
    s_no_accents = "".join(ch for ch in s_norm if not unicodedata.combining(ch))

    s_ws = " ".join(s_no_accents.split())
    return s_ws.casefold()

def _parse_sched_item(obj: Dict[str, Any]) -> SchedLineItem:
    return SchedLineItem(
        line_id=obj.get("line_id"),
        sde_code=obj.get("sde_code"),
        sdc_code=obj.get("sdc_code"),
        sds_code=obj.get("sds_code"),
        sde_aa=obj.get("sde_aa"),
        sde_line1=obj.get("sde_line1"),
        sde_kp1=obj.get("sde_kp1"),
        sde_start1=obj.get("sde_start1"),
        sde_end1=obj.get("sde_end1"),
        sde_line2=obj.get("sde_line2"),
        sde_kp2=obj.get("sde_kp2"),
        sde_start2=obj.get("sde_start2"),
        sde_end2=obj.get("sde_end2"),
        sde_sort=obj.get("sde_sort"),
        sde_descr1=obj.get("sde_descr1"),
        sde_descr2=obj.get("sde_descr2"),
        line_circle=obj.get("line_circle"),
        line_descr=obj.get("line_descr"),
        line_descr_eng=obj.get("line_descr_eng"),
    )
