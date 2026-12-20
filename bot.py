"""Abbys FC Discord botu: takım kurma, antrenman, penaltı, canlı maç ve ödüller.

Tüm komutlar slash komutudur ve cevaplar PNG resim olarak gönderilir.
"""

import asyncio
import base64
import hashlib
import io
import os
import time
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

import football
import render
import storage

FOOTER = "Abbys FC"
ASSETS = Path(__file__).parent / "assets"
BOT_NAMES = ["abbys.fc", "abbysfc"]
EMOJI_FALLBACK = {"ball": "⚽", "trophy": "🏆", "boot": "👟", "glove": "🧤", "fire": "🔥"}
EMOJI_NAMES = {"ball": "abbysball", "trophy": "abbystrophy", "boot": "abbysboot", "glove": "abbysglove", "fire": "abbysfire"}

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="\x00", intents=intents, help_command=None)

aktif_maclar = {}  # sunucu id -> (ev slug, deplasman slug)
hazirlik_yapildi = False


# ---------------------------------------------------------------- Resimli cevap yardımcıları


async def _deliver(send, title, blocks, accent="blue", subtitle=None, view=None, content=None, footer=None,
                   ephemeral=None, filename="abbysfc.png"):
    """Kart resmini hazırlar ve verilen send fonksiyonuyla gönderir. Hata olursa yazıya düşer."""
    color = discord.Color.from_rgb(*render.ACCENTS.get(accent, render.ACCENTS["blue"]))
    kwargs = {"content": content}
    if view is not None:
        kwargs["view"] = view
    if ephemeral is not None:
        kwargs["ephemeral"] = ephemeral
    try:
        png = render.card_image(
            title,
            blocks,
            accent=accent,
            subtitle=subtitle or "ABBYS FC",
            footer=FOOTER if footer is None else footer,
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
        return await send(embed=embed, **kwargs)
    file = discord.File(io.BytesIO(png), filename=filename)
    embed = discord.Embed(color=color)
    embed.set_image(url=f"attachment://{filename}")
    return await send(file=file, embed=embed, **kwargs)


async def respond(interaction, title, blocks, accent="blue", subtitle=None, ephemeral=False, view=None,
                  content=None, footer=None):
    if not interaction.response.is_done():
        await interaction.response.defer(ephemeral=ephemeral)
    return await _deliver(
        interaction.followup.send,
        title,
        blocks,
        accent=accent,
        subtitle=subtitle,
        view=view,
        content=content,
        footer=footer,
        ephemeral=ephemeral,
    )


async def hata(interaction, text):
    return await respond(interaction, "Hata", [("text", text)], accent="red", ephemeral=True)


async def kanala(channel, title, blocks, accent="blue", subtitle=None, view=None, content=None, footer=None,
                 filename="abbysfc.png"):
    return await _deliver(
        channel.send,
        title,
        blocks,
        accent=accent,
        subtitle=subtitle,
        view=view,
        content=content,
        footer=footer,
        filename=filename,
    )


def _emoji(data, key):
    return data.get("meta", {}).get("emojiler", {}).get(key) or EMOJI_FALLBACK.get(key, "")


def _saat(ts):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(ts))


def _cfg(data, guild_id):
    return data.setdefault("ayarlar", {}).setdefault(str(guild_id), {})


def _yonetici(interaction):
    member = interaction.user
    return isinstance(member, discord.Member) and member.guild_permissions.manage_guild


def _takim_yetkili(interaction, team):
    return team["sahip"] == interaction.user.id or _yonetici(interaction)


def _yonetici_takimi(data, guild_id, user_id):
    for team in football.teams(data, guild_id).values():
        if team["sahip"] == user_id:
            return team
    return None


async def _rol_ver(guild, role_id, member):
    if guild is None or member is None:
        return False
    try:
        role = guild.get_role(int(role_id))
    except (TypeError, ValueError):
        role = None
    if role is None or role >= guild.me.top_role or not guild.me.guild_permissions.manage_roles:
        return False
    try:
        await member.add_roles(role, reason="Abbys FC takım işlemi")
        return True
    except discord.HTTPException:
        return False


async def _rol_al(guild, role_id, member):
    if guild is None or member is None:
        return False
    try:
        role = guild.get_role(int(role_id))
    except (TypeError, ValueError):
        role = None
    if role is None or role >= guild.me.top_role or not guild.me.guild_permissions.manage_roles:
        return False
    try:
        await member.remove_roles(role, reason="Abbys FC takım işlemi")
        return True
    except discord.HTTPException:
        return False


async def _transfer_duyuru(guild, data, text, accent="purple"):
    if guild is None:
        return
    cfg = _cfg(data, guild.id)
    kanal = guild.get_channel(int(cfg["transfer_kanali"])) if str(cfg.get("transfer_kanali", "")).isdigit() else None
    if kanal is None:
        return
    try:
        await kanala(kanal, "Transfer Haberi", [("text", text)], accent=accent, subtitle="TRANSFER")
    except Exception as exc:
        print("transfer duyurusu gonderilemedi:", repr(exc))


# ---------------------------------------------------------------- Transfer teklifi butonları


