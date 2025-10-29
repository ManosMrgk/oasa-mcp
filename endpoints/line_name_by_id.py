from typing import Dict, List, Optional
import requests

from endpoints.utils.call_utils import HEADERS

def get_line_name(headers: Dict[str, str], line_id: int = 1015, cookies: Optional[Dict[str, str]] = None, timeout: int = 15,
    session: Optional[requests.Session] = None) -> Optional[List[Dict[str,str]]]:
    url = "https://telematics.oasa.gr/api/"
    params = {
        "act": "getLineName",
        "p1": str(line_id)
    }

    data = b""
    client = session or requests
    resp = client.post(url, params=params, headers=headers, cookies=cookies, data=data, timeout=timeout)
    resp.raise_for_status()

    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text}

if __name__ == "__main__":
    result = get_line_name(HEADERS, 1015)
    print(result)
