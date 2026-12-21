# Abbys FC — Futbol Discord Botu

Abbys SMP için yapılan bot **Abbys FC** futbol botuna çevrildi. Eski tüm ünlem (`!`) komutları ve eski slash komutları silindi. Artık **sadece slash komutları** var ve tüm cevaplar **PNG resim** olarak gönderilir.

## Gereksinimler

- Python 3.10+ (bot-hosting.net'te Python 3.14)
- `requirements.txt`: `discord.py>=2.3`, `pillow>=10.0`
- Bot ortam değişkeni: `DISCORD_TOKEN`

Botu yeni izinlerle yeniden davet et (Rolleri Yönet, Kanalları Yönet, Mesajları Yönet, Dosya Ekle, Gömme Bağlantı):

```
https://discord.com/oauth2/authorize?client_id=1538990806487146546&permissions=268692560&scope=bot
```

## Kurulum (bot-hosting.net)

1. Panelde **Pull** yap, sonra **Restart** et.
2. Bot açılırken kendi profilini günceller: kullanıcı adı `abbys.fc`, avatar ve banner (`assets/avatar.png`, `assets/banner.png`). Botsuz API'de biyografi alanı yok; durum yazısı `Abbys Lig • /yardim` olur.
3. Bot 5 uygulama emojisi ekler: `abbysball`, `abbystrophy`, `abbysboot`, `abbysglove`, `abbysfire`.
4. Sunucuda yönetici olarak `/kurulum` yaz: `⚽ ABBYS LİG` kategorisi ve `⚽・lig`, `🏆・sonuçlar`, `📰・transferler`, `📊・istatistikler` kanalları açılır.
5. Maç sonuçları için farklı kanal istersen: `/ayarla kanal:#kanal`.

## Komutlar

### Takım
| Komut | Açıklama |
|---|---|
| `/takim-kur isim` | Takım kurar. Takım rolü, kategori içinde `⚽・takim` metin kanalı ve `🔊 Takım Ses` kanalı otomatik açılır; izinler ayarlanır. Başlangıç bütçesi €15,00M. |
| `/takimlar` | Tüm takımlar, puanlar ve bütçeler |
| `/takim-bilgi takim` | Bütçe, maaş yükü, kadro değeri, güç, puan, kanal, rol |
| `/takim-taktik takim dizilis stil` | Diziliş: 4-4-2, 4-3-3, 3-5-2, 5-3-2, 4-2-3-1. Stil: Hücum, Dengeli, Savunma |
| `/kadro takim` | İlk 11 ve yedekler. Eksik yerler NPC oyuncularla dolar |
| `/oyuncu-ekle üye pozisyon` | Başkan oyuncu ekler; takım rolü verilir, futbolcu kaydı açılır |
| `/oyuncu-cikar üye` | Başkan oyuncuyu kadrodan çıkarır, rolü alınır |
| `/takim-sil takim` | Yönetici takımı rolü ve kanalıyla siler |

### Futbolcu
| Komut | Açıklama |
|---|---|
| `/profil [üye]` | Takım, pozisyon, genel güç, değer, maaş, maç, gol, asist, penaltı, özellikler |
| `/antreman özellik` | 20 dakikada bir. Gelişme şansı özellik yükseldikçe düşer (99 sınır) |
| `/penalti yön` | 5 dakikada bir. Şut ve kaleci gücüne göre gol olasılığı; gol atınca %12 Şut +1 |
| `/mac rakip [taktik] [hizli]` | Canlı maç. 1 maç dakikası = 10 saniye (90 dakika = 15 dakika). `hizli:True` ise 1 dakika = 1 saniye |

Değer ve maaş, genel güce göre otomatik hesaplanır. Antrenman, maç performansı (gol/asist) ve penaltı değer kasmanın yollarıdır. Yüksek değerlerde kasılma zorlaşır.

### Transfer ve bütçe
| Komut | Açıklama |
|---|---|
| `/transfer-teklif oyuncu takim ücret` | Başkan başka takımın oyuncusuna teklif gönderir. Satıcı başkan 5 dakika içinde butonla kabul/red eder. Kabulde rol değişir, bonservis bütçelere işlenir |
| `/serbest-al oyuncu takim` | Serbest oyuncuyu alır. İmza parası = değerin üçte biri |
| `/transfer-liste` | Serbest oyuncular |
| `/butce-ekle takim miktar` | Yönetici bütçe ekler |
| `/ver-deger üye özellik değer` | Yönetici özelliği anında ayarlar; değer ve maaş hemen güncellenir |

Her maçta oyuncu maaşları bütçeden düşer. Galibiyet €900K, beraberlik €350K, mağlubiyet €150K gelir getirir.

### Canlı maç
- Maç; oyuncu özellikleri, diziliş ve taktiğe göre dakika dakika simüle edilir.
- Kanalda canlı mesaj her 10 saniyede bir güncellenir: dakika, skor, gol/asist, kurtarış, kartlar, topla oynama.
- Maç bitince sonuç ve istatistikler (şut, isabetli şut, kurtarış, korner, faul, kart, topla oynama, gelişim) sonuç kanalına PNG olarak gider.
- Oyuncusu olmayan takımlar NPC futbolcularla oynar. NPC'ler takım adına göre hep aynı kadroyu verir.

### Lig ve ödüller
| Komut | Açıklama |
|---|---|
| `/lig-tablosu` | Puan tablosu (galibiyet 3 puan) |
| `/gol-kralligi` | En çok gol atanlar |
| `/asist-kralligi` | En çok asist yapanlar |
| `/altin-elden` | Kaleciler: temiz kale ve kurtarış |
| `/ballondor` | Gol×5 + asist×3 + temiz kale×4 + kurtarış×0,08 + maç×0,25 + güç bonusu |
| `/sezon-sifirla` | Yönetici: lig, maçlar ve istatistikleri sıfırlar; değerler ve bütçeler kalır |
| `/yardim` | Tüm komutlar resimli kart |

### Ayarlar
| Komut | Açıklama |
|---|---|
| `/kurulum` | Kategori ve kanalları otomatik kurar (yönetici) |
| `/ayarla kanal` | Maç sonuçları kanalı (yönetici) |

## Dosyalar
- `bot.py` — slash komutları, rol/kanal kurulumu, canlı maç yayını, profil ve emoji
- `football.py` — takım, oyuncu, antrenman, penaltı, maç simülasyonu, ödüller (Discord'suz)
- `render.py` — PNG kart, tablo ve emoji resimleri
- `storage.py` — `data.json` verisi
- `assets/` — fontlar, avatar, banner, `make_assets.py`

## Topluluk Botu (Ayrı Bot)

`topluluk.py` ayrı bir bot olarak çalışır. Mevcut Abbys FC botunu değiştirmez. Kendi token'ı ve kendi veri dosyası (`topluluk_data.json`) vardır.

### Komutlar (hepsi PNG resim cevaplar)

- `/anket olustur` — soru ve `|` ile ayrılmış seçeneklerle anket açar. Butonla oy verilir. Anketi açan, oy verenler veya yöneticiler kapatabilir.
- `/anket sonuc` — anket sonucunu resim olarak gösterir.
- `/saka` — rastgele şaka.
- `/yarisma` — butonlu bilgi yarışması.
- `/etkinlik ekle` — yönetici etkinlik duyurusu yapar ve seçilen sürede bir hatırlatma kurar.
- `/etkinlik liste` — yaklaşan etkinlikleri listeler.
- `/etkinlik sil` — etkinliği iptal eder.
- `/yardim` — komut listesi.

### Kurulum

1. Discord Developer Portal'da yeni bir uygulama/bot oluştur ve token'ını al.
2. Bot-hosting.net'te ayrı bir sunucu aç.
3. Çevre değişkenlerine `TOPLULUK_TOKEN` ekle. Abbys FC'nin `DISCORD_TOKEN` değerini buraya koyma.
4. Başlangıç dosyasını (Startup File) `topluluk.py` yap. Dosyaları GitHub'dan çekmek için Pull yap.
5. Botu davet et: `https://discord.com/oauth2/authorize?client_id=YENI_BOT_ID&permissions=2147485696&scope=bot+applications.commands`
6. `/yardim` yazıp test et.

Etkinlik hatırlatmaları 20 saniyede bir kontrol edilir. Bot yeniden başlasa da kayıtlı kalır. Anketler bot yeniden başlayınca butonları kullanılamaz. Sonuçlar `/anket sonuc` ile görülebilir.
