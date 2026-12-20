"""Abbys FC futbol motoru: takımlar, oyuncular, antrenman, penaltı ve canlı maç.

Discord'dan bağımsızdır; test edilebilir saf fonksiyonlardan oluşur.
"""

import random
import re
import time
import unicodedata

POSITIONS = {"KL": "Kaleci", "DEF": "Defans", "ORT": "Orta Saha", "FOR": "Forvet"}
ATTR_KEYS = ["hiz", "sut", "pas", "dribling", "defans", "fizik", "kaleci"]
ATTR_LABELS = {
    "hiz": "Hız",
    "sut": "Şut",
    "pas": "Pas",
    "dribling": "Dribling",
    "defans": "Defans",
    "fizik": "Fizik",
    "kaleci": "Kaleci",
}
WEIGHTS = {
    "KL": {"kaleci": 0.70, "fizik": 0.10, "pas": 0.10, "hiz": 0.10},
    "DEF": {"defans": 0.40, "fizik": 0.25, "hiz": 0.15, "pas": 0.10, "dribling": 0.10},
    "ORT": {"pas": 0.35, "dribling": 0.25, "sut": 0.15, "defans": 0.10, "fizik": 0.10, "hiz": 0.05},
    "FOR": {"sut": 0.35, "dribling": 0.25, "hiz": 0.20, "fizik": 0.10, "pas": 0.10},
}
FORMATIONS = {
    "4-4-2": {"DEF": 4, "ORT": 4, "FOR": 2},
    "4-3-3": {"DEF": 4, "ORT": 3, "FOR": 3},
    "3-5-2": {"DEF": 3, "ORT": 5, "FOR": 2},
    "5-3-2": {"DEF": 5, "ORT": 3, "FOR": 2},
    "4-2-3-1": {"DEF": 4, "ORT": 5, "FOR": 1},
}
TACTICS = {
    "hucum": ("Hücum", 1.18, 0.86),
    "dengeli": ("Dengeli", 1.00, 1.00),
    "savunma": ("Savunma", 0.84, 1.18),
}

START_BUDGET = 15_000_000
TRAIN_COOLDOWN = 20 * 60
PENALTY_COOLDOWN = 5 * 60
MAX_SQUAD = 18
MAX_TEAMS = 20
TICK_SECONDS = 10  # 1 maç dakikası = 10 saniye (canlı maç)
MATCH_REWARD = {"win": 900_000, "draw": 350_000, "loss": 150_000}

NPC_NAMES = [
    "Emre Kaya", "Mert Aydın", "Kerem Yılmaz", "Burak Demir", "Onur Çelik", "Serkan Arslan",
    "Volkan Şahin", "Hakan Koç", "Ozan Yıldız", "Cem Öztürk", "Deniz Aksoy", "Barış Erdem",
    "Tolga Polat", "Umut Karaca", "Efe Tunç", "Arda Bulut", "Kaan Soylu", "Yiğit Ateş",
    "Sinan Kurt", "Murat Güneş", "Caner Toprak", "Okan Yalçın", "Levent Bozkurt", "Selim Acar",
    "Tuna Özkan", "Berk Sarı", "Ege Duman", "Alper Kılıç", "Furkan Taş", "Doruk Aydemir",
]

SLUG_TRANS = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


# ---------------------------------------------------------------- Yardımcılar


def format_wait(seconds):
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} saat {minutes} dakika"
    if minutes:
        return f"{minutes} dakika {secs} saniye"
    return f"{secs} saniye"


def money(value):
    value = float(value)
    sign = "-" if value < 0 else ""
    v = abs(value)
    if v >= 1_000_000:
        text = f"{v / 1_000_000:.2f}M"
    elif v >= 1_000:
        text = f"{v / 1_000:.0f}K"
    else:
        text = f"{v:.0f}"
    return f"{sign}€{text.replace('.', ',')}"


def slugify(name):
    text = unicodedata.normalize("NFKD", name.translate(SLUG_TRANS))
    text = text.encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text[:24] or "takim"