class TransferView(discord.ui.View):
    def __init__(self, guild_id, player_id, seller_slug, buyer_slug, fee, buyer_owner_id):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.player_id = player_id
        self.seller_slug = seller_slug
        self.buyer_slug = buyer_slug
        self.fee = fee
        self.buyer_owner_id = buyer_owner_id
        self.bitti = False

    async def interaction_check(self, interaction: discord.Interaction):
        if self.bitti:
            await interaction.response.send_message("Bu teklif zaten sonuçlandı.", ephemeral=True)
            return False
        return True

    async def _sonuc(self, interaction: discord.Interaction, kabul: bool):
        data = storage.load()
        guild = interaction.guild
        if guild is None:
            return await interaction.response.send_message("Bu işlem sadece sunucularda çalışır.", ephemeral=True)
        seller = football.teams(data, guild.id).get(self.seller_slug)
        if seller is None:
            self.bitti = True
            await interaction.response.edit_message(view=None)
            return await kanala(interaction.channel, "Transfer Olmadı", [("text", "Satıcı takım artık yok.")], accent="red")
        if interaction.user.id != seller["sahip"] and not _yonetici(interaction):
            return await interaction.response.send_message(
                "Bu teklife sadece satıcı takımın başkanı cevap verebilir.", ephemeral=True
            )
        self.bitti = True
        await interaction.response.edit_message(view=None)
        if not kabul:
            buyer = football.teams(data, guild.id).get(self.buyer_slug)
            await kanala(
                interaction.channel,
                "Transfer Reddedildi",
                [
                    (
                        "text",
                        f"{seller['ad']}, {buyer['ad'] if buyer else 'alıcı takım'}'ın teklifini reddetti.",
                    )
                ],
                accent="red",
                subtitle="TRANSFER",
            )
            return
        try:
            player, seller, buyer = football.transfer_player(
                data, guild.id, self.player_id, self.buyer_slug, self.fee
            )
        except ValueError as exc:
            return await kanala(interaction.channel, "Transfer Olmadı", [("text", str(exc))], accent="red", subtitle="TRANSFER")
        storage.save(data)
        member = guild.get_member(int(self.player_id))
        if member is not None:
            await _rol_al(guild, seller.get("rol"), member)
            await _rol_ver(guild, buyer.get("rol"), member)
        text = f"{player['ad']}, {seller['ad']} takımından {buyer['ad']} takımına {football.money(self.fee)} karşılığında transfer oldu."
        await kanala(
            interaction.channel,
            "Transfer Tamamlandı",
            [
                ("text", text),
                (
                    "fields",
                    [
                        ("Oyuncu", f"{player['ad']} (OV {football.overall(player)})"),
                        ("Eski takım", seller["ad"]),
                        ("Yeni takım", buyer["ad"]),
                        ("Bonservis", football.money(self.fee)),
                        ("Yeni bütçe", football.money(buyer["butce"])),
                        ("Yeni maaş", football.money(player["maas"]) + " / maç"),
                    ],
                ),
            ],
            accent="green",
            subtitle="TRANSFER TAMAMLANDI",
        )
        await _transfer_duyuru(guild, data, text)

    @discord.ui.button(label="Kabul Et", style=discord.ButtonStyle.success)
    async def kabul(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._sonuc(interaction, True)

    @discord.ui.button(label="Reddet", style=discord.ButtonStyle.danger)
    async def reddet(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._sonuc(interaction, False)

    async def on_timeout(self):
        self.bitti = True


# ---------------------------------------------------------------- Bot profili ve emojiler


async def profil_ayarla():
    data = storage.load()
    meta = data.setdefault("meta", {})
    avatar_path = ASSETS / "avatar.png"
    banner_path = ASSETS / "banner.png"
    avatar = avatar_path.read_bytes() if avatar_path.exists() else None
    banner = banner_path.read_bytes() if banner_path.exists() else None
    imza = hashlib.sha256((avatar or b"") + (banner or b"") + BOT_NAMES[0].encode()).hexdigest()[:16]
    if meta.get("profil_imza") == imza:
        return
    if meta.get("profil_ad") != BOT_NAMES[0]:
        for name in BOT_NAMES:
            try:
                await bot.user.edit(username=name)
                meta["profil_ad"] = name
                print("bot adi degistirildi:", name)
                break
            except Exception as exc:
                print("bot adi degistirilemedi:", name, repr(exc))
        await asyncio.sleep(1)
    if avatar:
        try:
            await bot.user.edit(avatar=avatar)
            print("bot avatar guncellendi")
        except Exception as exc:
            print("avatar degistirilemedi:", repr(exc))
        await asyncio.sleep(1)
    if banner:
        try:
            payload = {"banner": "data:image/png;base64," + base64.b64encode(banner).decode()}
            await bot.http.request(discord.http.Route("PATCH", "/users/@me"), json=payload)
            print("bot banner guncellendi")
        except Exception as exc:
            print("banner degistirilemedi:", repr(exc))
    meta["profil_imza"] = imza
    storage.save(data)


async def emoji_ayarla():
    data = storage.load()
    meta = data.setdefault("meta", {})
    emojiler = meta.setdefault("emojiler", {})
    degisti = False
    for key, name in EMOJI_NAMES.items():
        if key in emojiler:
            continue
        try:
            png = render.emoji_png(key)
            payload = {"name": name, "image": "data:image/png;base64," + base64.b64encode(png).decode()}
            result = await bot.http.request(
                discord.http.Route("POST", "/applications/{application_id}/emojis", application_id=bot.application_id),
                json=payload,
            )
            emojiler[key] = f"<:{name}:{result['id']}>"
            degisti = True
            print("bot emojisi eklendi:", name)
        except Exception as exc:
            print("emoji eklenemedi:", name, repr(exc))
            break
        await asyncio.sleep(1)
    if degisti:
        storage.save(data)


# ---------------------------------------------------------------- Bot olayları


@bot.event
async def on_ready():
    global hazirlik_yapildi
    print(f"{bot.user} olarak giriş yapıldı. (Abbys FC)")
    try:
        await bot.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="Abbys Lig • /yardim")
        )
    except Exception as exc:
        print("durum ayarlanamadi:", repr(exc))
    if hazirlik_yapildi:
        return
    hazirlik_yapildi = True
    try:
        await profil_ayarla()
    except Exception as exc:
        print("profil ayarlanamadi:", repr(exc))
    try:
        await emoji_ayarla()
    except Exception as exc:
        print("emojiler ayarlanamadi:", repr(exc))


# ---------------------------------------------------------------- Yardım


@bot.tree.command(name="yardim", description="Abbys FC botunun tüm komutlarını göster")
async def yardim(interaction: discord.Interaction):
    data = storage.load()
    e = lambda key: _emoji(data, key)  # noqa: E731
    blocks = [
        (
            "text",
            f"{e('trophy')} TAKIM\n"
            "/takim-kur isim - Takım kur (rol ve kanal otomatik açılır)\n"
            "/takimlar - Tüm takımlar\n"
            "/takim-bilgi takim - Bütçe, kadro, puan\n"
            "/takim-taktik takim dizilis stil - Taktik seç\n"
            "/kadro takim - İlk 11 ve yedekler\n"
            "/oyuncu-ekle üye pozisyon - Kadroya oyuncu ekle (başkan)\n"
            "/oyuncu-cikar üye - Oyuncuyu kadrodan çıkar (başkan)\n"
            "/takim-sil takim - Takımı sil (yönetici)",
        ),
        (
            "text",
            f"{e('ball')} FUTBOLCU\n"
            "/profil [üye] - Detaylı futbolcu profili\n"
            "/antreman özellik - Antrenman yap (20 dk bekleme)\n"
            "/penalti yön - Penaltı at (5 dk bekleme)\n"
            "/mac rakip [taktik] [hizli] - Canlı maç oyna\n"
            "Antrenman ve maçlar değer kasar. Değerler yükseldikçe kasılma zorlaşır.",
        ),
        (
            "text",
            f"{e('boot')} TRANSFER VE BÜTÇE\n"
            "/transfer-teklif oyuncu takim ücret - Teklif gönder\n"
            "/serbest-al oyuncu takim - Serbest oyuncu al\n"
            "/transfer-liste - Serbest oyuncular\n"
            "/butce-ekle takim miktar - Bütçe ekle (yönetici)\n"
            "Her maçta oyuncu maaşları bütçeden düşer, galibiyet geliri eklenir.",
        ),
        (
            "text",
            f"{e('trophy')} ÖDÜLLER VE LİG\n"
            "/lig-tablosu - Puan tablosu\n"
            "/gol-kralligi - Gol krallığı\n"
            "/asist-kralligi - Asist krallığı\n"
            "/altin-elden - Altın Eldiven (kaleci)\n"
            "/ballondor - Ballon d'Or sıralaması\n"
            "/sezon-sifirla - Sezonu sıfırla (yönetici)",
        ),
        (
            "text",
            "AYARLAR\n"
            "/kurulum - Kanal ve kategorileri otomatik kur (yönetici)\n"
            "/ayarla kanal - Maç sonuçlarının gideceği kanal (yönetici)\n"
            "/ver-deger üye özellik değer - Değeri anında ayarla (yönetici)",
        ),
        (
            "text",
            "Canlı maçta 1 maç dakikası 10 saniyedir (90 dakika = 15 dakika). "
            "Sonuç; oyuncu değerleri, diziliş ve taktiğe göre olasılıkla belirlenir.",
        ),
    ]
    await respond(interaction, "Abbys FC", blocks, accent="blue", subtitle="KOMUTLAR")


# ---------------------------------------------------------------- Kurulum ve ayarlar


