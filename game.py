"""Abyss SMP oyun mantığı: altın ekonomisi ve hayvan yakalama. Discord'dan bağımsızdır."""

import random
import time

RARITIES = {
    "yaygin": {"label": "Yaygın", "weight": 60, "catch": 0.90, "emoji": "⚪"},
    "nadir": {"label": "Nadir", "weight": 25, "catch": 0.70, "emoji": "🔵"},
    "efsanevi": {"label": "Efsanevi", "weight": 12, "catch": 0.45, "emoji": "🟣"},
    "mitik": {"label": "Mitik", "weight": 3, "catch": 0.25, "emoji": "🟡"},
}

# Hayvan adı -> (nadirlik, satış değeri)
ANIMALS = {
    "yaygin": [("Kedi", 40), ("Köpek", 45), ("Tavşan", 35), ("Kuş", 30), ("Balık", 25), ("Hamster", 35)],
    "nadir": [("Tilki", 120), ("Baykuş", 110), ("Geyik", 130), ("Panda", 140)],
    "efsanevi": [("Kaplan", 400), ("Kartal", 380), ("Yunus", 350), ("Boz Ayı", 420)],
    "mitik": [("Ejderha", 1500), ("Anka Kuşu", 1400), ("Tek Boynuz", 1300)],
}

ANIMAL_INFO = {
    name: (rarity, value) for rarity, items in ANIMALS.items() for name, value in items
}

DAILY_REWARD = 500
DAILY_COOLDOWN = 24 * 3600
WORK_COOLDOWN = 3600
FISH_COOLDOWN = 30 * 60
MINE_COOLDOWN = 45 * 60
DAILY_STREAK_BONUS = 100
DAILY_STREAK_BONUS_MAX = 600
DAILY_STREAK_EXTRA = 1000
TRAP_COST = 300
SPAWN_TTL = 60  # saniye


def format_wait(seconds):
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} saat {minutes} dakika"
    if minutes:
        return f"{minutes} dakika {secs} saniye"
    return f"{secs} saniye"


def new_player():
    return {
        "altin": 0,
        "hayvanlar": {},
        "tuzak": 0,
        "son_gunluk": 0,
        "son_calis": 0,
        "son_balik": 0,
        "son_maden": 0,
        "gunluk_seri": 0,
    }


def get_player(data, user_id):
    ekonomi = data.setdefault("ekonomi", {})
    uid = str(user_id)
    if uid not in ekonomi:
        ekonomi[uid] = new_player()
    player = ekonomi[uid]
    for key, value in new_player().items():
        player.setdefault(key, value)
    return player


def daily(data, user_id, now=None):
    now = time.time() if now is None else now
    player = get_player(data, user_id)
    wait = DAILY_COOLDOWN - (now - player["son_gunluk"])
    if player["son_gunluk"] and wait > 0:
        raise ValueError(f"Günlük ödülünü zaten aldın. {format_wait(wait)} sonra tekrar gel.")
    last = player["son_gunluk"]
    if last and now - last < 48 * 3600:
        player["gunluk_seri"] += 1
    else:
        player["gunluk_seri"] = 1
    reward = DAILY_REWARD + min((player["gunluk_seri"] - 1) * DAILY_STREAK_BONUS, DAILY_STREAK_BONUS_MAX)
    if player["gunluk_seri"] % 7 == 0:
        reward += DAILY_STREAK_EXTRA
    player["son_gunluk"] = now
    player["altin"] += reward
    return reward


def work(data, user_id, now=None):
    now = time.time() if now is None else now
    player = get_player(data, user_id)
    wait = WORK_COOLDOWN - (now - player["son_calis"])
    if player["son_calis"] and wait > 0:
        raise ValueError(f"Çalışma molası bitmedi. {format_wait(wait)} sonra tekrar dene.")
    reward = random.randint(100, 250)
    player["son_calis"] = now
    player["altin"] += reward
    return reward


def fish(data, user_id, now=None):
    now = time.time() if now is None else now
    player = get_player(data, user_id)
    wait = FISH_COOLDOWN - (now - player["son_balik"])
    if player["son_balik"] and wait > 0:
        raise ValueError(f"Oltan dinleniyor. {format_wait(wait)} sonra tekrar dene.")
    reward = random.randint(60, 160)
    player["son_balik"] = now
    player["altin"] += reward
    return reward


