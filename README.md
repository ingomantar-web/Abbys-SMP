# Abyss SMP Discord Botu

Python ve discord.py ile yazılmış sunucu botu: sunucu bilgisi, kurallar, duyuru, destek talebi (ticket), kayıt, etkinlik, çekiliş, öneri/şikayet ve OwO tarzı hayvan yakalama + altın oyunu.

Bütün komut cevapları PNG resim olarak gönderilir. Resimler Pillow ile `render.py` içinde çizilir.

## Kurulum

1. [Discord Developer Portal](https://discord.com/developers/applications) adresinde bir uygulama oluştur ve **Bot** sayfasından token al.
2. **Bot** sayfasında **Message Content Intent** ayarını aç.
3. Botu sunucuya davet et. Gerekli yetkiler: `Kanalları Yönet`, `Kanalları Gör`, `Mesaj Gönder`, `Bağlantı Yerleştir`, `Mesaj Geçmişini Oku`, `Dosya Ekle`, `Mesajları Yönet`, `Rolleri Yönet` (kayıt rolü için), `Herkesi Etiketle` (etkinlik için).
4. Token'ı ortam değişkeni olarak ayarla:

   Linux/macOS:
   ```bash
   export DISCORD_TOKEN="tokenin"
   ```

   Windows (PowerShell):
   ```powershell
   $env:DISCORD_TOKEN="tokenin"
   ```

5. Gerekli paketi kur ve botu başlat:

   ```bash
   pip install -r requirements.txt
   python bot.py
   ```

## Komutlar

Önek: `!`

### Sunucu
| Komut | Açıklama |
| --- | --- |
| `!yardim` | Komut listesi |
| `!sunucu` | Sunucu bilgisi (IP, sürüm, üye sayısı) |
| `!kurallar` | Sunucu kuralları |
| `!kayit [mc-adin]` | Minecraft adıyla kayıt olur; ad yoksa kayıt bilgisini gösterir |
| `!oneri <metin>` | Öneriyi öneri kanalına gönderir |
| `!sikayet <metin>` | Şikayeti şikayet kanalına gönderir |
| `!duyuru <metin>` | Duyuru gönderir (Sunucuyu Yönet yetkisi) |
| `!ayarla <anahtar> <değer>` | Ayar kaydeder (Sunucuyu Yönet yetkisi) |
| `!ticket-panel` | Destek paneli gönderir (Sunucuyu Yönet yetkisi) |
| `!temizle <sayı>` | Son mesajları siler, 1-100 (Mesajları Yönet yetkisi) |
| `!etkinlik <zaman> <konu>` | Etkinlik hatırlatması kurar (Sunucuyu Yönet yetkisi). `!etkinlik` tek başına bekleyen etkinlikleri listeler |
| `!cekilis <süre> <ödül>` | Butonlu çekiliş başlatır (Sunucuyu Yönet yetkisi) |

`!ayarla` anahtarları: `ip`, `surum`, `aciklama`, `ad`, `oneri #kanal`, `sikayet #kanal`, `personel @rol`, `uye @rol`.

- `personel`: Destek talebi kanalını görebilen ve talebi kapatabilen rol. Ayarlıysa ticket mesajı `@everyone` yerine bu rolü etiketler.
- `uye`: `!kayit` komutunda üyeye verilecek rol.

Etkinlik zamanı: `20:00` (Türkiye saati, geçmişse yarın) ya da `30dk`, `2sa`, `1g` gibi süreler.

### Oyun
| Komut | Açıklama |
| --- | --- |
| `!yakala` | Kanalda beliren hayvanı yakalar |
| `!gunluk` | Günlük altın (24 saatte bir). Seri her gün +100 altın, en fazla +600. 7. günde ekstra 1000 altın |
| `!calis` | 100-250 altın kazanır (1 saatte bir) |
| `!balik` | 60-160 altın kazanır (30 dakikada bir) |
| `!maden` | 90-220 altın kazanır (45 dakikada bir) |
| `!cuzdan [@üye]` | Altın, tuzak ve hayvan sayısı |
| `!ver @üye <miktar>` | Altın verir |
| `!takas @üye <miktar>` | Takas teklifi gönderir. Alıcı butonla kabul veya reddeder. Teklif 5 dakika geçerli |
| `!yazitura <miktar> [yazi\|tura]` | Yazı tura, 50/50 |
| `!market` | Market |
| `!satin-al tuzak` | Tuzak alır (300 altın) |
| `!envanter [@üye]` | Envanter |
| `!koleksiyon [@üye]` | Yakalanan hayvanlar |
| `!sat <hayvan>` | Hayvanı altına çevirir |
| `!profil [@üye]` | Oyuncu profili ve rozetler |
| `!liderlik` | Altın sıralaması |

### Rozetler
| Rozet | Koşul |
| --- | --- |
| İlk Av | 1+ hayvan |
| Avcı | 10+ hayvan |
| Koleksiyoncu | 25+ hayvan |
| Efsane Avcısı | 5000+ altın değerinde koleksiyon |
| Mitik Avcı | Mitik hayvan sahibi |
| Zengin | 10000+ altın |
| Seri Oyuncu | 7 günlük günlük seri |

### Hayvan yakalama
Sohbet kanallarında ara sıra vahşi bir hayvan belirir. İlk `!yakala` yazan onu yakalamayı dener.

| Nadirlik | Yakalama şansı | Örnek |
| --- | --- | --- |
| ⚪ Yaygın | %90 | Kedi, Köpek, Tavşan |
| 🔵 Nadir | %70 | Tilki, Baykuş, Panda |
| 🟣 Efsanevi | %45 | Kaplan, Kartal, Boz Ayı |
| 🟡 Mitik | %25 | Ejderha, Anka Kuşu, Tek Boynuz |

Yakalama kaçarsa ve envanterinde tuzak varsa tuzak kullanılır.

### Destek talebi
Yetkili `!ticket-panel` yazar. Üye butona basınca bot özel bir `talep-<ad>` kanalı açar. Üye veya yetkili `Talebi Kapat` butonuyla kanalı siler. Her üyenin aynı anda en fazla bir açık talebi olur.

### Çekiliş
`!cekilis 10dk Elmas kılıç` yazılır. Mesajdaki `Katıl` butonuna basanlar listeye girer. Süre bitince bot kazananı resimli kartla duyurur. Çekilişler `data.json` içinde tutulur, bot yeniden başlasa da devam eder.

Veriler `data.json` dosyasında tutulur.
