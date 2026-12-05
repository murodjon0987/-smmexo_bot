import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "smmexo_bot").strip().lstrip("@")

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

MARKUP_PERCENT = float(os.getenv("MARKUP_PERCENT", "70"))
USD_TO_UZS = float(os.getenv("USD_TO_UZS", "12800"))
# Panel API narxi valyutasi: USD (standart SMM panel) yoki UZS.
# AUTO ham mumkin, lekin ba'zi qimmat xizmatlarda xato aniqlashi mumkin.
PANEL_CURRENCY = os.getenv("PANEL_CURRENCY", "AUTO").strip().upper()
FIVESIM_API_KEY = os.getenv("FIVESIM_API_KEY", "").strip()
FIVESIM_BASE_URL = os.getenv("FIVESIM_BASE_URL", "https://5sim.net/v1").strip()
# 5SIM narxlari RUB (rubl)da keladi — so'mga aylantirish uchun kurs
RUB_TO_UZS = float(os.getenv("RUB_TO_UZS", "160"))
# Virtual raqamlarga ustama (foiz)
VNUM_MARKUP_PERCENT = float(os.getenv("VNUM_MARKUP_PERCENT", "75"))
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
PORT = int(os.getenv("PORT", "10000"))
