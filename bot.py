"""Abyss SMP Discord botu: sunucu bilgisi, duyuru, destek talebi ve oyun."""

import io
import os
import random
import time

import discord
from discord.ext import commands

import game
import render
import storage

PREFIX = "!"
EMBED_COLOR = discord.Color.from_rgb(88, 101, 242)
SPAWN_CHANCE = 0.03

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# Kanal ID -> {"animal", "rarity", "expires"}
spawns = {}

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


def ok(text):
    return discord.Embed(description=text, color=discord.Color.green())


def err(text):
    return discord.Embed(description=text, color=discord.Color.red())


def info_embed(title, text):
    return discord.Embed(title=title, description=text, color=EMBED_COLOR)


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
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, attach_files=True
        ),
        me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, manage_channels=True
        ),
    }
    name = "talep-" + "".join(c for c in interaction.user.name.lower() if c.isalnum() or c in "-_")[:80]
    try:
        channel = await guild.create_text_channel(name, overwrites=overwrites, reason="Destek talebi")
    except discord.Forbidden:
        return await interaction.followup.send("Kanal açamadım. Bot yetkilerini kontrol et.", ephemeral=True)
    tickets[str(channel.id)] = {"user": interaction.user.id, "created": int(time.time())}
    storage.save(data)
    embed = discord.Embed(
        title="🎫 Destek Talebi",
        description=(
            f"{interaction.user.mention} yardımını buraya yaz. Yetkililer en kısa sürede cevap verecek.\n\n"
            "Talebi kapatmak için aşağıdaki butona bas."
        ),
        color=EMBED_COLOR,
    )
    await channel.send(content="@everyone", embed=embed, view=TicketCloseView())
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


# ---------------------------------------------------------------- Bot olayları


@bot.event
async def on_ready():
    print(f"{bot.user} olarak giriş yapıldı.")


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
    embed = discord.Embed(
        title="🐾 Vahşi bir hayvan belirdi!",
        description=(
            f"{r['emoji']} **{name}** ({r['label']})\n"
            f"Yakalamak için `!yakala` yaz.\n"
            f"⏳ {game.SPAWN_TTL} saniye içinde yakala!"
        ),
        color=EMBED_COLOR,
    )
    await message.channel.send(embed=embed)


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
    embed = discord.Embed(title="Abyss SMP Botu", description="Komutlar (`!` öneki ile):", color=EMBED_COLOR)
    embed.add_field(
        name="📖 Sunucu",
        value=(
            "`!sunucu` - Sunucu bilgisi\n"
            "`!kurallar` - Sunucu kuralları\n"
            "`!duyuru <metin>` - Duyuru gönder (yetkili)\n"
            "`!ayarla <ip|surum|aciklama> <değer>` - Sunucu bilgisini ayarla (yetkili)\n"
            "`!ticket-panel` - Destek paneli gönder (yetkili)"
        ),
        inline=False,
    )
    embed.add_field(
        name="🎮 Oyun",
        value=(
            "`!yakala` - Beliren hayvanı yakala\n"
            "`!gunluk` - Günlük 500 altın\n"
            "`!calis` - Çalış ve altın kazan\n"
            "`!cuzdan [@üye]` - Altın miktarı\n"
            "`!ver @üye <miktar>` - Altın ver\n"
            "`!yazitura <miktar> [yazi|tura]` - Yazı tura oyna\n"
            "`!market` - Market\n"
            "`!satin-al tuzak` - Tuzak al (kaçan hayvanı yakalar)\n"
            "`!envanter [@üye]` - Envanter\n"
            "`!koleksiyon [@üye]` - Yakalanan hayvanlar\n"
            "`!sat <hayvan>` - Hayvan sat\n"
            "`!profil [@üye]` - Oyuncu profili\n"
            "`!liderlik` - Altın sıralaması"
        ),
        inline=False,
    )
    await ctx.send(embed=embed)