def clamp(value, low, high):
    return max(low, min(high, value))


# ---------------------------------------------------------------- Takım / oyuncu


def teams(data, guild_id):
    return data.setdefault("takimlar", {}).setdefault(str(guild_id), {})


def find_team(data, guild_id, name):
    all_teams = teams(data, guild_id)
    name = str(name).strip()
    if not name:
        return None
    slug = slugify(name)
    if slug in all_teams:
        return all_teams[slug]
    folded = name.casefold()
    for team in all_teams.values():
        if team["ad"].casefold() == folded:
            return team
    return None


def find_player_team(data, guild_id, user_id):
    uid = str(user_id)
    for team in teams(data, guild_id).values():
        if uid in team["oyuncular"]:
            return team
    return None


def overall(player):
    attrs = player["degerler"]
    return int(round(sum(attrs[k] * w for k, w in WEIGHTS[player["pozisyon"]].items())))


def refresh_value(player):
    ov = overall(player)
    base = 100_000 * (ov / 50) ** 5
    value = max(50_000, int(round(base / 1000)) * 1000)
    player["deger"] = value
    player["maas"] = max(5_000, int(value * 0.05 / 1000) * 1000)
    return value


def _make_attrs(pozisyon, base, spread, rng):
    weights = WEIGHTS[pozisyon]
    attrs = {}
    for key in ATTR_KEYS:
        w = weights.get(key, 0)
        if w > 0:
            v = base + rng.randint(-2, spread) + int(w * 12) - 5
        else:
            v = base - rng.randint(8, 24)
        attrs[key] = clamp(v, 22, 85)
    return attrs


def create_player(user_id, name, pozisyon):
    rng = random.Random(f"player-{user_id}-{pozisyon}")
    base = rng.randint(52, 58)
    attrs = _make_attrs(pozisyon, base, 8, rng)
    player = {
        "id": str(user_id),
        "ad": name[:32],
        "pozisyon": pozisyon,
        "takim": None,
        "lonca": None,
        "degerler": attrs,
        "istatistik": {
            "mac": 0,
            "gol": 0,
            "asist": 0,
            "kurtaris": 0,
            "temiz_kale": 0,
            "penalti": 0,
            "penalti_gol": 0,
            "sari": 0,
            "kirmizi": 0,
        },
        "son_antreman": 0,
        "son_penalti": 0,
        "antreman_sayisi": 0,
    }
    refresh_value(player)
    return player


def new_team(guild_id, name, slug, owner_id, role_id, channel_id):
    return {
        "slug": slug,
        "ad": name,
        "lonca": str(guild_id),
        "sahip": owner_id,
        "rol": role_id,
        "kanal": channel_id,
        "butce": START_BUDGET,
        "taktik": {"dizilis": "4-4-2", "stil": "dengeli"},
        "oyuncular": [],
        "kurulus": int(time.time()),
    }


def team_value(data, team):
    total = 0
    for uid in team["oyuncular"]:
        p = data["futbolcular"].get(uid)
        if p:
            total += p["deger"]
    return total


def team_salary(data, team):
    total = 0
    for uid in team["oyuncular"]:
        p = data["futbolcular"].get(uid)
        if p:
            total += p["maas"]
    return total


def free_agents(data):
    rows = [p for p in data["futbolcular"].values() if not p.get("takim")]
    rows.sort(key=lambda p: -p["deger"])
    return rows


# ---------------------------------------------------------------- NPC ve kadro


def npc_entry(team_slug, pozisyon, index, ov_range=(56, 68)):
    rng = random.Random(f"npc-{team_slug}-{pozisyon}-{index}")
    ov = rng.randint(*ov_range)
    attrs = _make_attrs(pozisyon, ov - 3, 6, rng)
    dummy = {"pozisyon": pozisyon, "degerler": attrs}
    real_ov = overall(dummy)
    name = NPC_NAMES[rng.randrange(len(NPC_NAMES))]
    return {
        "id": None,
        "ad": f"{name}",
        "pozisyon": pozisyon,
        "ov": real_ov,
        "degerler": attrs,
        "npc": True,
    }