def mine(data, user_id, now=None):
    now = time.time() if now is None else now
    player = get_player(data, user_id)
    wait = MINE_COOLDOWN - (now - player["son_maden"])
    if player["son_maden"] and wait > 0:
        raise ValueError(f"Kazma dinleniyor. {format_wait(wait)} sonra tekrar dene.")
    reward = random.randint(90, 220)
    player["son_maden"] = now
    player["altin"] += reward
    return reward


def give(data, from_id, to_id, amount):
    if amount <= 0:
        raise ValueError("Miktar 0'dan büyük olmalı.")
    if str(from_id) == str(to_id):
        raise ValueError("Kendine altın veremezsin.")
    sender = get_player(data, from_id)
    if sender["altin"] < amount:
        raise ValueError(f"Yetersiz altın. Cüzdanında {sender['altin']} altın var.")
    receiver = get_player(data, to_id)
    sender["altin"] -= amount
    receiver["altin"] += amount


def bet(data, user_id, amount, guess=None):
    if amount <= 0:
        raise ValueError("Miktar 0'dan büyük olmalı.")
    player = get_player(data, user_id)
    if player["altin"] < amount:
        raise ValueError(f"Yetersiz altın. Cüzdanında {player['altin']} altın var.")
    wanted = None
    if guess is not None:
        guesses = {"yazi": "Yazı", "yazı": "Yazı", "tura": "Tura"}
        wanted = guesses.get(guess.strip().casefold())
        if not wanted:
            raise ValueError("Tahmin `yazi` veya `tura` olmalı.")
    result = random.choice(["Yazı", "Tura"])
    won = wanted is None or result == wanted
    if won:
        player["altin"] += amount
    else:
        player["altin"] -= amount
    return won, result


def buy_trap(data, user_id):
    player = get_player(data, user_id)
    if player["altin"] < TRAP_COST:
        raise ValueError(f"Yetersiz altın. Tuzak {TRAP_COST} altın, cüzdanında {player['altin']} altın var.")
    player["altin"] -= TRAP_COST
    player["tuzak"] += 1
    return player["tuzak"]


def roll_spawn():
    rarity = random.choices(list(RARITIES), weights=[RARITIES[r]["weight"] for r in RARITIES], k=1)[0]
    name, value = random.choice(ANIMALS[rarity])
    return name, rarity, value


def catch_attempt(data, user_id, animal_name):
    info = ANIMAL_INFO.get(animal_name)
    if not info:
        raise ValueError("Bilinmeyen hayvan.")
    rarity = info[0]
    player = get_player(data, user_id)
    used_trap = False
    if random.random() <= RARITIES[rarity]["catch"]:
        success = True
    elif player["tuzak"] > 0:
        player["tuzak"] -= 1
        used_trap = True
        success = True
    else:
        success = False
    if success:
        player["hayvanlar"][animal_name] = player["hayvanlar"].get(animal_name, 0) + 1
    return success, used_trap


def sell(data, user_id, animal_name):
    player = get_player(data, user_id)
    match = None
    for name in player["hayvanlar"]:
        if name.casefold() == animal_name.strip().casefold():
            match = name
            break
    if not match or player["hayvanlar"].get(match, 0) <= 0:
        raise ValueError(f"Koleksiyonunda `{animal_name}` yok.")
    value = ANIMAL_INFO[match][1]
    player["hayvanlar"][match] -= 1
    if player["hayvanlar"][match] == 0:
        del player["hayvanlar"][match]
    player["altin"] += value
    return match, value


def collection_value(player):
    return sum(ANIMAL_INFO[name][1] * count for name, count in player["hayvanlar"].items())


def collection_count(player):
    return sum(player["hayvanlar"].values())


def badges(player):
    sonuc = []
    count = collection_count(player)
    value = collection_value(player)
    if count >= 1:
        sonuc.append("İlk Av")
    if count >= 10:
        sonuc.append("Avcı")
    if count >= 25:
        sonuc.append("Koleksiyoncu")
    if value >= 5000:
        sonuc.append("Efsane Avcısı")
    if any(ANIMAL_INFO[name][0] == "mitik" for name in player["hayvanlar"]):
        sonuc.append("Mitik Avcı")
    if player["altin"] >= 10000:
        sonuc.append("Zengin")
    if player.get("gunluk_seri", 0) >= 7:
        sonuc.append("Seri Oyuncu")
    return sonuc


def leaderboard(data, limit=10):
    ekonomi = data.get("ekonomi", {})
    rows = [(uid, p.get("altin", 0)) for uid, p in ekonomi.items()]
    rows.sort(key=lambda row: -row[1])
    return rows[:limit]
