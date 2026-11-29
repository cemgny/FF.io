# LoL Kişisel Overlay — Tasarım

Tarih: 2026-11-29 · Durum: onay bekliyor

## 1. Amaç ve neden

League of Legends oynarken açık kalan, Mobalytics tarzı bir yardımcı overlay. **Kişisel kullanım + birkaç arkadaş için.** Kullanıcı jungle oynuyor; tamamlanınca lane oynayan arkadaşlarına da verecek. Herkese açık dağıtılmayacak, mağazaya konmayacak.

Sonuç: araç tek bir bilgisayara/ekrana göre değil, **farklı çözünürlük ve rollerde** çalışmalı; Python kurulu olmayan birinin de açıp kullanabileceği şekilde paketlenmeli.

Temel ilke: **hesabı riske atmamak.** Araç oyunun sürecine hiç dokunmaz (bellek okumaz, kod enjekte etmez, oyuna tuş/tık göndermez). Bilgiyi yalnızca iki yerden alır:
1. Riot'un resmi **Live Client Data API**'si (oyun açıkken `https://127.0.0.1:2999`).
2. **Ekranda zaten görünen** minimap görüntüsü (ekran yakalama + görüntü işleme; OBS'in yaptığı türden okuma).

## 2. Hedefler

1. **Canlı build paneli** — Kendi şampiyonun için güncel meta build + karşı takımın şampiyonlarına ve **anlık aldığı itemlara** göre kurallarla güncellenen öneri.
2. **Minimap takibi** — Düşman şampiyonlar minimapte görünür olduğu anda yakalanır.
   - **Jungler:** son görüldüğü yer işaretlenir, "X sn önce" sayacı akar, o andan beri ulaşabileceği alan gösterilir.
   - **Laner'lar:** 10 sn görünmeyen laner için büyük "MID MISS" yazısı + ses.
3. **Jungle rotası** — Kendi jungler şampiyonun için meta clear rotası; düşman jungler'ın tahmini konumuna göre o an güvenli kamplar vurgulanır.
4. **Back göstergesi** — Ne zaman back atmanın mantıklı olduğu, gerekçesiyle.
5. **Push göstergesi** — Push'un güvenli mi riskli mi olduğu (tahmin).
6. **Ejderha sayacı** — Doğuşa 60 / 30 / 15 sn kala ekranın ortasında büyük yazı, son 10 sn geri sayım.
7. **İmleç kilidi** — Kenarlıksız modda mouse'un diğer monitöre kaçmaması.
8. ~~**Minimap aynası**~~ — **ERTELENDİ** (kullanıcı: "sonra bakacağız"). Ultrawide'da minimapi ortaya taşıma sorunu ilk sürümün dışında; aşağıdaki 7.10 ileride değerlendirilecek fikir olarak duruyor.

9. **Şampiyon seçimi yardımcısı** *(2026-11-29'da eklendi)*
   - Seçilen şampiyon + rol için **kazanma oranı en yüksek** rün sayfası, item seti ve summoner spell'ler önerilir; **tek tıkla** istemciye yüklenir.
   - Karşı takımın kilitlediği şampiyonlara göre **counter şampiyon önerileri** gösterilir (kendi rolün için).
   - Oyun içinde build önerisi gidişata göre güncellenmeye devam eder (Hedef 1 / §7.5).

### Öncelik

Kullanıcı **jungle** oynuyor; arkadaşları lane oynuyor. Özellikler role göre kendiliğinden açılır (jungle özellikleri yalnızca Smite varsa, back/push lane oynayanlarda). Yapım sırası:
1. Temel: oyun verisi okuyucu, overlay penceresi, kalibrasyon, imleç kilidi
2. Ejderha sayacı (kolay, herkes için hemen işe yarar)
3. Minimap algılama → düşman jungler takibi
4. Jungle rotası + güvenli kamplar
5. Build paneli (her rol)
6. Laner miss uyarıları
7. Back ve push göstergeleri (arkadaşlar için önemli)
8. Paketleme (exe) ve farklı çözünürlüklerde deneme — arkadaşlara vermeden önce

## 3. Hedef olmayanlar

- **Kule menzili halkası** — oyun dünyasına çizim bellek okuma gerektirir; ayrıca oyun bunu zaten gösteriyor. Çıkarıldı.
- **Otomatik ping / miss call** — oyuna girdi göndermek otomasyon sayılır. Onun yerine ekranda uyarı; pingi kullanıcı atar.
- Düşman ulti / summoner spell süresi takibi (Riot açıkça yasaklıyor).
- Jungle kamp yeniden doğma sayaçları (oyunun kendisinde var).
- Baron, Herald, Atakhan sayaçları — bu sürümde yok; ejderha sayacı genişletilebilir yazılacak.
- Overwolf, herkese açık dağıtım, kurulum sihirbazı (installer), otomatik güncelleme, çoklu dil.
- **Yalnızca Summoner's Rift 5v5** (normal, dereceli, Practice Tool, botlu özel oyun) *(tasarımcının kararı)*. ARAM, Arena, URF vb. algılanır ve overlay o modlarda kapalı kalır.

## 4. Kesinlikle olmaması gerekenler (anti-hedefler)

Teknik olarak çalışsa bile şunlardan biri olursa proje başarısız sayılır:
- Oyun sürecine dokunan herhangi bir şey (bellek okuma, DLL enjeksiyonu, DirectX hook, oyuna SendInput/tuş/tık).
- Overlay'in tıklamaları yutması ya da oyundan odağı çalması.
- Hissedilir FPS düşüşü veya input gecikmesi.
- **Sürekli yanlış alarm.** Sık yanılan bir "MISS" ya da "BACK" uyarısı kısa sürede görmezden gelinir; araç işe yaramaz hale gelir. Emin olunmayan durumda susmak, yanlış uyarı vermekten iyidir.

## 5. Kısıtlar ve ortam

- **Bilgisayar:** Windows 11, ekran 5120×1440 (32:9), RTX 5090. Birden fazla monitör olabilir.
- **Arkadaşların bilgisayarları** *(tasarımcının kararı)*: 16:9, 21:9, 32:9 her çözünürlük desteklenir; hiçbir ekran boyutu koda gömülmez. Minimap konumu her bilgisayarda kalibrasyonla bulunur. Birden fazla monitörde LoL'ün açık olduğu monitör otomatik bulunur.
- **Paketleme** *(tasarımcının kararı)*: PyInstaller ile tek klasörlük bir `.exe` (zip olarak paylaşılır). Python kurulumu gerekmez. Ayarlar exe'nin yanındaki dosyada; ayrıca sistem tepsisi (tray) menüsünden kalibrasyon, özellik aç/kapa ve çıkış.
- Ultrawide HUD modu (LTK Manager) artık kullanılmayacak; minimap varsayılan yerinde (sağ alt) kabul edilir. Kalibrasyon yine de minimap nerede olursa olsun çalışır.
- **Oyun modu:** Kenarlıksız (Borderless). Tam ekranda overlay görünmez; bu bilinen ve kabul edilen bir kısıt.
- **Python 3.14** kurulu. dxcam / OpenCV / PySide6 için 3.14 wheel'i yoksa proje için 3.12 veya 3.13 sanal ortamı kullanılır.
- **Arayüz dili:** Türkçe.
- **Live Client Data API:** self-signed sertifika (doğrulama kapatılır, yalnızca 127.0.0.1). Yalnızca maç içindeyken yanıt verir. Konum ve minion bilgisi **vermez**. Kullanılacak alanlar:
  - `activePlayer`: `currentGold`, `championStats` (can, mana, hareket hızı), `summonerName`/`riotId`
  - `allPlayers[]`: `championName`, `team` (ORDER/CHAOS), `items[]`, `level`, `position`, `summonerSpells`, `isDead`, `respawnTimer`
  - `events.Events[]`: `DragonKill` (`EventTime`, `DragonType`), `GameStart`
  - `gameData.gameTime`
- **Statik veri:** Riot Data Dragon — şampiyon ikonları, item verisi (fiyat, parçalar, istatistikler, etiketler), şampiyon etiketleri. Yama sürümü değişince yeniden indirilip önbelleğe alınır.
- **Meta build verisi:** Bir LoL istatistik sitesinden, yama başına bir kez çekilip yerel olarak önbelleğe alınır. Site erişilemezse son önbellek, o da yoksa yalnızca kurallar kullanılır. Oyun sırasında siteye istek atılmaz.

## 6. Yaklaşımlar

| | Yaklaşım | Artı | Eksi |
|---|---|---|---|
| **A — seçildi** | Tek parça Python uygulaması: dxcam + OpenCV (görüntü), PySide6 şeffaf pencere (overlay), requests (API) | Tek program; görüntü işleme Python'da en güçlü; kişisel araç için en hızlı yol | Arayüz web teknolojileri kadar esnek değil |
| B | Electron arayüzü + Python görüntü işleme yan servisi | Daha şık arayüz | İki ayrı çalışma ortamı, aralarında iletişim katmanı; kişisel araç için gereksiz |
| C | Overwolf | Tam ekranda da overlay görünür (Mobalytics'in kullandığı) | Geliştirici + Riot onayı gerekir; Overwolf kuralları back/push önerilerini yasaklıyor; HTML/JS'de görüntü işleme zahmetli |

Kullanıcı A'yı seçti.

## 7. Bileşenler ve davranış

### 7.1 Genel yapı

Tek Python süreci, birbirinden ayrık modüller:
- **Oyun verisi okuyucu** — Live Client API'yi ~2 Hz sorgular, oyunun başladığını ve bittiğini algılar. Değişiklikleri (yeni item, ejderha olayı vb.) diğer modüllere bildirir.
- **Statik veri** — Data Dragon + meta build önbelleği.
- **Görüntü** — Ayrı thread'de minimap bölgesini yakalar, düşman ikonlarını ve minion noktalarını bulur.
- **Mantık** — Takipçi, build kuralları, back/push, ejderha sayacı.
- **Overlay** — Şeffaf, her zaman üstte, tıklamaları oyuna geçiren (click-through), odak almayan pencere(ler).
- **Ayar ve kalibrasyon** — Minimap alanı, kısayollar, eşikler; tek bir ayar dosyasında, elle düzenlenebilir.

Oyun açık değilken uygulama sessizce bekler; maç başlayınca kendiliğinden devreye girer.

### 7.2 Kalibrasyon

- İlk çalıştırmada kullanıcı minimap alanını ekranda bir dikdörtgenle işaretler. Kaydedilir.
- Kısayol tuşuyla yeniden kalibrasyon yapılabilir (minimap ölçeği oyunda değiştirilirse).
- Minimap piksel koordinatları harita birimlerine (0–14870) çevrilir; tüm mesafe hesapları harita biriminde yapılır.

### 7.3 Minimap takibi

**Algılama**
- Minimap bölgesi saniyede 5–10 kez yakalanır.
- Düşman takımı API'den bilindiği için yalnızca o 5 şampiyonun ikonu aranır. Düşman ikonları kırmızı çerçeveli dairelerdir.
- Hedef: görünür hale gelen düşman ≤0,5 sn içinde yakalanmalı; yanlış eşleşme nadir olmalı. Yöntemin ayrıntısı (aday daire bulma + ikon eşleme vb.) yapan kişiye kalmıştır.
- Kendi şampiyonun ve takım arkadaşları da algılanabilir (push mantığı için kendi konumun gerekir).

**Jungler**
- Düşman jungler, summoner spell'lerinde Smite olan oyuncudur.
- Göründüğü sürece konumu canlı izlenir. Kaybolduğunda overlay, minimap üzerine son konumu, "X sn önce" sayacını ve ulaşabileceği alanı çizer.
- Ulaşılabilir alan = son konum + tahmini hareket hızı × geçen süre (botlara göre tahmin; ayarlanabilir sabit). Basit bir daire yeterli; duvarlar hesaba katılmaz.
- Jungler ölüyse (`isDead`) işaret kaldırılır; doğunca kendi üssünde varsayılır.
- **Bilgi bayatlaması** *(tasarımcının kararı)*: ~380 birim/sn hızla daire 20–30 sn içinde haritanın büyük kısmını kaplar. Daire haritanın belirli bir oranını (ilk değer %50, ayarlanabilir) aştığında jungler durumu **"BİLİNMİYOR"** olur. Bu durumda jungle rotası ve push göstergesi jungler'a dayanarak "riskli" demez, "bilinmiyor" der. Yol bulma / akıllı tahmin modeli bu sürümde yok.

**Laner miss uyarısı**
- Her düşman laner'ın (`position`: TOP / MIDDLE / BOTTOM / UTILITY) koridoru bilinir.
- Laner kendi koridorunda görülmüş, sonra **10 sn** boyunca hiç görünmemişse: ekranda büyük "MID MISS" (TOP / BOT / SUP) + ses.
- Uyarı verilmeyen durumlar: laner ölü, uyarı zaten verilmiş ve laner henüz yeniden görülmemiş, oyunun ilk ~1:30'u.
- **Görüş kaybı ≠ miss** *(tasarımcının kararı)*: Düşman yalnızca takımımızdan biri onu görüyorsa minimapte görünür. Bu yüzden takip **dost şampiyonları da** algılar (mavi çerçeveli ikonlar). Laner kaybolduğu anda o koridorda hiçbir dost şampiyon yoksa (dost back attı, öldü) uyarı **verilmez**; kayıp yalnızca "görüş yok" olarak işaretlenir. Wardlar hesaba katılmaz.
- Recall ile miss ayırt edilemez (API düşman recall'ını vermez). Bu kabul edilir: oyuncuların sözlü miss call'u da aynı belirsizliği taşır.
- Kapsam *(tasarımcının kararı)*: dört koridorun hepsi; her koridor tek tek ayarlardan kapatılabilir.
- `position` boşsa (bazı modlarda olur) rol, summoner spell ve şampiyon verisinden tahmin edilir; emin olunamıyorsa o oyuncu için miss uyarısı verilmez.
- Süre (10 sn) ayarlanabilir.

### 7.4 Jungle rotası

- Kullanıcı jungler ise (Smite'ı var) maç başında, şampiyonu ve tarafı (mavi/kırmızı) için önerilen clear rotası gösterilir.
- Kaynak: meta siteden rota verisi varsa o; yoksa tarafa göre yerleşik şablon rotalar.
- Oyun sırasında: düşman jungler'ın ulaşılabilir alanına giren kendi kamplarının "riskli", diğerlerinin "güvenli" olarak işaretlenmesi.

### 7.5 Build paneli

- **Taban:** Kendi şampiyonun + rolün için meta build (item sırası, botlar).
- **Kurallar:** Karşı takımın şampiyonları ve itemları değiştikçe yeniden değerlendirilir. Örnekler:
  - Çok iyileşme (şampiyon/itemlardan) → anti-heal itemi öne
  - Hasarın çoğu AD → zırh; çoğu AP → büyü direnci
  - Karşı tank zırh/MR diziyor → penetrasyon itemı öne
  - Ağır CC → Merkür botları / direnç
  - Patlayıcı suikastçi öne geçti → Zhonya / koruyucu item
- Kurallar kod değil **veri dosyasında** tutulur; kullanıcı yeni kural ekleyebilir.
- Panel: sıradaki 3 item ve her birinin yanında kısa gerekçe ("karşı: 3 AD, Aatrox iyileşme"). Kısayolla aç/kapa.

### 7.6 Back göstergesi

- Girdiler: mevcut gold, build'deki sıradaki anlamlı parçanın fiyatı, can % ve mana %, düşman laner/jungler görünürlüğü.
- İki seviye *(tasarımcının kararı)*:
  - **Küçük ipucu "ITEM HAZIR":** gold tek başına sıradaki parçaya yetiyor → panelde sessiz bir not ("1300g – BF Sword alınabilir"). Büyük uyarı değil.
  - **Büyük "BACK":** yalnızca birden fazla koşul birleşince yanar ve gerekçe yazar. Örnekler:
    - Gold yetiyor **ve** (can veya mana düşük **ya da** push göstergesi dalganın düşman kulesine gittiğini söylüyor)
    - Can düşük **ve** düşman laner/jungler görünmüyor → "Can %25, jungler kayıp"
- Eşikler ayarlanabilir. Kural: emin değilse gösterme.

### 7.7 Push göstergesi

- Minimapte kendi koridorundaki minion noktaları (dost/düşman renkleri) okunur; dalganın nehre göre konumu tahmin edilir.
- Birleştirilen bilgiler: dalga konumu, karşı laner görünür mü, düşman jungler'ın ulaşılabilir alanı kendi konumunu kapsıyor mu.
- Çıktı: **PUSH GÜVENLİ / RİSKLİ / BİLİNMİYOR**. Görüş yoksa "bilinmiyor". Tahmin olduğu açıkça belirtilir.

### 7.7b Minion dalgası sayacı *(2026-11-29'da eklendi; lane planında yapılacak)*

- Minion dalgaları oyun süresine bağlı sabit aralıklarla çıkar (ilk dalga ve aralık ayar dosyasında sabit; yapan kişi güncel yama değerlerini doğrular — şu an bilinen: her 30 sn'de bir dalga, top tipi dalga her 3. dalgada). Bu yüzden **ekran okumadan, yalnızca `gameTime` ile** hesaplanır.
- Her koridor için "sıradaki dalga kendi kulene / koridorun ortasına **X sn** içinde gelir" sayacı. Koridor uzunluğu farklı olduğundan (mid kısa) yürüme süreleri koridor başına sabittir.
- Back/push göstergesini besler:
  - **Back zamanlaması:** recall (8 sn) + üsten koridora yürüme süresi, sıradaki dalganın kuleye varış süresinden kısaysa → "ŞİMDİ BACK AT, dalgaya yetişirsin". Değilse → "dalgayı kuleye ittir, sonra back".
  - **Cannon dalgası** yaklaşıyorsa ayrıca belirtilir (genelde kaçırılmaması istenir).
- Sayaç her zaman ekranda küçük bir satırdır; büyük uyarı değildir.

### 7.8 Ejderha sayacı

- İlk ejderha 5:00'te doğar; kesildikten 5:00 sonra yeniden doğar. Elder ve diğer süreler yamaya göre değişebileceği için ayar dosyasında sabit olarak tutulur; yapan kişi güncel değerleri doğrular.
- Doğuşa 60 / 30 / 15 sn kala ekranın ortasında büyük yazı (birkaç saniye görünür, oyunu kapatmaz), son 10 sn geri sayım, doğduğunda "EJDERHA DOĞDU".
- Kaynak: API'deki `DragonKill` olayının `EventTime`'ı + oyun süresi.

### 7.9 İmleç kilidi

- LoL penceresi öndeyken Windows `ClipCursor` ile imleç oyun ekranına hapsedilir.
- Oyun önde değilse (alt-tab) kilit kalkar. Kısayolla aç/kapa.
- Oyun sürecine dokunmaz; tamamen Windows seviyesinde.

### 7.10 Minimap aynası — ERTELENDİ, ilk sürümde yapılmayacak

Not olarak saklanıyor. Önerilen fikir (alternatifi: oyunu ortada dar pencerede oynatmak):

- Takip için zaten yakalanan minimap görüntüsü, kullanıcının seçtiği yere ve boyuta büyütülerek çizilir (ilk konum: ekranın alt-ortası).
- Jungler işareti, "X sn önce" sayacı ve ulaşılabilir alan aynanın üzerinde de görünür.
- Ayna yalnızca görüntüdür, tıklanamaz (click-through). Kamera/ping için gerçek minimap kullanılır; aynaya gelen tıklamayı oyuna aktarmak oyuna girdi göndermek olur.
- Ayna, algılamadan bağımsız olarak daha akıcı (~30 fps) güncellenir; konumu, boyutu ve opaklığı ayarlanabilir; kısayolla aç/kapa.

### 7.11 Şampiyon seçimi yardımcısı *(eklendi; ayrı bir planda yapılacak)*

- **Kaynak:** League Client'ın yerel API'si (LCU). İstemci kurulum klasöründeki `lockfile`'dan port ve parola okunur; yalnızca 127.0.0.1. Bu istemciyle konuşur, oyunla değil. Rün yükleme Mobalytics/Blitz'in de kullandığı yöntemdir.
  - Seçim durumu: `GET /lol-champ-select/v1/session` (kendi şampiyonun, rolün, karşı takımın kilitlediği şampiyonlar)
  - Rün: `GET/POST/DELETE /lol-perks/v1/pages` — uygulamanın kendi sayfası ("LoL Helper") güncellenir/yenilenir; kullanıcının diğer sayfalarına dokunulmaz. Sayfa limiti doluysa yalnızca uygulamanın kendi sayfası değiştirilir, yoksa kullanıcıya bildirilir.
  - Item seti: `/lol-item-sets/v1/item-sets/{summonerId}/sets` — uygulamanın kendi seti.
  - Summoner spell: `PATCH /lol-champ-select/v1/session/my-selection`.
- **Veri:** Meta build verisiyle aynı istatistik sitesi (yama başına önbellek): şampiyon+rol için en yüksek kazanma oranlı rün/item/spell; rol bazlı matchup kazanma oranları (counter listesi). Yeterli maç sayısı olmayan seçenekler elenir (düşük örneklemli %60'lar yanıltır).
- **Ekran:** League Client penceresinin yanında/üstünde küçük panel: "Rünleri yükle" düğmesi, önerilen spell'ler, counter listesi (şampiyon + kazanma oranı). Panel **tıklanabilir** olmalı (oyun overlay'inden farklı olarak) ama odak çalmamalı.
- **Tek tık = kullanıcının tıklaması.** Uygulama hiçbir şeyi kendiliğinden kilitlemez, seçmez, yüklemez.
- Dereceli seçimde karşı oyuncu isimleri gizli; yalnızca şampiyonlar kullanılır.

## 8. Test ve doğrulama

- Live Client API maç içinde gerekir: **Practice Tool** ve botlu özel oyun ile test edilir.
- API yanıtları kaydedilip tekrar oynatılabilir olmalı; mantık modülleri oyun açmadan test edilebilsin.
- Görüntü işleme kaydedilmiş minimap ekran görüntüleri/videoları üzerinde test edilir; gerçek maçlardan örnek toplanır.
- Performans ölçülür: oyundaki FPS'e etkisi ve uygulamanın CPU kullanımı.

## 9. Yapan kişiye kalanlar

- Görüntü işleme algoritmasının ayrıntıları (ikon eşleme yöntemi, eşikler).
- Hangi istatistik sitesinin kullanılacağı ve verinin nasıl çekileceği.
- Arayüzün görsel stili, panel yerleri, kısayol tuşları, ses dosyaları.
- Dosya/klasör yapısı, ayar dosyası formatı, kurallar dosyasının şeması.
- Back/push/miss eşiklerinin ilk değerleri (hepsi ayarlanabilir olmalı).
