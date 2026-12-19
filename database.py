"""데이터베이스 모듈 (SQLite)

- mice 테이블      : 마우스 30종 스펙 (data/mice.csv 에서 불러옴)
- diagnoses 테이블 : 사용자가 손 진단을 할 때마다 입력값과 1순위 추천 결과를 저장
"""
import csv
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "instance" / "mousefit.db"
CSV_PATH = BASE_DIR / "data" / "mice.csv"


def get_conn():
    """DB 연결을 만든다. row_factory 덕분에 결과를 dict 처럼 row['model'] 로 꺼낼 수 있다."""
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """테이블을 만들고, mice 테이블은 CSV 내용으로 매번 새로 채운다.
    (CSV 만 고치면 앱을 다시 켤 때 자동으로 반영되도록)"""
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        DROP TABLE IF EXISTS mice;
        CREATE TABLE mice (
            id          INTEGER PRIMARY KEY,
            brand       TEXT NOT NULL,
            model       TEXT NOT NULL,
            price       INTEGER,          -- 판매가(원), 확인 전이면 NULL
            list_price  INTEGER,          -- 정가(원)
            price_check TEXT,             -- 가격 확인 상태
            tier        TEXT,             -- 저가/중가/고가/하이엔드
            shape       TEXT NOT NULL,    -- 대칭/비대칭
            weight_g    REAL NOT NULL,
            length_mm   REAL NOT NULL,
            connection  TEXT,
            polling_hz  INTEGER,          -- 최대 폴링레이트(Hz)
            battery_mah INTEGER,          -- 배터리 용량(mAh), 정보 없으면 NULL
            sensor      TEXT,             -- 센서 이름
            ips         INTEGER,          -- 센서 최대 추적 속도(IPS)
            features    TEXT,             -- 특수 기능 (예: 햅틱 클릭)
            checked_date TEXT,
            note        TEXT
        );
        CREATE TABLE IF NOT EXISTS diagnoses (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at  TEXT DEFAULT (datetime('now', '+9 hours')),
            hand_length REAL NOT NULL,    -- 손 길이(cm)
            grip        TEXT NOT NULL,    -- palm/claw/fingertip
            hand        TEXT NOT NULL,    -- right/left
            budget      INTEGER,          -- 최대 예산(원), 제한 없음이면 NULL
            weight_pref TEXT,
            priority    TEXT,             -- perf(성능 우선) / value(가성비 우선)
            top_mouse_id INTEGER          -- 1순위로 추천된 마우스
        );
        """
    )

    def to_int(v):
        return int(v) if v.strip() else None

    with open(CSV_PATH, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cur.execute(
                "INSERT INTO mice VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    int(r["id"]), r["brand"], r["model"],
                    to_int(r["price"]), to_int(r["list_price"]), r["price_check"],
                    r["tier"] or None, r["shape"], float(r["weight_g"]),
                    float(r["length_mm"]), r["connection"],
                    to_int(r["polling_hz"]), to_int(r["battery_mah"]),
                    r["sensor"], to_int(r["ips"]), r["features"],
                    r["checked_date"], r["note"],
                ),
            )
    conn.commit()
    conn.close()


def _clean(row):
    """127.0 처럼 소수점이 의미 없는 값은 127 로 바꿔 화면에 깔끔하게 보이게 한다."""
    m = dict(row)
    for k in ("weight_g", "length_mm"):
        if m[k] == int(m[k]):
            m[k] = int(m[k])
    return m


def all_mice():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM mice ORDER BY price IS NULL, price").fetchall()
    conn.close()
    return [_clean(r) for r in rows]


def mice_by_ids(ids):
    if not ids:
        return []
    conn = get_conn()
    marks = ",".join("?" * len(ids))
    rows = conn.execute(f"SELECT * FROM mice WHERE id IN ({marks})", ids).fetchall()
    conn.close()
    order = {mid: i for i, mid in enumerate(ids)}  # 사용자가 고른 순서 유지
    return sorted((_clean(r) for r in rows), key=lambda m: order[m["id"]])


def save_diagnosis(hand_length, grip, hand, budget, weight_pref, priority, top_mouse_id):
    conn = get_conn()
    conn.execute(
        "INSERT INTO diagnoses (hand_length, grip, hand, budget, weight_pref, priority, top_mouse_id) "
        "VALUES (?,?,?,?,?,?,?)",
        (hand_length, grip, hand, budget, weight_pref, priority, top_mouse_id),
    )
    conn.commit()
    conn.close()


def diagnosis_stats():
    """통계 페이지용 집계: 그립 분포, 손 길이 분포, 가장 많이 1순위로 추천된 마우스"""
    conn = get_conn()
    total = conn.execute("SELECT COUNT(*) FROM diagnoses").fetchone()[0]
    grips = conn.execute(
        "SELECT grip, COUNT(*) AS n FROM diagnoses GROUP BY grip"
    ).fetchall()
    hands = conn.execute(
        "SELECT CAST(hand_length AS INTEGER) AS cm, COUNT(*) AS n "
        "FROM diagnoses GROUP BY cm ORDER BY cm"
    ).fetchall()
    tops = conn.execute(
        "SELECT m.brand, m.model, COUNT(*) AS n FROM diagnoses d "
        "JOIN mice m ON m.id = d.top_mouse_id GROUP BY d.top_mouse_id "
        "ORDER BY n DESC LIMIT 5"
    ).fetchall()
    recent = conn.execute(
        "SELECT d.created_at, d.hand_length, d.grip, m.brand, m.model FROM diagnoses d "
        "LEFT JOIN mice m ON m.id = d.top_mouse_id ORDER BY d.id DESC LIMIT 10"
    ).fetchall()
    conn.close()
    return {
        "total": total,
        "grips": [dict(r) for r in grips],
        "hands": [dict(r) for r in hands],
        "tops": [dict(r) for r in tops],
        "recent": [dict(r) for r in recent],
    }
