# Motor çıkar mı?

Valilikler kar, buzlanma ya da fırtına yüzünden motokuryelerin trafiğe çıkışını yasaklayabiliyor. Bu kararlar 81 ayrı valilik sitesinde, valilerin sosyal medya hesaplarında ve haberlerde dağınık halde yayımlanıyor.

Bu proje bu duyuruları **15 dakikada bir otomatik tarar** ve tek bir sayfada gösterir:

- Hangi ilde **şu an yasak var**, hangisinde **yasak başlayacak**
- Başlangıç ve bitiş saati, bitişe kalan süre ("İkinci bir açıklamaya kadar" dahil)
- Kapsam: motokurye, motosiklet, scooter, ağır vasıta
- Her kaydın kaynağının linki
- Son 30 günde biten yasaklar
- İsteğe bağlı **Telegram bildirimi**: yasak başladı, güncellendi, bitti

Sunucu, veritabanı ya da ücretli bir servis kullanmaz. Tamamen GitHub Actions ve GitHub Pages üzerinde çalışır, **maliyeti 0 TL'dir**.

> ⚠️ Resmi bir hizmet değildir. Yasak kararında her zaman ilgili valiliğin duyurusu esastır.

## Nasıl çalışır

```
 15 dk'da bir (GitHub Actions)
 ┌──────────────────────────────┐
 │ 81 valilik sitesi            │──┐
 │  /duyurular, /haberler       │  │   ┌───────────────┐    ┌────────────────────┐
 ├──────────────────────────────┤  ├──▶│ ayrıştırıcı   │───▶│ docs/data/*.json   │──▶ GitHub Pages sayfası
 │ Bing News + Google News RSS  │──┤   │ (kural tabanlı)│    │ (repoya commit)    │──▶ Telegram bildirimi
 ├──────────────────────────────┤  │   └───────────────┘    └────────────────────┘
 │ data/manuel.json (elle giriş)│──┘
 └──────────────────────────────┘
```

1. **Toplama:** Her valiliğin duyuru ve haber listeleri okunur. Sadece **yeni** linklerin detayına girilir (`data/goruldu.json`). Başlığı alakasız olanlar (ziyaret, tören vb.) atlanır.
2. **Ayrıştırma** (`yasak/ayristir.py`): Türkçe metinden şunlar çıkarılır: yasak mı kaldırma mı, başlangıç, bitiş, kapsam. Tanıdığı ifadeler:
   - "7 Aralık saat 00.00'dan 8 Aralık saat 08.00'e kadar"
   - "bu gece saat 22.00'den", "yarın 12.00'ye kadar", "dün saat 23.00'den bugün 18.00'e kadar"
   - "22.00 ile 06.00 saatleri arasında", "1 gün süreyle", "24 Şubat'a kadar"
   - "ikinci bir açıklamaya kadar" (açık uçlu)
   - "… itibarıyla kaldırılmıştır", "… sona erecektir", "… izin verilecektir" (kaldırma)
3. **Birleştirme** (`yasak/durum.py`): Her il için tek bir açık kayıt tutulur. Yeni duyuru gelince kayıt uzatılır ya da güncellenir, kaldırma duyurusu gelince kapatılır.
4. **Güven seviyesi:**
   - **Valilik sitesinden** gelen kayıt resmidir.
   - **Sadece haberde** görülen kayıt "haberlerde var, valilik sitesinde yok" olarak gösterilir. Bazı valilikler (ör. Erzincan, Elazığ) açıklamayı basına verip sitesine koymuyor; bu yüzden haberler de taranır. Tek ili anlatan haberin metni okunur ve valiliğin verdiği gün/saat oradan alınır. Bitiş bilgisi yoksa 18 saat sonra kendiliğinden düşer.
   - Resmi bir kayıt için haberlerde "yasak kalktı" çıkarsa kayıt kapatılmaz, sadece uyarı gösterilir.
5. **Durum hesabı sayfada yapılır:** Bitiş saati gelen yasak, bir sonraki taramayı beklemeden sayfada "bitti" görünür.

## Kurulum (yaklaşık 10 dakika)

1. GitHub'da **public** bir repo açın (ör. `motor-cikar-mi`). Public repolarda GitHub Actions ücretsizdir.
2. Bu klasörü repoya gönderin:
   ```bash
   git remote add origin https://github.com/ahmettalha69/motor-cikar-mi.git
   git push -u origin main
   ```
3. **Settings → Actions → General → Workflow permissions** bölümünde **Read and write permissions** seçin. Botun veriyi commit edebilmesi için gerekli.
4. **Settings → Pages** bölümünde Source olarak **Deploy from a branch**, Branch olarak **main** ve **/docs** seçin.
5. **Actions → Tara → Run workflow** ile ilk taramayı elle başlatın. İlk tur daha uzun sürer, çünkü her valiliğin son duyurularına bakılır.
6. Sayfa `https://ahmettalha69.github.io/motor-cikar-mi/` adresinde açılır.
   - Örnek veriyle görmek için adrese `?demo=1` ekleyin.

### Taramanın kendi kendine sürmesi

