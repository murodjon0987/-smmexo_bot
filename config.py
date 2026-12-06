import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "smmexo_bot").strip().lstrip("@")

# Yordam/admin bilan bog'lanish uchun username.
# Bitta joyda saqlanadi — kodda hech qayerda hardcode qilinmaydi.
# Aks holda admin o'zgarganda ba'zi tugmalar eski (o'chirilgan)
# akkauntga olib borib "Username not found" xatosi chiqadi.
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "smmexo_support").strip().lstrip("@")

# Majburiy obuna kanali. Kanalni almashtirish uchun FAQAT shu qatorni
# (yoki Render'dagi SPONSOR_CHANNEL env'ini) o'zgartiring — kodni tahrirlash
# shart emas. Bot bu kanalga HECH NARSA yozmaydi, faqat a'zolikni tekshiradi.
# Kanal nomi bo'sh bo'lsa — majburiy obuna butunlay o'chadi.
SPONSOR_CHANNEL = os.getenv("SPONSOR_CHANNEL", "@smmexo_yangiliklari").strip()

_raw_admins = os.getenv("ADMIN_IDS", "")
ADMIN_IDS = {int(x.strip()) for x in _raw_admins.split(",") if x.strip().isdigit()}

JAP_API_URL = os.getenv("JAP_API_URL", "").strip()
JAP_API_KEY = os.getenv("JAP_API_KEY", "").strip()

CARD_1_BANK = os.getenv("CARD_1_BANK", "Uzum Bank").strip()
CARD_1_NUMBER = os.getenv("CARD_1_NUMBER", os.getenv("CARD_NUMBER", "8600 0000 0000 0000")).strip()
CARD_1_OWNER = os.getenv("CARD_1_OWNER", os.getenv("CARD_OWNER", "Karta egasi ko'rsatilmagan")).strip()

CARD_2_BANK = os.getenv("CARD_2_BANK", "Open Bank").strip()
CARD_2_NUMBER = os.getenv("CARD_2_NUMBER", "").strip()
CARD_2_OWNER = os.getenv("CARD_2_OWNER", CARD_1_OWNER).strip()

MARKUP_PERCENT = float(os.getenv("MARKUP_PERCENT", "50"))
USD_TO_UZS = float(os.getenv("USD_TO_UZS", "12800"))

# --- TEXNIK PAUZA (butun bot) ---
# "1" bo'lsa YANGI buyurtmalar qabul qilinmaydi: mijoz "texnik ishlar
# olib borilmoqda" xabarini oladi. Balans to'ldirish, profil, buyurtmalarim,
# referal — hammasi ishlab turadi (mijoz pulini yo'qotmaydi).
# Mavjud buyurtmalar va ularning holati ham ishlayveradi.
# "0" (yoki bo'sh) — oddiy rejim.
#
# DIQQAT: standart "1" — pauza YOQILGAN holda keladi (zarar to'xtashi uchun).
# Ish tugagach: botda /maint off yoki Render'da MAINTENANCE_MODE=0.
MAINTENANCE_MODE = os.getenv("MAINTENANCE_MODE", "1").strip().lower() in (
    "1", "true", "yes", "on"
)
# Ixtiyoriy: mijozlarga ko'rsatiladigan qo'shimcha izoh (masalan,
# "Taxminan 2 soatdan so'ng qayta urinib ko'ring").
MAINTENANCE_NOTE = os.getenv("MAINTENANCE_NOTE", "").strip()
# Panel API narxi valyutasi: USD (standart SMM panel) yoki UZS.
# AUTO ham mumkin, lekin ba'zi qimmat xizmatlarda xato aniqlashi mumkin.
PANEL_CURRENCY = os.getenv("PANEL_CURRENCY", "AUTO").strip().upper()

# Katalogni panel bilan avtomatik sinxronlash davri (daqiqada).
# Panelda narx yoki xizmat o'zgarsa, bot o'zi yangilab oladi — qo'lda /sync shart emas.
SYNC_INTERVAL_MINUTES = float(os.getenv("SYNC_INTERVAL_MINUTES", "5"))
FIVESIM_API_KEY = os.getenv("FIVESIM_API_KEY", "").strip()
FIVESIM_BASE_URL = os.getenv("FIVESIM_BASE_URL", "https://5sim.net/v1").strip()
# 5SIM narxlari RUB (rubl)da keladi — so'mga aylantirish uchun kurs
RUB_TO_UZS = float(os.getenv("RUB_TO_UZS", "160"))
# Virtual raqamlarga ustama (foiz)
VNUM_MARKUP_PERCENT = float(os.getenv("VNUM_MARKUP_PERCENT", "75"))

# --- Virtual raqamlar: numbers.net.uz (asosiy manba) ---
VNUM_API_KEY = os.getenv("VNUM_API_KEY", "").strip()
VNUM_BASE_URL = os.getenv("VNUM_BASE_URL", "https://numbers.net.uz/api").strip()

# Virtual raqamlar bo'limi vaqtincha yopiq (ta'mirlash).
# "1" bo'lsa foydalanuvchiga "ta'mirlashda" xabari chiqadi; ishga tushirish uchun "" qiling.
VNUM_MAINTENANCE = os.getenv("VNUM_MAINTENANCE", "1").strip().lower() in ("1", "true", "yes", "on")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
PORT = int(os.getenv("PORT", "10000"))

# --- Himoya / suiiste'mol cheklovlari ---
# Referal bonusi (so'm) va bir kunda beriladigan maksimal bonus soni.
# Cheklovsiz bo'lsa, soxta akkauntlar orqali cheksiz pul ishlash mumkin.
REFERRAL_BONUS_UZS = int(os.getenv("REFERRAL_BONUS_UZS", "500"))
REFERRAL_DAILY_BONUS_LIMIT = int(os.getenv("REFERRAL_DAILY_BONUS_LIMIT", "20"))
# "1" (standart) bo'lsa bonus faqat taklif qilingan odam HAQIQIY pul
# to'lagandan keyin beriladi. Bu soxta akkaunt bilan pul ishlashni
# butunlay yo'q qiladi. "0" qilinsa — eski xulq (faqat /start uchun bonus).
REFERRAL_REQUIRE_TOPUP = os.getenv("REFERRAL_REQUIRE_TOPUP", "1").strip().lower() in (
    "1", "true", "yes", "on"
)

# Buyurtmani tasdiqlashda narx qayta tekshiriladi. Kesh shu soniyadan
# eski bo'lsa — panelga yangi so'rov yuboriladi (eskirgan narxdan sotmaslik uchun).
CONFIRM_REFRESH_SECONDS = int(os.getenv("CONFIRM_REFRESH_SECONDS", "60"))

# Bir foydalanuvchi chekni qayta yuborishi mumkin bo'lgan minimal oraliq (soniya).
TOPUP_COOLDOWN_SECONDS = int(os.getenv("TOPUP_COOLDOWN_SECONDS", "30"))

# Minimal to'ldirish summasi (so'm). 0 = cheklov yo'q.
TOPUP_MIN_UZS = int(os.getenv("TOPUP_MIN_UZS", "0"))
