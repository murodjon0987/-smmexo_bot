import asyncio
import logging
import math
import os
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
)

import config
import database as db
import jap_api

if not config.BOT_TOKEN:
    raise ValueError("BOT_TOKEN topilmadi! .env faylini tekshiring.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(os.path.dirname(__file__), "bot.log"), encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher()

_SERVICES_CACHE: list[dict] = []
_SERVICES_TS: float = 0.0


class OrderStates(StatesGroup):
    waiting_for_link = State()
    waiting_for_quantity = State()


def main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛒 Buyurtma berish"), KeyboardButton(text="📦 Buyurtmalarim")],
            [KeyboardButton(text="⭐ Balans to'ldirish"), KeyboardButton(text="👤 Profilim")],
        ],
        resize_keyboard=True,
    )


def back_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⬅️ Orqaga")]],
        resize_keyboard=True,
    )


async def get_cached_services() -> list[dict]:
    global _SERVICES_CACHE, _SERVICES_TS
    if not _SERVICES_CACHE or (time.time() - _SERVICES_TS > 600):
        _SERVICES_CACHE = await jap_api.get_services()
        _SERVICES_TS = time.time()
    return _SERVICES_CACHE


def calc_stars_price(rate_per_1000_usd: float, quantity: int) -> int:
    usd_cost = (rate_per_1000_usd / 1000.0) * quantity
    usd_with_markup = usd_cost * (1.0 + config.MARKUP_PERCENT / 100.0)
    return max(1, math.ceil(usd_with_markup / config.USD_PER_STAR))


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    await message.answer(
        f"👋 Salom, <b>{message.from_user.full_name}</b>!\n\n"
        f"🚀 <b>@{config.BOT_USERNAME}</b> — Telegram, Instagram, TikTok va YouTube uchun tezkor SMM xizmatlari boti.\n\n"
        f"⭐ Balansingiz: <b>{u['stars_balance']} ⭐</b>\n"
        "👇 Kerakli bo'limni tanlang:",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "⬅️ Orqaga")
@dp.message(Command("cancel"))
async def cmd_back(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Bosh menyu 👇", reply_markup=main_kb())


@dp.message(F.text == "👤 Profilim")
async def btn_profile(message: types.Message, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    await message.answer(
        "👤 <b>Sizning profilingiz</b>\n\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"⭐ Balans: <b>{u['stars_balance']} ⭐</b>\n"
        f"📅 Ro'yxatdan o'tgan: {u['created_at']}",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "⭐ Balans to'ldirish")
async def btn_topup(message: types.Message, state: FSMContext):
    await state.clear()
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="15 ⭐ (~3 800 so'm)", callback_data="topup:15")],
            [InlineKeyboardButton(text="50 ⭐ (~12 700 so'm)", callback_data="topup:50")],
            [InlineKeyboardButton(text="100 ⭐ (25 400 so'm)", callback_data="topup:100")],
            [InlineKeyboardButton(text="250 ⭐ (60 000 so'm)", callback_data="topup:250")],
        ]
    )
    await message.answer(
        "⭐ <b>Balansni Telegram Stars bilan to'ldirish</b>\n\n"
        "Kerakli summani tanlang (1 ⭐ ≈ 254 so'm):",
        reply_markup=ikb,
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("topup:"))
async def cb_topup(callback: types.CallbackQuery):
    stars = int(callback.data.split(":", 1)[1])
    await callback.answer()
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Balans to'ldirish — {stars} ⭐",
        description=f"@{config.BOT_USERNAME} hisobingizga {stars} Stars qo'shiladi.",
        payload=f"topup:{callback.from_user.id}:{stars}:{int(time.time())}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars} Stars", amount=stars)],
    )


@dp.pre_checkout_query()
async def handle_pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=(q.invoice_payload or "").startswith("topup:"))


@dp.message(F.successful_payment)
async def handle_payment(message: types.Message):
    sp = message.successful_payment
    if sp.currency != "XTR":
        return
    ok = await db.credit_stars(message.from_user.id, sp.telegram_payment_charge_id, sp.total_amount)
    if ok:
        await message.answer(
            f"✅ Hisobingizga <b>+{sp.total_amount} ⭐</b> qo'shildi!",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )


@dp.message(F.text == "🛒 Buyurtma berish")
async def btn_order(message: types.Message, state: FSMContext):
    await state.clear()
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📱 Telegram", callback_data="plat:Telegram"),
                InlineKeyboardButton(text="📸 Instagram", callback_data="plat:Instagram"),
            ],
            [
                InlineKeyboardButton(text="🎵 TikTok", callback_data="plat:TikTok"),
                InlineKeyboardButton(text="▶️ YouTube", callback_data="plat:YouTube"),
            ],
        ]
    )
    await message.answer("🌐 <b>Ijtimoiy tarmoqni tanlang:</b>", reply_markup=ikb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("plat:"))
async def cb_platform(callback: types.CallbackQuery):
    plat = callback.data.split(":", 1)[1]
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Kafolatli (Refill)", callback_data=f"tier:{plat}:refill")],
            [InlineKeyboardButton(text="⚡ Arzon (Kafolatsiz)", callback_data=f"tier:{plat}:cheap")],
        ]
    )
    await callback.message.edit_text(
        f"🌐 <b>{plat}</b>\n\nXizmat turini tanlang:",
        reply_markup=ikb,
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("tier:"))
async def cb_tier(callback: types.CallbackQuery):
    _, plat, tier = callback.data.split(":", 2)
    await callback.answer("⏳ Xizmatlar yuklanmoqda...")
    try:
        services = await get_cached_services()
    except Exception as e:
        logger.exception(f"JAP services fetch error: {e}")
        await callback.message.edit_text("⚠️ Xizmatlarni yuklashda xatolik. Keyinroq urinib ko'ring.")
        return

    filtered = []
    for s in services:
        name = str(s.get("name", ""))
        cat = str(s.get("category", ""))
        if plat.lower() not in (name + " " + cat).lower():
            continue
        has_refill = bool(s.get("refill")) or "refill" in name.lower()
        if tier == "refill" and not has_refill:
            continue
        if tier == "cheap" and has_refill:
            continue
        filtered.append(s)

    filtered.sort(key=lambda x: float(x.get("rate", 999)))
    top = filtered[:8]
    if not top:
        await callback.message.edit_text("Bu bo'limda hozircha xizmat topilmadi.")
        return

    rows = []
    for s in top:
        sid = s["service"]
        rate = float(s.get("rate", 0))
        stars_1k = calc_stars_price(rate, 1000)
        short_name = str(s.get("name", ""))[:34]
        rows.append([InlineKeyboardButton(text=f"{short_name} ({stars_1k} ⭐/1k)", callback_data=f"srv:{sid}")])

    await callback.message.edit_text(
        f"🌐 <b>{plat}</b> — kerakli xizmatni tanlang:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("srv:"))
async def cb_service(callback: types.CallbackQuery, state: FSMContext):
    sid = int(callback.data.split(":", 1)[1])
    services = await get_cached_services()
    srv = next((x for x in services if int(x.get("service", 0)) == sid), None)
    if not srv:
        await callback.answer("Xizmat topilmadi.", show_alert=True)
        return

    await state.set_state(OrderStates.waiting_for_link)
    await state.update_data(
        service_id=sid,
        service_name=srv.get("name", ""),
        rate=float(srv.get("rate", 0)),
        min_q=int(srv.get("min", 10)),
        max_q=int(srv.get("max", 10000)),
    )
    await callback.message.answer(
        f"📌 <b>{srv.get('name')}</b>\n"
        f"📉 Min: <b>{srv.get('min')}</b> | 📈 Max: <b>{srv.get('max')}</b>\n\n"
        "Endi kanal/post havolasini (link) yuboring 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.message(OrderStates.waiting_for_link, F.text)
async def step_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    if not (link.startswith("http://") or link.startswith("https://") or link.startswith("@")):
        await message.answer("⚠️ To'g'ri havola yuboring (masalan: `https://t.me/...` yoki `@kanal`).")
        return
    data = await state.get_data()
    await state.update_data(link=link)
    await state.set_state(OrderStates.waiting_for_quantity)
    await message.answer(
        f"🔢 Miqdorni yozing (<b>{data['min_q']}</b> dan <b>{data['max_q']}</b> gacha):",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.message(OrderStates.waiting_for_quantity, F.text)
async def step_quantity(message: types.Message, state: FSMContext):
    if not message.text.strip().isdigit():
        await message.answer("⚠️ Faqat raqam kiriting.")
        return
    qty = int(message.text.strip())
    data = await state.get_data()
    if qty < data["min_q"] or qty > data["max_q"]:
        await message.answer(f"⚠️ Miqdor {data['min_q']} dan {data['max_q']} gacha bo'lishi kerak.")
        return

    stars_needed = calc_stars_price(data["rate"], qty)
    u = await db.get_or_create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    if u["stars_balance"] < stars_needed:
        await state.clear()
        await message.answer(
            f"❌ Balansingiz yetarli emas!\n"
            f"Kerak: <b>{stars_needed} ⭐</b> | Sizda: <b>{u['stars_balance']} ⭐</b>\n\n"
            "Avval <b>«⭐ Balans to'ldirish»</b> tugmasi orqali balansni to'ldiring.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return

    if not await db.deduct_stars(message.from_user.id, stars_needed):
        await state.clear()
        await message.answer("❌ Balans yetarli emas.", reply_markup=main_kb())
        return

    try:
        res = await jap_api.add_order(data["service_id"], data["link"], qty)
        jap_order_id = int(res.get("order", 0))
        await db.save_order(
            message.from_user.id,
            jap_order_id,
            data["service_id"],
            data["service_name"],
            data["link"],
            qty,
            stars_needed,
        )
        await state.clear()
        await message.answer(
            f"✅ <b>Buyurtma qabul qilindi!</b>\n\n"
            f"🆔 Buyurtma ID: <code>{jap_order_id}</code>\n"
            f"🔢 Miqdor: <b>{qty}</b>\n"
            f"⭐ Yechilgan summa: <b>{stars_needed} ⭐</b>",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
    except Exception as e:
        logger.exception(f"JAP add_order error: {e}")
        # Xatolik bo'lsa balansni qaytarish
        await db.credit_stars(message.from_user.id, f"refund_{int(time.time()*1000)}_{message.from_user.id}", stars_needed)
        await state.clear()
        await message.answer("⚠️ Buyurtma yuborishda xatolik yuz berdi, Stars balansingiz qaytarildi.", reply_markup=main_kb())


@dp.message(F.text == "📦 Buyurtmalarim")
async def btn_my_orders(message: types.Message, state: FSMContext):
    await state.clear()
    orders = await db.get_user_orders(message.from_user.id, limit=10)
    if not orders:
        await message.answer("📦 Sizda hali buyurtmalar yo'q.", reply_markup=main_kb())
        return
    lines = ["📦 <b>Oxirgi buyurtmalaringiz:</b>\n"]
    for o in orders:
        lines.append(
            f"• <code>#{o['jap_order_id']}</code> | {o['service_name'][:28]} | {o['quantity']} ta | {o['stars_paid']} ⭐ | {o['status']}"
        )
    await message.answer("\n".join(lines), reply_markup=main_kb(), parse_mode="HTML")


@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    st = await db.get_admin_stats()
    jap_bal = "Noma'lum"
    try:
        b = await jap_api.get_balance()
        jap_bal = f"${b.get('balance', '0')} {b.get('currency', 'USD')}"
    except Exception:
        pass
    await message.answer(
        "🔐 <b>@smmexo_bot Admin Panel</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{st['users']}</b>\n"
        f"📦 Jami buyurtmalar: <b>{st['orders']}</b>\n"
        f"⭐ Sarflangan Stars: <b>{st['stars_spent']} ⭐</b>\n"
        f"💵 JAP Panel balansi: <b>{jap_bal}</b>",
        parse_mode="HTML",
    )


async def handle_ping(request):
    return web.Response(text="smmexo_bot is alive!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    app.router.add_get("/ping", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.PORT)
    await site.start()


async def main():
    await start_web_server()
    await db.init_db()
    logger.info(f"@{config.BOT_USERNAME} ishga tushdi!")
    await dp.start_polling(bot, skip_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
