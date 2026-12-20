"""Abyss SMP Discord botu: sunucu bilgisi, duyuru, destek talebi ve oyun."""

import asyncio
import io
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands

import game
import render
import storage

PREFIX = "!"
SPAWN_CHANCE = 0.03
TZ = timezone(timedelta(hours=3))  # Türkiye saati (UTC+3)
FOOTER = "Abbys SMP"
HELP_FOOTER = "Abbys SMP • !yardim"

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# Kanal ID -> {"animal", "rarity", "expires"}
spawns = {}
timer_task = None

RULES = [
    ("Saygılı Ol", "Herkese karşı nazik ol. Aşağılamak, alay etmek yok."),
    ("Küfür Yasak", "DDK, MDK, ADK gibi harfli küfürler dahil her türlü küfür yasak."),
    (
        "Irkçılık ve Ayrımcılık Yasak",
        "Din, dil, ırk, cinsiyet, engellilik vb. konularda hakaret, ayrımcılık ve nefret söylemi kesinlikle yasak.",
    ),
    ("Reklam Yasak 🚫", "İzin almadan sunucu, site, YouTube veya Discord linki atmak yasak."),
    (
        "Spam ve Flood Yasak",
        "Aşırı emoji, sürekli aynı mesaj ve caps lock yağmuru yok. Klavyeyi dövmeye gerek yok 🧨",
    ),
    (
        "Kişisel Bilgi Paylaşmak Yasak",
        "Numara, adres, şifre veya hesap bilgisi gibi kişisel veriler paylaşılmaz.",
    ),
    (
        "Trollük ve Kavga Yasak",
        "Tartışma çıkarmak, insanları kızdırmak yasak. Sorun varsa yetkililere bildir.",
    ),
    (
        "Ses Kanallarında Terbiyeli Ol",
        "Hoparlör/mikrofon açık bırakıp ortam sesi basmak, bağırmak yasak. "
        "Ses filtresiyle kulak patlatanlara kötü sürpriz var 🎧💥",
    ),
    (
        "Uygun Kullanıcı Adı ve Profil",
        "Ahlaksız, siyasi veya küfürlü kullanıcı adı, profil fotoğrafı ve durum yasak.",
    ),
    ("Yetkilileri Dinle", "Yetkililerin ve moderasyonun talimatlarına uy."),
    (
        "NSFW ve +18 İçerik Yasak",
        "Her türlü +18, müstehcen veya özel görüntü paylaşmak ve yaymak kesinlikle yasak.",
    ),
]

TIME_RE = re.compile(r"^(\d{1,2})[:.](\d{2})$")
DURATION_RE = re.compile(r"^(\d+)\s*(sn|saniye|dk|dakika|sa|saat|g|gun|gün)?$", re.IGNORECASE)
MC_NAME_RE = re.compile(r"[A-Za-z0-9_]{3,16}")


# ---------------------------------------------------------------- Resimli cevap yardımcıları


def _rgb(accent):
    return render.ACCENTS.get(accent, render.ACCENTS["blue"])


async def send_card(target, title, blocks, accent="blue", subtitle=None, view=None, content=None, footer=None):
    """Komut cevabını PNG resim olarak gönderir. target: ctx ya da kanal."""
    color = discord.Color.from_rgb(*_rgb(accent))
    try:
        png = render.card_image(
            title,
            blocks,
            accent=accent,
            subtitle=subtitle or "ABBYS SMP",
            footer=HELP_FOOTER if footer is None else footer,
        )
    except Exception as exc:
        print("resim olusturulamadi:", repr(exc))
        parts = []
        for block in blocks:
            if block[0] == "text":
                parts.append(block[1])
            elif block[0] == "fields":
                parts.extend(f"**{k}:** {v}" for k, v in block[1])
        embed = discord.Embed(title=title, description="\n\n".join(parts)[:4000], color=color)
        return await target.send(content=content, embed=embed, view=view)
    file = discord.File(io.BytesIO(png), filename="komut.png")
    embed = discord.Embed(color=color)
    embed.set_image(url="attachment://komut.png")
    return await target.send(content=content, embed=embed, file=file, view=view)


async def send_err(target, text):
    return await send_card(target, "Hata", [("text", text)], accent="red")