# ---------------------------------------------------------------- Sunucu komutları


@bot.command(name="sunucu")
async def sunucu(ctx):
    config = storage.load()["sunucular"].get(str(ctx.guild.id), {}) if ctx.guild else {}
    embed = discord.Embed(
        title=config.get("ad", "Abyss SMP"),
        description=config.get("aciklama", "Abyss SMP Minecraft sunucusu."),
        color=EMBED_COLOR,
    )
    embed.add_field(name="🌐 IP", value=config.get("ip", "Ayarlanmadı (`!ayarla ip <adres>`)"), inline=True)
    embed.add_field(name="🧩 Sürüm", value=config.get("surum", "1.21"), inline=True)
    embed.add_field(name="👥 Üye", value=str(ctx.guild.member_count) if ctx.guild else "-", inline=True)
    await ctx.send(embed=embed)


@bot.command(name="kurallar")
async def kurallar(ctx):
    lines = "\n\n".join(
        f"🔹 **{i}. {title}**\n{text}" for i, (title, text) in enumerate(RULES, start=1)
    )
    embed = info_embed("📜 Sunucu Kuralları", lines)
    embed.set_footer(text="Kurallara uymayan oyuncular cezalandırılır.")
    await ctx.send(embed=embed)


@bot.command(name="duyuru")
@commands.has_permissions(manage_guild=True)
async def duyuru(ctx, *, metin):
    embed = discord.Embed(title="📢 Duyuru", description=metin, color=EMBED_COLOR)
    embed.set_footer(text=f"Yetkili: {ctx.author.display_name}")
    embed.timestamp = discord.utils.utcnow()
    await ctx.send(embed=embed)


@bot.command(name="ayarla")
@commands.has_permissions(manage_guild=True)
async def ayarla(ctx, anahtar: str, *, deger):
    keys = {"ip": "ip", "surum": "surum", "sürüm": "surum", "aciklama": "aciklama", "açıklama": "aciklama", "ad": "ad"}
    key = keys.get(anahtar.strip().casefold())
    if not key:
        return await ctx.send(embed=err("Geçersiz ayar. Seçenekler: `ip`, `surum`, `aciklama`, `ad`"))
    data = storage.load()
    data["sunucular"].setdefault(str(ctx.guild.id), {})[key] = deger.strip()
    storage.save(data)
    await ctx.send(embed=ok(f"`{key}` ayarı kaydedildi: {deger.strip()}"))


@bot.command(name="ticket-panel", aliases=["ticketpanel"])
@commands.has_permissions(manage_guild=True)
async def ticket_panel(ctx):
    embed = discord.Embed(
        title="🛠 Destek Sistemi",
        description="Yardım mı lazım? Aşağıdaki butona bas. Bot senin için özel bir kanal açar.",
        color=EMBED_COLOR,
    )
    await ctx.send(embed=embed, view=TicketPanelView())


# ---------------------------------------------------------------- Oyun komutları


@bot.command(name="yakala", aliases=["catch"])
async def yakala(ctx):
    now = time.time()
    spawn = spawns.get(ctx.channel.id)
    if not spawn or spawn["expires"] < now:
        spawns.pop(ctx.channel.id, None)
        return await ctx.send(embed=err("Bu kanalda yakalanacak hayvan yok. Biraz sohbet et, hayvan belirebilir."))
    data = storage.load()
    animal = spawn["animal"]
    try:
        success, used_trap = game.catch_attempt(data, ctx.author.id, animal)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    rarity = game.ANIMAL_INFO[animal][0]
    label = game.RARITIES[rarity]["label"]
    if success:
        spawns.pop(ctx.channel.id, None)
        storage.save(data)
        text = f"🎉 {ctx.author.mention} **{animal}** yakaladı! ({label})"
        if used_trap:
            text += "\n🪤 Tuzak kullanıldı."
        embed = discord.Embed(description=text, color=discord.Color.green())
        await ctx.send(embed=embed)
    else:
        storage.save(data)
        await ctx.send(embed=err(f"Kaçtı! **{animal}** ({label}) hâlâ burada. Tekrar dene."))