GitHub'ın zamanlanmış görevleri yeni repolarda geç başlayabiliyor, yoğun saatlerde de atlanabiliyor. Bu yüzden iki katman var:

- **Zincir:** Her tarama bittikten ~12 dakika sonra bir sonrakini kendisi başlatır. Bir kez elle başlatmak yeter.
- **Zamanlama (cron):** Saat başından sonraki 7, 22, 37 ve 52. dakikalarda. Zincir koparsa onu yeniden başlatır.

Aynı anda en fazla bir tarama çalışır, fazlası kendiliğinden iptal olur. Zinciri durdurmak için **Settings → Secrets and variables → Actions → Variables** bölümüne `ZINCIR_KAPALI = 1` ekleyin. Public repolarda Actions dakikaları ücretsizdir.

### İlk turdan sonra kontrol

Sayfadaki **"valilik sitesi okunabiliyor"** kutusu kaç valiliğin okunduğunu gösterir (ör. `74/81`). Okunamayan iller sayfanın altında listelenir; hata ayrıntısı `docs/data/saglik.json` dosyasındadır.

- **Site adresi farklıysa:** `yasak/iller.py` içinde o ilin site alanını düzeltin.
- **Çok sayıda il okunamıyorsa:** Bazı `gov.tr` siteleri yurt dışı IP'lerinden gelen istekleri engelleyebilir, GitHub sunucuları da yurt dışındadır. Bu durumda aşağıdaki "kendi bilgisayarında çalıştırma" bölümüne bakın.

## Tarama durursa haber al (isteğe bağlı)