def _saat(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M")


def _config(guild):
    if guild is None:
        return {}
    return storage.load()["sunucular"].get(str(guild.id), {})


def _role_from_config(guild, cfg, key="personel"):
    if guild is None:
        return None
    raw = str(cfg.get(key, ""))
    if not raw.isdigit():
        return None
    return guild.get_role(int(raw))


def _mc_adi(data, guild, user_id):
    if guild is None:
        return "-"
    kayit = data.get("kayitlar", {}).get(str(guild.id), {}).get(str(user_id))
    return kayit["ad"] if kayit else "-"


# ---------------------------------------------------------------- Ticket


async def open_ticket(interaction: discord.Interaction):
    guild = interaction.guild
    if guild is None:
        return await interaction.response.send_message("Bu işlem sadece sunucularda çalışır.", ephemeral=True)
    me = guild.me
    if not me.guild_permissions.manage_channels:
        return await interaction.response.send_message(
            "Botun **Kanalları Yönet** yetkisi yok. Botu yeniden davet et.", ephemeral=True
        )
    await interaction.response.defer(ephemeral=True)
    data = storage.load()
    tickets = data.setdefault("tickets", {})
    for ch_id, info in list(tickets.items()):
        if info.get("user") == interaction.user.id:
            channel = guild.get_channel(int(ch_id))
            if channel is not None:
                return await interaction.followup.send(f"Zaten açık talebin var: {channel.mention}", ephemeral=True)
            tickets.pop(ch_id, None)
    cfg = data["sunucular"].get(str(guild.id), {})
    staff_role = _role_from_config(guild, cfg)
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, attach_files=True
        ),
        me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, manage_channels=True
        ),
    }
    if staff_role is not None:
        overwrites[staff_role] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, attach_files=True
        )
    name = "talep-" + "".join(c for c in interaction.user.name.lower() if c.isalnum() or c in "-_")[:80]
    try:
        channel = await guild.create_text_channel(name, overwrites=overwrites, reason="Destek talebi")
    except discord.Forbidden:
        return await interaction.followup.send("Kanal açamadım. Bot yetkilerini kontrol et.", ephemeral=True)
    tickets[str(channel.id)] = {"user": interaction.user.id, "created": int(time.time())}
    storage.save(data)
    ping = staff_role.mention if staff_role is not None else "@everyone"
    await send_card(
        channel,
        "Destek Talebi",
        [
            (
                "text",
                f"{interaction.user.display_name} yardımını buraya yaz. Yetkililer en kısa sürede cevap verecek.\n\n"
                "Talebi kapatmak için aşağıdaki butona bas.",
            )
        ],
        accent="blue",
        view=TicketCloseView(),
        content=ping,
        footer=FOOTER,
    )
    await interaction.followup.send(f"Talebin açıldı: {channel.mention}", ephemeral=True)


async def close_ticket(interaction: discord.Interaction):
    channel = interaction.channel
    if not isinstance(channel, discord.TextChannel):
        return await interaction.response.send_message("Burada kapatılacak talep yok.", ephemeral=True)
    data = storage.load()
    info = data.get("tickets", {}).get(str(channel.id))
    if info is None:
        return await interaction.response.send_message("Bu kanal bir destek talebi değil.", ephemeral=True)
    is_owner = interaction.user.id == info.get("user")
    is_staff = isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.manage_channels
    if not is_staff and isinstance(interaction.user, discord.Member):
        staff_role = _role_from_config(channel.guild, data["sunucular"].get(str(channel.guild.id), {}))
        if staff_role is not None and staff_role in interaction.user.roles:
            is_staff = True
    if not (is_owner or is_staff):
        return await interaction.response.send_message(
            "Bu talebi sadece sahibi veya yetkililer kapatabilir.", ephemeral=True
        )
    await interaction.response.send_message("Talep kapatıldı, kanal siliniyor.", ephemeral=True)
    data["tickets"].pop(str(channel.id), None)
    storage.save(data)
    try:
        await channel.delete(reason="Destek talebi kapatıldı")
    except discord.Forbidden:
        pass


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🎫 Destek Talebi Oluştur", style=discord.ButtonStyle.primary, custom_id="ticket:open")
    async def open_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await open_ticket(interaction)


class TicketCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔒 Talebi Kapat", style=discord.ButtonStyle.danger, custom_id="ticket:close")
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await close_ticket(interaction)


# ---------------------------------------------------------------- Çekiliş ve takas butonları


