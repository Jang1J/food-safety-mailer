"""
LLM 기반 주간 동향 요약 모듈
OpenAI GPT를 사용하여 국가별 식품 법규 동향을 요약
"""

import logging
from collections import OrderedDict

from openai import OpenAI

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """당신은 식품 법규 전문 애널리스트입니다.
주어진 국가의 식품안전 관련 정보를 분석하여 핵심 동향을 요약해주세요.

규칙:
1. 각 국가별로 3~5개의 핵심 포인트로 요약
2. 각 포인트는 1줄로 간결하게 (50자 이내)
3. 정보 유형(위해식품정보/법제도정보/글로벌동향)을 앞에 태그로 표시
4. 수출 기업이 주의해야 할 사항 위주로 우선순위 정리
5. 한국어로 작성
"""

COUNTRY_PROMPT_TEMPLATE = """아래는 {country}의 최근 1주간 식품안전 관련 정보 {count}건입니다.
핵심 동향을 3~5개 포인트로 요약해주세요.

---
{items_text}
---

형식:
• [정보유형] 핵심 내용 요약
"""

OVERVIEW_PROMPT_TEMPLATE = """아래는 이번 주 12개국 식품안전 동향 요약입니다.
전체를 아우르는 총평을 3줄 이내로 작성해주세요.
수출 기업이 이번 주에 특히 주의해야 할 포인트를 강조해주세요.

---
{all_summaries}
---

형식:
이번 주 글로벌 식품안전 동향 총평 (3줄 이내)
"""


class Summarizer:
    def __init__(self, config: dict):
        self.api_key = config.get("openai_api_key", "")
        self.model = config.get("summarizer", {}).get("model", "gpt-4o-mini")
        self.client = OpenAI(api_key=self.api_key)

    def summarize_by_country(self, items_by_country: OrderedDict) -> dict:
        """
        국가별 데이터를 LLM으로 요약.
        반환: {
            "overview": "전체 총평",
            "countries": {
                "유럽연합": "• [법제도] ...\n• [위해식품] ...",
                ...
            }
        }
        """
        result = {"overview": "", "countries": {}}

        for country, items in items_by_country.items():
            try:
                summary = self._summarize_country(country, items)
                result["countries"][country] = summary
                logger.info(f"요약 완료: {country} ({len(items)}건)")
            except Exception as e:
                logger.error(f"요약 실패: {country} - {e}")
                result["countries"][country] = f"(요약 생성 실패: {len(items)}건의 원본 데이터 참조)"

        # 전체 총평 생성
        try:
            result["overview"] = self._generate_overview(result["countries"])
            logger.info("전체 총평 생성 완료")
        except Exception as e:
            logger.error(f"총평 생성 실패: {e}")
            result["overview"] = ""

        return result

    def _summarize_country(self, country: str, items: list[dict]) -> str:
        """한 국가의 데이터를 요약."""
        items_text = ""
        for item in items:
            items_text += f"[{item.get('info_type', '')}] {item.get('title', '')}\n"
            content = item.get("content", "")
            if content:
                items_text += f"  내용: {content[:200]}\n"
            items_text += "\n"

        prompt = COUNTRY_PROMPT_TEMPLATE.format(
            country=country,
            count=len(items),
            items_text=items_text[:3000],
        )

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=500,
        )

        return response.choices[0].message.content.strip()

    def _generate_overview(self, country_summaries: dict) -> str:
        """전체 국가 요약을 바탕으로 총평 생성."""
        all_summaries = ""
        for country, summary in country_summaries.items():
            all_summaries += f"## {country}\n{summary}\n\n"

        prompt = OVERVIEW_PROMPT_TEMPLATE.format(all_summaries=all_summaries)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=300,
        )

        return response.choices[0].message.content.strip()
