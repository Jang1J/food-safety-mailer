"""
식품안전정보 자동 수집 & 주간 메일링 시스템
메인 진입점

사용법:
    python main.py collect                  # 즉시 데이터 수집
    python main.py collect --from 20260101 --to 20260224  # 기간 지정 수집
    python main.py mail                     # 즉시 주간 메일 발송
    python main.py run                      # 스케줄러 실행 (데몬 모드)
    python main.py stats                    # DB 통계 확인
"""

import argparse
import logging
import os
import sys

import yaml
from dotenv import load_dotenv

from src.collector import Collector
from src.database import Database
from src.mailer import Mailer
from src.scheduler import AppScheduler

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def load_config(config_path: str = "config.yaml") -> dict:
    """설정 파일 로드 + 환경변수 병합."""
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # 환경변수에서 민감 정보 주입
    config["api_key"] = os.getenv("FOODINFO_API_KEY", "")
    config["smtp_host"] = os.getenv("SMTP_HOST", "smtp.gmail.com")
    config["smtp_port"] = int(os.getenv("SMTP_PORT", "587"))
    config["smtp_user"] = os.getenv("SMTP_USER", "")
    config["smtp_password"] = os.getenv("SMTP_PASSWORD", "")
    config["smtp_use_tls"] = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    config["openai_api_key"] = os.getenv("OPENAI_API_KEY", "")
    config["gemini_api_key"] = os.getenv("GEMINI_API_KEY", "")

    # config.yaml의 recipients를 mailing 하위로 매핑
    if "recipients" in config:
        config.setdefault("mailing", {})["recipients"] = config["recipients"]

    return config


def cmd_collect(args, config):
    """데이터 수집 커맨드."""
    db = Database(config["database"]["path"])
    collector = Collector(config, db)
    result = collector.collect(start_date=args.start, end_date=args.end)
    print(f"\n수집 완료:")
    print(f"  조회: {result['fetched']}건")
    print(f"  신규 저장: {result['new']}건")
    print(f"  중복 스킵: {result['duplicates']}건")
    if result["errors"]:
        print(f"  오류: {result['errors']}")


def cmd_mail(args, config):
    """메일 발송 커맨드."""
    if not config.get("smtp_user"):
        print("오류: SMTP 설정이 없습니다. .env 파일을 확인해주세요.")
        sys.exit(1)

    db = Database(config["database"]["path"])
    mailer = Mailer(config, db)
    result = mailer.send_weekly_digest()
    print(f"\n메일 발송 완료:")
    print(f"  발송: {result['sent']}건")
    print(f"  스킵(이미발송): {result['skipped']}건")
    print(f"  실패: {result['failed']}건")
    for d in result["details"]:
        print(f"    - {d['email']}: {d['status']}")


def cmd_run(args, config):
    """스케줄러 실행 (데몬 모드)."""
    db = Database(config["database"]["path"])
    collector = Collector(config, db)
    mailer = Mailer(config, db)
    scheduler = AppScheduler(collector, mailer, config)
    print("스케줄러 시작 (Ctrl+C로 종료)")
    print(f"  수집: {config.get('collection', {}).get('cron', '0 9 * * *')}")
    print(f"  메일: {config.get('mailing', {}).get('cron', '0 10 * * 1')}")
    scheduler.start()


def cmd_stats(args, config):
    """DB 통계 확인."""
    db = Database(config["database"]["path"])
    stats = db.get_stats()
    print(f"\nDB 통계:")
    print(f"  총 항목: {stats['total_items']}건")
    print(f"  수집 국가: {', '.join(stats['countries']) if stats['countries'] else '없음'}")
    print(f"  최신 날짜: {stats['latest_date'] or '없음'}")


def main():
    parser = argparse.ArgumentParser(
        description="식품안전정보 자동 수집 & 주간 메일링 시스템"
    )
    parser.add_argument(
        "--config", default="config.yaml", help="설정 파일 경로 (기본: config.yaml)"
    )
    subparsers = parser.add_subparsers(dest="command", help="실행할 명령")

    # collect
    p_collect = subparsers.add_parser("collect", help="데이터 수집")
    p_collect.add_argument("--from", dest="start", help="시작일 (yyyyMMdd)")
    p_collect.add_argument("--to", dest="end", help="종료일 (yyyyMMdd)")

    # mail
    subparsers.add_parser("mail", help="주간 다이제스트 메일 즉시 발송")

    # run
    subparsers.add_parser("run", help="스케줄러 실행 (데몬 모드)")

    # stats
    subparsers.add_parser("stats", help="DB 통계 확인")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    config = load_config(args.config)

    commands = {
        "collect": cmd_collect,
        "mail": cmd_mail,
        "run": cmd_run,
        "stats": cmd_stats,
    }
    commands[args.command](args, config)


if __name__ == "__main__":
    main()
