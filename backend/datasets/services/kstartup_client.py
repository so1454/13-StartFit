"""K-Startup v02 공고 조회. 인증키·인증 URL·응답 본문은 오류에 넣지 않는다."""
from dataclasses import dataclass
import os
from urllib.parse import unquote

import requests

ANNOUNCEMENTS_URL = (
    "https://apis.data.go.kr/B552735/kisedKstartupService02/getAnnouncementInformation02"
)
SOURCE_URL = "https://www.data.go.kr/data/15125364/openapi.do"
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class KStartupError(Exception):
    """인증정보를 포함하지 않는 수집 오류."""


@dataclass(frozen=True)
class AnnouncementPage:
    number: int
    per_page: int
    match_count: int
    total_count: int
    records: list


def _count(payload, key):
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise KStartupError(f"K-Startup 응답의 {key} 값이 올바르지 않습니다.")
    if isinstance(value, str) and not value.isdecimal():
        raise KStartupError(f"K-Startup 응답의 {key} 값이 올바르지 않습니다.")
    value = int(value)
    if value < 0:
        raise KStartupError(f"K-Startup 응답의 {key} 값이 올바르지 않습니다.")
    return value


def parse_page(payload, expected_page, requested_size):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise KStartupError("K-Startup 공고 배열을 확인할 수 없습니다. 인증·응답 형식을 확인하세요.")
    records = payload["data"]
    current = _count(payload, "currentCount")
    number = _count(payload, "page")
    size = _count(payload, "perPage")
    matched = _count(payload, "matchCount")
    total = _count(payload, "totalCount")
    if (
        number != expected_page or size != requested_size
        or current != len(records) or current > size
        or matched > total or size < 1
        or (matched == 0 and current != 0)
    ):
        raise KStartupError("K-Startup 페이지·건수 정보가 일치하지 않습니다.")
    return AnnouncementPage(number, size, matched, total, records)


class KStartupClient:
    def __init__(self, api_key=None, session=None, timeout=(5, 20)):
        key = os.getenv("DATA_GO_KR_API_KEY", "") if api_key is None else api_key
        if not isinstance(key, str) or not key.strip():
            raise KStartupError("DATA_GO_KR_API_KEY를 서버 환경변수에 설정해주세요.")
        self._api_key = unquote(key.strip())
        self._session = session or requests.Session()
        self._owns_session = session is None
        self.timeout = timeout

    def close(self):
        if self._owns_session:
            self._session.close()

    def fetch_page(self, page=1, per_page=100, recruiting="Y"):
        if isinstance(page, bool) or not isinstance(page, int) or page < 1:
            raise KStartupError("page는 1 이상 정수여야 합니다.")
        if isinstance(per_page, bool) or not isinstance(per_page, int) or not 1 <= per_page <= 100:
            raise KStartupError("per_page는 1~100 사이 정수여야 합니다.")
        if recruiting not in {"Y", "N"}:
            raise KStartupError("모집 여부는 Y 또는 N이어야 합니다.")
        try:
            response = self._session.get(
                ANNOUNCEMENTS_URL,
                params={
                    "serviceKey": self._api_key, "page": page, "perPage": per_page,
                    "returnType": "json", "cond[rcrt_prgs_yn::EQ]": recruiting,
                },
                timeout=self.timeout,
                allow_redirects=False,
            )
        except requests.Timeout:
            raise KStartupError("K-Startup 조회 시간이 초과됐습니다. 이전 수집 자료를 유지하고 재시도하세요.") from None
        except requests.RequestException:
            raise KStartupError("K-Startup 연결에 실패했습니다. 이전 수집 자료를 유지하고 재시도하세요.") from None
        if response.status_code in {401, 403}:
            raise KStartupError("K-Startup 인증키와 API 활용신청 승인 상태를 확인해주세요.")
        if response.status_code == 429:
            raise KStartupError("K-Startup 호출 한도에 도달했습니다. 잠시 후 재시도하세요.")
        if response.status_code != 200:
            raise KStartupError(f"K-Startup 조회 실패 (HTTP {response.status_code}).")
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise KStartupError("K-Startup 응답이 너무 큽니다. 페이지 크기를 줄여주세요.")
        try:
            payload = response.json()
        except ValueError:
            raise KStartupError("K-Startup이 JSON 공고를 반환하지 않았습니다. 인증·서비스 상태를 확인하세요.") from None
        return parse_page(payload, page, per_page)

    def collect(self, per_page=100, max_pages=10, recruiting="Y"):
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 1000:
            raise KStartupError("max_pages는 1~1000 사이 정수여야 합니다.")
        records = []
        first_count = None
        stable = True
        complete = False
        for number in range(1, max_pages + 1):
            page = self.fetch_page(number, per_page, recruiting)
            if first_count is None:
                first_count = page.match_count
            stable = stable and page.match_count == first_count
            records.extend(page.records)
            if number * per_page >= page.match_count:
                complete = True
                break
            if len(page.records) < per_page:
                raise KStartupError("K-Startup 공고 건수에 비해 페이지가 짧습니다. 수집을 다시 시도하세요.")
        return records, {
            "pages_fetched": number,
            "expected_count": first_count,
            "raw_count": len(records),
            "is_complete": complete and stable,
            "count_stable": stable,
            "recruiting_filter": recruiting,
        }