@bot.tree.command(name="kurulum", description="Abbys Lig kanallarını ve kategorisini otomatik kur")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
async def kurulum(interaction: discord.Interaction):
    guild = interaction.guild
    if guild is None:
        return await hata(interaction, "Bu komut sadece sunucularda çalışır.")
    if not _yonetici(interaction):
        return await hata(interaction, "Bu komut için Sunucuyu Yönet yetkisi gerekir.")
    if not guild.me.guild_permissions.manage_channels:
        return await hata(interaction, "Botun Kanalları Yönet yetkisi yok. Botu yeni izinlerle yeniden davet et.")
    await interaction.response.defer(ephemeral=True)
    data = storage.load()
    cfg = _cfg(data, guild.id)
    try:
        cat = discord.utils.get(guild.categories, name="⚽ ABBYS LİG")
        if cat is None:
            cat = await guild.create_category("⚽ ABBYS LİG", reason="Abbys Lig kurulumu")
        cfg["kategori"] = cat.id
        tanimlar = [
            ("lig_kanali", "⚽・lig", "Abbys Lig sohbet kanalı", False),
            ("sonuc_kanali", "🏆・sonuçlar", "Maç sonuçları ve istatistikleri", True),
            ("transfer_kanali", "📰・transferler", "Transfer haberleri", True),
            ("istatistik_kanali", "📊・istatistikler", "Lig istatistikleri", True),
        ]
        kanallar = []
        for key, name, topic, salt_okunur in tanimlar:
            ch = discord.utils.get(cat.text_channels, name=name) or discord.utils.get(guild.text_channels, name=name)
            if ch is None:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        view_channel=True, send_messages=not salt_okunur
                    ),
                    guild.me: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        attach_files=True,
                        read_message_history=True,
                        manage_messages=True,
                    ),
                }
                ch = await guild.create_text_channel(name, category=cat, topic=topic, overwrites=overwrites)
            else:
                if salt_okunur:
                    try:
                        await ch.set_permissions(guild.default_role, view_channel=True, send_messages=False)
                    except discord.HTTPException:
                        pass
                if ch.category is None:
                    try:
                        await ch.edit(category=cat)
                    except discord.HTTPException:
                        pass
            cfg[key] = ch.id
            kanallar.append((name, ch.mention))
        storage.save(data)
    except discord.Forbidden:
        return await hata(interaction, "Kanal oluşturma yetkim yok. Botun Kanalları Yönet yetkisini kontrol et.")
    except discord.HTTPException as exc:
        return await hata(interaction, f"Kurulum sırasında hata oldu: {exc}")
    await respond(
        interaction,
        "Kurulum Tamamlandı",
        [
            ("text", "Abbys Lig kanalları hazır. Maç sonuçları sonuç kanalına otomatik gönderilecek."),
            ("fields", [("Kategori", cat.name)] + kanallar),
        ],
        accent="green",
        subtitle="ABBYS LİG KURULUM",
        ephemeral=True,
    )


@bot.tree.command(name="ayarla", description="Maç sonuçlarının gönderileceği kanalı ayarla")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
@app_commands.describe(kanal="Maç sonuçlarının gideceği kanal")
async def ayarla(interaction: discord.Interaction, kanal: discord.TextChannel):
    if interaction.guild is None:
        return await hata(interaction, "Bu komut sadece sunucularda çalışır.")
    if not _yonetici(interaction):
        return await hata(interaction, "Bu komut için Sunucuyu Yönet yetkisi gerekir.")
    data = storage.load()
    cfg = _cfg(data, interaction.guild.id)
    cfg["sonuc_kanali"] = kanal.id
    storage.save(data)
    await respond(
        interaction,
        "Ayar Kaydedildi",
        [
            ("text", "Maç sonuçları ve istatistikler artık bu kanala gönderilecek."),
            ("fields", [("Sonuç kanalı", kanal.mention), ("Ayarlayan", interaction.user.display_name)]),
        ],
        accent="green",
    )


# ---------------------------------------------------------------- Takım komutları


@bot.tree.command(name="takim-kur", description="Yeni futbol takımı kur (rol ve kanal otomatik açılır)")
@app_commands.guild_only()
@app_commands.describe(isim="Takım adı (2-24 karakter)")
async def takim_kur(interaction: discord.Interaction, isim: str):
    guild = interaction.guild
    if guild is None:
        return await hata(interaction, "Bu komut sadece sunucularda çalışır.")
    isim = " ".join(isim.split())
    if len(isim) < 2 or len(isim) > 24:
        return await hata(interaction, "Takım adı 2 ile 24 karakter arasında olmalı.")
    data = storage.load()
    teams = football.teams(data, guild.id)
    slug = football.slugify(isim)
    if slug in teams or football.find_team(data, guild.id, isim) is not None:
        return await hata(interaction, "Bu isimde bir takım zaten var. Başka bir ad seç.")
    if len(teams) >= football.MAX_TEAMS:
        return await hata(interaction, f"En fazla {football.MAX_TEAMS} takım kurulabilir.")
    if _yonetici_takimi(data, guild.id, interaction.user.id) is not None:
        return await hata(interaction, "Zaten bir takımın başkanısın. Önce o takımı sil.")
    if not guild.me.guild_permissions.manage_roles or not guild.me.guild_permissions.manage_channels:
        return await hata(
            interaction,
            "Botun Rolleri Yönet ve Kanalları Yönet yetkisi yok. Botu yeni izinlerle yeniden davet et.\n"
            "Davet bağlantısı README dosyasında.",
        )
    await interaction.response.defer()

    # Kategori
    cfg = _cfg(data, guild.id)
    cat = None
    if str(cfg.get("kategori", "")).isdigit():
        cat = guild.get_channel(int(cfg["kategori"]))
    if not isinstance(cat, discord.CategoryChannel):
        cat = discord.utils.get(guild.categories, name="⚽ ABBYS LİG")
        if cat is None:
            cat = await guild.create_category("⚽ ABBYS LİG", reason="Abbys Lig")
        cfg["kategori"] = cat.id

    renkler = [
        (229, 45, 45), (46, 204, 113), (88, 101, 242), (255, 200, 60),
        (155, 89, 182), (26, 188, 156), (230, 126, 34), (52, 152, 219),
    ]
    renk = renkler[len(teams) % len(renkler)]
    try:
        role = await guild.create_role(
            name=f"⚽ {isim}"[:100],
            color=discord.Color.from_rgb(*renk),
            mentionable=True,
            reason=f"Abbys FC takım rolü: {isim}",
        )
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            role: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True, attach_files=True
            ),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
                attach_files=True, manage_messages=True,
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True,
                manage_permissions=True, read_message_history=True, attach_files=True,
            ),
        }
        channel = await guild.create_text_channel(
            f"⚽・{slug}"[:100],
            category=cat,
            overwrites=overwrites,
            topic=f"Abbys Lig • {isim} takım kanalı",
            reason=f"Abbys FC takım kanalı: {isim}",
        )
        try:
            await guild.create_voice_channel(
                f"🔊 {isim} Ses"[:100], category=cat, overwrites=overwrites, reason=f"Abbys FC takım sesi: {isim}"
            )
        except discord.HTTPException:
            pass
    except discord.Forbidden:
        return await respond(
            interaction, "Hata", [("text", "Rol veya kanal oluşturma yetkim yok. Bot izinlerini kontrol et.")], accent="red"
        )
    except discord.HTTPException as exc:
        return await respond(interaction, "Hata", [("text", f"Takım kurulamadı: {exc}")], accent="red")

    team = football.new_team(guild.id, isim, slug, interaction.user.id, role.id, channel.id)
    teams[slug] = team
    football.standings(data, guild.id)[slug] = football.new_row()
    storage.save(data)
    await _rol_ver(guild, role.id, interaction.user)

    await kanala(
        channel,
        f"{isim} Takım Kanalı",
        [
            ("text", f"{_emoji(data, 'ball')} {interaction.user.mention} tarafından kuruldu.\nBu kanal takımına özel."),
            (
                "fields",
                [
                    ("Başkan", interaction.user.display_name),
                    ("Bütçe", football.money(football.START_BUDGET)),
                    ("Diziliş", "4-4-2"),
                    ("Taktik", "Dengeli"),
                ],
            ),
            ("text", "Oyuncu eklemek için: /oyuncu-ekle üye pozisyon\nAntrenman: /antreman\nMaç: /mac rakip"),
        ],
        accent="red",
        subtitle="TAKIM KURULDU",
        footer=FOOTER,
    )
    await respond(
        interaction,
        "Takım Kuruldu",
        [
            ("text", f"{_emoji(data, 'ball')} **{isim}** kuruldu. Rol ve kanal otomatik açıldı."),
            (
                "fields",
                [
                    ("Başkan", interaction.user.display_name),
                    ("Rol", role.mention),
                    ("Kanal", channel.mention),
                    ("Bütçe", football.money(football.START_BUDGET)),
                ],
            ),
            ("text", "Kendini kadroya eklemek için: /oyuncu-ekle üye:@kendin pozisyon:FOR"),
        ],
        accent="green",
        subtitle="TAKIM KURULDU",
    )