def lineup(data, team):
    form = FORMATIONS.get(team["taktik"]["dizilis"], FORMATIONS["4-4-2"])
    slots = {"KL": 1, "DEF": form["DEF"], "ORT": form["ORT"], "FOR": form["FOR"]}
    real = []
    for uid in team["oyuncular"]:
        p = data["futbolcular"].get(uid)
        if p:
            real.append(p)
    result = []
    for pos in ("KL", "DEF", "ORT", "FOR"):
        pool = sorted([p for p in real if p["pozisyon"] == pos], key=lambda p: -overall(p))
        for i in range(slots[pos]):
            if i < len(pool):
                p = pool[i]
                result.append(
                    {
                        "id": p["id"],
                        "ad": p["ad"],
                        "pozisyon": pos,
                        "ov": overall(p),
                        "degerler": p["degerler"],
                        "npc": False,
                    }
                )
            else:
                result.append(npc_entry(team["slug"], pos, i, (54, 66)))
    return result


def strength(line, taktik):
    def avg(pos):
        vals = [p["ov"] for p in line if p["pozisyon"] == pos]
        return sum(vals) / len(vals) if vals else 50.0

    gk, df, md, fw = avg("KL"), avg("DEF"), avg("ORT"), avg("FOR")
    attack = fw * 0.50 + md * 0.35 + df * 0.15
    mid = md * 0.55 + df * 0.20 + fw * 0.25
    defense = gk * 0.35 + df * 0.45 + md * 0.20
    _, amul, dmul = TACTICS.get(taktik.get("stil", "dengeli"), TACTICS["dengeli"])
    return attack * amul, mid, defense * dmul


# ---------------------------------------------------------------- Antrenman / penaltı


def train(player, attr, now=None):
    """Antrenman yapar. (kazanilan, yeni_deger, yeni_genel) döndürür."""
    now = time.time() if now is None else now
    if attr not in ATTR_KEYS:
        raise ValueError("Bilinmeyen özellik.")
    wait = TRAIN_COOLDOWN - (now - player.get("son_antreman", 0))
    if player.get("son_antreman") and wait > 0:
        raise ValueError(f"Antrenman molası bitmedi. {format_wait(wait)} sonra tekrar gel.")
    cur = player["degerler"][attr]
    if cur >= 99:
        raise ValueError(f"{ATTR_LABELS[attr]} zaten 99, daha fazla kasılamaz.")
    chance = clamp(0.10 + (75 - cur) * 0.006, 0.06, 0.45)
    player["son_antreman"] = now
    player["antreman_sayisi"] = player.get("antreman_sayisi", 0) + 1
    gained = 0
    if random.random() < chance:
        gain = 2 if cur < 45 and random.random() < 0.30 else 1
        new_value = min(99, cur + gain)
        gained = new_value - cur
        player["degerler"][attr] = new_value
        refresh_value(player)
    return gained, player["degerler"][attr], overall(player)


def penalty(player, yon, now=None):
    """Penaltı atışı. Sonuç sözlüğü döndürür."""
    now = time.time() if now is None else now
    wait = PENALTY_COOLDOWN - (now - player.get("son_penalti", 0))
    if player.get("son_penalti") and wait > 0:
        raise ValueError(f"Penaltı molası bitmedi. {format_wait(wait)} sonra tekrar gel.")
    sut = player["degerler"]["sut"]
    keeper_skill = random.randint(54, 80)
    keeper_yon = random.choice(["sol", "sag", "sag", "sol", "orta"])
    prob = 0.80 + (sut - 65) * 0.0035 - (keeper_skill - 65) * 0.004
    if keeper_yon == yon:
        prob -= 0.32 if yon != "orta" else 0.25
    prob = clamp(prob, 0.08, 0.93)
    scored = random.random() < prob
    player["son_penalti"] = now
    st = player["istatistik"]
    st["penalti"] = st.get("penalti", 0) + 1
    gained = 0
    if scored:
        st["penalti_gol"] = st.get("penalti_gol", 0) + 1
        if random.random() < 0.12 and sut < 99:
            player["degerler"]["sut"] = sut + 1
            gained = 1
            refresh_value(player)
    return {
        "gol": scored,
        "yon": yon,
        "kaleci_yon": keeper_yon,
        "kaleci": keeper_skill,
        "olasilik": prob,
        "kazanilan": gained,
        "genel": overall(player),
    }


