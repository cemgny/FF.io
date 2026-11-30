# Feeder.io — Oyun İçi Deneme Adımları

Kod ve otomatik testler hazır (389 test geçiyor, replay duman testi temiz). Aşağıdakiler **gerçek oyunda / istemcide**
senin gözünle doğrulanması gerekenler. Çalışmayan bir madde olursa ekran görüntüsü + kısa not yeter.

## Başlatma

Önce tepsideki eski Feeder.io'yu kapat (sağ tık → **Quit**), sonra ana klasörden başlat:

```powershell
cd "E:\AI PROJECTS\LoL Addon"; .venv\Scripts\python -m lolhelper
```

Kısayollar: **Ctrl+Alt+L** imleç kilidi · **Ctrl+Alt+D** ejderha uyarıları · **Ctrl+Alt+M** minimap kalibrasyonu ·
**Ctrl+Alt+B** build paneli.

## 1. Şampiyon seçimi (özel oyun → botlara karşı)

- [ ] Panel istemcinin yanında açılıyor mu (1080p'de de istemciyi kapatmamalı)?
- [ ] Karşı takım seçince **COUNTERS** satırında 5 şampiyon ikonu + kazanma oranı; yasaklı/alınmış şampiyonlar listede yok.
- [ ] Şampiyon üzerine gelince build: rün ağacı ikonları, spell'ler, yetenek sırası (Q › W › E), itemler.
- [ ] **Build seçimi (yeni):** RUNES ve ITEMS başlıklarının yanında en yüksek winrate'li 3 seçenek (yüzdeleriyle);
      tıklayınca altındaki rün sayfası / item yolu değişiyor. IMPORT ALL seçili olanı yükler; oyunda NEXT ITEMS da
      seçtiğin item yolunu izler.
- [ ] **IMPORT ALL** → ilk seferde "hangi rün sayfası" sorusu → bir sayfa seç → rünler yalnızca o sayfaya yazılıyor,
      diğer sayfalar değişmiyor; Flash aynı tuşta; mağazada "Feeder.io – <şampiyon>" item seti.
- [ ] ARAM / Arena lobisinde panel **görünmemeli**.
- [ ] Alt-Tab yapınca panel gizleniyor, istemciye dönünce geri geliyor.

## 2. Oyun içi (Practice Tool veya botlara karşı, Kenarlıksız mod)

- [ ] **Ejderha:** 4:00'te üst-ortada "DRAGON IN 60s" (LoL duyuru stilinde) + **ejderha kükremesi** (60/30/15 sn ve
      Elder'da); son saniyelerde geri sayım ve tık sesi; doğunca uyarı yok (oyun zaten duyuruyor). MISS uyarıları
      kükremez, kendi çan sesini çalar.
- [ ] **Overlay taşıma (Shift + sürükle):** oyun içinde **Shift basılıyken** kareleri / noktaları / lane göstergesini
      sol tıkla tutup sürükle → grup birlikte taşınır, bırakınca yeri kaydedilir. Build paneli de aynı şekilde.
      (Yedek yol: Tepsi → **Move objective timers** → sürükle veya ok tuşları, Enter ile kilitle.)
- [ ] **Oyun içi ayarlar (⚙, yeni):** objektif karelerinin solundaki çark ikonuna tıkla → AYARLAR paneli yukarı açılır;
      bir satıra tıklayınca o özellik açılır/kapanır (tepsi menüsüyle aynı anda güncellenir); çarka tekrar ya da
      panel dışına tıklayınca kapanır. Alt-tab gerekmez.
- [ ] **Overlay boyutu (yeni):** ⚙ panelinin altındaki **Overlay size − / +** ile %60–200 arası (10'ar); kareler,
      noktalar, lane göstergesi, build paneli ve ejderha yazısı birlikte büyür/küçülür. Kareler yukarı doğru büyür,
      item paneline binmez. Tepside de **Overlay size** alt menüsünde hazır boyutlar var.
- [ ] **Ekran paylaşımı (yeni):** Discord/OBS paylaşımında ve ekran görüntüsünde overlayler görünüyor; sadece
      minimapteki jungler işaretleri görünmez (takip kendi çizimini okumasın diye). Ayarlar → **Hide from screen
      capture** açılınca hepsi paylaşımdan gizlenir.
- [ ] **Objektif kareleri:** varsayılan yer item panelinin hemen üstü. Ejderha karesi saat yönünde açılan karartmayla
      geri sayıyor; 8:00'de böcek karesi "UP"; böceklerden sonra Herald, sonra Baron.
- [ ] **Düşman durum noktaları (yeni):** karelerin hemen sağında **TOP · JNG · MID · BOT · SUP**, her birinin altında
      bir nokta — 🟢 kendi lane'inde (jungler: son 5 sn içinde görüldü), 🟠 MISS (5 sn görünmedi / lane'den çıktı),
      🔴 ölü, ⚪ gri = henüz bilgi yok. Jungler oynarken de görünmeli. Tepsi → **Lane status dots** ile aç/kapat.
      (Botlara karşı özel oyunda pozisyon bilgisi gelirse lane noktaları dolar; gelmezse yalnızca JNG çalışır.)
- [ ] **Dalga çubukları + GANK (yeni):** TOP/MID/BOT noktalarının altında ince çubuk: sol = bizim kule, sağ = onların;
      beyaz çizgi dalgaların buluştuğu yer. Jungler oynarken: düşman dalgası bizim yarıya itilmiş ve o lane'in rakibi
      görünür (ya da ölü) ise sütun altın çerçeve + **GANK** yazar. Rakip MISS ise GANK yanmaz.
- [ ] **Gank önceliği (yeni):** TOP/JNG/MID/BOT noktasının sağında iki küçük satır: seviye farkı (+1lv) ve item değeri
      farkı (+1.2k), bizim taraf eksi onlarınki; BOT ikiliyi birlikte sayar. Yeşil öndeyiz, kırmızı gerideyiz, "=" eşit.
      TAB tablosuyla karşılaştır.
- [ ] **Jungler takibi:** minimap kalibrasyonu (bir kere): ⚙ → **Calibrate minimap** (ya da Ctrl+Alt+M), kutu
      minimapin üstünde gelir, gerekirse sürükleyerek düzelt, ekrandaki **SAVE**'e bas. Düşman jungler sise girince kırmızı halka
      + "Ns" + büyüyen alan; bir süre sonra "JUNGLER ?". Jungler minimapte **belirince kılıç çekme sesi**
      (Tepsi → **Jungler spotted sound**).
- [ ] **Lane göstergeleri** (bir lane şampiyonuyla): karelerin **üstünde** "NEXT WAVE m:ss" (cannon dalgasında
      "· CANNON"), "PUSH SAFE / PUSH RISKY / WAVE INCOMING / EVEN WAVE", altın yetince "ITEM …g · <item>", canın
      azalınca / dalga itilmişken "BACK" + sebep. Ölüyken ve üste dönmüşken öneri yok.
- [ ] **MISS uyarısı:** herhangi bir lane'deki rakip koridordan çıkıp 5 sn görünmeyince (⚙ → **MISS after** ile 3–30 sn) "MID MISSING" (TOP/BOT/SUP)
      + ses — sadece kendi lane'in için değil, hepsi için.
- [ ] **Build paneli:** Ctrl+Alt+B ile aç/kapat; karşı takımın itemlarına göre önerilen itemler. Item üzerine gelince
      isim, fiyat ve açıklama. Tepsi → **Move build panel** ile yerini değiştir.
- [ ] **Yerleşim:** kareler, noktalar ve lane göstergesi 16:9, 21:9 ve 32:9'da ekranın içinde ve yetenek çubuğunun
      yanında kalıyor mu? (Farklı çözünürlüğe geçince yeniden yerleşmeli.)
- [ ] **Maç sonu raporu (yeni):** maç bitip istatistik ekranı gelince ~5–30 sn içinde istemcinin yanında POST-GAME paneli
      çıkmalı (sonuç, KDA, notlar, altta TEAM listesi). **FULL REPORT** tarayıcıda sayfayı açar; takım tablosunda bir
      şampiyona tıklayınca o oyuncunun bölümü açılır, "↑ All players" geri getirir. Yeni maça girince panel kaybolur.
      Tepsi → **Last game report** son raporu açar. Panel 2 dakikada gelmezse feeder.log'u gönder.
- [ ] FPS: özellikler açık/kapalıyken karşılaştır (Ctrl+F oyun içi FPS göstergesi).

## Kayıt (isteğe bağlı, sonraki iyileştirmeler için çok faydalı)

```powershell
cd "E:\AI PROJECTS\LoL Addon"; .venv\Scripts\python tools\record_game.py
```

Bir maç boyunca açık bırak; `recordings\` altına kayıt düşer. Böcek/Herald olay adlarını ve dalga zamanlarını gerçek
veriyle doğrulamak için kullanacağım.
