# -*- coding: utf-8 -*-
"""发证数据库：每次签发记一条，一机一码授权工具里可以直接写 SQL 增删改查。

数据库是普通 SQLite 文件：发证记录.db
两张表：
    licenses          每张授权一行（序列号、产品、客户、签发/到期、整段授权码）
    license_features  每张授权的每个功能一行（功能、天数、到期时间）
"""
import hashlib
import json
import os
import random
import sqlite3
import time

from runtime_paths import app_dir

MODULE_DIR = os.path.dirname(os.path.abspath(__file__))   # 模块
TOOL_DIR = app_dir()                                      # 工具
DB_PATH = os.path.join(TOOL_DIR, "发证记录.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS licenses (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    serial       TEXT UNIQUE,
    product      TEXT NOT NULL,
    product_name TEXT,
    machine_id   TEXT,
    identity     TEXT,
    kind         TEXT,
    issued_at    INTEGER,
    expires_at   INTEGER,
    token        TEXT,
    created_at   TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS license_features (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    license_id INTEGER NOT NULL,
    feature    TEXT NOT NULL,
    days       INTEGER,
    expires_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_licenses_machine ON licenses(product, machine_id);
CREATE INDEX IF NOT EXISTS idx_features_license ON license_features(license_id);
CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    contact    TEXT,
    company    TEXT,
    note       TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS customer_machines (
    machine_id  TEXT PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    first_seen  TEXT DEFAULT CURRENT_TIMESTAMP,
    last_seen   TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_machine_customer ON customer_machines(customer_id);
"""


def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init():
    with connect() as connection:
        connection.executescript(SCHEMA)


def add_license(product, name, identity, request, result, features, kind):
    """签发成功后写库：一条 licenses + 每个功能一条 license_features。"""
    init()
    issued = int(result.get("iat") or time.time())
    expiry = int(result["exp"])
    with connect() as connection:
        cursor = connection.execute(
            "INSERT OR REPLACE INTO licenses"
            " (serial, product, product_name, machine_id, identity, kind,"
            "  issued_at, expires_at, token)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (result["serial"], product, name, request.get("id", ""), identity,
             kind, issued, expiry, result["token"]))
        connection.execute("DELETE FROM license_features WHERE license_id = ?",
                           (cursor.lastrowid,))
        for feature, days in features.items():
            feature_expiry = expiry if days in (None, 0) else min(
                expiry, issued + int(days) * 86400)
            connection.execute(
                "INSERT INTO license_features (license_id, feature, days, expires_at)"
                " VALUES (?, ?, ?, ?)",
                (cursor.lastrowid, feature,
                 None if days in (None, 0) else int(days), feature_expiry))


def run_sql(sql):
    """执行一条 SQL。返回 (列名, 行, 影响行数, 错误)。

    有结果集（SELECT/PRAGMA…）时返回列名和行；其它语句提交后返回影响行数。
    """
    init()
    text = (sql or "").strip()
    if not text:
        return [], [], 0, "SQL 是空的"
    try:
        with connect() as connection:
            cursor = connection.execute(text)
            if cursor.description:
                columns = [item[0] for item in cursor.description]
                rows = [[row[index] for index in range(len(columns))]
                        for row in cursor.fetchall()]
                return columns, rows, len(rows), None
            connection.commit()
            return [], [], cursor.rowcount, None
    except sqlite3.Error as error:
        return [], [], 0, str(error)


def recent(limit=50):
    return run_sql(
        "SELECT l.id, l.serial, l.product_name AS name, l.product,"
        "       l.kind, date(l.issued_at, 'unixepoch', 'localtime') AS issued,"
        "       date(l.expires_at, 'unixepoch', 'localtime') AS expires,"
        "       group_concat(f.feature) AS features"
        " FROM licenses l LEFT JOIN license_features f ON f.license_id = l.id"
        " GROUP BY l.id ORDER BY l.id DESC LIMIT %d" % int(limit))


def days_left_rows():
    """每个功能还剩多少天（含已过期），给界面/脚本用。"""
    return run_sql(
        "SELECT l.serial, l.product_name AS name, f.feature, f.days,"
        "       date(f.expires_at, 'unixepoch', 'localtime') AS expires,"
        "       CAST((f.expires_at - strftime('%s','now')) / 86400 AS INTEGER) AS days_left"
        " FROM license_features f JOIN licenses l ON l.id = f.license_id"
        " ORDER BY l.id DESC, f.feature")

# --------------------------------------------------------------------------- #
# 客户（CRM）：客户 ↔ 机器 ↔ 授权
# --------------------------------------------------------------------------- #
def _lit(value):
    """把值转成 SQL 字符串字面量（只用于我们自己拼的简单查询）。"""
    return "'" + str(value).replace("'", "''") + "'"


def save_customer(customer_id=None, name="", contact="", company="", note=""):
    """新增或修改客户，返回客户 id。"""
    init()
    name = (name or "").strip()
    if not name:
        raise ValueError("客户姓名不能为空")
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with connect() as connection:
        if customer_id:
            connection.execute(
                "UPDATE customers SET name=?, contact=?, company=?, note=?,"
                " updated_at=? WHERE id=?",
                (name, contact, company, note, now, int(customer_id)))
            return int(customer_id)
        cursor = connection.execute(
            "INSERT INTO customers (name, contact, company, note,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (name, contact, company, note, now, now))
        return cursor.lastrowid


def customer(customer_id):
    columns, rows, _count, _error = run_sql(
        "SELECT * FROM customers WHERE id = %d" % int(customer_id))
    return dict(zip(columns, rows[0])) if rows else None


def customers(search="", field="all", min_machines=None, max_machines=None):
    """客户列表：可按字段搜索、按机器数范围过滤。"""
    term = _lit("%" + (search or "").strip() + "%")
    fields = {"name": "c.name", "contact": "c.contact", "company": "c.company"}
    if field in fields:
        conditions = ["%s LIKE %s" % (fields[field], term)]
    else:
        conditions = ["(c.name LIKE {0} OR c.contact LIKE {0}"
                      " OR c.company LIKE {0})".format(term)]
    count_sql = ("(SELECT count(*) FROM customer_machines m"
                 " WHERE m.customer_id = c.id)")
    if min_machines not in (None, ""):
        conditions.append("%s >= %d" % (count_sql, int(min_machines)))
    if max_machines not in (None, ""):
        conditions.append("%s <= %d" % (count_sql, int(max_machines)))
    sql = (
        "SELECT c.id, c.name, c.contact, c.company,"
        " (SELECT count(*) FROM customer_machines m WHERE m.customer_id=c.id)"
        "   AS machines,"
        " (SELECT count(*) FROM licenses l WHERE l.machine_id IN"
        "   (SELECT machine_id FROM customer_machines m WHERE m.customer_id=c.id))"
        "   AS licenses,"
        " (SELECT max(date(l.issued_at,'unixepoch','localtime')) FROM licenses l"
        "   WHERE l.machine_id IN"
        "   (SELECT machine_id FROM customer_machines m WHERE m.customer_id=c.id))"
        "   AS last_issued"
        " FROM customers c"
        " WHERE " + " AND ".join(conditions) +
        " ORDER BY c.id DESC")
    return run_sql(sql)


def create_fake_customer():
    """生成一个一眼假的测试客户，并绑一台假机器，方便测搜索。"""
    init()
    existing = customers("测试客户")[1]
    number = len(existing) + 1
    name = "测试客户%03d（假）" % number
    contact = "000-0000-%04d" % number
    company = "假公司%03d（测试）" % number
    customer_id = save_customer(None, name, contact, company,
                                "随机生成，仅供测试")
    machine_id = "test" + os.urandom(30).hex()
    bind_machine(machine_id, customer_id)
    return customer_id


def customer_for_machine(machine_id):
    if not machine_id:
        return None
    columns, rows, _count, _error = run_sql(
        "SELECT c.* FROM customers c"
        " JOIN customer_machines m ON m.customer_id = c.id"
        " WHERE m.machine_id = %s" % _lit(machine_id))
    return dict(zip(columns, rows[0])) if rows else None


def bind_machine(machine_id, customer_id):
    """把机器挂到客户名下（已有绑定则改绑，保留 first_seen）。"""
    init()
    machine_id = (machine_id or "").strip()
    if not machine_id:
        raise ValueError("机器标识为空")
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with connect() as connection:
        row = connection.execute(
            "SELECT first_seen FROM customer_machines WHERE machine_id=?",
            (machine_id,)).fetchone()
        first = row["first_seen"] if row else now
        connection.execute(
            "INSERT OR REPLACE INTO customer_machines"
            " (machine_id, customer_id, first_seen, last_seen)"
            " VALUES (?, ?, ?, ?)",
            (machine_id, int(customer_id), first, now))


def unbind_machine(machine_id):
    init()
    with connect() as connection:
        connection.execute("DELETE FROM customer_machines WHERE machine_id=?",
                           ((machine_id or "").strip(),))


def customer_machines(customer_id):
    return run_sql(
        "SELECT machine_id, first_seen, last_seen FROM customer_machines"
        " WHERE customer_id = %d ORDER BY machine_id" % int(customer_id))


def customer_licenses(customer_id):
    """某个客户名下所有机器签发过的授权。"""
    return run_sql(
        "SELECT l.serial, l.product_name AS 产品, l.kind AS 类型,"
        " l.machine_id AS 客户机器标识,"
        " date(l.issued_at,'unixepoch','localtime') AS 签发,"
        " date(l.expires_at,'unixepoch','localtime') AS 到期,"
        " group_concat(f.feature) AS 功能"
        " FROM licenses l"
        " JOIN customer_machines m ON m.machine_id = l.machine_id"
        " LEFT JOIN license_features f ON f.license_id = l.id"
        " WHERE m.customer_id = %d"
        " GROUP BY l.id ORDER BY l.id DESC" % int(customer_id))


def delete_customer(customer_id):
    """删除客户，同时解除它的机器绑定（授权记录不动）。"""
    init()
    with connect() as connection:
        connection.execute("DELETE FROM customer_machines WHERE customer_id=?",
                           (int(customer_id),))
        connection.execute("DELETE FROM customers WHERE id=?", (int(customer_id),))
TEST_NOTE = "测试案例（自动生成，取消勾选会删除）"
LEGACY_TEST_NOTE = "随机生成，仅供测试"
TEST_COMPANIES = [
    "远航贸易（假）", "蓝海科技（假）", "晨光文具（假）",
    "南山物流（假）", "小满餐饮（假）", "青禾设计（假）",
    "星河软件（假）", "明德教育（假）",
]


def seed_test_customers(count=100):
    """补齐到 count 个一眼假的测试客户，每人 1~2 台假机器。返回新增数量。"""
    init()
    with connect() as connection:
        connection.execute("UPDATE customers SET note = ? WHERE note = ?",
                           (TEST_NOTE, LEGACY_TEST_NOTE))
        row = connection.execute(
            "SELECT count(*) FROM customers WHERE note = ?", (TEST_NOTE,)).fetchone()
        existing = row[0] if row else 0
        added = 0
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        for number in range(existing + 1, count + 1):
            name = "测试客户%03d（假）" % number
            contact = "000-0000-%04d" % number
            company = "假公司%03d（测试）" % number
            cursor = connection.execute(
                "INSERT INTO customers (name, contact, company, note,"
                " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (name, contact, company, TEST_NOTE, now, now))
            customer_id = cursor.lastrowid
            machines = 2 if number % 10 == 0 else 1
            for _index in range(machines):
                machine_id = "test" + os.urandom(30).hex()
                connection.execute(
                    "INSERT OR REPLACE INTO customer_machines"
                    " (machine_id, customer_id, first_seen, last_seen)"
                    " VALUES (?, ?, ?, ?)",
                    (machine_id, customer_id, now, now))
            added += 1
    ensure_test_licenses()
    refresh_test_companies()
    return added


def refresh_test_companies():
    """让测试客户像真实世界一样，多家客户属于同一家（假）公司。"""
    init()
    with connect() as connection:
        rows = connection.execute(
            "SELECT id FROM customers WHERE note IN (?, ?) ORDER BY id",
            (TEST_NOTE, LEGACY_TEST_NOTE)).fetchall()
        for index, (customer_id,) in enumerate(rows):
            rng = random.Random(customer_id * 13)
            if rng.random() < 0.72:
                company = TEST_COMPANIES[customer_id % len(TEST_COMPANIES)]
            else:
                company = "假公司%03d（测试）" % (index + 1)
            connection.execute("UPDATE customers SET company = ? WHERE id = ?",
                               (company, customer_id))


def clear_test_customers():
    """删除所有自动生成的测试客户（只删测试标记的，不动真实客户）。"""
    init()
    with connect() as connection:
        connection.execute(
            "DELETE FROM license_features WHERE license_id IN"
            " (SELECT id FROM licenses WHERE serial LIKE ?)",
            (TEST_SERIAL_PREFIX + "%",))
        connection.execute("DELETE FROM licenses WHERE serial LIKE ?",
                           (TEST_SERIAL_PREFIX + "%",))
        rows = connection.execute(
            "SELECT id FROM customers WHERE note IN (?, ?)",
            (TEST_NOTE, LEGACY_TEST_NOTE)).fetchall()
        for row in rows:
            connection.execute(
                "DELETE FROM customer_machines WHERE customer_id = ?", (row[0],))
            connection.execute("DELETE FROM customers WHERE id = ?", (row[0],))
    return len(rows)
TEST_SERIAL_PREFIX = "TESTCASE-"
TEST_PRODUCTS = [
    ("小账本", ["export", "report", "backup", "chart", "multi"]),
    ("工具箱", ["qrcode", "compress", "mergepdf", "rename"]),
    ("日记本", ["exportpdf", "encrypt", "search", "cloud"]),
]


def _fake_license_profile(rng):
    """随机一个接近真实的授权画像。"""
    name, codes = rng.choice(TEST_PRODUCTS)
    trial = rng.random() < 0.15
    if trial:
        issued = int(time.time()) - rng.randint(1, 20) * 86400
        total_days = 14
        kind = "trial"
    else:
        kind = "paid"
        roll = rng.random()
        if roll < 0.20:                     # 已过期
            issued = int(time.time()) - rng.randint(60, 400) * 86400
            total_days = rng.choice([30, 90, 180])
        elif roll < 0.35:                   # 快过期（7 天内）
            issued = int(time.time()) - rng.randint(20, 40) * 86400
            total_days = rng.choice([25, 30, 35, 45])
        elif roll < 0.80:                   # 正常有效期
            issued = int(time.time()) - rng.randint(1, 120) * 86400
            total_days = rng.choice([90, 180, 365])
        else:                               # 永久/长期
            issued = int(time.time()) - rng.randint(1, 200) * 86400
            total_days = 365 * 20
    expiry = issued + total_days * 86400
    chosen = rng.sample(codes, rng.randint(1, len(codes)))
    features = []
    for code in chosen:
        if trial:
            feature_days = 14
        else:
            feature_days = rng.choice([30, 90, 180, 365, None])
        feature_expiry = (expiry if feature_days is None
                          else min(expiry, issued + feature_days * 86400))
        features.append((code, feature_days, feature_expiry))
    return name, kind, issued, expiry, features


def ensure_test_licenses():
    """给测试客户补齐假授权（每个客户 0~3 张），让数据库有真实世界的数据量。"""
    init()
    added = 0
    with connect() as connection:
        customers = connection.execute(
            "SELECT id FROM customers WHERE note = ?", (TEST_NOTE,)).fetchall()
        for (customer_id,) in customers:
            machines = [row[0] for row in connection.execute(
                "SELECT machine_id FROM customer_machines WHERE customer_id = ?",
                (customer_id,)).fetchall()]
            if not machines:
                continue
            existing = connection.execute(
                "SELECT count(*) FROM licenses WHERE machine_id IN (%s)"
                " AND serial LIKE ?" % ",".join("?" * len(machines)),
                tuple(machines) + (TEST_SERIAL_PREFIX + "%",)).fetchone()[0]
            if existing:
                continue
            rng = random.Random(customer_id * 7919)
            count = rng.choices([0, 1, 2, 3], weights=[12, 50, 26, 12])[0]
            for _index in range(count):
                name, kind, issued, expiry, features = _fake_license_profile(rng)
                product = "p" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
                serial = "%s%s-%s-%s" % (
                    TEST_SERIAL_PREFIX, product[1:9].upper(),
                    time.strftime("%Y%m%d", time.localtime(issued)),
                    os.urandom(3).hex().upper())
                machine_id = rng.choice(machines)
                cursor = connection.execute(
                    "INSERT INTO licenses"
                    " (serial, product, product_name, machine_id, identity, kind,"
                    "  issued_at, expires_at, token)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (serial, product, name, machine_id, "", kind,
                     issued, expiry, "TESTCASE-TOKEN-" + serial))
                for code, days, feature_expiry in features:
                    connection.execute(
                        "INSERT INTO license_features"
                        " (license_id, feature, days, expires_at)"
                        " VALUES (?, ?, ?, ?)",
                        (cursor.lastrowid, code, days, feature_expiry))
                added += 1
    return added
def trial_history(machine_id, product=None):
    """这台机器以前有没有试用过（可按产品过滤）。"""
    if not machine_id:
        return [], []
    sql = ("SELECT serial, product_name, kind,"
           " date(issued_at,'unixepoch','localtime') AS 签发,"
           " date(expires_at,'unixepoch','localtime') AS 到期"
           " FROM licenses WHERE machine_id = %s AND kind = 'trial'"
           % _lit(machine_id))
    if product:
        sql += " AND product = %s" % _lit(product)
    sql += " ORDER BY id DESC"
    return run_sql(sql)[:2]


def active_trial_features(machine_id, product):
    """最近一份试用授权里的功能到期时间；没有就返回空 dict。"""
    if not machine_id or not product:
        return {}
    sql = (
        "SELECT l.id AS license_id, f.feature, f.expires_at"
        " FROM licenses l"
        " JOIN license_features f ON f.license_id = l.id"
        " WHERE l.machine_id = %s AND l.product = %s"
        " AND l.kind = 'trial'"
        " ORDER BY l.id DESC, f.id ASC"
        % (_lit(machine_id), _lit(product)))
    _columns, rows = run_sql(sql)[:2]
    if not rows:
        return {}
    latest = rows[0][0]
    result = {}
    for row in rows:
        if row[0] != latest:
            continue
        try:
            expiry = int(row[2])
        except (TypeError, ValueError):
            continue
        if expiry > 0:
            result[row[1]] = expiry
    return result