@bot.tree.command(name="takimlar", description="Sunucudaki tüm takımları listele")
@app_commands.guild_only()
async def takimlar(interaction: discord.Interaction):
    data = storage.load()
    teams = football.teams(data, interaction.guild.id)
    if not teams:
        return await respond(
            interaction,
            "Takımlar",
            [("text", "Henüz takım yok. İlk takımı /takim-kur ile kur.")],
            accent="blue",
        )
    rows = football.standings_sorted(data, interaction.guild.id)
    lines = []
    for i, (slug, row, points, avg) in enumerate(rows, start=1):
        team = teams[slug]
        lines.append(
            f"{i}. {team['ad']} — {points} puan | Bütçe {football.money(team.get('butce', 0))} | "
            f"{len(team['oyuncular'])} oyuncu"
        )
    await respond(
        interaction,
        "Takımlar",
        [("text", "\n".join(lines)), ("text", "Takım detayı: /takim-bilgi takim")],
        accent="red",
        subtitle="ABBYS LİG",
    )


@bot.tree.command(name="takim-bilgi", description="Bir takımın detaylarını göster")
@app_commands.guild_only()
@app_commands.describe(takim="Takım adı")
async def takim_bilgi(interaction: discord.Interaction, takim: str):
    data = storage.load()
    guild = interaction.guild
    team = football.find_team(data, guild.id, takim)
    if team is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı. /takimlar yaz.")
    line = football.lineup(data, team)
    avg = round(sum(p["ov"] for p in line) / len(line), 1)
    row = football.standings(data, guild.id).get(team["slug"], football.new_row())
    points = row["g"] * 3 + row["b"]
    sahip = guild.get_member(team["sahip"])
    kanal = guild.get_channel(int(team["kanal"])) if str(team.get("kanal", "")).isdigit() else None
    rol = guild.get_role(int(team["rol"])) if str(team.get("rol", "")).isdigit() else None
    stil = football.TACTICS.get(team["taktik"]["stil"], football.TACTICS["dengeli"])[0]
    await respond(
        interaction,
        team["ad"],
        [
            (
                "fields",
                [
                    ("Başkan", sahip.display_name if sahip else f"<@{team['sahip']}>"),
                    ("Bütçe", football.money(team.get("butce", 0))),
                    ("Kadro Değeri", football.money(football.team_value(data, team))),
                    ("Maaş Yükü", football.money(football.team_salary(data, team)) + " / maç"),
                    ("Takım Gücü", str(avg)),
                    ("Diziliş", team["taktik"]["dizilis"]),
                    ("Taktik", stil),
                    ("Puan", f"{points} ({row['g']}G {row['b']}B {row['m']}M)"),
                    ("Gol", f"{row['a']} attı / {row['y']} yedi"),
                    ("Kadro", f"{len(team['oyuncular'])} gerçek + NPC"),
                ],
            ),
            ("text", f"Kanal: {kanal.mention if kanal else '-'} | Rol: {rol.mention if rol else '-'}"),
        ],
        accent="red",
        subtitle="TAKIM BİLGİSİ",
    )


@bot.tree.command(name="kadro", description="Takımın ilk 11'ini ve yedeklerini göster")
@app_commands.guild_only()
@app_commands.describe(takim="Takım adı")
async def kadro(interaction: discord.Interaction, takim: str):
    data = storage.load()
    team = football.find_team(data, interaction.guild.id, takim)
    if team is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı. /takimlar yaz.")
    line = football.lineup(data, team)
    labels = football.POSITIONS
    lines = []
    for p in line:
        tag = "NPC" if p["npc"] else "Oyuncu"
        lines.append(f"{labels[p['pozisyon']]} — {p['ad']} (OV {p['ov']}) [{tag}]")
    used = {p["id"] for p in line if not p["npc"]}
    yedekler = []
    for uid in team["oyuncular"]:
        if uid in used:
            continue
        p = data["futbolcular"].get(uid)
        if p:
            yedekler.append(f"{p['ad']} — {labels[p['pozisyon']]} (OV {football.overall(p)})")
    blocks = [
        ("text", f"Diziliş: {team['taktik']['dizilis']}\n\n" + "\n".join(lines)),
        ("text", "Yedekler: " + (", ".join(yedekler) if yedekler else "Yok")),
    ]
    await respond(
        interaction,
        f"{team['ad']} Kadrosu",
        blocks,
        accent="blue",
        subtitle="İLK 11",
    )


@bot.tree.command(name="takim-taktik", description="Takımın dizilişini ve taktiğini değiştir")
@app_commands.guild_only()
@app_commands.describe(takim="Takım adı", dizilis="Diziliş", stil="Oyun stili")
@app_commands.choices(
    dizilis=[app_commands.Choice(name=f"{k} ({v['DEF']}DEF-{v['ORT']}ORT-{v['FOR']}FOR)", value=k) for k, v in football.FORMATIONS.items()],
    stil=[app_commands.Choice(name=f"{v[0]}", value=k) for k, v in football.TACTICS.items()],
)
async def takim_taktik(
    interaction: discord.Interaction,
    takim: str,
    dizilis: app_commands.Choice[str],
    stil: app_commands.Choice[str],
):
    data = storage.load()
    team = football.find_team(data, interaction.guild.id, takim)
    if team is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı.")
    if not _takim_yetkili(interaction, team):
        return await hata(interaction, "Sadece takım başkanı taktik değiştirebilir.")
    team["taktik"]["dizilis"] = dizilis.value
    team["taktik"]["stil"] = stil.value
    storage.save(data)
    line = football.lineup(data, team)
    attack, mid, defense = football.strength(line, team["taktik"])
    await respond(
        interaction,
        "Taktik Güncellendi",
        [
            ("text", f"{team['ad']} takımı yeni dizilişe geçti: {dizilis.value} • {stil.name}"),
            (
                "fields",
                [
                    ("Diziliş", dizilis.value),
                    ("Stil", stil.name),
                    ("Hücum Gücü", f"{attack:.1f}"),
                    ("Orta Saha", f"{mid:.1f}"),
                    ("Defans", f"{defense:.1f}"),
                ],
            ),
        ],
        accent="green",
        subtitle="TAKTİK",
    )


@bot.tree.command(name="oyuncu-ekle", description="Takımına oyuncu ekle (başkan)")
@app_commands.guild_only()
@app_commands.describe(uye="Eklenecek üye", pozisyon="Oyuncunun pozisyonu")
@app_commands.choices(
    pozisyon=[app_commands.Choice(name=v, value=k) for k, v in football.POSITIONS.items()]
)
async def oyuncu_ekle(interaction: discord.Interaction, uye: discord.Member, pozisyon: app_commands.Choice[str]):
    guild = interaction.guild
    if guild is None:
        return await hata(interaction, "Bu komut sadece sunucularda çalışır.")
    if uye.bot:
        return await hata(interaction, "Botlar oyuncu olamaz.")
    data = storage.load()
    team = _yonetici_takimi(data, guild.id, interaction.user.id)
    if team is None:
        team = football.find_player_team(data, guild.id, interaction.user.id)
    if team is None:
        return await hata(interaction, "Önce bir takım kur ya da bir takıma katıl.")
    if not _takim_yetkili(interaction, team):
        return await hata(interaction, "Sadece takım başkanı oyuncu ekleyebilir.")
    if len(team["oyuncular"]) >= football.MAX_SQUAD:
        return await hata(interaction, f"Kadro dolu. En fazla {football.MAX_SQUAD} oyuncu olabilir.")
    mevcut = football.find_player_team(data, guild.id, uye.id)
    if mevcut is not None:
        if mevcut["slug"] == team["slug"]:
            return await hata(interaction, f"{uye.display_name} zaten takımında.")
        return await hata(interaction, f"{uye.display_name} şu an {mevcut['ad']} takımında. Transfer için /transfer-teklif kullan.")
    player = data["futbolcular"].get(str(uye.id))
    yeni = player is None
    if yeni:
        player = football.create_player(uye.id, uye.display_name, pozisyon.value)
        data["futbolcular"][str(uye.id)] = player
    else:
        player["ad"] = uye.display_name[:32]
    player["takim"] = team["slug"]
    player["lonca"] = str(guild.id)
    team["oyuncular"].append(str(uye.id))
    storage.save(data)
    rol_verildi = await _rol_ver(guild, team.get("rol"), uye)
    note = "Yeni futbolcu oluşturuldu." if yeni else "Mevcut futbolcu kadroya eklendi."
    if not yeni and player["pozisyon"] != pozisyon.value:
        note += f" Pozisyonu {football.POSITIONS[player['pozisyon']]} olarak kaldı."
    if not rol_verildi:
        note += " Takım rolü verilemedi (bot izinlerini kontrol et)."
    await respond(
        interaction,
        "Oyuncu Eklendi",
        [
            ("text", note),
            (
                "fields",
                [
                    ("Oyuncu", uye.display_name),
                    ("Takım", team["ad"]),
                    ("Pozisyon", football.POSITIONS[player["pozisyon"]]),
                    ("Genel", str(football.overall(player))),
                    ("Değer", football.money(player["deger"])),
                    ("Maaş", football.money(player["maas"]) + " / maç"),
                ],
            ),
        ],
        accent="green",
        subtitle="KADRO",
    )


