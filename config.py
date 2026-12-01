import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "smmexo_bot").strip().lstrip("@")

_raw_admins = os.getenv("ADMIN_IDS", "")
ADMIN_IDS = {int(x.strip()) for x in _raw_admins.split(",") if x.strip().isdigit()}

JAP_API_URL = os.getenv("JAP_API_URL", "https://justanotherpanel.com/api/v2").strip()
JAP_API_KEY = os.getenv("JAP_API_KEY", "").strip()

MARKUP_PERCENT = float(os.getenv("MARKUP_PERCENT", "50"))
PORT = int(os.getenv("PORT", "10000"))

# 1 Star ≈ $0.013 (Telegram Stars kursi bo'yicha)
USD_PER_STAR = 0.013
