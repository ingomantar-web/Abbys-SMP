# Abyss SMP Discord Botu

Python ve discord.py ile yazılmış sunucu botu: sunucu bilgisi, kurallar, duyuru, destek talebi (ticket) ve OwO tarzı hayvan yakalama + altın oyunu.

## Kurulum

1. [Discord Developer Portal](https://discord.com/developers/applications) adresinde bir uygulama oluştur ve **Bot** sayfasından token al.
2. **Bot** sayfasında **Message Content Intent** ayarını aç.
3. Botu sunucuya davet et. Gerekli yetkiler: `Kanalları Yönet`, `Kanalları Gör`, `Mesaj Gönder`, `Bağlantı Yerleştir`, `Mesaj Geçmişini Oku`, `Dosya Ekle`, `Mesajları Yönet`.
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
| `!sunucu` | Sunucu bilgisi (IP, sürüm, üye sayısı) |
| `!kurallar` | Sunucu kuralları |
| `!duyuru <metin>` | Duyuru gönderir (Sunucuyu Yönet yetkisi) |
| `!ayarla <ip\|surum\|aciklama\|ad> <değer>` | Sunucu bilgisini ayarlar (Sunucuyu Yönet yetkisi) |
| `!ticket-panel` | Destek paneli gönderir (Sunucuyu Yönet yetkisi) |

### Oyun
| Komut | Açıklama |
| --- | --- |
| `!yakala` | Kanalda beliren hayvanı yakalar |
| `!gunluk` | Günlük 500 altın (24 saatte bir) |
| `!calis` | 100-250 altın kazanır (1 saatte bir) |
| `!cuzdan [@üye]` | Altın, tuzak ve hayvan sayısı |
| `!ver @üye <miktar>` | Altın verir |
| `!yazitura <miktar> [yazi\|tura]` | Yazı tura, 50/50 |
| `!market` | Market |
| `!satin-al tuzak` | Tuzak alır (300 altın) |
| `!envanter [@üye]` | Envanter |
| `!koleksiyon [@üye]` | Yakalanan hayvanlar |
| `!sat <hayvan>` | Hayvanı altına çevirir |
| `!profil [@üye]` | Oyuncu profili |
| `!liderlik` | Altın sıralaması (resim olarak) |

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

Veriler `data.json` dosyasında tutulur.
