"""
스케줄러 모듈
- 매일: API 데이터 수집
- 주 1회: 다이제스트 메일 발송
"""

import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from src.collector import Collector
from src.mailer import Mailer

logger = logging.getLogger(__name__)


def parse_cron(cron_str: str) -> dict:
    """cron 문자열 '분 시 일 월 요일'을 APScheduler 인자로 변환."""
    parts = cron_str.strip().split()
    keys = ["minute", "hour", "day", "month", "day_of_week"]
    return {k: v for k, v in zip(keys, parts)}


class AppScheduler:
    def __init__(self, collector: Collector, mailer: Mailer, config: dict):
        self.collector = collector
        self.mailer = mailer
        self.config = config
        self.scheduler = BlockingScheduler()

    def start(self):
        """스케줄 등록 후 실행."""
        # 매일 데이터 수집
        collect_cron = self.config.get("collection", {}).get("cron", "0 9 * * *")
        self.scheduler.add_job(
            self._run_collection,
            CronTrigger(**parse_cron(collect_cron)),
            id="daily_collect",
            name="일일 데이터 수집",
            replace_existing=True,
        )
        logger.info(f"수집 스케줄 등록: {collect_cron}")

        # 주 1회 메일 발송
        mail_cron = self.config.get("mailing", {}).get("cron", "0 10 * * 1")
        self.scheduler.add_job(
            self._run_mailing,
            CronTrigger(**parse_cron(mail_cron)),
            id="weekly_mail",
            name="주간 다이제스트 메일 발송",
            replace_existing=True,
        )
        logger.info(f"메일링 스케줄 등록: {mail_cron}")

        logger.info("스케줄러 시작")
        try:
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("스케줄러 종료")

    def _run_collection(self):
        """수집 작업 실행."""
        logger.info("=== 일일 수집 시작 ===")
        try:
            result = self.collector.collect()
            logger.info(f"수집 결과: {result}")
        except Exception as e:
            logger.error(f"수집 중 오류: {e}", exc_info=True)

    def _run_mailing(self):
        """메일 발송 작업 실행."""
        logger.info("=== 주간 메일 발송 시작 ===")
        try:
            result = self.mailer.send_weekly_digest()
            logger.info(f"메일 발송 결과: {result}")
        except Exception as e:
            logger.error(f"메일 발송 중 오류: {e}", exc_info=True)
