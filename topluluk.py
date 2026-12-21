"""Topluluk botu: anket, şaka, bilgi yarışması ve etkinlik hatırlatma.

Abbys FC botundan ayrıdır. Kendi token'ı (TOPLULUK_TOKEN) ve kendi veri dosyası
(topluluk_data.json) vardır. Bütün komut cevapları PNG resim olarak gönderilir.
"""

import asyncio
import io
import json
import os
import random
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

import render

FOOTER = "Topluluk Botu"
DATA_FILE = Path(__file__).parent / "topluluk_data.json"
TZ = timezone(timedelta(hours=3))  # Türkiye saati (UTC+3)
PNG_ADI = "topluluk.png"

# ------------------------------------------------------------------ Yardımcılar


def veri_yukle():
    if DATA_FILE.exists():
        try:
            with DATA_FILE.open(encoding="utf-8") as f:
                veri = json.load(f)
        except (OSError, ValueError):
            veri = {}
    else:
        veri = {}
    veri.setdefault("etkinlikler", {})
    veri.setdefault("anketler", {})
    return veri


def veri_kaydet(veri):
    with DATA_FILE.open("w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)


def tr_saat(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M")


def yetkili_mi(interaction):
    uye = interaction.user
    return isinstance(uye, discord.Member) and uye.guild_permissions.manage_guild


# ------------------------------------------------------------------ İçerik


SAKALAR = [
    "Doktor hastaya sordu: 'Sigara içiyor musunuz?' Hasta: 'Hayır, ben sadece yanıyorum.'",
    "Bilgisayarım çok yavaşladı. Meğer içine yavaş şarkılar indirmişim.",
    "Matematik sınavında sordular: 'İki elma alsam?' Cevap: 'O zaman elmayı bölmeyin.'",
    "Balık hafızası varmış bende. Az önce ne konuştuğumuzu unuttum ama balık güzelmiş.",
    "Kediye sordum: 'Neden klavyenin üstünde yatıyorsun?' Dedi ki: 'Sıcak, sen de dene.'",
    "Bir tabakta iki kişilik yemek varmış. Ben de tek başıma ikisini de yedim, sorun bitti.",
    "Rüyamda sınavda uyuyordum. Uyanınca sınavdaydım, hâlâ uyuyordum.",
    "Arkadaşım saat 3'te buluşalım dedi. Ben de saat 4'te gittim, o saat 5'te geldi. Herkes mutlu.",
    "Wi-Fi şifresini sordum: 'Söylemem, güvenlik.' Ben de sormadım, zaten sinyal iyiydi.",
    "Kitap okumayı çok severim. Hele birini okumaya başlayınca en sevdiğim kısım son sayfası.",
    "Bugün bir kuş gördüm, bana baktı. Ben de ona baktım. İkimiz de işimizi bilmiyorduk.",
    "Spor yapmaya karar verdim. Karar vermek 2 saat sürdü, yoruldum, oturdum.",
    "Buzdolabı bozuldu, tamirci çağırdım. Meğer fiş takılı değilmiş. Usta da bunu 1 dakikada buldu.",
    "Patron: 'Erken geldin, saat 9.' Ben: 'Yataktan kalkınca erken oluyor.'",
    "Arkadaşım 'Kısa yoldan gidelim' dedi. En uzun gezintimizdi."""
]

SORULAR = [
    ("Türkiye'nin başkenti neresidir?", ["İstanbul", "Ankara", "İzmir", "Bursa"], 1),
    ("Bir yılda kaç ay vardır?", ["10", "11", "12", "13"], 2),
    ("Güneş sistemindeki en büyük gezegen hangisidir?", ["Dünya", "Mars", "Satürn", "Jüpiter"], 3),
    ("İnsan vücudundaki en büyük organ hangisidir?", ["Karaciğer", "Deri", "Kalp", "Akciğer"], 1),
    ("Su normalde kaç derecede kaynar?", ["50", "80", "100", "150"], 2),
    ("Fatih Sultan Mehmet İstanbul'u hangi yılda aldı?", ["1453", "1071", "1299", "1520"], 0),
    ("Aşağıdakilerden hangisi bir ülke değildir?", ["Norveç", "İzlanda", "Sibirya", "Portekiz"], 2),
    ("Bir saatin kaç saniye vardır?", ["1200", "2400", "3600", "6000"], 2),
    ("Dünyanın en büyük okyanusu hangisidir?", ["Atlas", "Pasifik", "Hint", "Arktik"], 1),
    ("Suyun kimyasal formülü nedir?", ["CO2", "O2", "H2O", "NaCl"], 2),
    ("Bir üçgenin iç açıları toplamı kaçtır?", ["90", "180", "270", "360"], 1),
    ("Hangi hayvan memelidir?", ["Köpekbalığı", "Yunus", "Penguen", "Timsah"], 1),
    ("Türkçede kaç ünlü harf vardır?", ["6", "7", "8", "9"], 2),
    ("İstiklal Marşı'nı kim yazdı?", ["Mehmet Akif Ersoy", "Yahya Kemal", "Nazım Hikmet", "Orhan Veli"], 0),
    ("Bir asır kaç yıldır?", ["10", "50", "100", "1000"], 2),
    ("Gökkuşağında kaç renk vardır?", ["5", "6", "7", "8"], 2),
    ("Dünyanın en yüksek dağı hangisidir?", ["Ağrı Dağı", "Everest", "Alpler", "Kilimanjaro"], 1),
    ("Bir gün kaç saattir?", ["12", "20", "24", "30"], 2),
]


# ------------------------------------------------------------------ Resimli cevap


async def _gonder(gonder, baslik, bloklar, accent="blue", view=None, ephemeral=None):
    renk = discord.Color.from_rgb(*render.ACCENTS.get(accent, render.ACCENTS["blue"]))
    kwargs = {}
    if view is not None:
        kwargs["view"] = view
    if ephemeral is not None:
        kwargs["ephemeral"] = ephemeral
    try:
        png = render.card_image(baslik, bloklar, accent=accent, subtitle="TOPLULUK", footer=FOOTER)
    except Exception as hata_exc:
        print("resim olusturulamadi:", repr(hata_exc))
        parcalar = []
        for blok in bloklar:
            if blok[0] == "text":
                parcalar.append(blok[1])
            elif blok[0] == "fields":
                parcalar.extend(f"**{k}:** {v}" for k, v in blok[1])
        embed = discord.Embed(title=baslik, description="\n\n".join(parcalar)[:4000], color=renk)
        return await gonder(embed=embed, **kwargs)
    dosya = discord.File(io.BytesIO(png), filename=PNG_ADI)
    embed = discord.Embed(color=renk)
    embed.set_image(url=f"attachment://{PNG_ADI}")
    return await gonder(file=dosya, embed=embed, **kwargs)


async def cevapla(interaction, baslik, bloklar, accent="blue", ephemeral=False, view=None):
    if not interaction.response.is_done():
        await interaction.response.defer(ephemeral=ephemeral)
    return await _gonder(
        interaction.followup.send, baslik, bloklar, accent=accent, view=view, ephemeral=ephemeral
    )


async def hata(interaction, metin):
    return await cevapla(interaction, "Hata", [("text", metin)], accent="red", ephemeral=True)


def kart_verisi(png_bytes, renk):
    embed = discord.Embed(color=renk)
    embed.set_image(url=f"attachment://{PNG_ADI}")
    return discord.File(io.BytesIO(png_bytes), filename=PNG_ADI), embed


# ------------------------------------------------------------------ Anket


def anket_resmi(soru, secenekler, oylar, kapali=False):
    toplam = sum(len(oy) for oy in oylar)
    satirlar = []
    for i, secenek in enumerate(secenekler):
        oy = len(oylar[i])
        oran = (oy / toplam * 100) if toplam else 0
        satirlar.append((f"{i + 1}. {secenek}", f"{oy} oy • %{oran:.0f}"))
    bloklar = [("text", soru), ("fields", satirlar)]
    if toplam:
        bloklar.append(("text", f"Toplam oy: {toplam}" + (" • Anket kapandı." if kapali else "")))
    else:
        bloklar.append(("text", "Henüz oy yok. Aşağıdaki butonlardan oy ver."))
    return render.card_image("Anket", bloklar, accent="purple", subtitle="TOPLULUK", footer=FOOTER)


class AnketGorunumu(discord.ui.View):
    def __init__(self, anket_id, soru, secenekler, oylar):
        super().__init__(timeout=None)
        self.anket_id = anket_id
        self.soru = soru
        self.secenekler = secenekler
        self.oylar = oylar  # secenek indeksi -> kullanici id kümesi
        self.kapali = False
        for i, secenek in enumerate(secenekler):
            etiket = f"{i + 1}. {secenek}"[:80]
            buton = discord.ui.Button(label=etiket, style=discord.ButtonStyle.primary, custom_id=f"anket:{anket_id}:{i}")
            buton.callback = self.oy_ver
            self.add_item(buton)
        kapat = discord.ui.Button(label="Anketi Kapat", style=discord.ButtonStyle.danger, custom_id=f"anket:{anket_id}:kapat")
        kapat.callback = self.kapat
        self.add_item(kapat)

    async def _guncelle(self, interaction):
        png = anket_resmi(self.soru, self.secenekler, self.oylar, kapali=self.kapali)
        dosya, embed = kart_verisi(png, discord.Color.from_rgb(*render.ACCENTS["purple"]))
        for cocuk in self.children:
            cocuk.disabled = self.kapali
        await interaction.message.edit(attachments=[dosya], embed=embed, view=self)

    def kaydet(self):
        veri = veri_yukle()
        veri.setdefault("anketler", {})[self.anket_id] = {
            "soru": self.soru,
            "secenekler": self.secenekler,
            "oylar": {str(k): sorted(v) for k, v in self.oylar.items()},
            "kapali": self.kapali,
        }
        veri_kaydet(veri)

    async def oy_ver(self, interaction):
        if self.kapali:
            await interaction.response.send_message("Bu anket kapandı.", ephemeral=True)
            return
        indeks = int(interaction.data["custom_id"].split(":")[-1])
        kullanici = interaction.user.id
        for oy in self.oylar.values():
            oy.discard(kullanici)
        self.oylar[indeks].add(kullanici)
        self.kaydet()
        await interaction.response.defer()
        try:
            await self._guncelle(interaction)
        except discord.HTTPException as exc:
            print("anket guncellenemedi:", repr(exc))

    async def kapat(self, interaction):
        katilan = any(u == interaction.user.id for oy in self.oylar.values() for u in oy)
        if not (yetkili_mi(interaction) or katilan):
            await interaction.response.send_message("Anketi sadece anketi açan, oy verenler veya yöneticiler kapatabilir.", ephemeral=True)
            return
        self.kapali = True
        self.kaydet()
        await interaction.response.defer()
        try:
            await self._guncelle(interaction)
        except discord.HTTPException as exc:
            print("anket guncellenemedi:", repr(exc))


# ------------------------------------------------------------------ Bilgi yarışması


class YarismaGorunumu(discord.ui.View):
    def __init__(self, soru, secenekler, dogru, zorluk):
        super().__init__(timeout=120)
        self.soru = soru
        self.secenekler = secenekler
        self.dogru = dogru
        self.zorluk = zorluk
        self.cevaplayan = None
        self.dogru_mu = None
        for i, secenek in enumerate(secenekler):
            buton = discord.ui.Button(
                label=f"{'ABCD'[i]} • {secenek}"[:80],
                style=discord.ButtonStyle.primary,
                custom_id=f"yarisma:{i}",
            )
            buton.callback = self.sec
            self.add_item(buton)

    async def sec(self, interaction):
        if self.cevaplayan is not None:
            await interaction.response.send_message("Bu soru zaten cevaplandı.", ephemeral=True)
            return
        indeks = int(interaction.data["custom_id"].split(":")[-1])
        self.cevaplayan = interaction.user
        self.dogru_mu = indeks == self.dogru
        for i, cocuk in enumerate(self.children):
            cocuk.disabled = True
            if i == self.dogru:
                cocuk.style = discord.ButtonStyle.success
            elif i == indeks and not self.dogru_mu:
                cocuk.style = discord.ButtonStyle.danger
        sonuc = "Doğru cevap! Tebrikler." if self.dogru_mu else "Yanlış cevap."
        bloklar = [
            ("text", self.soru),
            ("text", f"Cevap: {'ABCD'[self.dogru]} • {self.secenekler[self.dogru]}"),
            ("fields", [("Cevap veren", interaction.user.display_name), ("Sonuç", sonuc), ("Zorluk", self.zorluk)]),
        ]
        png = render.card_image("Bilgi Yarışması", bloklar, accent="green" if self.dogru_mu else "red", subtitle="TOPLULUK", footer=FOOTER)
        dosya, embed = kart_verisi(png, discord.Color.from_rgb(*render.ACCENTS["green" if self.dogru_mu else "red"]))
        await interaction.response.edit_message(attachments=[dosya], embed=embed, view=self)


# ------------------------------------------------------------------ Bot


intents = discord.Intents.default()
bot = commands.Bot(command_prefix="\x00", intents=intents, help_command=None)
aktif_anketler = {}  # anket_id -> AnketGorunumu


async def _hatirlatma_dongusu():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            veri = veri_yukle()
            degisti = False
            simdi = time.time()
            for guild_id, etkinlikler in veri.get("etkinlikler", {}).items():
                for etkinlik in etkinlikler:
                    if etkinlik.get("hatirlatildi"):
                        continue
                    dk = int(etkinlik.get("hatirlatma_dk", 30))
                    if dk <= 0:
                        etkinlik["hatirlatildi"] = True
                        degisti = True
                        continue
                    if simdi >= etkinlik["ts"] - dk * 60:
                        guild = bot.get_guild(int(guild_id))
                        kanal = guild.get_channel(int(etkinlik["kanal"])) if guild else None
                        if kanal is not None:
                            kalan = max(0, int((etkinlik["ts"] - simdi) // 60))
                            bloklar = [
                                ("text", etkinlik["baslik"]),
                                ("fields", [("Ne zaman", tr_saat(etkinlik["ts"])), ("Kalan süre", f"{kalan} dakika")]),
                            ]
                            if etkinlik.get("aciklama"):
                                bloklar.append(("text", etkinlik["aciklama"]))
                            await _gonder(kanal.send, "Etkinlik Hatırlatması", bloklar, accent="gold")
                        etkinlik["hatirlatildi"] = True
                        degisti = True
            if degisti:
                veri_kaydet(veri)
        except Exception as exc:
            print("hatirlatma hatasi:", repr(exc))
        await asyncio.sleep(20)


hatirlatma_gorevi = None


@bot.event
async def on_ready():
    global hatirlatma_gorevi
    print(f"Topluluk botu hazır: {bot.user} (id: {bot.user.id})")
    if hatirlatma_gorevi is None or hatirlatma_gorevi.done():
        hatirlatma_gorevi = asyncio.create_task(_hatirlatma_dongusu())


async def setup_hook():
    synced = await bot.tree.sync()
    print("topluluk slash komutlari esitlendi:", len(synced), "komut")


bot.setup_hook = setup_hook


@bot.tree.error
async def komut_hatasi(interaction, error):
    print("komut hatasi:", repr(error))
    if not interaction.response.is_done():
        try:
            await hata(interaction, "Bir şey ters gitti. Lütfen tekrar dene.")
        except Exception:
            pass


# ------------------------------------------------------------------ Komutlar


@bot.tree.command(name="yardim", description="Botun komutlarını gösterir.")
async def yardim(interaction):
    bloklar = [
        ("fields", [
            ("/anket", "Soru ve seçeneklerle anket açar, butonla oy verilir."),
            ("/saka", "Rastgele bir şaka paylaşır."),
            ("/yarisma", "Bilgi yarışması başlatır."),
            ("/etkinlik-ekle", "Etkinlik duyurusu yapar ve hatırlatma kurar. (Yönetici)"),
            ("/etkinlik-liste", "Yaklaşan etkinlikleri gösterir."),
            ("/etkinlik-sil", "Bir etkinliği iptal eder. (Yönetici)"),
        ]),
        ("text", "Bütün cevaplar resim olarak gelir. Başlamak için bir komut yaz."),
    ]
    await cevapla(interaction, "Topluluk Botu", bloklar, accent="blue", ephemeral=True)


anket_grubu = app_commands.Group(name="anket", description="Anket komutları.")


@anket_grubu.command(name="olustur", description="Yeni bir anket açar.")
@app_commands.describe(soru="Anket sorusu.", secenekler="Seçenekleri | işaretiyle ayır. Örnek: Film | Oyun | Müzik")
async def anket_olustur(interaction, soru: str, secenekler: str):
    soru = soru.strip()
    if not soru or len(soru) > 200:
        await hata(interaction, "Soru 1 ile 200 harf arasında olmalı.")
        return
    ham = [s.strip() for s in secenekler.replace("\n", "|").split("|")]
    secenekler_listesi = []
    for s in ham:
        if s and s not in secenekler_listesi:
            secenekler_listesi.append(s[:80])
    if len(secenekler_listesi) < 2:
        await hata(interaction, "En az 2 seçenek yaz. Seçenekleri | işaretiyle ayır.")
        return
    if len(secenekler_listesi) > 10:
        await hata(interaction, "En fazla 10 seçenek olabilir.")
        return
    anket_id = uuid.uuid4().hex[:8]
    oylar = {i: set() for i in range(len(secenekler_listesi))}
    view = AnketGorunumu(anket_id, soru, secenekler_listesi, oylar)
    aktif_anketler[anket_id] = view
    veri = veri_yukle()
    veri.setdefault("anketler", {})[anket_id] = {
        "soru": soru,
        "secenekler": secenekler_listesi,
        "oylar": {str(i): [] for i in range(len(secenekler_listesi))},
        "kapali": False,
    }
    veri_kaydet(veri)
    await cevapla(interaction, "Anket", [("text", soru), ("text", "Aşağıdaki butonlardan oy ver.")], accent="purple", view=view)


@anket_grubu.command(name="sonuc", description="Bir anketin sonucunu gösterir.")
@app_commands.describe(anket_id="Anket açıldığında mesajın altındaki kısa kod. Boş bırakırsan en son anket.")
async def anket_sonuc(interaction, anket_id: str = ""):
    veri = veri_yukle()
    anketler = veri.get("anketler", {})
    secim = None
    if anket_id:
        secim = anketler.get(anket_id.strip())
        if secim is None:
            await hata(interaction, "Bu kodla bir anket bulunamadı.")
            return
    else:
        if not anketler:
            await hata(interaction, "Henüz anket yok.")
            return
        secim = list(anketler.values())[-1]
    oylar = {int(k): set(v) for k, v in secim["oylar"].items()}
    for i in range(len(secim["secenekler"])):
        oylar.setdefault(i, set())
    png = anket_resmi(secim["soru"], secim["secenekler"], oylar, kapali=secim.get("kapali", False))
    dosya, embed = kart_verisi(png, discord.Color.from_rgb(*render.ACCENTS["purple"]))
    if not interaction.response.is_done():
        await interaction.response.defer()
    await interaction.followup.send(file=dosya, embed=embed)


@bot.tree.command(name="saka", description="Rastgele bir şaka paylaşır.")
async def saka(interaction):
    metin = random.choice(SAKALAR)
    await cevapla(interaction, "Şaka", [("text", metin)], accent="gold")


@bot.tree.command(name="yarisma", description="Kısa bir bilgi yarışması başlatır.")
@app_commands.describe(zorluk="Soru zorluğu.")
@app_commands.choices(zorluk=[
    app_commands.Choice(name="Kolay", value="Kolay"),
    app_commands.Choice(name="Orta", value="Orta"),
    app_commands.Choice(name="Zor", value="Zor"),
])
async def yarisma(interaction, zorluk: app_commands.Choice[str] = None):
    soru, secenekler, dogru = random.choice(SORULAR)
    zorluk_adi = zorluk.value if zorluk else "Orta"
    view = YarismaGorunumu(soru, secenekler, dogru, zorluk_adi)
    await cevapla(
        interaction,
        "Bilgi Yarışması",
        [("text", soru), ("text", "Doğru cevabı seç. İlk cevap veren kazanır.")],
        accent="green",
        view=view,
    )


etkinlik_grubu = app_commands.Group(name="etkinlik", description="Etkinlik komutları.")


@etkinlik_grubu.command(name="ekle", description="Etkinlik duyurusu yapar ve hatırlatma kurar.")
@app_commands.describe(
    baslik="Etkinliğin adı.",
    tarih="Tarih ve saat. Örnek: 25.12.2026 21:00",
    aciklama="Etkinlik hakkında kısa açıklama.",
    hatirlatma="Etkinlikten kaç dakika önce hatırlatılsın?",
)
@app_commands.choices(hatirlatma=[
    app_commands.Choice(name="10 dakika önce", value=10),
    app_commands.Choice(name="30 dakika önce", value=30),
    app_commands.Choice(name="1 saat önce", value=60),
    app_commands.Choice(name="2 saat önce", value=120),
    app_commands.Choice(name="Hatırlatma yok", value=0),
])
async def etkinlik_ekle(interaction, baslik: str, tarih: str, aciklama: str = "", hatirlatma: app_commands.Choice[int] = None):
    if not yetkili_mi(interaction):
        await hata(interaction, "Bu komutu sadece sunucuyu yönetme yetkisi olanlar kullanabilir.")
        return
    baslik = baslik.strip()
    if not baslik or len(baslik) > 120:
        await hata(interaction, "Başlık 1 ile 120 harf arasında olmalı.")
        return
    try:
        zaman = datetime.strptime(tarih.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=TZ)
    except ValueError:
        await hata(interaction, "Tarihi şu biçimde yaz: 25.12.2026 21:00")
        return
    ts = zaman.timestamp()
    if ts <= time.time():
        await hata(interaction, "Etkinlik gelecekte bir zaman olmalı.")
        return
    dk = hatirlatma.value if hatirlatma else 30
    etkinlik_id = uuid.uuid4().hex[:4].upper()
    kayit = {
        "id": etkinlik_id,
        "baslik": baslik,
        "aciklama": aciklama.strip()[:500],
        "ts": ts,
        "kanal": interaction.channel.id if interaction.channel else None,
        "olusturan": interaction.user.id,
        "hatirlatma_dk": dk,
        "hatirlatildi": dk == 0,
    }
    bloklar = [
        ("text", baslik),
        ("fields", [("Ne zaman", tr_saat(ts)), ("Kod", etkinlik_id)]),
    ]
    if aciklama.strip():
        bloklar.append(("text", aciklama.strip()))
    bloklar.append(("text", f"Hatırlatma: {dk} dakika önce." if dk else "Hatırlatma kapalı."))
    mesaj = await cevapla(interaction, "Etkinlik Duyurusu", bloklar, accent="gold")
    kanal = interaction.channel or (mesaj.channel if mesaj else None)
    if kanal is None:
        await hata(interaction, "Etkinlik duyurusu için bir kanal bulunamadı.")
        return
    kayit["kanal"] = kanal.id
    veri = veri_yukle()
    veri.setdefault("etkinlikler", {}).setdefault(str(interaction.guild_id), []).append(kayit)
    veri_kaydet(veri)


@etkinlik_grubu.command(name="liste", description="Yaklaşan etkinlikleri gösterir.")
async def etkinlik_liste(interaction):
    veri = veri_yukle()
    simdi = time.time()
    etkinlikler = [e for e in veri.get("etkinlikler", {}).get(str(interaction.guild_id), []) if e["ts"] > simdi]
    etkinlikler.sort(key=lambda e: e["ts"])
    if not etkinlikler:
        await cevapla(interaction, "Etkinlikler", [("text", "Yaklaşan etkinlik yok.")], accent="blue")
        return
    satirlar = [(f"{e['id']} • {e['baslik']}", tr_saat(e["ts"])) for e in etkinlikler[:15]]
    await cevapla(interaction, "Yaklaşan Etkinlikler", [("fields", satirlar)], accent="gold")


@etkinlik_grubu.command(name="sil", description="Bir etkinliği iptal eder.")
@app_commands.describe(etkinlik_id="Etkinliğin kısa kodu. Örnek: A1B2")
async def etkinlik_sil(interaction, etkinlik_id: str):
    if not yetkili_mi(interaction):
        await hata(interaction, "Bu komutu sadece sunucuyu yönetme yetkisi olanlar kullanabilir.")
        return
    veri = veri_yukle()
    liste = veri.get("etkinlikler", {}).get(str(interaction.guild_id), [])
    hedef = next((e for e in liste if e["id"] == etkinlik_id.strip().upper()), None)
    if hedef is None:
        await hata(interaction, "Bu kodla bir etkinlik bulunamadı.")
        return
    liste.remove(hedef)
    veri_kaydet(veri)
    await cevapla(
        interaction,
        "Etkinlik İptal Edildi",
        [("fields", [("Etkinlik", hedef["baslik"]), ("Zaman", tr_saat(hedef["ts"]))])],
        accent="red",
    )


bot.tree.add_command(anket_grubu)
bot.tree.add_command(etkinlik_grubu)


def main():
    token = os.environ.get("TOPLULUK_TOKEN", "").strip()
    if not token:
        print("TOPLULUK_TOKEN bulunamadi. Bot-hosting panelinde cevre degiskeni olarak ekleyin.")
        return
    bot.run(token)


if __name__ == "__main__":
    main()