class CekilisView(discord.ui.View):
    """Çekiliş mesajlarına kalıcı olarak eklenen katılma butonu."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Katıl", style=discord.ButtonStyle.success, emoji="🎉", custom_id="cekilis:join")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = storage.load()
        cekilis = data["cekilisler"].get(str(interaction.message.id))
        if cekilis is None or cekilis.get("bitti") or time.time() >= cekilis["son"]:
            return await interaction.response.send_message("Bu çekiliş bitti.", ephemeral=True)
        if interaction.user.id in cekilis["katilanlar"]:
            return await interaction.response.send_message("Zaten katıldın.", ephemeral=True)
        cekilis["katilanlar"].append(interaction.user.id)
        storage.save(data)
        await interaction.response.send_message(
            f"Çekilişe katıldın! Katılımcı sayısı: {len(cekilis['katilanlar'])}", ephemeral=True
        )


class TakasView(discord.ui.View):
    def __init__(self, from_id, to_id, miktar):
        super().__init__(timeout=300)
        self.from_id = from_id
        self.to_id = to_id
        self.miktar = miktar
        self.bitti = False

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.to_id:
            await interaction.response.send_message("Bu takas teklifi sana değil.", ephemeral=True)
            return False
        if self.bitti:
            await interaction.response.send_message("Bu takas zaten sonuçlandı.", ephemeral=True)
            return False
        return True

    async def _sonuc(self, interaction: discord.Interaction, kabul: bool):
        self.bitti = True
        await interaction.response.edit_message(view=None)
        guild = interaction.guild
        gonderen = guild.get_member(self.from_id) if guild else None
        alan = guild.get_member(self.to_id) if guild else None
        gonderen_adi = gonderen.display_name if gonderen else "Gönderen"
        alan_adi = alan.display_name if alan else "Alan"
        if not kabul:
            return await send_card(
                interaction.channel,
                "Takas Reddedildi",
                [("text", f"{alan_adi}, {gonderen_adi} adlı üyenin {self.miktar} altınlık takas teklifini reddetti.")],
                accent="red",
            )
        data = storage.load()
        try:
            game.give(data, self.from_id, self.to_id, self.miktar)
        except ValueError as e:
            return await send_err(interaction.channel, str(e))
        storage.save(data)
        await send_card(
            interaction.channel,
            "Takas Tamamlandı",
            [("text", f"{gonderen_adi}, {alan_adi} adlı üyeye {self.miktar} altın gönderdi.")],
            accent="green",
        )

    @discord.ui.button(label="Kabul Et", style=discord.ButtonStyle.success)
    async def kabul(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._sonuc(interaction, True)

    @discord.ui.button(label="Reddet", style=discord.ButtonStyle.danger)
    async def reddet(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._sonuc(interaction, False)


# ---------------------------------------------------------------- Zamanlayıcı (etkinlik + çekiliş)


def parse_duration(text):
    """'30sn', '10dk', '2sa', '1g' gibi süreleri saniyeye çevirir. Sadece sayı = dakika."""
    m = DURATION_RE.match(text.strip())
    if not m:
        return None
    n = int(m.group(1))
    unit = (m.group(2) or "dk").casefold()
    if unit in ("sn", "saniye"):
        return n
    if unit in ("dk", "dakika"):
        return n * 60
    if unit in ("sa", "saat"):
        return n * 3600
    return n * 86400


def parse_when(text):
    """'20:00' saatini ya da '30dk', '2sa' gibi süreyi zaman damgasına çevirir."""
    text = text.strip()
    m = TIME_RE.match(text)
    now = datetime.now(TZ)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        if hour > 23 or minute > 59:
            return None
        hedef = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if hedef <= now:
            hedef += timedelta(days=1)
        return int(hedef.timestamp())
    seconds = parse_duration(text)
    if seconds is None or seconds < 10:
        return None
    return int(time.time()) + seconds


async def etkinlik_kontrol():
    data = storage.load()
    now = time.time()
    due = [e for e in data["etkinlikler"] if not e.get("gonderildi") and e["zaman"] <= now]
    if not due:
        return
    for e in due:
        e["gonderildi"] = True
    storage.save(data)
    for e in due:
        kanal = bot.get_channel(int(e["kanal"]))
        if kanal is None:
            continue
        await send_card(
            kanal,
            "Etkinlik Başlıyor",
            [
                ("text", e["konu"]),
                ("fields", [("Zaman", _saat(e["zaman"])), ("Düzenleyen", e.get("yazan", "-"))]),
            ],
            accent="gold",
            content="@everyone",
            footer=FOOTER,
        )
    # Eski kayıtları temizle
    data = storage.load()
    eski = len(data["etkinlikler"])
    data["etkinlikler"] = [e for e in data["etkinlikler"] if not e.get("gonderildi") or e["zaman"] > now - 3600]
    if len(data["etkinlikler"]) != eski:
        storage.save(data)


async def cekilis_kontrol():
    data = storage.load()
    now = time.time()
    bitenler = [mid for mid, c in data["cekilisler"].items() if now >= c["son"] and not c.get("bitti")]
    if not bitenler:
        return
    for mid in bitenler:
        fresh = storage.load()
        c = fresh["cekilisler"].pop(mid, None)
        if c is None:
            continue
        storage.save(fresh)
        kanal = bot.get_channel(int(c["kanal"]))
        if kanal is None:
            continue
        try:
            msg = await kanal.fetch_message(int(mid))
            await msg.edit(view=None)
        except Exception:
            pass
        uyeler = c.get("katilanlar", [])
        if uyeler:
            kazanan_id = random.choice(uyeler)
            member = kanal.guild.get_member(kazanan_id) if kanal.guild else None
            isim = member.display_name if member is not None else f"Kullanıcı {kazanan_id}"
            await send_card(
                kanal,
                "Çekiliş Sonucu",
                [
                    ("text", f"Ödül: {c['odul']}"),
                    ("fields", [("Kazanan", isim), ("Katılımcı", str(len(uyeler)))]),
                ],
                accent="gold",
                content=f"<@{kazanan_id}>",
                footer=FOOTER,
            )
        else:
            await send_card(
                kanal,
                "Çekiliş Sonucu",
                [("text", f"Ödül: {c['odul']}\nKimse katılmadı.")],
                accent="red",
                footer=FOOTER,
            )


async def zamanlayici():
    await bot.wait_until_ready()
    while True:
        try:
            await etkinlik_kontrol()
            await cekilis_kontrol()
        except Exception as exc:
            print("zamanlayici hatasi:", repr(exc))
        await asyncio.sleep(5)


# ---------------------------------------------------------------- Bot olayları


@bot.event
async def on_ready():
    global timer_task
    print(f"{bot.user} olarak giriş yapıldı.")
    if timer_task is None or timer_task.done():
        timer_task = asyncio.create_task(zamanlayici())


@bot.event
async def on_guild_join(guild):
    print(f"Sunucuya eklendi: {guild.name} ({guild.id})")


async def maybe_spawn(message):
    now = time.time()
    channel_id = message.channel.id
    spawn = spawns.get(channel_id)
    if spawn and spawn["expires"] > now:
        return
    if random.random() > SPAWN_CHANCE:
        return
    name, rarity, value = game.roll_spawn()
    spawns[channel_id] = {"animal": name, "rarity": rarity, "expires": now + game.SPAWN_TTL}
    r = game.RARITIES[rarity]
    await send_card(
        message.channel,
        "Vahşi Hayvan Belirdi",
        [
            (
                "text",
                f"{name} ({r['label']}) belirdi.\n\n"
                f"Yakalamak için !yakala yaz.\n"
                f"{game.SPAWN_TTL} saniye içinde yakala!",
            )
        ],
        accent="gold",
        footer=FOOTER,
    )


@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    if not message.content.startswith(PREFIX):
        await maybe_spawn(message)
    await bot.process_commands(message)


# ---------------------------------------------------------------- Yardım


@bot.command(name="yardim", aliases=["help"])
async def yardim(ctx):
    blocks = [
        (
            "text",
            "SUNUCU\n"
            "!sunucu - Sunucu bilgisi\n"
            "!kurallar - Sunucu kuralları\n"
            "!kayit [mc-adin] - Minecraft kaydı\n"
            "!oneri <metin> - Öneri gönder\n"
            "!sikayet <metin> - Şikayet gönder\n"
            "!duyuru <metin> - Duyuru gönder (yetkili)\n"
            "!ayarla <anahtar> <değer> - Ayar yap (yetkili)\n"
            "!ticket-panel - Destek paneli gönder (yetkili)\n"
            "!temizle <sayı> - Son mesajları sil (yetkili)\n"
            "!etkinlik <zaman> <konu> - Etkinlik hatırlatması (yetkili)\n"
            "!cekilis <süre> <ödül> - Çekiliş başlat (yetkili)",
        ),
        (
            "text",
            "OYUN\n"
            "!yakala - Beliren hayvanı yakala\n"
            "!gunluk - Günlük altın ve seri\n"
            "!calis - Çalış, altın kazan\n"
            "!balik - Balık tut\n"
            "!maden - Maden kaz\n"
            "!cuzdan [@üye] - Altın miktarı\n"
            "!ver @üye <miktar> - Altın ver\n"
            "!takas @üye <miktar> - Takas teklifi\n"
            "!yazitura <miktar> [yazi|tura] - Yazı tura\n"
            "!market - Market\n"
            "!satin-al tuzak - Tuzak al\n"
            "!envanter [@üye] - Envanter\n"
            "!koleksiyon [@üye] - Yakalanan hayvanlar\n"
            "!sat <hayvan> - Hayvan sat\n"
            "!profil [@üye] - Oyuncu profili\n"
            "!liderlik - Altın sıralaması",
        ),
        (
            "text",
            "AYARLAR (!ayarla ile)\n"
            "ip, surum, aciklama, ad - Sunucu bilgisi\n"
            "oneri #kanal - Öneri kanalı\n"
            "sikayet #kanal - Şikayet kanalı\n"
            "personel @rol - Destek talebini görecek rol\n"
            "uye @rol - Kayıtta verilecek rol",
        ),
    ]
    await send_card(ctx, "Abyss SMP Botu", blocks, accent="blue", subtitle="KOMUTLAR")


# ---------------------------------------------------------------- Sunucu komutları


@bot.command(name="sunucu")
async def sunucu(ctx):
    config = _config(ctx.guild)
    await send_card(
        ctx,
        config.get("ad", "Abyss SMP"),
        [
            ("text", config.get("aciklama", "Abyss SMP Minecraft sunucusu.")),
            (
                "fields",
                [
                    ("IP", config.get("ip", "Ayarlanmadı")),
                    ("Sürüm", config.get("surum", "1.21")),
                    ("Üye", str(ctx.guild.member_count) if ctx.guild else "-"),
                ],
            ),
        ],
        accent="blue",
    )


@bot.command(name="kurallar")
async def kurallar(ctx):
    lines = "\n\n".join(f"{i}. {title}\n{text}" for i, (title, text) in enumerate(RULES, start=1))
    await send_card(
        ctx,
        "Sunucu Kuralları",
        [
            ("text", lines),
            ("text", "Kurallara uymayan oyuncular cezalandırılır."),
        ],
        accent="red",
    )


@bot.command(name="duyuru")
@commands.has_permissions(manage_guild=True)
async def duyuru(ctx, *, metin):
    await send_card(
        ctx,
        "Duyuru",
        [
            ("text", metin),
            (
                "fields",
                [("Yetkili", ctx.author.display_name), ("Tarih", _saat(time.time()))],
            ),
        ],
        accent="blue",
    )


@bot.command(name="ayarla")
@commands.has_permissions(manage_guild=True)
async def ayarla(ctx, anahtar: str, *, deger):
    anahtarlar = {
        "ip": "ip",
        "surum": "surum",
        "sürüm": "surum",
        "aciklama": "aciklama",
        "açıklama": "aciklama",
        "ad": "ad",
    }
    raw = anahtar.strip().casefold()
    data = storage.load()
    cfg = data["sunucular"].setdefault(str(ctx.guild.id), {})
    if raw in anahtarlar:
        key = anahtarlar[raw]
        deger_temiz = deger.strip()
        cfg[key] = deger_temiz
        value_text = deger_temiz
    elif raw in ("oneri", "sikayet", "personel", "uye"):
        m = re.search(r"(\d{15,25})", deger)
        obj = None
        if m and ctx.guild is not None:
            ident = int(m.group(1))
            if raw in ("oneri", "sikayet"):
                obj = ctx.guild.get_channel(ident)
            else:
                obj = ctx.guild.get_role(ident)
        if obj is None:
            if raw in ("oneri", "sikayet"):
                return await send_err(ctx, f"Kanal bulunamadı. Örnek: !ayarla {raw} #kanal")
            return await send_err(ctx, f"Rol bulunamadı. Örnek: !ayarla {raw} @rol")
        cfg[raw] = str(obj.id)
        value_text = getattr(obj, "name", str(obj))
    else:
        return await send_err(
            ctx, "Geçersiz ayar. Seçenekler: ip, surum, aciklama, ad, oneri, sikayet, personel, uye"
        )
    storage.save(data)
    await send_card(
        ctx,
        "Ayar Kaydedildi",
        [
            ("text", f"{raw} ayarı kaydedildi."),
            ("fields", [("Ayar", raw), ("Değer", value_text)]),
        ],
        accent="green",
    )


@bot.command(name="ticket-panel", aliases=["ticketpanel"])
@commands.has_permissions(manage_guild=True)
async def ticket_panel(ctx):
    await send_card(
        ctx,
        "Destek Sistemi",
        [("text", "Yardım mı lazım? Aşağıdaki butona bas. Bot senin için özel bir kanal açar.")],
        accent="blue",
        view=TicketPanelView(),
    )


@bot.command(name="temizle", aliases=["sil", "clear"])
@commands.has_permissions(manage_messages=True)
async def temizle(ctx, adet: int):
    if adet < 1 or adet > 100:
        return await send_err(ctx, "1 ile 100 arasında bir sayı yaz.")
    try:
        deleted = await ctx.channel.purge(limit=adet + 1)
    except discord.Forbidden:
        return await send_err(ctx, "Mesajları silme yetkim yok.")
    await send_card(ctx, "Temizlik", [("text", f"{max(len(deleted) - 1, 0)} mesaj silindi.")], accent="green")


@bot.command(name="kayit")
async def kayit(ctx, isim: str = None):
    if ctx.guild is None:
        return await send_err(ctx, "Bu komut sadece sunucularda çalışır.")
    data = storage.load()
    guild_key = str(ctx.guild.id)
    kayitlar = data["kayitlar"].setdefault(guild_key, {})
    uid = str(ctx.author.id)
    if isim is None:
        mevcut = kayitlar.get(uid)
        if mevcut is None:
            return await send_card(
                ctx,
                "Kayıt",
                [("text", "Kayıtlı değilsin. Kayıt olmak için: !kayit <mc-adin>")],
                accent="blue",
            )
        return await send_card(
            ctx,
            "Kayıt Bilgisi",
            [
                (
                    "fields",
                    [
                        ("Minecraft adı", mevcut["ad"]),
                        ("Kayıt tarihi", _saat(mevcut.get("zaman", 0))),
                    ],
                )
            ],
            accent="blue",
        )
    isim = isim.strip()
    if not MC_NAME_RE.fullmatch(isim):
        return await send_err(ctx, "Minecraft adı 3-16 karakter olmalı. Sadece harf, sayı ve alt çizgi kullan.")
    for other_id, info in kayitlar.items():
        if other_id != uid and info.get("ad", "").casefold() == isim.casefold():
            return await send_err(ctx, f"{isim} adı başka bir üyede kayıtlı.")
    kayitlar[uid] = {"ad": isim, "zaman": int(time.time())}
    storage.save(data)
    role_text = ""
    role = _role_from_config(ctx.guild, data["sunucular"].get(guild_key, {}), "uye")
    if role is not None and role < ctx.guild.me.top_role and ctx.guild.me.guild_permissions.manage_roles:
        try:
            await ctx.author.add_roles(role, reason="Kayıt")
            role_text = f" ve {role.name} rolü verildi."
        except discord.Forbidden:
            role_text = "."
    else:
        role_text = "."
    await send_card(
        ctx,
        "Kayıt Tamamlandı",
        [
            ("text", f"{isim} adıyla kaydoldun{role_text}"),
            ("fields", [("Minecraft adı", isim), ("Üye", ctx.author.display_name)]),
        ],
        accent="green",
    )


@bot.command(name="etkinlik")
async def etkinlik(ctx, zaman: str = None, *, konu: str = None):
    if zaman is None:
        events = [e for e in storage.load()["etkinlikler"] if not e.get("gonderildi")]
        if not events:
            return await send_card(ctx, "Etkinlikler", [("text", "Yaklaşan etkinlik yok.")], accent="gold")
        events.sort(key=lambda e: e["zaman"])
        lines = "\n".join(f"{_saat(e['zaman'])} - {e['konu']}" for e in events[:15])
        return await send_card(ctx, "Etkinlikler", [("text", lines)], accent="gold")
    if ctx.guild is None or not ctx.author.guild_permissions.manage_guild:
        return await send_err(ctx, "Bu komut için yetkin yok.")
    if konu is None or not konu.strip():
        return await send_err(ctx, "Kullanım: !etkinlik 20:00 Boss savaşı (ya da !etkinlik 2sa Boss savaşı)")
    ts = parse_when(zaman)
    if ts is None:
        return await send_err(ctx, "Zamanı anlamadım. Örnek: 20:00, 30dk, 2sa, 1g")
    if len(konu) > 300:
        return await send_err(ctx, "Konu çok uzun. En fazla 300 karakter yaz.")
    data = storage.load()
    bekleyen = [e for e in data["etkinlikler"] if not e.get("gonderildi")]
    if len(bekleyen) >= 20:
        return await send_err(ctx, "Çok fazla bekleyen etkinlik var. Birkaçının saati gelsin.")
    data["etkinlikler"].append(
        {
            "kanal": str(ctx.channel.id),
            "konu": konu.strip(),
            "zaman": ts,
            "yazan": ctx.author.display_name,
            "gonderildi": False,
        }
    )
    storage.save(data)
    await send_card(
        ctx,
        "Etkinlik Ayarlandı",
        [
            ("text", konu.strip()),
            (
                "fields",
                [("Zaman", _saat(ts)), ("Kanal", getattr(ctx.channel, "name", "-"))],
            ),
        ],
        accent="gold",
    )


async def _gonderi(ctx, key, baslik, accent, metin):
    metin = metin.strip()
    if len(metin) > 500:
        return await send_err(ctx, "Metin çok uzun. En fazla 500 karakter yaz.")
    if ctx.guild is None:
        return await send_err(ctx, "Bu komut sadece sunucularda çalışır.")
    cfg = _config(ctx.guild)
    kanal_id = str(cfg.get(key, ""))
    kanal = ctx.guild.get_channel(int(kanal_id)) if kanal_id.isdigit() else None
    if kanal is None:
        return await send_err(ctx, f"{baslik} kanalı ayarlı değil. Yetkili !ayarla {key} #kanal yazmalı.")
    await send_card(
        kanal,
        baslik,
        [
            ("text", metin),
            (
                "fields",
                [("Gönderen", ctx.author.display_name), ("Tarih", _saat(time.time()))],
            ),
        ],
        accent=accent,
        footer=FOOTER,
    )
    await send_card(
        ctx,
        baslik,
        [("text", f"{baslik} gönderildi: {kanal.name}")],
        accent="green",
    )


@bot.command(name="oneri")
async def oneri(ctx, *, metin):
    await _gonderi(ctx, "oneri", "Öneri", "green", metin)


@bot.command(name="sikayet")
async def sikayet(ctx, *, metin):
    await _gonderi(ctx, "sikayet", "Şikayet", "red", metin)


# ---------------------------------------------------------------- Oyun komutları


@bot.command(name="yakala", aliases=["catch"])
async def yakala(ctx):
    now = time.time()
    spawn = spawns.get(ctx.channel.id)
    if not spawn or spawn["expires"] < now:
        spawns.pop(ctx.channel.id, None)
        return await send_err(ctx, "Bu kanalda yakalanacak hayvan yok. Biraz sohbet et, hayvan belirebilir.")
    data = storage.load()
    animal = spawn["animal"]
    try:
        success, used_trap = game.catch_attempt(data, ctx.author.id, animal)
    except ValueError as e:
        return await send_err(ctx, str(e))
    rarity = game.ANIMAL_INFO[animal][0]
    label = game.RARITIES[rarity]["label"]
    if success:
        spawns.pop(ctx.channel.id, None)
        storage.save(data)
        text = f"{ctx.author.display_name}, {animal} yakaladı! ({label})"
        if used_trap:
            text += "\nTuzak kullanıldı."
        await send_card(ctx, "Hayvan Yakalandı", [("text", text)], accent="green")
    else:
        storage.save(data)
        await send_err(ctx, f"Kaçtı! {animal} ({label}) hâlâ burada. Tekrar dene.")


@bot.command(name="gunluk", aliases=["daily"])
async def gunluk(ctx):
    data = storage.load()
    try:
        reward = game.daily(data, ctx.author.id)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await send_card(
        ctx,
        "Günlük Ödül",
        [
            (
                "fields",
                [
                    ("Ödül", f"{reward} altın"),
                    ("Seri", f"{player['gunluk_seri']} gün"),
                    ("Toplam altın", str(player["altin"])),
                ],
            ),
            ("text", "Her gün gel, seri büyüsün. 7 günlük seride ekstra 1000 altın var."),
        ],
        accent="green",
    )


@bot.command(name="calis", aliases=["work"])
async def calis(ctx):
    data = storage.load()
    try:
        reward = game.work(data, ctx.author.id)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await send_card(
        ctx,
        "Çalışma",
        [
            ("text", f"Çalıştın ve {reward} altın kazandın."),
            ("fields", [("Kazanç", f"{reward} altın"), ("Toplam altın", str(player["altin"]))]),
        ],
        accent="green",
    )


@bot.command(name="balik", aliases=["fish"])
async def balik(ctx):
    data = storage.load()
    try:
        reward = game.fish(data, ctx.author.id)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await send_card(
        ctx,
        "Balık Tutma",
        [
            ("text", f"Balık tuttun ve {reward} altın kazandın."),
            ("fields", [("Kazanç", f"{reward} altın"), ("Toplam altın", str(player["altin"]))]),
        ],
        accent="blue",
    )


@bot.command(name="maden", aliases=["mine"])
async def maden(ctx):
    data = storage.load()
    try:
        reward = game.mine(data, ctx.author.id)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await send_card(
        ctx,
        "Maden",
        [
            ("text", f"Maden kazdın ve {reward} altın kazandın."),
            ("fields", [("Kazanç", f"{reward} altın"), ("Toplam altın", str(player["altin"]))]),
        ],
        accent="gold",
    )


@bot.command(name="cuzdan", aliases=["bakiye", "bal"])
async def cuzdan(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    await send_card(
        ctx,
        f"{uye.display_name} Cüzdanı",
        [
            (
                "fields",
                [
                    ("Altın", str(player["altin"])),
                    ("Tuzak", str(player["tuzak"])),
                    ("Hayvan", str(game.collection_count(player))),
                ],
            )
        ],
        accent="blue",
    )


@bot.command(name="ver", aliases=["give"])
async def ver(ctx, uye: discord.Member, miktar: int):
    if uye.bot:
        return await send_err(ctx, "Botlara altın veremezsin.")
    data = storage.load()
    try:
        game.give(data, ctx.author.id, uye.id, miktar)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    await send_card(
        ctx,
        "Altın Verildi",
        [("text", f"{ctx.author.display_name}, {uye.display_name} adlı üyeye {miktar} altın verdi.")],
        accent="green",
    )


@bot.command(name="takas", aliases=["trade"])
async def takas(ctx, uye: discord.Member, miktar: int):
    if uye.bot:
        return await send_err(ctx, "Botlara takas teklifi gönderemezsin.")
    if uye.id == ctx.author.id:
        return await send_err(ctx, "Kendinle takas yapamazsın.")
    if miktar <= 0:
        return await send_err(ctx, "Miktar 0'dan büyük olmalı.")
    data = storage.load()
    sender = game.get_player(data, ctx.author.id)
    if sender["altin"] < miktar:
        return await send_err(ctx, f"Yetersiz altın. Cüzdanında {sender['altin']} altın var.")
    view = TakasView(ctx.author.id, uye.id, miktar)
    await send_card(
        ctx,
        "Takas Teklifi",
        [
            (
                "text",
                f"{ctx.author.display_name}, {uye.display_name} adlı üyeye {miktar} altın göndermek istiyor.\n\n"
                f"{uye.display_name}, kabul etmek için aşağıdaki butona bas. Teklif 5 dakika geçerli.",
            )
        ],
        accent="gold",
        view=view,
    )


@bot.command(name="yazitura", aliases=["kumar", "bet"])
async def yazitura(ctx, miktar: int, tahmin: str = None):
    data = storage.load()
    try:
        won, result = game.bet(data, ctx.author.id, miktar, tahmin)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    if won:
        await send_card(
            ctx,
            "Yazı Tura",
            [
                ("text", f"Sonuç: {result}. Kazandın!"),
                ("fields", [("Kazanç", f"+{miktar} altın"), ("Cüzdan", str(player["altin"]))]),
            ],
            accent="green",
        )
    else:
        await send_card(
            ctx,
            "Yazı Tura",
            [
                ("text", f"Sonuç: {result}. Kaybettin!"),
                ("fields", [("Kayıp", f"-{miktar} altın"), ("Cüzdan", str(player["altin"]))]),
            ],
            accent="red",
        )


@bot.command(name="market")
async def market(ctx):
    await send_card(
        ctx,
        "Market",
        [
            (
                "text",
                f"Tuzak - {game.TRAP_COST} altın\n"
                "Yakalama denemende hayvan kaçarsa tuzak devreye girer ve hayvanı yakalarsın.",
            ),
            ("text", "Satın almak için: !satin-al tuzak"),
            ("text", "Hayvanlarını !sat <hayvan> ile altına çevirebilirsin."),
        ],
        accent="blue",
    )


@bot.command(name="satin-al", aliases=["satinal"])
async def satin_al(ctx, esya: str):
    if esya.strip().casefold() not in ("tuzak", "trap"):
        return await send_err(ctx, "Bu eşya markette yok. !market yaz.")
    data = storage.load()
    try:
        count = game.buy_trap(data, ctx.author.id)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    await send_card(
        ctx,
        "Satın Alındı",
        [("fields", [("Eşya", "Tuzak"), ("Eldeki tuzak", str(count))])],
        accent="green",
    )


@bot.command(name="envanter", aliases=["env"])
async def envanter(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    await send_card(
        ctx,
        f"{uye.display_name} Envanteri",
        [
            (
                "fields",
                [
                    ("Tuzak", str(player["tuzak"])),
                    ("Hayvan", str(game.collection_count(player))),
                    ("Koleksiyon değeri", f"{game.collection_value(player)} altın"),
                ],
            )
        ],
        accent="blue",
    )


@bot.command(name="koleksiyon", aliases=["hayvanlar"])
async def koleksiyon(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    if not player["hayvanlar"]:
        return await send_err(ctx, "Koleksiyon boş. !yakala ile hayvan yakala.")
    lines = []
    for rarity in game.RARITIES:
        names = [n for n in player["hayvanlar"] if game.ANIMAL_INFO[n][0] == rarity]
        if not names:
            continue
        names.sort(key=lambda n: -game.ANIMAL_INFO[n][1])
        entries = ", ".join(f"{n} x{player['hayvanlar'][n]}" for n in names)
        lines.append(f"{game.RARITIES[rarity]['label']}: {entries}")
    await send_card(
        ctx,
        f"{uye.display_name} Koleksiyonu",
        [
            ("text", "\n".join(lines)),
            ("text", f"Toplam değer: {game.collection_value(player)} altın"),
        ],
        accent="purple",
    )


@bot.command(name="sat", aliases=["sell"])
async def sat(ctx, hayvan: str):
    data = storage.load()
    try:
        name, value = game.sell(data, ctx.author.id, hayvan)
    except ValueError as e:
        return await send_err(ctx, str(e))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await send_card(
        ctx,
        "Satış",
        [
            ("text", f"{name} sattın ve {value} altın kazandın."),
            ("fields", [("Kazanç", f"{value} altın"), ("Cüzdan", str(player["altin"]))]),
        ],
        accent="green",
    )


@bot.command(name="profil")
async def profil(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    badges = game.badges(player)
    await send_card(
        ctx,
        f"{uye.display_name} Profili",
        [
            (
                "fields",
                [
                    ("Altın", str(player["altin"])),
                    ("Hayvan", str(game.collection_count(player))),
                    ("Koleksiyon değeri", f"{game.collection_value(player)} altın"),
                    ("Tuzak", str(player["tuzak"])),
                    ("Günlük seri", f"{player.get('gunluk_seri', 0)} gün"),
                    ("Minecraft adı", _mc_adi(data, ctx.guild, uye.id)),
                ],
            ),
            ("text", "Rozetler: " + (", ".join(badges) if badges else "Henüz rozet yok")),
        ],
        accent="blue",
    )


async def _avatar_bytes(user):
    try:
        return await user.display_avatar.replace(size=128, static_format="png").read()
    except Exception:
        return None


@bot.command(name="liderlik", aliases=["top"])
async def liderlik(ctx):
    data = storage.load()
    rows = game.leaderboard(data)
    if not rows or rows[0][1] == 0:
        return await send_err(ctx, "Henüz kimsenin altını yok. !gunluk ile başla.")
    items = []
    for i, (uid, altin) in enumerate(rows, start=1):
        member = None
        user = None
        try:
            uid_int = int(uid)
        except ValueError:
            uid_int = None
        if uid_int is not None:
            if ctx.guild is not None:
                member = ctx.guild.get_member(uid_int)
            user = member or bot.get_user(uid_int)
            if user is None:
                try:
                    user = await bot.fetch_user(uid_int)
                except Exception:
                    user = None
        name = member.display_name if member is not None else (user.display_name if user else "Bilinmeyen oyuncu")
        avatar = await _avatar_bytes(user) if user is not None else None
        items.append({"rank": i, "name": name, "gold": altin, "avatar": avatar})
    try:
        png = render.leaderboard_image(items)
    except Exception as exc:
        print("liderlik resmi olusturulamadi:", repr(exc))
        medals = ["🥇", "🥈", "🥉"]
        lines = [
            f"{medals[i] if i < 3 else f'**{i + 1}.**'} <@{uid}> - {altin} altın"
            for i, (uid, altin) in enumerate(rows)
        ]
        embed = discord.Embed(title="🏆 Altın Sıralaması", description="\n".join(lines), color=discord.Color.from_rgb(88, 101, 242))
        return await ctx.send(embed=embed)
    file = discord.File(io.BytesIO(png), filename="siralama.png")
    embed = discord.Embed(color=discord.Color.from_rgb(229, 45, 45))
    embed.set_image(url="attachment://siralama.png")
    await ctx.send(embed=embed, file=file)


@bot.command(name="cekilis", aliases=["giveaway"])
@commands.has_permissions(manage_guild=True)
async def cekilis(ctx, sure: str, *, odul: str):
    seconds = parse_duration(sure)
    if seconds is None:
        return await send_err(ctx, "Süreyi anlamadım. Örnek: 10dk, 1sa, 1g")
    if seconds < 10 or seconds > 30 * 86400:
        return await send_err(ctx, "Süre en az 10 saniye, en fazla 30 gün olmalı.")
    if len(odul) > 200:
        return await send_err(ctx, "Ödül adı çok uzun. En fazla 200 karakter yaz.")
    son = int(time.time()) + seconds
    card = await send_card(
        ctx,
        "Çekiliş",
        [
            ("text", odul.strip()),
            ("fields", [("Bitiş", _saat(son)), ("Düzenleyen", ctx.author.display_name)]),
        ],
        accent="gold",
        subtitle="KATILMAK İÇİN BUTONA BAS",
        view=CekilisView(),
        footer=FOOTER,
    )
    if card is None:
        return
    data = storage.load()
    data["cekilisler"][str(card.id)] = {
        "kanal": str(ctx.channel.id),
        "odul": odul.strip(),
        "son": son,
        "katilanlar": [],
        "yazan": ctx.author.display_name,
    }
    storage.save(data)


# ---------------------------------------------------------------- Hata yönetimi


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingRequiredArgument):
        await send_err(ctx, "Eksik bilgi var. Komutları görmek için !yardim yaz.")
    elif isinstance(error, commands.BadArgument):
        await send_err(ctx, "Bir bilgi yanlış. Komutları görmek için !yardim yaz.")
    elif isinstance(error, commands.MissingPermissions):
        await send_err(ctx, "Bu komut için yetkin yok.")
    elif isinstance(error, commands.BotMissingPermissions):
        await send_err(ctx, "Bu komut için botun yetkisi yok.")
    elif isinstance(error, commands.NoPrivateMessage):
        await send_err(ctx, "Bu komut sadece sunucularda çalışır.")
    else:
        raise error


async def setup_hook():
    bot.add_view(TicketPanelView())
    bot.add_view(TicketCloseView())
    bot.add_view(CekilisView())


bot.setup_hook = setup_hook


def main():
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN ortam değişkeni yok. Bot tokenini ayarla.")
    bot.run(token)


if __name__ == "__main__":
    main()
