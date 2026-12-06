# @smmexo_bot

SMM xizmatlari va virtual raqamlarni sotuvchi Telegram bot.
Katalog `smmsb.uz` panel API'sidan **avtomatik** yuklanadi.

## Nima bor

| Bo'lim | Tavsif |
|---|---|
| 🛒 Buyurtma berish | Platforma → bo'lim → xizmat |
| 🎁 Tekin nakrutka | Panelda narxi 0 bo'lgan bepul xizmatlar |
| 📞 Virtual raqam | 5SIM orqali SMS-aktivatsiya raqamlari (ta'mirlashda) |
| 💳 Balans to'ldirish | Karta orqali, admin tasdiqlaydi |
| 📦 Buyurtmalarim | Tarix va ♻️ Refill |
| 👥 Do'st taklif qilish | Referal bonusi |
| ☎️ Admin | Adminga yozish |

## O'rnatish (lokal)

```bash
py -3 -m venv .venv
.venv\Scripts\activate
py -3 -m pip install -r requirements.txt
copy .env.example .env
```

`.env` faylini to'ldiring — kamida `BOT_TOKEN`, `ADMIN_IDS`, `JAP_API_URL`, `JAP_API_KEY`.

```bash
py -3 main.py
```

## Deploy (Render)

1. Repo'ni ulang, **Runtime: Python**
2. Build: `pip install -r requirements.txt`
3. Start: `python main.py` (Procfile'da bor)
4. **Environment** bo'limiga `.env.example`dagi o'zgaruvchilarni kiriting
5. `DATABASE_URL` bo'sh bo'lsa SQLite ishlatiladi — Render'da **Postgres** ulash tavsiya etiladi (SQLite diskka yozmaydi)

## Admin buyruqlari

| Buyruq | Vazifasi |
|---|---|
| `/admin` | Statistika va buyruqlar ro'yxati |
| `/sync` | Panel API'dan katalogni majburiy qayta yuklash |
| `/autosync` | Avtomatik sinxronlash holati va oxirgi yangilanish vaqti |
| `/diag` | API ulanishi, valyuta va kategoriya diagnostikasi |
| `/fivesim` | 5SIM balansi va sozlamalari |
| `/users` | Top 25 foydalanuvchi |
| `/addbal ID SUMMA` | Balans qo'shish/ayirish |
| `/rassilka` | Barchaga xabar yuborish |

## Narx hisoblash

```
panel rate (1000 ta uchun)
  ├─ 0 bo'lsa    → BEPUL (balans tegilmaydi)
  ├─ USD bo'lsa  → × USD_TO_UZS
  └─ UZS bo'lsa  → o'zgarishsiz
  → / 1000 × miqdor
  → × (1 + MARKUP_PERCENT/100)
  → 100 so'mga yuqoriga yaxlitlash
```

## Avtomatik yangilanish

Panel narxni yoki xizmatlar ro'yxatini o'zgartirsa, **qo'lda hech narsa qilish shart emas**:

- Bot har `SYNC_INTERVAL_MINUTES` daqiqada (standart **5**) panel API'dan katalogni o'zi yangilaydi
- Narx o'zgargan xizmatlar avtomatik yangi narxga o'tadi
- Yangi xizmatlar paydo bo'lsa — katalogga o'zi qo'shiladi
- O'chirilgan xizmatlar — o'zi olib tashlanadi
- Panel javob bermasa, eski kesh **saqlanib qoladi** (buzilmaydi)

**Eskirgan narx himoyasi:** foydalanuvchi narxni ko'rib, tasdiqlashdan oldin panel narxni oshirsa, bot eski narxdan **sotmaydi** — yangi narxni ko'rsatib, qayta tasdiqlash so'raydi.

`PANEL_CURRENCY=AUTO` bo'lsa valyuta qiymatga qarab aniqlanadi.
Qo'shimcha himoya: `USD` deb belgilangan bo'lsa-yu rate ≥ 1000 bo'lsa — so'm deb qabul qilinadi (ikki marta ko'payishining oldini oladi).

## Virtual raqamlar

5SIM narxlari **rubl (RUB)**da keladi:

```
cost_rub × RUB_TO_UZS × (1 + VNUM_MARKUP_PERCENT/100)  →  minimum 1000 so'm
```

Pul xavfsizligi:
- Narx **serverda qayta hisoblanadi** — tanlangan davlat narxi bo'yicha (callback'dagi narxga ishonilmaydi)
- Raqam olinmasa pul yechilmaydi
- SMS kelmasa/bekor bo'lsa pul **aynan bir marta** qaytariladi (atomik, restart'da ham takrorlanmaydi)
- Faqat buyurtma egasi bekor qilishi/yakunlashi mumkin

Bo'lim vaqtincha yopiq: `VNUM_MAINTENANCE=1`. Ochish uchun Render'da bo'sh qoldiring.

## Texnik pauza (butun bot)

Buyurtmalarni vaqtincha to'xtatish uchun — **deploy shart emas**:

```
/maint on      # yangi buyurtmalarni to'xtatish
/maint off     # davom ettirish
/maint         # holatni ko'rish
/maint reset   # env qiymatiga qaytish
```

Yoki Render'da `MAINTENANCE_MODE=0`/`1` qo'yib qayta deploy qiling.
**Standart holat: yoqilgan (`1`)** — birinchi deploy'da buyurtmalar to'siladi.

**Pauza paytida:**

| Bo'lim | Holat |
|---|---|
| Yangi buyurtma (katalog, tekin nakrutka) | 🔴 to'silgan |
| Tasdiqlash (pul yechish) | 🔴 to'silgan — **pul yechilmaydi** |
| Refill | 🔴 to'silgan |
| Balans to'ldirish | 🟢 ishlaydi |
| Profil, Buyurtmalarim, Do'st taklif qilish | 🟢 ishlaydi |
| Mavjud buyurtmalar holati | 🟢 ishlaydi |

`MAINTENANCE_NOTE` bilan mijozga qo'shimcha izoh berish mumkin
(masalan: "Taxminan 2 soatdan so'ng qayta urinib ko'ring").

## Xavfsizlik

| Himoya | Tavsif |
|---|---|
| HTML escape | Ism, havola, xizmat nomi — hammasi escape qilinadi (phishing `<a href>` bloklanadi) |
| Atomik qaytarish | `refund_order_once` / `refund_vnum_once` — pul ikki marta tushmaydi |
| Egalik tekshiruvi | Refill/bekor qilish — faqat o'z buyurtmangiz uchun |
| Manfiy summa bloki | `add_balance`/`deduct_balance` manfiy qiymatni rad etadi |
| Referal limit | `REFERRAL_DAILY_BONUS_LIMIT` — soxta akkauntlar bilan pul ishlash bloklanadi |
| Referal bonusi to'lovdan keyin | `REFERRAL_REQUIRE_TOPUP=1` — bonus faqat taklif qilingan odam **birinchi marta pul to'laganda** beriladi; `/start` bosishning o'zi pul bermaydi |
| Narx qayta tekshirish | Tasdiqlashda `CONFIRM_REFRESH_SECONDS`dan eski kesh yangilanadi |
| Chek cooldown | `TOPUP_COOLDOWN_SECONDS` — adminni chek spamidan himoya |
| Atomik topup | Bir chek ikki marta tasdiqlanmaydi |
| Sirlar | `.env` git'ga tushmaydi; loglarda token/kalit chiqmaydi |

## Loyiha tuzilishi

```
main.py          — barcha handlerlar, katalog, narx
jap_api.py       — SMM panel klienti + kesh
fivesim_api.py   — 5SIM klienti
database.py      — SQLite / Postgres (dual backend)
config.py        — env o'zgaruvchilari
dump_services.py — panel katalogini tekshirish (CLI)
sync_services.py — katalogni keshga yozish (CLI)
```
