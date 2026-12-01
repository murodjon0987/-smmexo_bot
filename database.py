import os
import aiosqlite

DB_PATH = os.path.join(os.path.dirname(__file__), "smm.db")


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                stars_balance INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                jap_order_id INTEGER,
                service_id INTEGER NOT NULL,
                service_name TEXT,
                link TEXT,
                quantity INTEGER,
                stars_paid INTEGER,
                status TEXT DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS stars_payments (
                charge_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                stars_amount INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def get_or_create_user(user_id: int, username: str | None, full_name: str | None) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, full_name) VALUES (?, ?, ?)",
            (user_id, username or "", full_name or ""),
        )
        await db.commit()
        async with db.execute(
            "SELECT user_id, username, full_name, stars_balance, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ) as cur:
            row = await cur.fetchone()
    return {
        "user_id": row[0],
        "username": row[1],
        "full_name": row[2],
        "stars_balance": row[3],
        "created_at": str(row[4] or "")[:16],
    }


async def credit_stars(user_id: int, charge_id: str, stars: int) -> bool:
    if stars <= 0 or not charge_id:
        return False
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT OR IGNORE INTO stars_payments (charge_id, user_id, stars_amount) VALUES (?, ?, ?)",
            (charge_id, user_id, stars),
        )
        if cur.rowcount == 0:
            return False
        await db.execute(
            "UPDATE users SET stars_balance = stars_balance + ? WHERE user_id = ?",
            (stars, user_id),
        )
        await db.commit()
        return True


async def deduct_stars(user_id: int, stars: int) -> bool:
    if stars <= 0:
        return False
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE users SET stars_balance = stars_balance - ? WHERE user_id = ? AND stars_balance >= ?",
            (stars, user_id, stars),
        )
        await db.commit()
        return cur.rowcount > 0


async def save_order(user_id: int, jap_order_id: int, service_id: int, service_name: str, link: str, quantity: int, stars_paid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO orders (user_id, jap_order_id, service_id, service_name, link, quantity, stars_paid)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, jap_order_id, service_id, service_name, link, quantity, stars_paid),
        )
        await db.commit()


async def get_user_orders(user_id: int, limit: int = 10) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT jap_order_id, service_name, quantity, stars_paid, status, created_at FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ) as cur:
            rows = await cur.fetchall()
    return [
        {
            "jap_order_id": r[0],
            "service_name": r[1],
            "quantity": r[2],
            "stars_paid": r[3],
            "status": r[4],
            "created_at": str(r[5] or "")[:16],
        }
        for r in rows
    ]


async def get_admin_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c1:
            users_cnt = (await c1.fetchone())[0]
        async with db.execute("SELECT COUNT(*), COALESCE(SUM(stars_paid), 0) FROM orders") as c2:
            ord_row = await c2.fetchone()
    return {
        "users": users_cnt,
        "orders": ord_row[0],
        "stars_spent": ord_row[1],
    }