# ---------------------------------------------------------------- Maç simülasyonu


def _pick(scorers, rng):
    total = sum(w for _, w in scorers)
    roll = rng.random() * total
    acc = 0.0
    for item, weight in scorers:
        acc += weight
        if roll <= acc:
            return item
    return scorers[-1][0]


def simulate(data, home, away, seed=None):
    """90 dakikalık maçı baştan sona simüle eder; dakika dakika olay listesi döndürür."""
    rng = random.Random(seed if seed is not None else random.random())
    lh = lineup(data, home)
    la = lineup(data, away)
    ah, mh, dh = strength(lh, home["taktik"])
    aa, ma, da = strength(la, away["taktik"])

    poss_h = clamp(mh / (mh + ma), 0.32, 0.68) * 100
    stats = {
        "shots": [0, 0],
        "on": [0, 0],
        "saves": [0, 0],
        "corners": [0, 0],
        "fouls": [0, 0],
        "yellow": [0, 0],
        "red": [0, 0],
    }
    score = [0, 0]
    timeline = []
    goals = []

    for minute in range(1, 91):
        evs = []
        for idx, (line, opp_line, att, opp_def) in enumerate(
            ((lh, la, ah, da), (la, lh, aa, dh))
        ):
            ratio = clamp(att / opp_def, 0.62, 1.55)
            if minute > 75:
                ratio *= 1.06
            shot_prob = 0.150 * (ratio ** 1.6)
            if rng.random() < shot_prob:
                attackers = [
                    (p, {"FOR": 5.0, "ORT": 2.4, "DEF": 0.6, "KL": 0.02}[p["pozisyon"]]) for p in line
                ]
                shooter = _pick(attackers, rng)
                stats["shots"][idx] += 1
                on_target = rng.random() < (0.44 + (shooter["degerler"]["sut"] - 60) * 0.004)
                if not on_target:
                    evs.append({"tip": "isabetsiz", "taraf": idx, "oyuncu": shooter["ad"], "dk": minute})
                else:
                    stats["on"][idx] += 1
                    keeper = next(p for p in opp_line if p["pozisyon"] == "KL")
                    goal_prob = (
                        0.285 * (ratio ** 1.2)
                        + (shooter["degerler"]["sut"] - 60) * 0.0035
                        - (keeper["degerler"]["kaleci"] - 62) * 0.005
                    )
                    goal_prob = clamp(goal_prob, 0.07, 0.55)
                    if rng.random() < goal_prob:
                        score[idx] += 1
                        assister = None
                        if rng.random() < 0.72:
                            mates = [p for p in line if p is not shooter and p["pozisyon"] != "KL"]
                            if mates:
                                weights = [(p, {"ORT": 4.0, "FOR": 2.2, "DEF": 1.0, "KL": 0.0}[p["pozisyon"]]) for p in mates]
                                assister = _pick(weights, rng)
                        goals.append({"taraf": idx, "oyuncu": shooter, "asist": assister, "dk": minute})
                        evs.append(
                            {
                                "tip": "gol",
                                "taraf": idx,
                                "oyuncu": shooter["ad"],
                                "asist": assister["ad"] if assister else None,
                                "dk": minute,
                            }
                        )
                    else:
                        stats["saves"][idx ^ 1] += 1
                        evs.append(
                            {
                                "tip": "kurtaris",
                                "taraf": idx,
                                "oyuncu": shooter["ad"],
                                "kaleci": keeper["ad"],
                                "dk": minute,
                            }
                        )
            if rng.random() < 0.10:
                stats["corners"][idx] += 1
            if rng.random() < 0.07:
                stats["fouls"][idx] += 1
                if rng.random() < 0.16:
                    outfield = [p for p in line if p["pozisyon"] != "KL"] or line
                    who = rng.choice(outfield)
                    stats["yellow"][idx] += 1
                    evs.append({"tip": "sari", "taraf": idx, "oyuncu": who["ad"], "dk": minute})
            if rng.random() < 0.0008:
                who = rng.choice(line)
                stats["red"][idx] += 1
                evs.append({"tip": "kirmizi", "taraf": idx, "oyuncu": who["ad"], "dk": minute})
        if rng.random() < 0.5:
            poss_h += rng.choice([-1, 1])
        poss_h = clamp(poss_h, 30, 70)
        timeline.append(
            {"dk": minute, "events": evs, "score": [score[0], score[1]], "poss": [round(poss_h), round(100 - poss_h)]}
        )

    return {
        "timeline": timeline,
        "lineups": {"a": lh, "b": la},
        "goals": goals,
        "stats": stats,
        "score": [score[0], score[1]],
        "home": home["slug"],
        "away": away["slug"],
        "home_ad": home["ad"],
        "away_ad": away["ad"],
    }