Tarama her başarılı bitişte [healthchecks.io](https://healthchecks.io)'ya haber verir. 45 dakika ses gelmezse healthchecks e-posta (ya da Telegram) ile uyarır.

1. healthchecks.io'da ücretsiz hesap açın, **Add Check** ile bir kontrol oluşturun: Period **15 dakika**, Grace **30 dakika**.
2. Kontrolün ping adresini (`https://hc-ping.com/...`) kopyalayın.
3. Repoda **Settings → Secrets and variables → Actions → New repository secret**: adı `HC_PING_URL`, değeri bu adres.

## Yedek tetik (isteğe bağlı)

Zincir de cron da durursa taramayı dışarıdan başlatmak için [cron-job.org](https://cron-job.org) kullanılabilir:

1. GitHub'da **Settings → Developer settings → Fine-grained tokens** ile sadece bu repoya erişen bir token açın. İzin: **Actions: Read and write**. Başka izin vermeyin.
2. cron-job.org'da yeni bir iş: her 30 dakikada bir, adres `https://api.github.com/repos/<kullanıcı>/motor-cikar-mi/actions/workflows/tara.yml/dispatches`, yöntem **POST**.
   - Başlıklar: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`
   - Gövde: `{"ref":"main"}`

Fazladan başlayan taramalar sorun çıkarmaz; aynı anda en fazla bir tarama çalışır.

## Telegram bildirimi (isteğe bağlı)

1. Telegram'da `@BotFather` ile bir bot oluşturun ve token'ı alın.
2. Botu operasyon grubuna ekleyin. Grubun `chat_id` değerini öğrenmek için gruba bir mesaj yazıp `https://api.telegram.org/bot<TOKEN>/getUpdates` adresine bakın.
3. Repoda **Settings → Secrets and variables → Actions** bölümüne şunları ekleyin:
   - Secret: `TELEGRAM_BOT_TOKEN`
   - Secret: `TELEGRAM_CHAT_ID`
   - Variable (isteğe bağlı): `SAYFA_URL`. Mesajlara sayfa linki eklenir.

Örnek mesaj:

```
🔴 İstanbul — yasak başladı
Başlangıç: 9 Ara 22:00
Bitiş: İkinci bir açıklamaya kadar
Kapsam: motokurye, motosiklet, scooter
Kaynak
```

## Kar tatili

Aynı duyurulardan okul tatilleri de çıkarılır (çoğu valilik ikisini tek açıklamada verir). Sayfada her il için tatil günleri (bugün, yarın, tarih), kapsamı (il geneli / il merkezi / bazı ilçeler) ve kaynağı gösterilir; haritada bugün tatil olan illerin adının üstünde kar tanesi çıkar. Telegram açıksa her yeni tatil için bir mesaj gider. Gün yazmayan haberlerde tatil, öğleden sonra yayımlandıysa ertesi gün sayılır; günü yazan bir duyuru gelince bu tahmin düzeltilir.

## Levhanın lafları

Sayfadaki trafik levhası, durumla ilgili kısa bir laf söyler: "Kar yok, yasak yok, bahane yok." Laflar `docs/data/laflar.json` dosyasındadır. Kod bilmeden GitHub'ın web editöründen yeni laf eklenebilir.

- **Kategori seçimi:** Sayfa o anki duruma göre bir kategori seçer. Öncelik sırası: `tarama_yok`, `gecikme`, `bitiyor` (bir yasağın bitmesine 1 saatten az kaldıysa), il özel laflar, `tek_il` / `birkac` / `cok` (6 ve üzeri), `yaklasan`, `soylenti`, gece 00–06 arası `gece`, son olarak `temiz`.
- **İle özel laflar:** `iller` altında plakaya göre yazılır, ör. `"34": [...]`. O ilde yasak varken yarı yarıya ihtimalle bunlardan biri seçilir.
- **Değişkenler:** `{il}`, `{il_de}` (İstanbul'da, Kars'ta), `{n}` (yasaklı il sayısı), `{sure}` (kalan süre).
- **Ne zaman değişir:** Laf 10 dakika boyunca ya da durum değişene kadar aynı kalır. Balona tıklayınca başka bir laf gelir.
- **Kapatma:** Üstteki "Levha konuşsun" düğmesiyle kapatılabilir. Tercih tarayıcıda hatırlanır.
- **Kural:** Laflar bilgi taşımaz, sadece havadır. Bir yasağı sadece lafta söyleyip asıl açıklamada söylememek olmaz.
- **Test:** `tests/test_laflar.py` dosyayı kontrol eder: JSON geçerli mi, kategorideki değişkenler doğru mu, laflar balona sığıyor mu (en fazla 90 karakter).

## Elle giriş

Valiliği okunamayan bir ilde yasak sadece X'te duyurulmuşsa, ya da bir kaydı düzeltmek gerekiyorsa `data/manuel.json` dosyasına GitHub'ın web editöründen giriş ekleyin. Dosya kaydedilince tarama hemen çalışır.

```json
[
  {"il": "Kocaeli", "baslangic": "2026-12-09T22:00", "bitis": "2026-12-10T08:00",
   "kapsam": ["motokurye", "motosiklet"], "kaynak": "https://x.com/...", "not": "Valinin X paylaşımı"},
  {"il": "Kocaeli", "baslangic": "2026-12-09T22:00", "ikinci_aciklama": true},
  {"il": "Kocaeli", "kapat": "2026-12-10T06:00", "not": "Yasak erken kaldırıldı"}
]
```

Her satır bir kez işlenir. `"ornek": true` olan satırlar atlanır.

## Kendi bilgisayarında çalıştırma (self-hosted runner)

Valilik siteleri GitHub sunucularını engelliyorsa tarama Türkiye'deki bir bilgisayarda yapılabilir. Bu da ücretsizdir.

1. Repoda **Settings → Actions → Runners → New self-hosted runner** adımlarını izleyin. Windows, Linux ve Mac desteklenir.
2. `.github/workflows/tara.yml` içinde `runs-on: ubuntu-latest` satırını `runs-on: self-hosted` yapın.

Bilgisayar açık olduğu sürece tarama orada yapılır, sayfa yine GitHub Pages'te yayında kalır.

## Yerelde deneme

```bash
pip install -r requirements.txt pytest
python -m pytest -q                 # ayrıştırıcı testleri
python -m yasak.main --il 34 41     # sadece İstanbul ve Kocaeli
python -m http.server -d docs       # http://localhost:8000/?demo=1
```

## Kaynaklara saygı

- Bot kendini açıkça tanıtır (`motor-cikar-mi/1.0` ve repo adresi) ve her sitenin `robots.txt` kuralına uyar; izin verilmeyen sayfayı okumaz.
- Her valilikte yalnızca birkaç liste sayfası ve sadece **yeni** duyurular okunur; 15 dakikada bir, düşük yük.
- Haberlerden metin kopyalanmaz: sayfada haberin yalnızca başlığı ve linki gösterilir. Valilik duyurularından ise ilgili tek cümle alıntılanır.
- Kişisel veri toplanmaz.

## Bilinen sınırlar

- **Görsel duyurular okunamaz.** Bazı valilikler yasağı sadece görsel olarak paylaşıyor. Bu durumda haber akışı ya da elle giriş devreye girer.
- **Valilerin X paylaşımları okunmaz.** X API ücretli olduğu için kullanılmıyor.
- **Bazı yasaklar ilçe bazlıdır.** Sayfada il düzeyinde gösterilir. Ayrıntı için özet cümlesine ve kaynağa bakın.
- **Ayrıştırıcı kural tabanlıdır.** Alışılmadık bir cümle yapısını yanlış okuyabilir. Yanlış okunan her duyuru `tests/test_ayristir.py`'ye örnek olarak eklenip düzeltilebilir. Katkılara açıktır.
- **GitHub zamanlanmış görevleri** yoğun saatlerde birkaç dakika gecikebilir. Repoda 60 gün hiç etkinlik olmazsa GitHub zamanlamayı durdurabilir; botun commit'leri bunu genelde engeller.

## Katkı

En değerli katkı, gerçek duyuru örnekleri ve okunamayan valilik adresleri için düzeltmelerdir. Yeni bir ifade kalıbı eklerken önce `tests/test_ayristir.py`'ye bir test yazın.

## Lisans

Kod: MIT. Yazı tipi (Barlow): SIL Open Font License, `docs/fonts/OFL.txt`. İl sınırları: [Natural Earth](https://www.naturalearthdata.com) (kamu malı); haritayı `araclar/il_haritasi.py` üretir.