@bot.tree.command(name="oyuncu-cikar", description="Oyuncuyu kadrodan çıkar (başkan)")
@app_commands.guild_only()
@app_commands.describe(uye="Çıkarılacak üye")
async def oyuncu_cikar(interaction: discord.Interaction, uye: discord.Member):
    guild = interaction.guild
    data = storage.load()
    team = _yonetici_takimi(data, guild.id, interaction.user.id)
    if team is None:
        return await hata(interaction, "Bir takımın başkanı değilsin.")
    if str(uye.id) not in team["oyuncular"]:
        return await hata(interaction, f"{uye.display_name} bu takımda değil.")
    try:
        player, team = football.release_player(data, guild.id, uye.id)
    except ValueError as exc:
        return await hata(interaction, str(exc))
    storage.save(data)
    await _rol_al(guild, team.get("rol"), uye)
    await respond(
        interaction,
        "Oyuncu Çıkarıldı",
        [("text", f"{player['ad']} {team['ad']} kadrosundan çıkarıldı ve serbest oyuncu oldu.")],
        accent="red",
        subtitle="KADRO",
    )


@bot.tree.command(name="takim-sil", description="Takımı rolü ve kanalıyla birlikte sil (yönetici)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
@app_commands.describe(takim="Silinecek takım")
async def takim_sil(interaction: discord.Interaction, takim: str):
    guild = interaction.guild
    if guild is None:
        return await hata(interaction, "Bu komut sadece sunucularda çalışır.")
    if not _yonetici(interaction):
        return await hata(interaction, "Bu komut için Sunucuyu Yönet yetkisi gerekir.")
    data = storage.load()
    team = football.find_team(data, guild.id, takim)
    if team is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı.")
    ad = team["ad"]
    for uid in team["oyuncular"]:
        p = data["futbolcular"].get(uid)
        if p:
            p["takim"] = None
            p["lonca"] = None
    football.teams(data, guild.id).pop(team["slug"], None)
    football.standings(data, guild.id).pop(team["slug"], None)
    storage.save(data)
    role = guild.get_role(int(team["rol"])) if str(team.get("rol", "")).isdigit() else None
    kanal = guild.get_channel(int(team["kanal"])) if str(team.get("kanal", "")).isdigit() else None
    if role is not None:
        try:
            await role.delete(reason="Takım silindi")
        except discord.HTTPException:
            pass
    if kanal is not None:
        try:
            await kanal.delete(reason="Takım silindi")
        except discord.HTTPException:
            pass
    await respond(
        interaction,
        "Takım Silindi",
        [("text", f"{ad} takımı silindi. Oyuncuları serbest kaldı.")],
        accent="red",
        subtitle="TAKIM SİLİNDİ",
    )


# ---------------------------------------------------------------- Futbolcu komutları


@bot.tree.command(name="antreman", description="Antrenman yap ve bir özelliğini geliştir (20 dk bekleme)")
@app_commands.describe(ozellik="Geliştirmek istediğin özellik")
@app_commands.choices(
    ozellik=[app_commands.Choice(name=football.ATTR_LABELS[k], value=k) for k in football.ATTR_KEYS]
)
async def antreman(interaction: discord.Interaction, ozellik: app_commands.Choice[str]):
    data = storage.load()
    player = data["futbolcular"].get(str(interaction.user.id))
    if player is None:
        return await hata(interaction, "Henüz futbolcu değilsin. Bir takım kurup /oyuncu-ekle ile kadroya gir.")
    before = football.overall(player)
    try:
        gained, new_value, ov = football.train(player, ozellik.value)
    except ValueError as exc:
        return await hata(interaction, str(exc))
    storage.save(data)
    label = football.ATTR_LABELS[ozellik.value]
    if gained:
        text = f"Antrenman iyi geçti! {label} +{gained} arttı."
        accent = "green"
    else:
        text = (
            f"Antrenman yaptın ama {label} bu sefer gelişmedi. "
            "Değer yükseldikçe gelişme şansı düşer, tekrar dene."
        )
        accent = "blue"
    await respond(
        interaction,
        "Antrenman",
        [
            ("text", text),
            (
                "fields",
                [
                    ("Özellik", f"{label} {new_value}"),
                    ("Genel", f"{ov} ({'+' if ov >= before else ''}{ov - before})"),
                    ("Değer", football.money(player["deger"])),
                    ("Maaş", football.money(player["maas"]) + " / maç"),
                ],
            ),
            ("text", "Sonraki antrenman için 20 dakika bekle. Sınır 99."),
        ],
        accent=accent,
        subtitle="ANTRENMAN",
    )


@bot.tree.command(name="penalti", description="Penaltı at (5 dk bekleme)")
@app_commands.describe(yon="Atacağın köşe")
@app_commands.choices(
    yon=[
        app_commands.Choice(name="Sol", value="sol"),
        app_commands.Choice(name="Orta", value="orta"),
        app_commands.Choice(name="Sağ", value="sag"),
    ]
)
async def penalti(interaction: discord.Interaction, yon: app_commands.Choice[str]):
    data = storage.load()
    player = data["futbolcular"].get(str(interaction.user.id))
    if player is None:
        return await hata(interaction, "Henüz futbolcu değilsin. Bir takım kurup /oyuncu-ekle ile kadroya gir.")
    try:
        res = football.penalty(player, yon.value)
    except ValueError as exc:
        return await hata(interaction, str(exc))
    storage.save(data)
    yon_ad = {"sol": "Sol", "orta": "Orta", "sag": "Sağ"}
    if res["gol"]:
        text = "GOL! Kaleciyi yanılttın, top ağlarda."
        accent = "green"
    else:
        text = f"Kaçtı! Kaleci {yon_ad[res['kaleci_yon']]} tarafına atladı ve kurtardı."
        accent = "red"
    blocks = [
        ("text", text),
        (
            "fields",
            [
                ("Atış", yon_ad[res["yon"]]),
                ("Kaleci", f"{yon_ad[res['kaleci_yon']]} (güç {res['kaleci']})"),
                ("Başarı", f"%{res['olasilik'] * 100:.0f}"),
                ("Genel", str(res["genel"])),
            ],
        ),
    ]
    if res["kazanilan"]:
        blocks.append(("text", "Penaltı golü Şut özelliğini +1 geliştirdi."))
    await respond(interaction, "Penaltı", blocks, accent=accent, subtitle="PENALTI")


@bot.tree.command(name="profil", description="Futbolcu profilini göster")
@app_commands.describe(uye="Profiline bakılacak üye (boşsa kendin)")
async def profil(interaction: discord.Interaction, uye: discord.Member = None):
    hedef = uye or interaction.user
    data = storage.load()
    player = data["futbolcular"].get(str(hedef.id))
    if player is None:
        return await hata(interaction, "Bu üye henüz futbolcu değil. Bir takım kurup /oyuncu-ekle ile kadroya gir.")
    team = football.find_team(data, interaction.guild.id, player.get("takim") or "") if interaction.guild else None
    st = player["istatistik"]
    fields = [
        ("Takım", team["ad"] if team else "Serbest"),
        ("Pozisyon", football.POSITIONS[player["pozisyon"]]),
        ("Genel", str(football.overall(player))),
        ("Değer", football.money(player["deger"])),
        ("Maaş", football.money(player["maas"]) + " / maç"),
        ("Maç", str(st.get("mac", 0))),
        ("Gol", str(st.get("gol", 0))),
        ("Asist", str(st.get("asist", 0))),
        ("Penaltı", f"{st.get('penalti_gol', 0)}/{st.get('penalti', 0)}"),
        ("Antrenman", str(player.get("antreman_sayisi", 0))),
    ]
    if player["pozisyon"] == "KL":
        fields.append(("Temiz Kale", str(st.get("temiz_kale", 0))))
        fields.append(("Kurtarış", str(st.get("kurtaris", 0))))
    keys = [k for k in football.ATTR_KEYS if k != "kaleci" or player["pozisyon"] == "KL"]
    attrs = " • ".join(f"{football.ATTR_LABELS[k]} {player['degerler'][k]}" for k in keys)
    await respond(
        interaction,
        f"{hedef.display_name}",
        [("fields", fields), ("text", "Özellikler\n" + attrs)],
        accent="blue",
        subtitle="FUTBOLCU PROFİLİ",
    )


@bot.tree.command(name="ver-deger", description="Bir oyuncunun özelliğini anında ayarla (yönetici)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(uye="Oyuncu", ozellik="Özellik", deger="Yeni değer (1-99)")
@app_commands.choices(
    ozellik=[app_commands.Choice(name=football.ATTR_LABELS[k], value=k) for k in football.ATTR_KEYS]
)
async def ver_deger(
    interaction: discord.Interaction,
    uye: discord.Member,
    ozellik: app_commands.Choice[str],
    deger: app_commands.Range[int, 1, 99],
):
    if interaction.guild is None or not _yonetici(interaction):
        return await hata(interaction, "Bu komut için Sunucuyu Yönet yetkisi gerekir.")
    data = storage.load()
    player = data["futbolcular"].get(str(uye.id))
    if player is None:
        return await hata(interaction, "Bu üye henüz futbolcu değil.")
    eski = player["degerler"][ozellik.value]
    player["degerler"][ozellik.value] = deger
    football.refresh_value(player)
    storage.save(data)
    await respond(
        interaction,
        "Değer Ayarlandı",
        [
            ("text", "Yeni değer hemen işlendi. Sonraki antrenman ve maçlarda geçerli."),
            (
                "fields",
                [
                    ("Oyuncu", player["ad"]),
                    ("Özellik", f"{football.ATTR_LABELS[ozellik.value]}: {eski} → {deger}"),
                    ("Genel", str(football.overall(player))),
                    ("Değer", football.money(player["deger"])),
                ],
            ),
        ],
        accent="green",
        subtitle="YETKİLİ İŞLEMİ",
    )


# ---------------------------------------------------------------- Transfer ve bütçe


@bot.tree.command(name="transfer-teklif", description="Başka takımın oyuncusuna transfer teklifi gönder")
@app_commands.guild_only()
@app_commands.describe(oyuncu="Almak istediğin futbolcu", takim="Senin takımın", ucret="Teklif (€)")
async def transfer_teklif(
    interaction: discord.Interaction,
    oyuncu: discord.Member,
    takim: str,
    ucret: app_commands.Range[int, 1000, 500000000],
):
    guild = interaction.guild
    data = storage.load()
    buyer = football.find_team(data, guild.id, takim)
    if buyer is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı. /takimlar yaz.")
    if buyer["sahip"] != interaction.user.id and not _yonetici(interaction):
        return await hata(interaction, "Sadece takım başkanı teklif verebilir.")
    seller = football.find_player_team(data, guild.id, oyuncu.id)
    if seller is None:
        return await hata(interaction, "Bu oyuncu serbest. /serbest-al ile bedelsiz kadrona kat.")
    if seller["slug"] == buyer["slug"]:
        return await hata(interaction, "Oyuncu zaten senin takımında.")
    player = data["futbolcular"].get(str(oyuncu.id))
    if player is None:
        return await hata(interaction, "Futbolcu kaydı bulunamadı.")
    if buyer.get("butce", 0) < ucret:
        return await hata(interaction, f"Bütçen yetmiyor. Bütçe: {football.money(buyer.get('butce', 0))}")
    if len(buyer["oyuncular"]) >= football.MAX_SQUAD:
        return await hata(interaction, f"Kadro dolu. En fazla {football.MAX_SQUAD} oyuncu olabilir.")
    await interaction.response.defer(ephemeral=True)
    kanal = guild.get_channel(int(seller["kanal"])) if str(seller.get("kanal", "")).isdigit() else None
    if kanal is None:
        kanal = interaction.channel
    view = TransferView(guild.id, str(oyuncu.id), seller["slug"], buyer["slug"], ucret, interaction.user.id)
    await kanala(
        kanal,
        "Transfer Teklifi",
        [
            (
                "text",
                f"**{buyer['ad']}** başkanı {interaction.user.display_name}, "
                f"**{player['ad']}** için **{football.money(ucret)}** teklif etti.\n\n"
                "Satıcı takım başkanı 5 dakika içinde cevap vermeli.",
            ),
            (
                "fields",
                [
                    ("Oyuncu", f"{player['ad']} (OV {football.overall(player)})"),
                    ("Pozisyon", football.POSITIONS[player["pozisyon"]]),
                    ("Değer", football.money(player["deger"])),
                    ("Teklif", football.money(ucret)),
                ],
            ),
        ],
        accent="purple",
        subtitle="SATICI TAKIM ONAYI",
        view=view,
        content=f"<@{seller['sahip']}>",
    )
    await interaction.followup.send(
        f"Teklif {seller['ad']} takım kanalına gönderildi: {kanal.mention}",
        ephemeral=True,
    )


@bot.tree.command(name="serbest-al", description="Serbest oyuncuyu takımına kat")
@app_commands.guild_only()
@app_commands.describe(oyuncu="Serbest oyuncu", takim="Senin takımın")
async def serbest_al(interaction: discord.Interaction, oyuncu: discord.Member, takim: str):
    guild = interaction.guild
    data = storage.load()
    buyer = football.find_team(data, guild.id, takim)
    if buyer is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı.")
    if buyer["sahip"] != interaction.user.id and not _yonetici(interaction):
        return await hata(interaction, "Sadece takım başkanı oyuncu alabilir.")
    try:
        player, buyer, bonus = football.sign_free_agent(data, guild.id, oyuncu.id, buyer["slug"])
    except ValueError as exc:
        return await hata(interaction, str(exc))
    storage.save(data)
    await _rol_ver(guild, buyer.get("rol"), oyuncu)
    await respond(
        interaction,
        "Oyuncu Alındı",
        [
            ("text", f"{player['ad']} bedelsiz olarak {buyer['ad']} kadrosuna katıldı."),
            (
                "fields",
                [
                    ("Oyuncu", f"{player['ad']} (OV {football.overall(player)})"),
                    ("Takım", buyer["ad"]),
                    ("İmza Parası", football.money(bonus)),
                    ("Kalan Bütçe", football.money(buyer["butce"])),
                    ("Maaş", football.money(player["maas"]) + " / maç"),
                ],
            ),
        ],
        accent="green",
        subtitle="SERBEST OYUNCU",
    )


@bot.tree.command(name="transfer-liste", description="Serbest oyuncuları listele")
async def transfer_liste(interaction: discord.Interaction):
    data = storage.load()
    rows = football.free_agents(data)
    if not rows:
        return await respond(
            interaction,
            "Serbest Oyuncular",
            [("text", "Şu an serbest oyuncu yok. Yeni oyuncular bir takıma girmediyse burada görünür.")],
            accent="purple",
            subtitle="SERBEST OYUNCULAR",
        )
    lines = []
    for i, p in enumerate(rows[:15], start=1):
        lines.append(
            f"{i}. {p['ad']} — {football.POSITIONS[p['pozisyon']]} | OV {football.overall(p)} | "
            f"Değer {football.money(p['deger'])}"
        )
    await respond(
        interaction,
        "Serbest Oyuncular",
        [
            ("text", "\n".join(lines)),
            ("text", "Almak için: /serbest-al oyuncu:@üye takim:takımın\nİmza parası = değerin üçte biri."),
        ],
        accent="purple",
        subtitle="SERBEST OYUNCULAR",
    )


@bot.tree.command(name="butce-ekle", description="Takım bütçesine para ekle (yönetici)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
@app_commands.describe(takim="Takım adı", miktar="Eklenecek miktar (€)")
async def butce_ekle(
    interaction: discord.Interaction,
    takim: str,
    miktar: app_commands.Range[int, 1000, 500000000],
):
    if interaction.guild is None or not _yonetici(interaction):
        return await hata(interaction, "Bu komut için Sunucuyu Yönet yetkisi gerekir.")
    data = storage.load()
    team = football.find_team(data, interaction.guild.id, takim)
    if team is None:
        return await hata(interaction, f"`{takim}` adında takım bulunamadı.")
    team["butce"] = team.get("butce", 0) + miktar
    storage.save(data)
    await respond(
        interaction,
        "Bütçe Eklendi",
        [
            ("text", f"{team['ad']} bütçesine {football.money(miktar)} eklendi."),
            ("fields", [("Takım", team["ad"]), ("Yeni bütçe", football.money(team["butce"]))]),
        ],
        accent="gold",
        subtitle="YETKİLİ İŞLEMİ",
    )


# ---------------------------------------------------------------- Canlı maç


def _live_embed(data, home, away, minute, lines, score, poss):
    e = _emoji(data, "ball")
    embed = discord.Embed(
        title=f"{e} CANLI MAÇ",
        description=f"⏱ Dakika **{minute}/90**\n\n" + ("\n".join(lines) if lines else "Oyun başladı..."),
        color=discord.Color.from_rgb(255, 200, 60),
    )
    embed.add_field(name=home["ad"], value=f"**{score[0]}**", inline=True)
    embed.add_field(name="Skor", value="⚽", inline=True)
    embed.add_field(name=away["ad"], value=f"**{score[1]}**", inline=True)
    embed.set_footer(text=f"Topla oynama: {home['ad']} %{poss[0]} - %{poss[1]} {away['ad']} • Abbys FC")
    return embed


def _event_text(ev, home, away):
    takim = home["ad"] if ev["taraf"] == 0 else away["ad"]
    if ev["tip"] == "gol":
        line = f"⚽ {ev['dk']}' GOL! {ev['oyuncu']} ({takim})"
        if ev.get("asist"):
            line += f" — Asist: {ev['asist']}"
        return line
    if ev["tip"] == "kurtaris":
        return f"🧤 {ev['dk']}' {ev['kaleci']} kurtardı! ({ev['oyuncu']} şutu, {takim})"
    if ev["tip"] == "sari":
        return f"🟨 {ev['dk']}' Sarı kart: {ev['oyuncu']} ({takim})"
    if ev["tip"] == "kirmizi":
        return f"🟥 {ev['dk']}' Kırmızı kart: {ev['oyuncu']} ({takim})"
    return None


async def _mac_yayini(guild, kanal, home_slug, away_slug, hizli):
    gid = guild.id
    tick = 1.0 if hizli else football.TICK_SECONDS
    try:
        data = storage.load()
        all_teams = football.teams(data, gid)
        home = all_teams.get(home_slug)
        away = all_teams.get(away_slug)
        if home is None or away is None:
            return
        result = football.simulate(data, home, away)
        poss = [50, 50]
        live = await kanal.send(embed=_live_embed(data, home, away, 0, [], [0, 0], poss))
        lines = []
        for item in result["timeline"]:
            await asyncio.sleep(tick)
            for ev in item["events"]:
                line = _event_text(ev, home, away)
                if line:
                    lines.append(line)
            lines = lines[-12:]
            poss = item["poss"]
            if item["dk"] == 45:
                lines.append("⏸ İlk yarı bitti.")
            if item["dk"] == 90:
                lines.append("🏁 Maç bitti.")
            try:
                await live.edit(embed=_live_embed(data, home, away, item["dk"], lines, item["score"], poss))
            except discord.HTTPException:
                pass

        # Sonucu kaydet
        fresh = storage.load()
        fresh_teams = football.teams(fresh, gid)
        h2 = fresh_teams.get(home_slug)
        a2 = fresh_teams.get(away_slug)
        if h2 is None or a2 is None:
            return
        info = football.apply_match(fresh, gid, result, h2, a2)
        storage.save(fresh)
        await _sonuc_gonder(guild, fresh, kanal, h2, a2, result, info)
    except Exception as exc:
        print("mac hatasi:", repr(exc))
        try:
            await kanal.send("Maç sırasında bir hata oldu. Konsoldaki hataya bak.")
        except Exception:
            pass
    finally:
        aktif_maclar.pop(gid, None)


async def _sonuc_gonder(guild, data, komut_kanali, home, away, result, info):
    stats = result["stats"]
    sh, sa = result["score"]
    e = _emoji(data, "trophy")
    goal_lines = []
    for g in result["goals"]:
        takim = home["ad"] if g["taraf"] == 0 else away["ad"]
        line = f"{g['dk']}' {g['oyuncu']['ad']} ({takim})"
        if g["asist"]:
            line += f" — Asist: {g['asist']['ad']}"
        goal_lines.append(line)
    if not goal_lines:
        goal_lines.append("Gol yok.")
    blocks = [
        ("text", "Goller\n" + "\n".join(goal_lines)),
        (
            "fields",
            [
                ("Topla Oynama", f"%{result['timeline'][-1]['poss'][0]} - %{result['timeline'][-1]['poss'][1]}"),
                ("Şut", f"{stats['shots'][0]} - {stats['shots'][1]}"),
                ("İsabetli Şut", f"{stats['on'][0]} - {stats['on'][1]}"),
                ("Kurtarış", f"{stats['saves'][0]} - {stats['saves'][1]}"),
                ("Korner", f"{stats['corners'][0]} - {stats['corners'][1]}"),
                ("Faul", f"{stats['fouls'][0]} - {stats['fouls'][1]}"),
                ("Sarı Kart", f"{stats['yellow'][0]} - {stats['yellow'][1]}"),
                ("Kırmızı Kart", f"{stats['red'][0]} - {stats['red'][1]}"),
            ],
        ),
    ]
    if info["growth"]:
        blocks.append(
            ("text", "Gelişim: " + ", ".join(f"{ad} +1 {attr}" for ad, attr in info["growth"][:8]))
        )
    blocks.append(
        (
            "text",
            f"Bütçe: {home['ad']} {football.money(home.get('butce', 0))} • "
            f"{away['ad']} {football.money(away.get('butce', 0))}",
        )
    )
    cfg = _cfg(data, guild.id)
    hedef = guild.get_channel(int(cfg["sonuc_kanali"])) if str(cfg.get("sonuc_kanali", "")).isdigit() else None
    if hedef is None:
        hedef = komut_kanali
    try:
        await kanala(
            hedef,
            f"{home['ad']} {sh} - {sa} {away['ad']}",
            blocks,
            accent="gold",
            subtitle="MAÇ SONUCU",
            content=f"{e} Maç sonucu: **{home['ad']} {sh} - {sa} {away['ad']}**",
        )
    except Exception as exc:
        print("sonuc gonderilemedi:", repr(exc))


@bot.tree.command(name="mac", description="Takımınla canlı maç oyna (1 maç dakikası = 10 saniye)")
@app_commands.guild_only()
@app_commands.describe(rakip="Rakip takım", taktik="Maçtaki taktiğin", hizli="Hızlı maç: 1 dakika = 1 saniye")
@app_commands.choices(
    taktik=[app_commands.Choice(name=v[0], value=k) for k, v in football.TACTICS.items()]
)
async def mac(
    interaction: discord.Interaction,
    rakip: str,
    taktik: app_commands.Choice[str] = None,
    hizli: bool = False,
):
    guild = interaction.guild
    if guild is None:
        return await hata(interaction, "Bu komut sadece sunucularda çalışır.")
    data = storage.load()
    benim = football.find_player_team(data, guild.id, interaction.user.id)
    if benim is None:
        benim = _yonetici_takimi(data, guild.id, interaction.user.id)
    if benim is None:
        return await hata(interaction, "Bir takımda değilsin. Önce takım kur ya da kadroya gir.")
    if not _takim_yetkili(interaction, benim):
        return await hata(interaction, "Maçı sadece takım başkanı başlatabilir.")
    karsi = football.find_team(data, guild.id, rakip)
    if karsi is None:
        return await hata(interaction, f"`{rakip}` adında rakip takım bulunamadı. /takimlar yaz.")
    if karsi["slug"] == benim["slug"]:
        return await hata(interaction, "Kendi takımınla maç yapamazsın.")
    if guild.id in aktif_maclar:
        ev, dep = aktif_maclar[guild.id]
        return await hata(interaction, f"Sunucuda şu an canlı maç var: {ev} - {dep}. Bitmesini bekle.")
    if taktik is not None and benim["taktik"]["stil"] != taktik.value:
        benim["taktik"]["stil"] = taktik.value
        storage.save(data)
    aktif_maclar[guild.id] = (benim["slug"], karsi["slug"])
    await interaction.response.defer(ephemeral=True)
    sure = "1 dakika = 1 saniye" if hizli else "1 dakika = 10 saniye"
    await interaction.followup.send(
        f"Maç başladı: **{benim['ad']} - {karsi['ad']}** ({sure}). Canlı anlatım {interaction.channel.mention} kanalında.",
        ephemeral=True,
    )
    asyncio.create_task(_mac_yayini(guild, interaction.channel, benim["slug"], karsi["slug"], hizli))


# ---------------------------------------------------------------- Lig, ödüller, sezon


@bot.tree.command(name="lig-tablosu", description="Lig puan tablosunu göster")
@app_commands.guild_only()
async def lig_tablosu(interaction: discord.Interaction):
    data = storage.load()
    rows = football.standings_sorted(data, interaction.guild.id)
    if not rows:
        return await respond(
            interaction,
            "Lig Tablosu",
            [("text", "Henüz maç oynanmadı. İlk maçı /mac ile başlat.")],
            accent="gold",
            subtitle="PUAN TABLOSU",
        )
    table_rows = []
    for slug, row, points, avg in rows:
        team = football.teams(data, interaction.guild.id).get(slug)
        ad = team["ad"] if team else slug
        table_rows.append((ad, f"{row['g']}G {row['b']}B {row['m']}M • {row['a']}:{row['y']} • AV {avg:+d}", points))
    png = render.table_image("LİG TABLOSU", table_rows, accent="gold", subtitle="ABBYS LİG", unit="puan")
    await interaction.response.defer()
    file = discord.File(io.BytesIO(png), filename="tablo.png")
    embed = discord.Embed(color=discord.Color.from_rgb(255, 200, 60))
    embed.set_image(url="attachment://tablo.png")
    await interaction.followup.send(embed=embed, file=file)


@bot.tree.command(name="gol-kralligi", description="Gol krallığı sıralaması")
async def gol_kralligi(interaction: discord.Interaction):
    data = storage.load()
    rows = football.top_scorers(data)
    await _odul_gonder(interaction, data, "GOL KRALLIĞI", rows, "gol", "gold", lambda p, t: f"{t} • OV {football.overall(p)}")


@bot.tree.command(name="asist-kralligi", description="Asist krallığı sıralaması")
async def asist_kralligi(interaction: discord.Interaction):
    data = storage.load()
    rows = football.top_assists(data)
    await _odul_gonder(interaction, data, "ASİST KRALLIĞI", rows, "asist", "blue", lambda p, t: f"{t} • OV {football.overall(p)}")


@bot.tree.command(name="altin-elden", description="Altın Eldiven sıralaması (kaleciler)")
async def altin_elden(interaction: discord.Interaction):
    data = storage.load()
    rows = football.golden_glove(data)
    await _odul_gonder(
        interaction, data, "ALTIN ELDİVEN", rows, "temiz kale", "green",
        lambda p, t: f"{t} • {p['istatistik'].get('kurtaris', 0)} kurtarış",
    )


@bot.tree.command(name="ballondor", description="Ballon d'Or sıralaması")
async def ballondor(interaction: discord.Interaction):
    data = storage.load()
    rows = football.ballon_dor(data)
    if not rows:
        return await respond(
            interaction,
            "Ballon d'Or",
            [("text", "Henüz maç oynayan futbolcu yok. Maçlar oynandıkça puanlar oluşur.")],
            accent="purple",
            subtitle="BALLON D'OR",
        )
    table_rows = [(p["ad"], f"{t} • {p['istatistik'].get('gol', 0)} gol {p['istatistik'].get('asist', 0)} asist", score) for p, t, score in rows]
    await _tablo_gonder(interaction, "BALLON D'OR", table_rows, "purple", "puan")


async def _odul_gonder(interaction, data, baslik, rows, birim, accent, alt_yazi):
    if not rows:
        return await respond(
            interaction,
            baslik,
            [("text", "Henüz veri yok. Maçlar oynandıkça sıralama oluşur.")],
            accent=accent,
            subtitle=baslik,
        )
    table_rows = []
    for p, team in rows:
        deger = p["istatistik"].get({"gol": "gol", "asist": "asist", "temiz kale": "temiz_kale"}[birim], 0)
        table_rows.append((p["ad"], alt_yazi(p, team), deger))
    await _tablo_gonder(interaction, baslik, table_rows, accent, birim)


async def _tablo_gonder(interaction, baslik, rows, accent, birim):
    await interaction.response.defer()
    png = render.table_image(baslik, rows, accent=accent, subtitle="ABBYS FC", unit=birim)
    file = discord.File(io.BytesIO(png), filename="odul.png")
    embed = discord.Embed(color=discord.Color.from_rgb(*render.ACCENTS.get(accent, render.ACCENTS["gold"])))
    embed.set_image(url="attachment://odul.png")
    await interaction.followup.send(embed=embed, file=file)


@bot.tree.command(name="sezon-sifirla", description="Sezon istatistiklerini ve ligi sıfırla (yönetici)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
async def sezon_sifirla(interaction: discord.Interaction):
    if interaction.guild is None or not _yonetici(interaction):
        return await hata(interaction, "Bu komut için Sunucuyu Yönet yetkisi gerekir.")
    data = storage.load()
    football.reset_season(data, interaction.guild.id)
    storage.save(data)
    await respond(
        interaction,
        "Sezon Sıfırlandı",
        [
            ("text", "Lig puanları, maç geçmişi ve gol/asist gibi istatistikler sıfırlandı. "
                     "Oyuncu değerleri, bütçeler ve takımlar korundu."),
        ],
        accent="gold",
        subtitle="YENİ SEZON",
    )


# ---------------------------------------------------------------- Hata yönetimi


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandInvokeError):
        error = error.original
    if isinstance(error, app_commands.MissingPermissions):
        text = "Bu komut için yetkin yok."
    elif isinstance(error, app_commands.CheckFailure):
        text = "Bu komutu burada kullanamazsın."
    elif isinstance(error, app_commands.CommandOnCooldown):
        text = f"Komut bekleme süresinde. {int(error.retry_after)} saniye sonra dene."
    else:
        print("komut hatasi:", repr(error))
        text = "Bir hata oluştu. Konsoldaki hataya bak."
    try:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await hata(interaction, text)
    except Exception:
        pass


# ---------------------------------------------------------------- Kurulum ve çalıştırma


async def setup_hook():
    try:
        synced = await bot.tree.sync()
        print(f"slash komutlari esitlendi: {len(synced)} komut")
    except Exception as exc:
        print("slash komutlari esitlenemedi:", repr(exc))


bot.setup_hook = setup_hook


def main():
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN ortam değişkeni yok. Bot tokenini ayarla.")
    bot.run(token)


if __name__ == "__main__":
    main()
