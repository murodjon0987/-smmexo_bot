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
                uzs_balance INTEGER DEFAULT 0,
                referred_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            await db.execute("ALTER TABLE users ADD COLUMN referred_by INTEGER")
        except Exception:
            pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                jap_order_id INTEGER,
                service_id INTEGER NOT NULL,
                service_name TEXT,
                link TEXT,
                quantity INTEGER,
                uzs_paid INTEGER,
                status TEXT DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS receipt_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount_uzs INTEGER NOT NULL,
                status TEXT DEFAULT 'pending',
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
            "SELECT user_id, username, full_name, uzs_balance, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ) as cur:
            row = await cur.fetchone()
    return {
        "user_id": row[0],
        "username": row[1],
        "full_name": row[2],
        "uzs_balance": row[3],
        "created_at": str(row[4] or "")[:16],
    }


async def credit_uzs(user_id: int, amount_uzs: int) -> None:
    if amount_uzs <= 0:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
            (amount_uzs, user_id),
        )
        await db.commit()


async def deduct_uzs(user_id: int, amount_uzs: int) -> bool:
    if amount_uzs <= 0:
        return False
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE users SET uzs_balance = uzs_balance - ? WHERE user_id = ? AND uzs_balance >= ?",
            (amount_uzs, user_id, amount_uzs),
        )
        await db.commit()
        return cur.rowcount > 0


async def create_receipt_payment(user_id: int, amount_uzs: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO receipt_payments (user_id, amount_uzs, status) VALUES (?, ?, 'pending')",
            (user_id, amount_uzs),
        )
        await db.commit()
        return cur.lastrowid


async def approve_receipt_payment(payment_id: int, custom_amount: int | None = None) -> tuple[int, int] | None:
    """To'lovni tasdiqlaydi va (user_id, amount_uzs) qaytaradi. Oldin tasdiqlangan bo'lsa None."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT user_id, amount_uzs, status FROM receipt_payments WHERE id = ?",
            (payment_id,),
        ) as cur:
            row = await cur.fetchone()
        if not row or row[2] != "pending":
            return None
        user_id = row[0]
        amount_uzs = custom_amount if (custom_amount and custom_amount > 0) else row[1]
        await db.execute(
            "UPDATE receipt_payments SET status = 'approved', amount_uzs = ? WHERE id = ?",
            (amount_uzs, payment_id),
        )
        await db.execute(
            "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
            (amount_uzs, user_id),
        )
        await db.commit()
        return user_id, amount_uzs


async def reject_receipt_payment(payment_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT user_id, status FROM receipt_payments WHERE id = ?",
            (payment_id,),
        ) as cur:
            row = await cur.fetchone()
        if not row or row[1] != "pending":
            return None
        await db.execute("UPDATE receipt_payments SET status = 'rejected' WHERE id = ?", (payment_id,))
        await db.commit()
        return row[0]


async def save_order(user_id: int, jap_order_id: int, service_id: int, service_name: str, link: str, quantity: int, uzs_paid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO orders (user_id, jap_order_id, service_id, service_name, link, quantity, uzs_paid)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, jap_order_id, service_id, service_name, link, quantity, uzs_paid),
        )
        await db.commit()


async def get_user_orders(user_id: int, limit: int = 10) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT jap_order_id, service_name, quantity, uzs_paid, status, created_at FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ) as cur:
            rows = await cur.fetchall()
    return [
        {
            "jap_order_id": r[0],
            "service_name": r[1],
            "quantity": r[2],
            "uzs_paid": r[3],
            "status": r[4],
            "created_at": str(r[5] or "")[:16],
        }
        for r in rows
    ]


async def get_admin_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c1:
            users_cnt = (await c1.fetchone())[0]
        async with db.execute("SELECT COUNT(*), COALESCE(SUM(uzs_paid), 0) FROM orders") as c2:
            ord_row = await c2.fetchone()
        async with db.execute("SELECT COALESCE(SUM(amount_uzs), 0) FROM receipt_payments WHERE status = 'approved'") as c3:
            topup_sum = (await c3.fetchone())[0]
    return {
        "users": users_cnt,
        "orders": ord_row[0],
        "uzs_spent": ord_row[1],
        "uzs_topups": topup_sum,
    }


async def register_referral(user_id: int, referrer_id: int, bonus_uzs: int = 500) -> bool:
    """Yangi foydalanuvchi referal havola orqali kirganda taklif qiluvchiga +500 so'm beradi."""
    if not referrer_id or user_id == referrer_id:
        return False
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT referred_by FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] is not None:
            return False
        async with db.execute("SELECT 1 FROM users WHERE user_id = ?", (referrer_id,)) as c2:
            if not await c2.fetchone():
                return False
        await db.execute("UPDATE users SET referred_by = ? WHERE user_id = ?", (referrer_id, user_id))
        await db.execute("UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?", (bonus_uzs, referrer_id))
        await db.commit()
        return True


async def get_referral_count(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,)) as cur:
            row = await cur.fetchone()
    return row[0] if row else 0


async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cur:
            rows = await cur.fetchall()
    return [r[0] for r in rows]


async def get_users_summary(limit: int = 20) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT u.user_id, u.full_name, u.username, u.uzs_balance,
                   COALESCE((SELECT SUM(t.amount_uzs) FROM topups t WHERE t.user_id = u.user_id AND t.status = 'approved'), 0) AS total_topup
            FROM users u
            ORDER BY total_topup DESC, u.uzs_balance DESC
            LIMIT ?
            """,
            (limit,),
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]