def _grow(player, attr):
    if player["degerler"][attr] >= 99:
        return 0
    player["degerler"][attr] += 1
    return 1


def apply_match(data, guild_id, result, home, away):
    """Maç sonucunu oyuncu istatistiklerine, bütçeye ve puan tablosuna işler."""
    gid = str(guild_id)
    stats = result["stats"]
    goals_for = {}
    assists_for = {}
    for g in result["goals"]:
        scorer_id = g["oyuncu"]["id"]
        if scorer_id:
            goals_for[scorer_id] = goals_for.get(scorer_id, 0) + 1
        if g["asist"] and g["asist"]["id"]:
            assists_for[g["asist"]["id"]] = assists_for.get(g["asist"]["id"], 0) + 1

    growth = []
    for side_key, idx in (("a", 0), ("b", 1)):
        for entry in result["lineups"][side_key]:
            uid = entry["id"]
            if not uid:
                continue
            player = data["futbolcular"].get(uid)
            if not player:
                continue
            st = player["istatistik"]
            st["mac"] = st.get("mac", 0) + 1
            g = goals_for.get(uid, 0)
            a = assists_for.get(uid, 0)
            st["gol"] = st.get("gol", 0) + g
            st["asist"] = st.get("asist", 0) + a
            if entry["pozisyon"] == "KL":
                st["kurtaris"] = st.get("kurtaris", 0) + stats["saves"][idx]
                conceded = result["score"][idx ^ 1]
                if conceded == 0:
                    st["temiz_kale"] = st.get("temiz_kale", 0) + 1
            chance = 0.20 + 0.08 * g + 0.05 * a
            if random.random() < chance:
                pools = {
                    "KL": [("kaleci", 6), ("fizik", 2), ("pas", 1), ("hiz", 1)],
                    "DEF": [("defans", 5), ("fizik", 3), ("hiz", 2), ("pas", 1), ("dribling", 1)],
                    "ORT": [("pas", 4), ("dribling", 3), ("sut", 2), ("defans", 1), ("fizik", 2), ("hiz", 1)],
                    "FOR": [("sut", 5), ("dribling", 3), ("hiz", 3), ("fizik", 1), ("pas", 1)],
                }[player["pozisyon"]]
                attr = random.choices([k for k, _ in pools], weights=[w for _, w in pools], k=1)[0]
                if _grow(player, attr):
                    growth.append((player["ad"], ATTR_LABELS[attr]))
            refresh_value(player)

    # Bütçe ve puan tablosu
    sh, sa = result["score"]
    rows = standings(data, guild_id)
    for side_key, team, gf, ga in (("a", home, sh, sa), ("b", away, sa, sh)):
        if gf > ga:
            outcome = "win"
        elif gf < ga:
            outcome = "loss"
        else:
            outcome = "draw"
        salary = team_salary(data, team)
        team["butce"] = team.get("butce", 0) + MATCH_REWARD[outcome] - salary
        row = rows.setdefault(team["slug"], new_row())
        row["p"] += 1
        row["a"] += gf
        row["y"] += ga
        if outcome == "win":
            row["g"] += 1
        elif outcome == "draw":
            row["b"] += 1
        else:
            row["m"] += 1

    match_summary = {
        "tarih": int(time.time()),
        "ev": home["slug"],
        "deplasman": away["slug"],
        "ev_ad": home["ad"],
        "dep_ad": away["ad"],
        "skor": [sh, sa],
        "goller": [
            {
                "dk": g["dk"],
                "takim": home["ad"] if g["taraf"] == 0 else away["ad"],
                "oyuncu": g["oyuncu"]["ad"],
                "asist": g["asist"]["ad"] if g["asist"] else None,
            }
            for g in result["goals"]
        ],
        "istatistik": stats,
    }
    matches = data.setdefault("maclar", {}).setdefault(gid, [])
    matches.append(match_summary)
    del matches[:-50]
    return {"growth": growth, "summary": match_summary}


