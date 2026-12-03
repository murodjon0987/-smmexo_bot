import asyncio
import logging
import math
import os
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

import config
import database as db
import jap_api
import fivesim_api
import services_catalog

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


class TopupStates(StatesGroup):
    waiting_for_receipt = State()


class AdminTopupStates(StatesGroup):
    waiting_for_pay_amount = State()


def main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛒 Buyurtma berish"), KeyboardButton(text="📦 Buyurtmalarim")],
            [KeyboardButton(text="💳 Balans to'ldirish"), KeyboardButton(text="👥 Do'st taklif qilish")],
            [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="📖 Qo'llanma")],
            [KeyboardButton(text="☎️ Admin"), KeyboardButton(text="📞 Virtual raqam")],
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


def translate_service_name(name: str) -> str:
    """JAP inglizcha xizmat nomini 100% tushunarli o'zbekcha ko'rinishga keltiradi."""
    replacements = [
        ("No Refill", "Kafolatsiz"),
        ("Refill: No", "Kafolatsiz"),
        ("Refill", "Kafolat"),
        ("Non Drop", "Tushmaydi"),
        ("Low Drop", "Kam tushish"),
        ("High Drop", "Ko'p tushish"),
        ("Guaranteed", "Kafolatli"),
        ("Lifetime", "Umrbod"),
        ("Followers", "Obunachilar"),
        ("Subscribers", "Obunachilar"),
        ("Members", "A'zolar"),
        ("Views", "Ko'rishlar"),
        ("Likes", "Layklar"),
        ("Reactions", "Reaksiyalar"),
        ("Comments", "Izohlar"),
        ("Shares", "Ulashishlar"),
        ("Super Fast", "Juda tezkor"),
        ("Fast", "Tezkor"),
        ("Instant", "Darhol"),
        ("Real", "Jonli"),
        ("High Quality", "Yuqori sifat"),
        ("Cheapest", "Eng arzon"),
        ("Cheap", "Arzon"),
        ("RANDOM", "Tasodifiy"),
        ("EMOJI", "Emoji"),
        ("CUSTOM", "Maxsus matnli"),
        ("Days", "kun"),
        ("Day", "kun"),
        ("Hours", "soat"),
        ("Hour", "soat"),
        ("Posts", "post"),
        ("Post", "post"),
        ("Auto", "Avto"),
        ("Start Time", "Boshlanish"),
        ("Speed", "Tezlik"),
    ]
    out = name
    for eng, uz in replacements:
        out = out.replace(eng, uz).replace(eng.lower(), uz)
    return out


def calc_uzs_price(rate_per_1000_usd: float, quantity: int) -> int:
    usd_cost = (rate_per_1000_usd / 1000.0) * quantity
    usd_with_markup = usd_cost * (1.0 + config.MARKUP_PERCENT / 100.0)
    return max(100, int(math.ceil(usd_with_markup * config.USD_TO_UZS / 100.0) * 100))


def fmt_uzs(amount: int) -> str:
    return f"{amount:,}".replace(",", " ")


SPONSOR_CHANNEL = "@my_shaxsiyolam"
SPONSOR_URL = "https://t.me/my_shaxsiyolam"


async def _check_sub(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(SPONSOR_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return True


def sub_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Kanalga obuna bo'lish", url=SPONSOR_URL)],
            [InlineKeyboardButton(text="✅ Obunani tekshirish", callback_data="check_sub")],
        ]
    )


@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: types.CallbackQuery):
    if await _check_sub(callback.from_user.id):
        await callback.message.delete()
        await callback.message.answer(
            "✅ Obuna tasdiqlandi! Endi botdan bemalol foydalanishingiz mumkin.",
            reply_markup=main_kb(),
        )
    else:
        await callback.answer("❌ Siz hali kanalga obuna bo'lmadingiz!", show_alert=True)


