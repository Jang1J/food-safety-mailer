"""
주간 다이제스트 메일 발송 모듈
"""

import smtplib
import logging
from collections import OrderedDict
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from jinja2 import Environment, FileSystemLoader

from src.database import Database
from src.summarizer import Summarizer

logger = logging.getLogger(__name__)

TEMPLATE_DIR = "src/templates"
MAX_CONTENT_PREVIEW = 150  # 본문 미리보기 최대 글자수


class Mailer:
    def __init__(self, config: dict, db: Database):
        self.config = config
        self.db = db
        # LLM 요약 기능 (OpenAI 키가 있을 때 활성화)
        self.summarizer = None
        if config.get("openai_api_key"):
            self.summarizer = Summarizer(config)
        self.smtp_host = config["smtp_host"]
        self.smtp_port = config["smtp_port"]
        self.smtp_user = config["smtp_user"]
        self.smtp_password = config["smtp_password"]
        self.smtp_use_tls = config.get("smtp_use_tls", True)
        self.sender_name = config["mailing"].get("sender_name", "식품안전정보 자동알림")
        self.subject_prefix = config["mailing"].get("subject_prefix", "[식품법규동향]")
        self.recipients = config["mailing"].get("recipients", [])

        self.jinja_env = Environment(
            loader=FileSystemLoader(TEMPLATE_DIR),
            autoescape=True,
        )

    def send_weekly_digest(self, target_date: datetime = None) -> dict:
        """
        주간 다이제스트 메일 발송.
        target_date 기준으로 지난 7일간의 데이터를 취합.
        """
        if target_date is None:
            target_date = datetime.now()

        period_end = target_date.strftime("%Y-%m-%d")
        period_start = (target_date - timedelta(days=7)).strftime("%Y-%m-%d")
        week_key = f"{period_start}__{period_end}"

        results = {"sent": 0, "skipped": 0, "failed": 0, "details": []}

        for recipient in self.recipients:
            email = recipient["email"]
            name = recipient.get("name", "")
            countries = recipient.get("countries", []) or None

            # 중복 발송 방지
            if self.db.is_week_mailed(week_key, email):
                logger.info(f"이미 발송됨: {email} ({week_key})")
                results["skipped"] += 1
                continue

            # 데이터 조회
            items = self.db.get_items_for_period(period_start, period_end, countries)

            # 국가별 그룹핑
            items_by_country = self._group_by_country(items)
            total_count = sum(len(v) for v in items_by_country.values())

            # LLM 요약 생성
            summary_data = {"overview": "", "countries": {}}
            if self.summarizer and total_count > 0:
                logger.info(f"LLM 요약 생성 중... ({total_count}건)")
                summary_data = self.summarizer.summarize_by_country(items_by_country)

            # 메일 본문 생성
            subject = f"{self.subject_prefix} {period_start} ~ {period_end} ({total_count}건)"
            html_body = self._render_template(
                subject=subject,
                period_start=period_start,
                period_end=period_end,
                items_by_country=items_by_country,
                total_count=total_count,
                country_count=len(items_by_country),
                send_date=target_date.strftime("%Y-%m-%d"),
                sender_email=self.smtp_user,
                overview=summary_data.get("overview", ""),
                country_summaries=summary_data.get("countries", {}),
            )

            # 발송
            try:
                self._send_email(email, name, subject, html_body)
                self.db.log_mailing(week_key, email, total_count, "success")
                results["sent"] += 1
                results["details"].append({"email": email, "status": "sent", "count": total_count})
                logger.info(f"발송 성공: {email} ({total_count}건)")
            except Exception as e:
                self.db.log_mailing(week_key, email, total_count, "failed", str(e))
                results["failed"] += 1
                results["details"].append({"email": email, "status": "failed", "error": str(e)})
                logger.error(f"발송 실패: {email} - {e}")

        return results

    def _group_by_country(self, items: list[dict]) -> OrderedDict:
        """항목을 국가별로 그룹핑. 건수 많은 국가 순서."""
        groups: dict[str, list] = {}
        for item in items:
            country = item.get("country", "기타")
            if country not in groups:
                groups[country] = []
            # 본문 미리보기 추가
            content = item.get("content", "")
            item["content_preview"] = (
                content[:MAX_CONTENT_PREVIEW] + "..." if len(content) > MAX_CONTENT_PREVIEW else content
            )
            groups[country].append(item)

        # 건수 내림차순 정렬
        return OrderedDict(sorted(groups.items(), key=lambda x: -len(x[1])))

    def _render_template(self, **kwargs) -> str:
        """Jinja2 템플릿으로 HTML 메일 본문 생성."""
        template = self.jinja_env.get_template("weekly_digest.html")
        return template.render(**kwargs)

    def _send_email(self, to_email: str, to_name: str, subject: str, html_body: str):
        """SMTP로 이메일 발송."""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{self.sender_name} <{self.smtp_user}>"
        msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email

        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            if self.smtp_use_tls:
                server.starttls()
            server.login(self.smtp_user, self.smtp_password)
            server.sendmail(self.smtp_user, to_email, msg.as_string())