@bot.command(name="gunluk", aliases=["daily"])
async def gunluk(ctx):
    data = storage.load()
    try:
        reward = game.daily(data, ctx.author.id)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    storage.save(data)
    await ctx.send(embed=ok(f"🎁 Günlük ödülün: **{reward} altın**! Toplam altının: {game.get_player(data, ctx.author.id)['altin']}"))


@bot.command(name="calis", aliases=["work"])
async def calis(ctx):
    data = storage.load()
    try:
        reward = game.work(data, ctx.author.id)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await ctx.send(embed=ok(f"⛏️ Çalıştın ve **{reward} altın** kazandın! Toplam altının: {player['altin']}"))


@bot.command(name="cuzdan", aliases=["bakiye", "bal"])
async def cuzdan(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    embed = discord.Embed(title=f"{uye.display_name} cüzdanı", color=EMBED_COLOR)
    embed.add_field(name="💰 Altın", value=str(player["altin"]), inline=True)
    embed.add_field(name="🪤 Tuzak", value=str(player["tuzak"]), inline=True)
    embed.add_field(name="🐾 Hayvan", value=str(game.collection_count(player)), inline=True)
    await ctx.send(embed=embed)


@bot.command(name="ver", aliases=["give"])
async def ver(ctx, uye: discord.Member, miktar: int):
    if uye.bot:
        return await ctx.send(embed=err("Botlara altın veremezsin."))
    data = storage.load()
    try:
        game.give(data, ctx.author.id, uye.id, miktar)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    storage.save(data)
    await ctx.send(embed=ok(f"{ctx.author.mention}, {uye.mention} adlı üyeye **{miktar} altın** verdi."))


@bot.command(name="yazitura", aliases=["kumar", "bet"])
async def yazitura(ctx, miktar: int, tahmin: str = None):
    data = storage.load()
    try:
        won, result = game.bet(data, ctx.author.id, miktar, tahmin)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    if won:
        text = f"🪙 Sonuç: **{result}**. Kazandın! **+{miktar} altın**. Cüzdanın: {player['altin']}"
        await ctx.send(embed=ok(text))
    else:
        text = f"🪙 Sonuç: **{result}**. Kaybettin! **-{miktar} altın**. Cüzdanın: {player['altin']}"
        await ctx.send(embed=err(text))


@bot.command(name="market")
async def market(ctx):
    embed = info_embed(
        "🛒 Market",
        f"**🪤 Tuzak** - {game.TRAP_COST} altın\n"
        "Yakalama denemende hayvan kaçarsa tuzak devreye girer ve hayvanı yakalarsın.\n"
        "Satın almak için: `!satin-al tuzak`",
    )
    embed.set_footer(text="Hayvanlarını `!sat <hayvan>` ile altına çevirebilirsin.")
    await ctx.send(embed=embed)


@bot.command(name="satin-al", aliases=["satinal"])
async def satin_al(ctx, esya: str):
    if esya.strip().casefold() not in ("tuzak", "trap"):
        return await ctx.send(embed=err("Bu eşya markette yok. `!market` yaz."))
    data = storage.load()
    try:
        count = game.buy_trap(data, ctx.author.id)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    storage.save(data)
    await ctx.send(embed=ok(f"🪤 Tuzak aldın! Elindeki tuzak: **{count}**"))


@bot.command(name="envanter", aliases=["env"])
async def envanter(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    embed = discord.Embed(title=f"{uye.display_name} envanteri", color=EMBED_COLOR)
    embed.add_field(name="🪤 Tuzak", value=str(player["tuzak"]), inline=True)
    embed.add_field(name="🐾 Hayvan", value=str(game.collection_count(player)), inline=True)
    embed.add_field(name="💎 Koleksiyon değeri", value=f"{game.collection_value(player)} altın", inline=True)
    await ctx.send(embed=embed)


@bot.command(name="koleksiyon", aliases=["hayvanlar"])
async def koleksiyon(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    if not player["hayvanlar"]:
        return await ctx.send(embed=err("Koleksiyon boş. `!yakala` ile hayvan yakala."))
    lines = []
    for rarity in game.RARITIES:
        names = [n for n in player["hayvanlar"] if game.ANIMAL_INFO[n][0] == rarity]
        if not names:
            continue
        names.sort(key=lambda n: -game.ANIMAL_INFO[n][1])
        entries = ", ".join(f"{n} x{player['hayvanlar'][n]}" for n in names)
        lines.append(f"{game.RARITIES[rarity]['emoji']} **{game.RARITIES[rarity]['label']}:** {entries}")
    embed = discord.Embed(title=f"{uye.display_name} koleksiyonu", description="\n".join(lines), color=EMBED_COLOR)
    embed.set_footer(text=f"Toplam değer: {game.collection_value(player)} altın")
    await ctx.send(embed=embed)


@bot.command(name="sat", aliases=["sell"])
async def sat(ctx, hayvan: str):
    data = storage.load()
    try:
        name, value = game.sell(data, ctx.author.id, hayvan)
    except ValueError as e:
        return await ctx.send(embed=err(str(e)))
    storage.save(data)
    player = game.get_player(data, ctx.author.id)
    await ctx.send(embed=ok(f"**{name}** sattın ve **{value} altın** kazandın. Cüzdanın: {player['altin']}"))


@bot.command(name="profil")
async def profil(ctx, uye: discord.Member = None):
    uye = uye or ctx.author
    data = storage.load()
    player = game.get_player(data, uye.id)
    embed = discord.Embed(title=f"{uye.display_name} profili", color=EMBED_COLOR)
    embed.set_thumbnail(url=uye.display_avatar.url)
    embed.add_field(name="💰 Altın", value=str(player["altin"]), inline=True)
    embed.add_field(name="🐾 Hayvan", value=str(game.collection_count(player)), inline=True)
    embed.add_field(name="💎 Koleksiyon değeri", value=f"{game.collection_value(player)} altın", inline=True)
    embed.add_field(name="🪤 Tuzak", value=str(player["tuzak"]), inline=True)
    embed.set_footer(text=str(uye))
    await ctx.send(embed=embed)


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
        return await ctx.send(embed=err("Henüz kimsenin altını yok. `!gunluk` ile başla."))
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
        return await ctx.send(embed=info_embed("🏆 Altın Sıralaması", "\n".join(lines)))
    file = discord.File(io.BytesIO(png), filename="siralama.png")
    embed = discord.Embed(title="🏆 Altın Sıralaması", color=EMBED_COLOR)
    embed.set_image(url="attachment://siralama.png")
    embed.set_footer(text="Abbys SMP • !liderlik")
    await ctx.send(embed=embed, file=file)


# ---------------------------------------------------------------- Hata yönetimi


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(embed=err("Eksik bilgi var. Komutları görmek için `!yardim` yaz."))
    elif isinstance(error, commands.BadArgument):
        await ctx.send(embed=err("Bir bilgi yanlış. Komutları görmek için `!yardim` yaz."))
    elif isinstance(error, commands.MissingPermissions):
        await ctx.send(embed=err("Bu komut için yetkin yok."))
    elif isinstance(error, commands.NoPrivateMessage):
        await ctx.send(embed=err("Bu komut sadece sunucularda çalışır."))
    else:
        raise error


async def setup_hook():
    bot.add_view(TicketPanelView())
    bot.add_view(TicketCloseView())


bot.setup_hook = setup_hook


def main():
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN ortam değişkeni yok. Bot tokenini ayarla.")
    bot.run(token)


if __name__ == "__main__":
    main()