# ---------------------------------------------------------------- Puan tablosu / ödüller


def new_row():
    return {"p": 0, "g": 0, "b": 0, "m": 0, "a": 0, "y": 0}


def standings(data, guild_id):
    return data.setdefault("lig", {}).setdefault(str(guild_id), {})


def standings_sorted(data, guild_id):
    rows = standings(data, guild_id)
    all_teams = teams(data, guild_id)
    items = []
    for slug, row in rows.items():
        if slug not in all_teams and row["p"] == 0:
            continue
        points = row["g"] * 3 + row["b"]
        avg = row["a"] - row["y"]
        items.append((slug, row, points, avg))
    items.sort(key=lambda item: (-item[2], -item[3], -item[1]["a"]))
    return items


def _player_rows(data):
    rows = []
    for uid, p in data["futbolcular"].items():
        team = None
        for t in data.get("takimlar", {}).values():
            for guild_teams in t.values():
                if uid in guild_teams.get("oyuncular", []):
                    team = guild_teams["ad"]
                    break
            if team:
                break
        rows.append((p, team or "Serbest"))
    return rows


def top_scorers(data, limit=10):
    rows = [r for r in _player_rows(data) if r[0]["istatistik"].get("gol", 0) > 0]
    rows.sort(key=lambda r: (-r[0]["istatistik"]["gol"], -r[0]["istatistik"].get("asist", 0), -overall(r[0])))
    return rows[:limit]


def top_assists(data, limit=10):
    rows = [r for r in _player_rows(data) if r[0]["istatistik"].get("asist", 0) > 0]
    rows.sort(key=lambda r: (-r[0]["istatistik"]["asist"], -r[0]["istatistik"].get("gol", 0), -overall(r[0])))
    return rows[:limit]


def golden_glove(data, limit=10):
    rows = [
        r
        for r in _player_rows(data)
        if r[0]["pozisyon"] == "KL"
        and (r[0]["istatistik"].get("temiz_kale", 0) > 0 or r[0]["istatistik"].get("kurtaris", 0) > 0)
    ]
    rows.sort(key=lambda r: (-r[0]["istatistik"].get("temiz_kale", 0), -r[0]["istatistik"].get("kurtaris", 0)))
    return rows[:limit]


def ballon_score(player):
    st = player["istatistik"]
    return (
        st.get("gol", 0) * 5
        + st.get("asist", 0) * 3
        + st.get("temiz_kale", 0) * 4
        + st.get("kurtaris", 0) * 0.08
        + st.get("mac", 0) * 0.25
        + max(0, overall(player) - 60) * 0.1
    )


