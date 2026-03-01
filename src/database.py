"""
식품안전정보 데이터베이스 모듈
SQLite 기반 데이터 저장/조회/중복 관리
"""

import sqlite3
import os
from datetime import datetime
from typing import Optional


class Database:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._init_tables()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self):
        conn = self._get_conn()
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS daily_info (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    api_id TEXT,
                    title TEXT NOT NULL,
                    registration_date TEXT,
                    country TEXT,
                    info_type TEXT,
                    content TEXT,
                    original_url TEXT,
                    content_hash TEXT UNIQUE NOT NULL,
                    collected_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_daily_info_country
                    ON daily_info(country);
                CREATE INDEX IF NOT EXISTS idx_daily_info_date
                    ON daily_info(registration_date);
                CREATE INDEX IF NOT EXISTS idx_daily_info_hash
                    ON daily_info(content_hash);

                CREATE TABLE IF NOT EXISTS mailing_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sent_at TEXT NOT NULL,
                    week_key TEXT UNIQUE NOT NULL,
                    recipient_email TEXT NOT NULL,
                    item_count INTEGER,
                    status TEXT DEFAULT 'success',
                    error_message TEXT
                );
            """)
            conn.commit()
        finally:
            conn.close()

    def insert_item(self, item: dict) -> bool:
        """항목 삽입. 중복이면 False 반환."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT INTO daily_info
                   (api_id, title, registration_date, country,
                    info_type, content, original_url, content_hash, collected_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    item["api_id"],
                    item["title"],
                    item["registration_date"],
                    item["country"],
                    item["info_type"],
                    item["content"],
                    item["original_url"],
                    item["content_hash"],
                    datetime.now().isoformat(),
                ),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def get_items_for_period(
        self,
        start_date: str,
        end_date: str,
        countries: Optional[list[str]] = None,
    ) -> list[dict]:
        """기간 내 항목 조회. 국가 필터 선택적 적용."""
        conn = self._get_conn()
        try:
            query = """
                SELECT * FROM daily_info
                WHERE registration_date >= ? AND registration_date <= ?
            """
            params: list = [start_date, end_date]

            if countries:
                placeholders = ",".join("?" for _ in countries)
                query += f" AND country IN ({placeholders})"
                params.extend(countries)

            query += " ORDER BY country, registration_date DESC"
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def is_week_mailed(self, week_key: str, recipient_email: str) -> bool:
        """해당 주에 해당 수신자에게 이미 발송했는지 확인."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT 1 FROM mailing_log WHERE week_key = ? AND recipient_email = ? AND status = 'success'",
                (week_key, recipient_email),
            ).fetchone()
            return row is not None
        finally:
            conn.close()

    def log_mailing(
        self,
        week_key: str,
        recipient_email: str,
        item_count: int,
        status: str = "success",
        error_message: str = "",
    ):
        """메일 발송 로그 기록."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO mailing_log
                   (sent_at, week_key, recipient_email, item_count, status, error_message)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now().isoformat(),
                    week_key,
                    recipient_email,
                    item_count,
                    status,
                    error_message,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_stats(self) -> dict:
        """DB 통계 반환."""
        conn = self._get_conn()
        try:
            total = conn.execute("SELECT COUNT(*) FROM daily_info").fetchone()[0]
            countries = conn.execute(
                "SELECT DISTINCT country FROM daily_info ORDER BY country"
            ).fetchall()
            latest = conn.execute(
                "SELECT MAX(registration_date) FROM daily_info"
            ).fetchone()[0]
            return {
                "total_items": total,
                "countries": [r[0] for r in countries],
                "latest_date": latest,
            }
        finally:
            conn.close()
