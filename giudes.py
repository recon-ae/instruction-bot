# Qo'llanma matnlarini shu yerda tahrirlang (HTML: <b>, <code> ishlaydi).

UZCARD_STEPS = [
    "1️⃣ Terminalni o‘chirib, 10 soniyadan keyin qayta yoqing.\n"
    "Wi-Fi router yoqilganini va internet borligini tekshiring.",

    "2️⃣ <b>Wi-Fi ni almashtirish:</b>\n\n"
    "1. Uzcard terminalida <code>1937</code> ni tering.\n"
    "2. Parol so‘raladi, <code>55555</code> ni kiriting.\n"
    "3. Holat panelini (tepadan) pastga tushiring.\n"
    "4. <b>Wi-Fi</b> belgisini bosib turing.\n"
    "5. Wi-Fi ro‘yxatiga kirib, kerakli tarmoqni tanlang va ulanib, almashtiring.",
]

GENERIC_STEPS = [
    "🌐 <b>Tarmoq / Wi-Fi tekshiruvi</b>\n\n"
    "1. Terminal va Wi-Fi routerni o‘chirib-yoqing.\n"
    "2. Terminalda Wi-Fi tarmog‘i to‘g‘ri tanlanganini va parol xatosiz "
    "kiritilganini tekshiring.\n"
    "3. Signal kuchini tekshiring — terminalni routerga yaqinroq olib keling.\n"
    "4. Telefoningizda shu Wi-Fi orqali internet ishlayotganini tekshiring.",
]


def get_steps(kind: str) -> list[str]:
    return UZCARD_STEPS if kind == "uzcard" else GENERIC_STEPS