@dp.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    if command.args and command.args.startswith("ref_"):
        ref_str = command.args.replace("ref_", "", 1).strip()
        if ref_str.isdigit():
            ref_id = int(ref_str)
            if await db.register_referral(message.from_user.id, ref_id, bonus_uzs=500):
                try:
                    await bot.send_message(
                        ref_id,
                        "🎁 <b>Yangi referal!</b> Do'stingiz botga qo'shildi va sizga <b>+500 so'm</b> bonus berildi!",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
    if not await _check_sub(message.from_user.id):
        await message.answer(
            "📢 <b>Botdan foydalanish uchun avval kanalimizga obuna bo'ling:</b>",
            reply_markup=sub_kb(),
            parse_mode="HTML",
        )
        return
    await message.answer(
        f"👋 Salom, <b>{message.from_user.full_name}</b>!\n\n"
        f"🚀 <b>@{config.BOT_USERNAME}</b> — Telegram, Instagram, TikTok va YouTube uchun tezkor SMM xizmatlari boti.\n\n"
        f"💰 Balansingiz: <b>{fmt_uzs(u['uzs_balance'])} so'm</b>\n"
        "👇 Kerakli bo'limni tanlang:",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "⬅️ Orqaga")
@dp.message(Command("cancel"))
async def cmd_back(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Bosh menyu 👇", reply_markup=main_kb())


@dp.message(F.text == "👥 Do'st taklif qilish")
async def btn_referral(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cnt = await db.get_referral_count(uid)
    ref_link = f"https://t.me/{config.BOT_USERNAME}?start=ref_{uid}"
    await message.answer(
        "👥 <b>Do'stlarni taklif qiling va pul ishlang!</b>\n\n"
        "Har bir taklif qilgan do'stingiz uchun balansingizga <b>+500 so'm</b> bonus tushadi!\n\n"
        f"🔗 <b>Sizning taklif havolangiz:</b>\n<code>{ref_link}</code>\n\n"
        f"📊 <b>Taklif qilgan do'stlaringiz:</b> <b>{cnt} kishi</b>",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "👤 Profilim")
async def btn_profile(message: types.Message, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    await message.answer(
        "👤 <b>Sizning profilingiz</b>\n\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"💰 Balans: <b>{fmt_uzs(u['uzs_balance'])} so'm</b>\n"
        f"📅 Ro'yxatdan o'tgan: {u['created_at']}",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


# --- KARTA ORQALI BALANS TO'LDIRISH (CHEK BILAN) ---

@dp.message(F.text == "💳 Balans to'ldirish")
async def btn_topup(message: types.Message, state: FSMContext):
    await state.set_state(TopupStates.waiting_for_receipt)
    cards_text = (
        f"🏦 <b>{config.CARD_1_BANK}:</b> <code>{config.CARD_1_NUMBER}</code>\n"
        f"👤 Egasi: <b>{config.CARD_1_OWNER}</b>\n"
    )
    if config.CARD_2_NUMBER:
        cards_text += (
            f"\n🏦 <b>{config.CARD_2_BANK}:</b> <code>{config.CARD_2_NUMBER}</code>\n"
            f"👤 Egasi: <b>{config.CARD_2_OWNER}</b>\n"
        )
    await message.answer(
        "💳 <b>Balansni karta orqali to'ldirish</b>\n\n"
        f"{cards_text}\n"
        "1️⃣ Yuqoridagi kartalardan biriga o'zingiz xohlagan summani o'tkazing.\n"
        "2️⃣ 📸 To'lov chekining rasmini (skrinshotini) shu yerga yuboring 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.message(TopupStates.waiting_for_receipt, F.photo | F.document)
async def step_topup_receipt(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = f"@{message.from_user.username}" if message.from_user.username else message.from_user.full_name

    pay_id = await db.create_receipt_payment(user_id, 0)
    await state.clear()

    await message.answer(
        "⏳ <b>Chekingiz qabul qilindi!</b>\n"
        "Admin chekni ko'rib chiqmoqda, tasdiqlangach balansingizga pul tushadi va sizga xabar beriladi.",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )

    adm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Tasdiqlash (Summa kiritish)", callback_data=f"adm_pay_custom:{pay_id}"),
                InlineKeyboardButton(text="❌ Rad etish", callback_data=f"adm_pay_no:{pay_id}"),
            ]
        ]
    )
    caption = (
        f"💳 <b>Yangi to'lov cheki #{pay_id}</b>\n\n"
        f"👤 Foydalanuvchi: {username} (<code>{user_id}</code>)\n"
        "👇 Chekdagi summani ko'rib, tasdiqlang:"
    )
    for admin_id in config.ADMIN_IDS:
        try:
            if message.photo:
                await bot.send_photo(admin_id, message.photo[-1].file_id, caption=caption, reply_markup=adm_kb, parse_mode="HTML")
            elif message.document:
                await bot.send_document(admin_id, message.document.file_id, caption=caption, reply_markup=adm_kb, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Admin {admin_id} ga chek yuborishda xato: {e}")


@dp.callback_query(F.data.startswith("adm_pay_custom:"))
async def cb_admin_approve_custom(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    pay_id = int(callback.data.split(":", 1)[1])
    await state.set_state(AdminTopupStates.waiting_for_pay_amount)
    await state.update_data(pay_id=pay_id)
    await callback.answer()
    await callback.message.reply(
        f"💰 <b>Chek #{pay_id}</b> uchun qancha summa (so'mda) o'tkazaylik?\nMasalan: <code>15000</code>",
        parse_mode="HTML",
    )


@dp.message(AdminTopupStates.waiting_for_pay_amount, F.text)
async def step_admin_enter_amount(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    raw = message.text.replace(" ", "").replace(",", "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Faqat musbat raqam kiriting (masalan: `15000`).")
        return
    amount_uzs = int(raw)
    data = await state.get_data()
    pay_id = data.get("pay_id")
    await state.clear()

    res = await db.approve_receipt_payment(pay_id, custom_amount=amount_uzs)
    if not res:
        await message.answer("⚠️ Bu chek allaqachon ko'rib chiqilgan.")
        return
    user_id, credited = res
    await message.answer(
        f"✅ Chek #{pay_id} tasdiqlandi! Foydalanuvchi (<code>{user_id}</code>) balansiga <b>+{fmt_uzs(credited)} so'm</b> tushdi.",
        parse_mode="HTML",
    )
    try:
        await bot.send_message(
            user_id,
            f"✅ <b>To'lovingiz tasdiqlandi!</b>\nBalansingizga <b>+{fmt_uzs(credited)} so'm</b> qo'shildi.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("adm_pay_no:"))
async def cb_admin_reject_pay(callback: types.CallbackQuery):
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    pay_id = int(callback.data.split(":", 1)[1])
    user_id = await db.reject_receipt_payment(pay_id)
    if not user_id:
        await callback.answer("Bu chek allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    await callback.answer("❌ Rad etildi!")
    try:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + "\n\n❌ <b>RAD ETILDI</b>",
            parse_mode="HTML",
        )
    except Exception:
        pass
    try:
        await bot.send_message(
            user_id,
            "❌ <b>To'lovingiz rad etildi.</b>\nAgar xatolik bo'lsa, adminga murojaat qiling.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
    except Exception:
        pass


# --- BUYURTMA BERISH ---

@dp.message(F.text == "🛒 Buyurtma berish")
async def btn_order(message: types.Message, state: FSMContext):
    await state.clear()
    if not await _check_sub(message.from_user.id):
        await message.answer(
            "📢 <b>Botdan foydalanish uchun avval kanalimizga obuna bo'ling:</b>",
            reply_markup=sub_kb(),
            parse_mode="HTML",
        )
        return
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


@dp.callback_query(F.data == "back_to_plats")
async def cb_back_to_plats(callback: types.CallbackQuery):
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
    await callback.message.edit_text("🌐 <b>Ijtimoiy tarmoqni tanlang:</b>", reply_markup=ikb, parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data.startswith("plat:"))
async def cb_platform(callback: types.CallbackQuery):
    plat = callback.data.split(":", 1)[1]
    layk_label = "❤️ Reaksiya" if plat == "Telegram" else "❤️ Layk"
    rows = [
        [
            InlineKeyboardButton(text="👥 Obunachi", callback_data=f"sub:{plat}:obuna"),
            InlineKeyboardButton(text="👁 Ko'rish (Prasmotr)", callback_data=f"sub:{plat}:korish"),
        ],
        [
            InlineKeyboardButton(text=layk_label, callback_data=f"sub:{plat}:layk"),
            InlineKeyboardButton(text="💬 Izoh", callback_data=f"sub:{plat}:izoh"),
        ],
    ]
    extra_btns = []
    if (plat, "hikoya", "cheap") in services_catalog.CURATED_SERVICES:
        extra_btns.append(InlineKeyboardButton(text="📖 Hikoya ko'rish", callback_data=f"sub:{plat}:hikoya"))
    if (plat, "avto", "cheap") in services_catalog.CURATED_SERVICES:
        extra_btns.append(InlineKeyboardButton(text="👀 Avto ko'rishlar", callback_data=f"sub:{plat}:avto"))
    if (plat, "saqlash", "cheap") in services_catalog.CURATED_SERVICES:
        extra_btns.append(InlineKeyboardButton(text="💾 Saqlash", callback_data=f"sub:{plat}:saqlash"))
    if (plat, "ovoz", "cheap") in services_catalog.CURATED_SERVICES:
        extra_btns.append(InlineKeyboardButton(text="📊 Ovoz berish", callback_data=f"sub:{plat}:ovoz"))
    if (plat, "watchtime", "cheap") in services_catalog.CURATED_SERVICES:
        extra_btns.append(InlineKeyboardButton(text="⏳ Watchtime (4000 soat)", callback_data=f"sub:{plat}:watchtime"))
    if (plat, "live", "cheap") in services_catalog.CURATED_SERVICES:
        extra_btns.append(InlineKeyboardButton(text="📺 Jonli efir (Live)", callback_data=f"sub:{plat}:live"))
    for i in range(0, len(extra_btns), 2):
        rows.append(extra_btns[i : i + 2])
    rows.append([InlineKeyboardButton(text="🔙 Orqaga qaytish", callback_data="back_to_plats")])

    await callback.message.edit_text(
        f"🌐 <b>{plat}</b>\n\nQaysi xizmat turi kerak?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("sub:"))
async def cb_subcat(callback: types.CallbackQuery):
    _, plat, sub = callback.data.split(":", 2)
    refill_list = services_catalog.CURATED_SERVICES.get((plat, sub, "refill"), [])
    cheap_list = services_catalog.CURATED_SERVICES.get((plat, sub, "cheap"), [])
    import re as _re
    max_items = 20 if (plat == "Telegram" and sub == "layk") else 10
    combined = []
    seen_ids = set()
    cheap_limit = len(cheap_list) if (plat == "Telegram" and sub == "layk") else 1
    for idx, s in enumerate(cheap_list[:cheap_limit]):
        item = dict(s)
        item["_tag"] = "🔥 Garantsiz"
        if idx == 0:
            item["_is_cheapest"] = True
        combined.append(item)
        seen_ids.add(str(s.get("service")))

    for s in refill_list:
        sid = str(s.get("service"))
        if sid in seen_ids:
            continue
        seen_ids.add(sid)
        item = dict(s)
        item["_tag"] = "✅ Garant"
        combined.append(item)
        if len(combined) >= max_items:
            break

    if len(combined) < max_items:
        for s in cheap_list[cheap_limit:]:
            sid = str(s.get("service"))
            if sid in seen_ids:
                continue
            seen_ids.add(sid)
            item = dict(s)
            item["_tag"] = "🔥 Garantsiz"
            combined.append(item)
            if len(combined) >= max_items:
                break

    combined.sort(key=lambda x: float(x.get("rate", 999)))
    top = combined

    if not top:
        await callback.answer("Xizmatlar yuklanmoqda...")
        try:
            services = await get_cached_services()
        except Exception:
            await callback.message.edit_text("⚠️ Xizmatlarni yuklashda xatolik.")
            return
        sub_keywords = {
            "obuna": ("follower", "subscriber", "member"),
            "korish": ("view", "watch"),
            "layk": ("like", "reaction"),
            "izoh": ("comment", "share", "repost"),
        }
        kws = sub_keywords.get(sub, ("follower",))
        filtered = [
            s for s in services
            if plat.lower() in (str(s.get("name", "")) + " " + str(s.get("category", ""))).lower()
            and any(k in (str(s.get("name", "")) + " " + str(s.get("category", ""))).lower() for k in kws)
        ]
        filtered.sort(key=lambda x: float(x.get("rate", 999)))
        top = filtered[:10]
    else:
        await callback.answer()

    if not top:
        await callback.message.edit_text("Bu bo'limda hozircha xizmat topilmadi.")
        return

    def _format_btn_label(s_item: dict, uzs_1k: int) -> str:
        raw_n = str(s_item.get("name", ""))
        low = raw_n.lower()

        if plat == "Telegram" and sub == "layk":
            if "ijobiy" in low or "positive" in low:
                return f"Ijobiy Reaksiya (❤️🥰👏👍🤩) - {fmt_uzs(uzs_1k)} so'm"
            if "salbiy" in low or "negative" in low:
                return f"Salbiy Reaksiya (🤮😡😢👎) - {fmt_uzs(uzs_1k)} so'm"
            if "aralash" in low or "mix" in low:
                return f"Aralash Reaksiya (🎭) - {fmt_uzs(uzs_1k)} so'm"
            m_em = _re.findall(r"(?:❤️|👍|👎|🔥|🥰|👏|🤩|😡|😢|🤮|💩|🙏|👌|🕊|🤡|🥱|🥴|😍|🐳|💔|🤣|😭|🎉|⚡)", raw_n)
            if m_em:
                em_str = "".join(dict.fromkeys(m_em))
                return f"Reaksiya ({em_str}) - {fmt_uzs(uzs_1k)} so'm"

        is_refill = s_item.get("_tag", "").startswith("✅") or ("kafolat" in low and "kafolatsiz" not in low) or "tushmaydi" in low
        # Kafolat muddatini ajratib olish
        import re as _re
        m_days = _re.search(r"(\d+)\s*(?:kun|d\b|days?)", low)
        if "umrbod" in low or "lifetime" in low:
            garant_str = "♻️Umrbod"
        elif m_days:
            garant_str = f"♻️{m_days.group(1)} Kun"
        elif is_refill:
            garant_str = "♻️Garant"
        elif s_item.get("_is_cheapest"):
            garant_str = "🔥Arzon"
        else:
            garant_str = "⚡Kafolatsiz"

        sub_names = {
            "obuna": "Obunachi",
            "korish": "Ko'rishlar",
            "layk": "Reaksiya" if plat == "Telegram" else "Layk",
            "izoh": "Izoh",
            "hikoya": "Hikoya ko'rish",
            "avto": "Avto ko'rish",
            "saqlash": "Saqlash",
            "ovoz": "Ovoz berish",
            "watchtime": "Watchtime",
            "live": "Jonli efir",
        }
        base = sub_names.get(sub, "Xizmat")
        if "premium" in low:
            base = "🌟Premium"
        elif "hq" in low:
            base = f"💎HQ {base}"
        elif "jonli" in low or "real" in low:
            base = f"🔥Jonli {base}"
        elif is_refill:
            base = f"🔑{base}"
        else:
            base = f"🔥{base}"

        return f"{base} ({garant_str}) - {fmt_uzs(uzs_1k)} so'm"

    rows = []
    seen_labels = set()
    for s in top:
        sid = s["service"]
        rate = float(s.get("rate", 0))
        uzs_1k = calc_uzs_price(rate, 1000)
        lbl = _format_btn_label(s, uzs_1k)
        lbl_key = lbl.rsplit(" - ", 1)[0]
        if lbl_key in seen_labels:
            continue
        seen_labels.add(lbl_key)
        rows.append([InlineKeyboardButton(text=lbl, callback_data=f"srv:{sid}")])
    rows.append([InlineKeyboardButton(text="🔙 Orqaga qaytish", callback_data=f"plat:{plat}")])

    try:
        await callback.message.edit_text(
            f"✅ <b>{plat}</b> — o'zingizga kerakli xizmatni tanlang (1 000 ta narxi):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            parse_mode="HTML",
        )
    except Exception:
        await callback.message.answer(
            f"✅ <b>{plat}</b> — o'zingizga kerakli xizmatni tanlang (1 000 ta narxi):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            parse_mode="HTML",
        )


@dp.callback_query(F.data.startswith("tier:"))
async def cb_tier(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    plat = parts[1]
    sub = parts[2] if len(parts) > 3 else "obuna"
    tier = parts[3] if len(parts) > 3 else parts[2]
    curated = services_catalog.CURATED_SERVICES.get((plat, sub, tier))
    if curated:
        top = curated
        await callback.answer()
    else:
        await callback.answer("⏳ Xizmatlar yuklanmoqda...")
        try:
            services = await get_cached_services()
        except Exception as e:
            logger.exception(f"JAP services fetch error: {e}")
            await callback.message.edit_text("⚠️ Xizmatlarni yuklashda xatolik. Render'da JAP_API_KEY kiritilganini tekshiring.")
            return

        sub_keywords = {
            "obuna": ("follower", "subscriber", "member"),
            "korish": ("view", "watch"),
            "layk": ("like", "reaction"),
            "izoh": ("comment", "share", "repost"),
        }
        kws = sub_keywords.get(sub, ("follower",))

        filtered = []
        for s in services:
            name = str(s.get("name", ""))
            cat = str(s.get("category", ""))
            hay = (name + " " + cat).lower()
            if plat.lower() not in hay:
                continue
            if not any(k in hay for k in kws):
                continue
            has_refill = bool(s.get("refill")) or "refill" in name.lower()
            if tier == "refill" and not has_refill:
                continue
            if tier == "cheap" and has_refill:
                continue
            filtered.append(s)

        filtered.sort(key=lambda x: float(x.get("rate", 999)))
        top = filtered[:10]
        if not top:
            await callback.message.edit_text("Bu bo'limda hozircha xizmat topilmadi. Boshqa turini tanlab ko'ring.")
            return

    def _format_btn_label(s_item: dict, uzs_1k: int) -> str:
        raw_n = str(s_item.get("name", ""))
        low = raw_n.lower()

        if plat == "Telegram" and sub == "layk":
            if "ijobiy" in low or "positive" in low:
                return f"Ijobiy Reaksiya (❤️🥰👏👍🤩) - {fmt_uzs(uzs_1k)} so'm"
            if "salbiy" in low or "negative" in low:
                return f"Salbiy Reaksiya (🤮😡😢👎) - {fmt_uzs(uzs_1k)} so'm"
            if "aralash" in low or "mix" in low:
                return f"Aralash Reaksiya (🎭) - {fmt_uzs(uzs_1k)} so'm"
            m_em = _re.findall(r"(?:❤️|👍|👎|🔥|🥰|👏|🤩|😡|😢|🤮|💩|🙏|👌|🕊|🤡|🥱|🥴|😍|🐳|💔|🤣|😭|🎉|⚡)", raw_n)
            if m_em:
                em_str = "".join(dict.fromkeys(m_em))
                return f"Reaksiya ({em_str}) - {fmt_uzs(uzs_1k)} so'm"

        is_refill = s_item.get("_tag", "").startswith("✅") or ("kafolat" in low and "kafolatsiz" not in low) or "tushmaydi" in low
        # Kafolat muddatini ajratib olish
        import re as _re
        m_days = _re.search(r"(\d+)\s*(?:kun|d\b|days?)", low)
        if "umrbod" in low or "lifetime" in low:
            garant_str = "♻️Umrbod"
        elif m_days:
            garant_str = f"♻️{m_days.group(1)} Kun"
        elif is_refill:
            garant_str = "♻️Garant"
        elif s_item.get("_is_cheapest"):
            garant_str = "🔥Arzon"
        else:
            garant_str = "⚡Kafolatsiz"

        sub_names = {
            "obuna": "Obunachi",
            "korish": "Ko'rishlar",
            "layk": "Reaksiya" if plat == "Telegram" else "Layk",
            "izoh": "Izoh",
            "hikoya": "Hikoya ko'rish",
            "avto": "Avto ko'rish",
            "saqlash": "Saqlash",
            "ovoz": "Ovoz berish",
            "watchtime": "Watchtime",
            "live": "Jonli efir",
        }
        base = sub_names.get(sub, "Xizmat")
        if "premium" in low:
            base = "🌟Premium"
        elif "hq" in low:
            base = f"💎HQ {base}"
        elif "jonli" in low or "real" in low:
            base = f"🔥Jonli {base}"
        elif is_refill:
            base = f"🔑{base}"
        else:
            base = f"🔥{base}"

        return f"{base} ({garant_str}) - {fmt_uzs(uzs_1k)} so'm"

    rows = []
    seen_labels = set()
    for s in top:
        sid = s["service"]
        rate = float(s.get("rate", 0))
        uzs_1k = calc_uzs_price(rate, 1000)
        lbl = _format_btn_label(s, uzs_1k)
        lbl_key = lbl.rsplit(" - ", 1)[0]
        if lbl_key in seen_labels:
            continue
        seen_labels.add(lbl_key)
        rows.append([InlineKeyboardButton(text=lbl, callback_data=f"srv:{sid}")])
    rows.append([InlineKeyboardButton(text="🔙 Orqaga qaytish", callback_data=f"plat:{plat}")])

    try:
        await callback.message.edit_text(
            f"✅ <b>{plat}</b> — o'zingizga kerakli xizmatni tanlang (1 000 ta narxi):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            parse_mode="HTML",
        )
    except Exception:
        await callback.message.answer(
            f"✅ <b>{plat}</b> — o'zingizga kerakli xizmatni tanlang (1 000 ta narxi):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            parse_mode="HTML",
        )


@dp.callback_query(F.data.startswith("srv:"))
async def cb_service(callback: types.CallbackQuery, state: FSMContext):
    sid = int(callback.data.split(":", 1)[1])
    srv = services_catalog.find_curated_service(sid)
    if not srv:
        services = await get_cached_services()
        srv = next((x for x in services if int(x.get("service", 0)) == sid), None)
    if not srv:
        await callback.answer("Xizmat topilmadi.", show_alert=True)
        return

    uz_name = translate_service_name(str(srv.get("name", "")))
    uzs_1k = calc_uzs_price(float(srv.get("rate", 0)), 1000)
    await state.set_state(OrderStates.waiting_for_quantity)
    await state.update_data(
        service_id=sid,
        service_name=uz_name,
        rate=float(srv.get("rate", 0)),
        min_q=int(srv.get("min", 10)),
        max_q=int(srv.get("max", 10000)),
    )
    await callback.message.answer(
        f"📌 <b>{uz_name}</b>\n\n"
        f"💰 <b>Narxi:</b> {fmt_uzs(uzs_1k)} so'm (1 000 ta uchun)\n"
        f"📉 <b>Min:</b> {srv.get('min')} | 📈 <b>Max:</b> {srv.get('max')}\n"
        f"⏱ <b>Boshlanish vaqti:</b> 0–1 soat ichida\n"
        f"🚀 <b>Bajarilish tezligi:</b> 10K–100K / kun\n\n"
        f"🔢 <b>1-qadam:</b> Nechta urmoqchisiz? Miqdorni yozing (<b>{srv.get('min')}</b> – <b>{srv.get('max')}</b>) 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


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

    uzs_needed = calc_uzs_price(data["rate"], qty)
    await state.update_data(quantity=qty, uzs_needed=uzs_needed)
    await state.set_state(OrderStates.waiting_for_link)
    await message.answer(
        f"💰 <b>{qty} ta</b> uchun aniq narx: <b>{fmt_uzs(uzs_needed)} so'm</b>\n\n"
        "🔗 <b>2-qadam:</b> Qaysi video, kanal yoki akkauntga uramiz? Havolani (link) yuboring\n"
        "<i>(Masalan: https://t.me/kanal yoki https://instagram.com/...)</i> 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.message(OrderStates.waiting_for_link, F.text)
async def step_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    if not (link.startswith("http://") or link.startswith("https://") or link.startswith("@")):
        await message.answer("⚠️ To'g'ri havola yuboring (masalan: `https://t.me/...` yoki `@kanal`).")
        return
    data = await state.get_data()
    qty = data["quantity"]
    uzs_needed = data["uzs_needed"]
    await state.update_data(link=link)
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Tasdiqlash ({fmt_uzs(uzs_needed)} so'm)", callback_data="confirm_order")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_order")],
        ]
    )
    await message.answer(
        "🧾 <b>Buyurtmani tasdiqlaysizmi?</b>\n\n"
        f"📌 <b>Xizmat:</b> {data['service_name']}\n"
        f"🔢 <b>Miqdor:</b> {qty} ta\n"
        f"🔗 <b>Havola:</b> {link}\n"
        f"💰 <b>Yechiladigan summa:</b> <b>{fmt_uzs(uzs_needed)} so'm</b>",
        reply_markup=ikb,
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "cancel_order")
async def cb_cancel_order(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await callback.message.edit_text("❌ Buyurtma bekor qilindi.")


@dp.callback_query(F.data == "confirm_order")
async def cb_confirm_order(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data or "quantity" not in data:
        await callback.answer("Buyurtma muddati tugagan, qaytadan boshlang.", show_alert=True)
        return
    qty = data["quantity"]
    uzs_needed = data["uzs_needed"]
    user_id = callback.from_user.id

    u = await db.get_or_create_user(user_id, callback.from_user.username, callback.from_user.full_name)
    if u["uzs_balance"] < uzs_needed:
        await state.clear()
        await callback.answer("❌ Balans yetarli emas!", show_alert=True)
        await callback.message.answer(
            f"❌ Balansingiz yetarli emas!\n"
            f"Kerak: <b>{fmt_uzs(uzs_needed)} so'm</b> | Sizda: <b>{fmt_uzs(u['uzs_balance'])} so'm</b>\n\n"
            "Avval <b>«💳 Balans to'ldirish»</b> tugmasi orqali balansni to'ldiring.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return

    if not await db.deduct_uzs(user_id, uzs_needed):
        await state.clear()
        await callback.answer("❌ Balans yetarli emas.", show_alert=True)
        return

    await callback.answer("⏳ Buyurtma yuborilmoqda...")
    try:
        res = await jap_api.add_order(data["service_id"], data["link"], qty)
        jap_order_id = int(res.get("order", 0))
        await db.save_order(
            user_id,
            jap_order_id,
            data["service_id"],
            data["service_name"],
            data["link"],
            qty,
            uzs_needed,
        )
        await state.clear()
        asyncio.create_task(_watch_order_completion(jap_order_id, user_id, data["service_name"], qty, uzs_needed))
        await callback.message.edit_text(
            f"✅ <b>Buyurtma qabul qilindi!</b>\n\n"
            f"🆔 Buyurtma ID: <code>{jap_order_id}</code>\n"
            f"🔢 Miqdor: <b>{qty} ta</b>\n"
            f"💰 Yechilgan summa: <b>{fmt_uzs(uzs_needed)} so'm</b>\n\n"
            "⏳ Bajarilishi bilan sizga xabar beramiz!",
            parse_mode="HTML",
        )
    except Exception as e:
        logger.exception(f"JAP add_order error: {e}")
        await db.credit_uzs(user_id, uzs_needed)
        await state.clear()
        await callback.message.edit_text("⚠️ Buyurtma yuborishda xatolik yuz berdi, balansingiz qaytarildi.")


@dp.message(F.text == "📦 Buyurtmalarim")
async def btn_my_orders(message: types.Message, state: FSMContext):
    await state.clear()
    orders = await db.get_user_orders(message.from_user.id, limit=10)
    if not orders:
        await message.answer("📦 Sizda hali buyurtmalar yo'q.", reply_markup=main_kb())
        return
    lines = ["📦 <b>Oxirgi buyurtmalaringiz:</b>\n"]
    refill_btns = []
    for o in orders:
        lines.append(
            f"• <code>#{o['jap_order_id']}</code> | {o['service_name'][:26]} | {o['quantity']} ta | {fmt_uzs(o['uzs_paid'])} so'm | {o['status']}"
        )
        refill_btns.append(
            InlineKeyboardButton(text=f"♻️ Refill #{o['jap_order_id']}", callback_data=f"refill:{o['jap_order_id']}")
        )
    ikb_rows = [refill_btns[i : i + 2] for i in range(0, len(refill_btns), 2)]
    await message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=ikb_rows) if ikb_rows else main_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("refill:"))
async def cb_refill_order(callback: types.CallbackQuery):
    jap_order_id = int(callback.data.split(":", 1)[1])
    try:
        res = await jap_api.refill_order(jap_order_id)
        if isinstance(res, dict) and res.get("error"):
            await callback.answer("⚠️ Bu buyurtma uchun Refill mavjud emas yoki muddati tugagan.", show_alert=True)
        else:
            await callback.answer("♻️ Qayta tiklash (Refill) so'rovi yuborildi!", show_alert=True)
    except Exception:
        await callback.answer("⚠️ Refill so'rovida xatolik yuz berdi.", show_alert=True)


@dp.message(F.text == "📖 Qo'llanma")
async def btn_guide(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "📖 <b>Qo'llanma va tez-tez so'raladigan savollar:</b>\n\n"
        "1️⃣ <b>Link (havola) qanday olinadi?</b>\n"
        "• Telegram: kanal/guruh yoki post ustiga bosib <i>Havolani nusxalash</i>.\n"
        "• Instagram / TikTok / YouTube: profil yoki video ustidagi 3 nuqta → <i>Ulashish → Havolani nusxalash</i>.\n\n"
        "2️⃣ <b>Buyurtma qancha vaqtda ketadi?</b>\n"
        "Odatda 1–15 daqiqa ichida boshlanadi. Katta hajmdagi buyurtmalar 1–24 soat ichida bosqichma-bosqich bajariladi.\n\n"
        "3️⃣ <b>Garant (Kafolat) nima?</b>\n"
        "• ♻️ <b>30/60/90/365 Kun / Umrbod</b> — agar obunachi tushib ketsa, <b>📦 Buyurtmalarim</b> ichidagi <b>♻️ Refill</b> tugmasi orqali bepul qayta tiklanadi.\n"
        "• 🔥 <b>Arzon / ⚡ Kafolatsiz</b> — arzon narxli, lekin tushib ketsa qayta tiklanmaydi.\n\n"
        "4️⃣ <b>Buyurtma bekor bo'lsa nima bo'ladi?</b>\n"
        "Pul avtomatik tarzda balansingizga qaytariladi!",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "☎️ Admin")
async def btn_admin_contact(message: types.Message, state: FSMContext):
    await state.clear()
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✍️ Adminga yozish", url="https://t.me/wenzone72")]
        ]
    )
    await message.answer(
        "☎️ <b>Admin bilan bog'lanish</b>\n\n"
        "Savol, taklif yoki to'lov/buyurtma bo'yicha muammo bo'lsa, adminga yozing: @wenzone72",
        reply_markup=ikb,
        parse_mode="HTML",
    )


@dp.message(F.text == "📞 Virtual raqam")
async def btn_virtual_numbers(message: types.Message, state: FSMContext):
    await state.clear()
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📱 Telegram", callback_data="vnum:telegram"),
                InlineKeyboardButton(text="💬 WhatsApp", callback_data="vnum:whatsapp"),
            ],
            [
                InlineKeyboardButton(text="📸 Instagram", callback_data="vnum:instagram"),
            ],
        ]
    )
    await message.answer(
        "📞 <b>Virtual raqamlar (SMS aktivatsiya)</b>\n\n"
        "Qaysi xizmat uchun raqam kerak?",
        reply_markup=ikb,
        parse_mode="HTML",
    )


VNUM_COUNTRIES = [
    ("indonesia", "🇮🇩 Indoneziya"),
    ("russia", "🇷🇺 Rossiya"),
    ("kazakhstan", "🇰🇿 Qozog'iston"),
    ("usa", "🇺🇸 AQSh"),
    ("england", "🇬🇧 Angliya"),
    ("philippines", "🇵🇭 Filippin"),
    ("india", "🇮🇳 Hindiston"),
    ("vietnam", "🇻🇳 Vetnam"),
    ("malaysia", "🇲🇾 Malayziya"),
    ("brazil", "🇧🇷 Braziliya"),
]


@dp.callback_query(F.data.startswith("vnum:"))
async def cb_vnum_service(callback: types.CallbackQuery):
    product = callback.data.split(":", 1)[1]
    await callback.answer("⏳ Narxlar yuklanmoqda...")
    try:
        data = await fivesim_api.get_prices(product)
        prod_data = data.get(product, {})
    except Exception:
        prod_data = {}

    rows = []
    for code, label in VNUM_COUNTRIES:
        c_info = prod_data.get(code)
        min_cost_rub = None
        if isinstance(c_info, dict):
            for op_info in c_info.values():
                if isinstance(op_info, dict) and op_info.get("count", 0) > 0:
                    cost = float(op_info.get("cost", 0))
                    if cost > 0 and (min_cost_rub is None or cost < min_cost_rub):
                        min_cost_rub = cost
        if min_cost_rub is None:
            continue
        # 5sim narxi (USD) -> UZS + 75% ustama
        uzs_price = int(math.ceil((min_cost_rub * config.USD_TO_UZS * 1.75) / 100.0) * 100)
        rows.append([
            InlineKeyboardButton(
                text=f"{label} — {fmt_uzs(uzs_price)} so'm",
                callback_data=f"vbuy:{product}:{code}:{uzs_price}",
            )
        ])

    if not rows:
        await callback.message.edit_text("⚠️ Hozircha bu xizmat uchun bo'sh raqamlar topilmadi.")
        return

    rows.append([InlineKeyboardButton(text="🔙 Orqaga qaytish", callback_data="vnum_back")])
    await callback.message.edit_text(
        f"📞 <b>{product.capitalize()}</b> — davlatni tanlang:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "vnum_back")
async def cb_vnum_back(callback: types.CallbackQuery):
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📱 Telegram", callback_data="vnum:telegram"),
                InlineKeyboardButton(text="💬 WhatsApp", callback_data="vnum:whatsapp"),
            ],
            [
                InlineKeyboardButton(text="📸 Instagram", callback_data="vnum:instagram"),
            ],
        ]
    )
    await callback.message.edit_text(
        "📞 <b>Virtual raqamlar (SMS aktivatsiya)</b>\n\n"
        "Qaysi xizmat uchun raqam kerak?",
        reply_markup=ikb,
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("vbuy:"))
async def cb_vnum_buy(callback: types.CallbackQuery):
    _, product, country, price_str = callback.data.split(":", 3)
    uzs_price = int(price_str)
    user_id = callback.from_user.id

    if not config.FIVESIM_API_KEY:
        await callback.answer("⚠️ Virtual raqamlar tizimi tez orada ishga tushadi!", show_alert=True)
        return

    bal = await db.get_balance(user_id)
    if bal < uzs_price:
        await callback.answer(f"❌ Balans yetarli emas! Kerak: {fmt_uzs(uzs_price)} so'm", show_alert=True)
        return

    res = await fivesim_api.buy_number(country, product)
    if "error" in res or not res.get("id"):
        await callback.answer("⚠️ Hozircha bu davlatda bo'sh raqam yo'q, boshqasini tanlang.", show_alert=True)
        return

    order_id = res["id"]
    phone = res.get("phone", "")
    await db.deduct_balance(user_id, uzs_price)

    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Bekor qilish (Pulni qaytarish)", callback_data=f"vcancel:{order_id}:{uzs_price}")]
        ]
    )
    await callback.message.edit_text(
        f"✅ <b>Raqam olindi!</b>\n\n"
        f"📱 Xizmat: <b>{product.capitalize()}</b>\n"
        f"📞 Raqam: <code>{phone}</code>\n"
        f"💰 Narxi: <b>{fmt_uzs(uzs_price)} so'm</b>\n\n"
        "⏳ <i>SMS-kod kelishini kutyapman (avtomatik yuboriladi)...</i>",
        reply_markup=ikb,
        parse_mode="HTML",
    )
    asyncio.create_task(_watch_vnum_sms(order_id, user_id, phone, uzs_price))
    await callback.answer()


@dp.callback_query(F.data.startswith("vcancel:"))
async def cb_vnum_cancel(callback: types.CallbackQuery):
    _, oid_str, price_str = callback.data.split(":", 2)
    order_id = int(oid_str)
    uzs_price = int(price_str)
    res = await fivesim_api.cancel_order(order_id)
    if res.get("status") == "CANCELED":
        await db.add_balance(callback.from_user.id, uzs_price)
        await callback.message.edit_text(
            f"♻️ Buyurtma bekor qilindi va <b>{fmt_uzs(uzs_price)} so'm</b> balansingizga qaytarildi."
        )
    else:
        await callback.answer("⚠️ Bekor qilib bo'lmadi (kod kelgan bo'lishi mumkin).", show_alert=True)


async def _watch_vnum_sms(order_id: int, user_id: int, phone: str, uzs_price: int):
    for _ in range(180):  # 15 daqiqa (har 5 soniyada)
        await asyncio.sleep(5)
        try:
            res = await fivesim_api.check_order(order_id)
            sms_list = res.get("sms") or []
            if sms_list:
                code = sms_list[-1].get("code") or sms_list[-1].get("text", "")
                await bot.send_message(
                    user_id,
                    f"📩 <b>SMS-kod keldi!</b>\n\n"
                    f"📞 Raqam: <code>{phone}</code>\n"
                    f"🔑 Kod: <code>{code}</code>",
                    parse_mode="HTML",
                )
                return
            if res.get("status") in ("CANCELED", "TIMEOUT", "BANNED"):
                await db.add_balance(user_id, uzs_price)
                await bot.send_message(
                    user_id,
                    f"⌛ Vaqt tugadi ({phone}). <b>{fmt_uzs(uzs_price)} so'm</b> balansingizga qaytarildi.",
                    parse_mode="HTML",
                )
                return
        except Exception:
            pass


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
        f"💰 Tasdiqlangan to'lovlar: <b>{fmt_uzs(st['uzs_topups'])} so'm</b>\n"
        f"🛒 Buyurtmalar summasi: <b>{fmt_uzs(st['uzs_spent'])} so'm</b>\n"
        f"💵 JAP Panel balansi: <b>{jap_bal}</b>\n\n"
        "📢 Barchaga xabar yuborish: /rassilka\n"
        "👥 Foydalanuvchilar va kirimlar: /users\n"
        "💰 Balans qo'shish/ayirish: <code>/addbal ID SUMMA</code>",
        parse_mode="HTML",
    )


@dp.message(Command("users"))
async def cmd_users(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    users = await db.get_users_summary(limit=25)
    if not users:
        await message.answer("Foydalanuvchilar yo'q.")
        return
    lines = ["👥 <b>Top 25 foydalanuvchilar (kirim bo'yicha):</b>\n"]
    for u in users:
        uname = f"@{u['username']}" if u.get("username") else u.get("full_name", "Noma'lum")
        lines.append(
            f"• <code>{u['user_id']}</code> | {uname} | Balans: <b>{fmt_uzs(u['uzs_balance'])}</b> | Kirim: <b>{fmt_uzs(u['total_topup'])} so'm</b>"
        )
    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("addbal"))
async def cmd_addbal(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    parts = message.text.split()
    if len(parts) != 3:
        await message.answer("Ishlatish: <code>/addbal USER_ID SUMMA</code>\nMasalan: <code>/addbal 123456789 5000</code>", parse_mode="HTML")
        return
    try:
        uid = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        await message.answer("❌ ID va summa raqam bo'lishi kerak.")
        return
    await db.add_balance(uid, amount)
    new_bal = await db.get_balance(uid)
    await message.answer(
        f"✅ <code>{uid}</code> balansiga <b>{fmt_uzs(amount)} so'm</b> qo'shildi.\n"
        f"💳 Yangi balans: <b>{fmt_uzs(new_bal)} so'm</b>",
        parse_mode="HTML",
    )


class AdminBroadcast(StatesGroup):
    waiting_message = State()


@dp.message(Command("rassilka"))
async def cmd_rassilka(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.set_state(AdminBroadcast.waiting_message)
    await message.answer(
        "📢 <b>Rassilka</b>\n\n"
        "Barcha foydalanuvchilarga yuboriladigan xabarni (matn, rasm, video) yuboring.\n"
        "Bekor qilish uchun /cancel yozing.",
        parse_mode="HTML",
    )


@dp.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Bekor qilindi.", reply_markup=main_kb())


@dp.message(AdminBroadcast.waiting_message)
async def process_rassilka(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.clear()
    user_ids = await db.get_all_user_ids()
    sent, failed = 0, 0
    status_msg = await message.answer(f"⏳ Yuborilmoqda... (Jami: {len(user_ids)} ta)")
    for uid in user_ids:
        try:
            await message.copy_to(uid)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(
        f"✅ <b>Rassilka yakunlandi!</b>\n\n"
        f"📤 Yetib bordi: <b>{sent} ta</b>\n"
        f"🚫 Bloklagan / xato: <b>{failed} ta</b>",
        parse_mode="HTML",
    )


async def _watch_order_completion(jap_order_id: int, user_id: int, service_name: str, qty: int, uzs_paid: int = 0):
    """Buyurtma JAP da tugaguncha kuzatib boradi, tugagach xabar beradi, bekor bo'lsa pulni qaytaradi."""
    for _ in range(360):  # max 6 soat (har 60 soniyada)
        await asyncio.sleep(60)
        try:
            st = await jap_api.get_order_status(jap_order_id)
            status = str(st.get("status", "")).lower()
            if status == "completed":
                await bot.send_message(
                    user_id,
                    f"🎉 <b>To'liq xizmat bajarildi!</b>\n\n"
                    f"🆔 Buyurtma: <code>#{jap_order_id}</code>\n"
                    f"📌 Xizmat: {service_name}\n"
                    f"🔢 Miqdor: <b>{qty} ta</b>\n\n"
                    "🔥 <i>Natija yoqdimi? Sahifangizni yanada tezroq o'stirish va trendga chiqarish uchun yana buyurtma berishingiz mumkin!</i> 👇",
                    reply_markup=main_kb(),
                    parse_mode="HTML",
                )
                return
            if status in ("canceled", "refunded"):
                if uzs_paid > 0:
                    await db.add_balance(user_id, uzs_paid)
                    await bot.send_message(
                        user_id,
                        f"♻️ <b>Buyurtma bekor qilindi!</b>\n\n"
                        f"🆔 Buyurtma: <code>#{jap_order_id}</code>\n"
                        f"📌 Xizmat: {service_name}\n"
                        f"💰 <b>{fmt_uzs(uzs_paid)} so'm</b> balansingizga avtomatik qaytarildi.",
                        reply_markup=main_kb(),
                        parse_mode="HTML",
                    )
                return
        except Exception:
            pass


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
