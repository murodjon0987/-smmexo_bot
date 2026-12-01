# Saralangan SMM xizmatlar katalogi (JAP original narxlarida, max 100 000 gacha)
# Keyinchalik ustiga foiz qo'shish uchun config.MARKUP_PERCENT ishlatiladi.

CURATED_SERVICES = {
    ("Telegram", "obuna", "refill"): [
        {"service": 7330, "name": "Telegram Obunachi [3 kun kafolat]", "rate": 0.0744, "min": 500, "max": 100000},
        {"service": 7102, "name": "Telegram Obunachi [7 kun kafolat]", "rate": 0.118, "min": 20, "max": 100000},
        {"service": 8091, "name": "Telegram Obunachi [14 kun avto-kafolat]", "rate": 0.1844, "min": 10, "max": 100000},
        {"service": 8525, "name": "Telegram HQ Obunachi [30 kun kafolat]", "rate": 0.2257, "min": 100, "max": 100000},
        {"service": 6685, "name": "Telegram Ochiq Kanal [Umrbod kafolat]", "rate": 0.25, "min": 100, "max": 100000},
        {"service": 8523, "name": "Telegram Obunachi [30 kun kafolat]", "rate": 0.2704, "min": 10, "max": 50000},
        {"service": 10433, "name": "Telegram Kanal/Guruh [90 kun kafolat]", "rate": 0.285, "min": 100, "max": 100000},
        {"service": 817, "name": "Telegram HQ Obunachi [365 kun kafolat]", "rate": 0.50, "min": 10, "max": 100000},
        {"service": 7762, "name": "Telegram Rossiya HQ [30 kun kafolat]", "rate": 0.76, "min": 10, "max": 100000},
        {"service": 10114, "name": "Telegram Premium Obunachi [7 kun kafolat]", "rate": 1.625, "min": 10, "max": 100000},
    ],
    ("Telegram", "obuna", "cheap"): [
        {"service": 7326, "name": "Telegram Obunachi [Tezkor, Kafolatsiz]", "rate": 0.1625, "min": 500, "max": 80000},
        {"service": 7333, "name": "Telegram Obunachi [Kam tushish]", "rate": 0.20, "min": 500, "max": 100000},
        {"service": 7335, "name": "Telegram Obunachi [Kafolatsiz]", "rate": 0.3125, "min": 500, "max": 100000},
        {"service": 7339, "name": "Telegram Obunachi [Tez, Kafolatsiz]", "rate": 0.50, "min": 10, "max": 100000},
    ],
    ("Telegram", "korish", "refill"): [
        {"service": 7395, "name": "Telegram Ko'rish [1 post, Tushmaydi]", "rate": 0.0013, "min": 10, "max": 100000},
        {"service": 7381, "name": "Telegram Ko'rish [1 post, Tez, Tushmaydi]", "rate": 0.0063, "min": 50, "max": 100000},
        {"service": 7383, "name": "Telegram Ko'rish [Tezkor, Tushmaydi]", "rate": 0.0088, "min": 50, "max": 100000},
        {"service": 7384, "name": "Telegram Ko'rish [Oxirgi 5 post, Tushmaydi]", "rate": 0.05, "min": 10, "max": 100000},
        {"service": 7385, "name": "Telegram Ko'rish [Oxirgi 10 post, Tushmaydi]", "rate": 0.0875, "min": 10, "max": 100000},
        {"service": 7386, "name": "Telegram Ko'rish [Oxirgi 20 post, Tushmaydi]", "rate": 0.1625, "min": 10, "max": 100000},
        {"service": 7392, "name": "Telegram Ko'rish [Oxirgi 50 post, Super Tez]", "rate": 0.25, "min": 10, "max": 100000},
    ],
    ("Telegram", "korish", "cheap"): [
        {"service": 10032, "name": "Telegram Ko'rish [Oxirgi post, Arzon]", "rate": 0.0032, "min": 10, "max": 100000},
        {"service": 8811, "name": "Telegram Ko'rish [Istalgan post, Arzon]", "rate": 0.0069, "min": 20, "max": 100000},
        {"service": 6584, "name": "Telegram Ko'rish [Post, Arzon]", "rate": 0.013, "min": 100, "max": 100000},
        {"service": 10033, "name": "Telegram Ko'rish [Oxirgi 5 post, Arzon]", "rate": 0.0157, "min": 10, "max": 100000},
        {"service": 10034, "name": "Telegram Ko'rish [Oxirgi 10 post, Arzon]", "rate": 0.0307, "min": 10, "max": 100000},
        {"service": 10036, "name": "Telegram Ko'rish [Oxirgi 20 post, Arzon]", "rate": 0.0613, "min": 10, "max": 100000},
    ],
    ("Telegram", "layk", "refill"): [
        {"service": 8485, "name": "Telegram Ijobiy Reaksiyalar + Ko'rish", "rate": 0.0425, "min": 1, "max": 40000},
        {"service": 7951, "name": "Telegram Aralash Reaksiyalar [30 kun]", "rate": 0.0619, "min": 10, "max": 100000},
        {"service": 8613, "name": "Telegram Salbiy Reaksiyalar + Ko'rish", "rate": 0.0619, "min": 10, "max": 100000},
        {"service": 7954, "name": "Telegram Reaksiya 👍 [30 kun]", "rate": 0.0732, "min": 10, "max": 100000},
        {"service": 7956, "name": "Telegram Reaksiya ❤️ [30 kun]", "rate": 0.0732, "min": 10, "max": 100000},
        {"service": 7955, "name": "Telegram Reaksiya 🔥 [30 kun]", "rate": 0.0732, "min": 10, "max": 100000},
    ],
    ("Telegram", "layk", "cheap"): [
        {"service": 7258, "name": "Telegram Reaksiya 👍 + Ko'rish [Arzon]", "rate": 0.0418, "min": 1, "max": 50000},
        {"service": 7256, "name": "Telegram Ijobiy Reaksiyalar + Ko'rish", "rate": 0.0425, "min": 1, "max": 100000},
        {"service": 7264, "name": "Telegram Reaksiya ❤️ + Ko'rish [Arzon]", "rate": 0.0429, "min": 2, "max": 40000},
        {"service": 7263, "name": "Telegram Reaksiya 🔥 + Ko'rish [Arzon]", "rate": 0.05, "min": 10, "max": 40000},
        {"service": 7257, "name": "Telegram Salbiy Reaksiyalar + Ko'rish", "rate": 0.0825, "min": 10, "max": 100000},
    ],
    ("Instagram", "obuna", "refill"): [
        {"service": 10321, "name": "Instagram Obunachi [30 kun kafolat]", "rate": 1.1125, "min": 10, "max": 100000},
        {"service": 2162, "name": "Instagram Obunachi [30 kun, Tez]", "rate": 1.4625, "min": 10, "max": 100000},
        {"service": 9431, "name": "Instagram Obunachi [60 kun kafolat]", "rate": 1.65, "min": 10, "max": 100000},
        {"service": 6591, "name": "Instagram Obunachi [30 kun, 50K/kun]", "rate": 1.9375, "min": 10, "max": 100000},
        {"service": 1766, "name": "Instagram HQ Obunachi [30 kun kafolat]", "rate": 2.00, "min": 10, "max": 100000},
        {"service": 10456, "name": "Instagram Obunachi [30 kun avto]", "rate": 2.025, "min": 10, "max": 100000},
        {"service": 2946, "name": "Instagram Jonli Obunachi [30 kun]", "rate": 2.875, "min": 10, "max": 100000},
        {"service": 10363, "name": "Instagram Obunachi [30 kun, Barqaror]", "rate": 3.75, "min": 10, "max": 100000},
    ],
    ("Instagram", "obuna", "cheap"): [
        {"service": 6330, "name": "Instagram Obunachi [Eng arzon, 150K/kun]", "rate": 0.375, "min": 1, "max": 100000},
        {"service": 10181, "name": "Instagram Obunachi [Arzon, 50K/kun]", "rate": 0.4375, "min": 100, "max": 50000},
        {"service": 720, "name": "Instagram Obunachi [Tezkor, 100K/kun]", "rate": 0.5625, "min": 10, "max": 100000},
        {"service": 10324, "name": "Instagram Obunachi [Kafolatsiz]", "rate": 0.625, "min": 10, "max": 100000},
        {"service": 10350, "name": "Instagram Obunachi [100K/kun]", "rate": 0.66, "min": 10, "max": 100000},
        {"service": 9139, "name": "Instagram Obunachi [HQ, 15+ post]", "rate": 0.7425, "min": 10, "max": 100000},
        {"service": 10354, "name": "Instagram Obunachi [Arzon, Tez]", "rate": 1.05, "min": 10, "max": 50000},
        {"service": 1757, "name": "Instagram Obunachi [Kafolatsiz]", "rate": 1.25, "min": 10, "max": 100000},
    ],
}


def find_curated_service(service_id: int) -> dict | None:
    for items in CURATED_SERVICES.values():
        for s in items:
            if s["service"] == service_id:
                return s
    return None