def ballon_dor(data, limit=10):
    rows = [(p, team) for p, team in _player_rows(data) if p["istatistik"].get("mac", 0) > 0]
    rows.sort(key=lambda r: -ballon_score(r[0]))
    return [(r[0], r[1], round(ballon_score(r[0]), 1)) for r in rows[:limit]]


def reset_season(data, guild_id):
    gid = str(guild_id)
    data["lig"][gid] = {}
    data["maclar"][gid] = []
    for team in teams(data, guild_id).values():
        data["lig"][gid][team["slug"]] = new_row()
        for uid in team["oyuncular"]:
            p = data["futbolcular"].get(uid)
            if p:
                p["istatistik"] = {
                    "mac": 0,
                    "gol": 0,
                    "asist": 0,
                    "kurtaris": 0,
                    "temiz_kale": 0,
                    "penalti": 0,
                    "penalti_gol": 0,
                    "sari": 0,
                    "kirmizi": 0,
                }


def transfer_player(data, guild_id, player_id, buyer_slug, fee):
    """Oyuncuyu satıcı takımdan alıcı takıma aktarır. (oyuncu, eski_takim, yeni_takim) döndürür."""
    gid = str(guild_id)
    player = data["futbolcular"].get(str(player_id))
    if player is None:
        raise ValueError("Futbolcu bulunamadı.")
    seller = find_team(data, gid, player.get("takim") or "")
    buyer = teams(data, gid).get(buyer_slug)
    if buyer is None:
        raise ValueError("Alıcı takım bulunamadı.")
    if seller is None:
        raise ValueError("Oyuncunun takımı yok. Serbest oyuncu için /serbest-al kullan.")
    if seller["slug"] == buyer["slug"]:
        raise ValueError("Oyuncu zaten bu takımda.")
    if fee <= 0:
        raise ValueError("Teklif 0'dan büyük olmalı.")
    if buyer.get("butce", 0) < fee:
        raise ValueError(f"Bütçe yetmiyor. Kullanılabilir bütçe: {money(buyer.get('butce', 0))}.")
    if len(buyer["oyuncular"]) >= MAX_SQUAD:
        raise ValueError(f"Kadro dolu. En fazla {MAX_SQUAD} oyuncu olabilir.")
    buyer["butce"] -= fee
    seller["butce"] = seller.get("butce", 0) + fee
    if str(player_id) in seller["oyuncular"]:
        seller["oyuncular"].remove(str(player_id))
    buyer["oyuncular"].append(str(player_id))
    player["takim"] = buyer["slug"]
    player["lonca"] = gid
    refresh_value(player)
    return player, seller, buyer


def sign_free_agent(data, guild_id, player_id, buyer_slug):
    gid = str(guild_id)
    player = data["futbolcular"].get(str(player_id))
    if player is None:
        raise ValueError("Futbolcu bulunamadı.")
    if player.get("takim"):
        raise ValueError("Bu oyuncu başka bir takımda. Transfer teklifi gönder.")
    buyer = teams(data, gid).get(buyer_slug)
    if buyer is None:
        raise ValueError("Takım bulunamadı.")
    if len(buyer["oyuncular"]) >= MAX_SQUAD:
        raise ValueError(f"Kadro dolu. En fazla {MAX_SQUAD} oyuncu olabilir.")
    bonus = max(10_000, player["deger"] // 3)
    if buyer.get("butce", 0) < bonus:
        raise ValueError(f"Bütçe yetmiyor. İmza parası: {money(bonus)}.")
    buyer["butce"] -= bonus
    buyer["oyuncular"].append(str(player_id))
    player["takim"] = buyer["slug"]
    player["lonca"] = gid
    return player, buyer, bonus


def release_player(data, guild_id, user_id):
    gid = str(guild_id)
    player = data["futbolcular"].get(str(user_id))
    team = find_player_team(data, gid, user_id)
    if player is None or team is None:
        raise ValueError("Oyuncu bir takımda değil.")
    team["oyuncular"].remove(str(user_id))
    player["takim"] = None
    player["lonca"] = None
    return player, team
