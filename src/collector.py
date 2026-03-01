"""
식품안전정보원 API 데이터 수집 모듈
공식 오픈 API를 통해 국내외 일일정보를 수집
"""

import hashlib
import html
import re
import time
import logging
from datetime import datetime, timedelta
from typing import Optional

import requests

from src.database import Database

logger = logging.getLogger(__name__)


def strip_html(text: str) -> str:
    """HTML 태그 제거 후 텍스트만 반환."""
    text = html.unescape(text)
    return re.sub(r"<[^>]+>", "", text).strip()


def make_content_hash(title: str, url: str, date: str) -> str:
    """중복 판별용 해시 생성."""
    raw = f"{title}|{url}|{date}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Collector:
    def __init__(self, config: dict, db: Database):
        self.api_url = config["api"]["base_url"]
        self.api_key = config.get("api_key", "")
        self.page_size = config["api"].get("page_size", 100)
        self.rate_limit = config["api"].get("rate_limit_per_min", 30)
        self.target_countries = config.get("countries", [])
        self.target_info_types = config.get("info_types", [])
        self.db = db

    def collect(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> dict:
        """
        지정 기간의 데이터를 API에서 수집하여 DB에 저장.
        날짜 미지정 시 어제~오늘 수집.
        반환: {"fetched": int, "new": int, "duplicates": int, "errors": list}
        """
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")
        if not start_date:
            start_date = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")

        logger.info(f"수집 시작: {start_date} ~ {end_date}")

        result = {"fetched": 0, "new": 0, "duplicates": 0, "errors": []}
        start_index = 1

        while True:
            end_index = start_index + self.page_size - 1
            items, total = self._fetch_page(start_date, end_date, start_index, end_index)

            if items is None:
                result["errors"].append(f"API 호출 실패: page {start_index}")
                break

            for item in items:
                result["fetched"] += 1
                processed = self._process_item(item)

                if not self._passes_filter(processed):
                    continue

                if self.db.insert_item(processed):
                    result["new"] += 1
                else:
                    result["duplicates"] += 1

            if start_index + self.page_size - 1 >= total:
                break

            start_index += self.page_size
            # rate limit 준수
            time.sleep(60 / self.rate_limit)

        logger.info(
            f"수집 완료: 조회 {result['fetched']}건, "
            f"신규 {result['new']}건, 중복 {result['duplicates']}건"
        )
        return result

    def _fetch_page(
        self, bgnde: str, endde: str, start: int, end: int
    ) -> tuple[Optional[list], int]:
        """API에서 한 페이지 데이터 조회."""
        params = {
            "apiKey": self.api_key,
            "bgnde": bgnde,
            "endde": endde,
            "startIndex": start,
            "endIndex": end,
        }
        try:
            resp = requests.get(self.api_url, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            if data.get("RESULT", {}).get("CODE") != "200":
                msg = data.get("RESULT", {}).get("MSG", "Unknown error")
                logger.error(f"API 오류: {msg}")
                return None, 0

            total = int(data.get("TOTAL_COUNT", 0))
            items = data.get("ITEMS", [])
            return items, total

        except requests.RequestException as e:
            logger.error(f"API 요청 실패: {e}")
            return None, 0

    def _process_item(self, raw: dict) -> dict:
        """API 응답 항목을 정규화."""
        return {
            "api_id": raw.get("ID", ""),
            "title": raw.get("TITLE", "").strip(),
            "registration_date": raw.get("REGISTRATION_DATE", ""),
            "country": raw.get("COUNTRY", "").strip(),
            "info_type": raw.get("INFO_TYPE", "").strip(),
            "content": strip_html(raw.get("CONTENT", "")),
            "original_url": raw.get("ORIGINAL_URL", "").strip(),
            "content_hash": make_content_hash(
                raw.get("TITLE", ""),
                raw.get("ORIGINAL_URL", ""),
                raw.get("REGISTRATION_DATE", ""),
            ),
        }

    def _passes_filter(self, item: dict) -> bool:
        """국가/정보유형 필터 통과 여부."""
        if self.target_countries and item["country"] not in self.target_countries:
            return False
        if self.target_info_types and item["info_type"] not in self.target_info_types:
            return False
        return True
