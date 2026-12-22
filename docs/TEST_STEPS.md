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
- [ ] **Tek tık içe aktarma (v0.2.0):** **Import runes, spells and items** → soru sormadan, istemcide o an **seçili olan
      rün sayfasının üzerine** yazar (sayfanın adı "Feeder.io" olur); diğer sayfalar değişmiyor. Seçili sayfa hazır
      (düzenlenemeyen) sayfaysa son yazdığı / ilk kendi sayfana yazar; hiç sayfan yoksa yeni sayfa açar.
      Flash aynı tuşta; mağazada "Feeder.io – <şampiyon>" item seti.
- [ ] ARAM / Arena lobisinde panel **görünmemeli**.
- [ ] Alt-Tab yapınca panel gizleniyor, istemciye dönünce geri geliyor.

## 2. Oyun içi (Practice Tool veya botlara karşı, Kenarlıksız mod)

- [ ] **Ejderha:** 4:00'te üst-ortada "DRAGON IN 60s" (LoL duyuru stilinde) + **ejderha kükremesi** (60/30/15 sn ve
      Elder'da); son saniyelerde geri sayım ve tık sesi; doğunca uyarı yok (oyun zaten duyuruyor). MISS uyarıları
      kükremez, kendi çan sesini çalar.
- [ ] **Overlay taşıma (Shift + sürükle):** oyun içinde **Shift basılıyken** kareleri / noktaları / lane göstergesini
      sol tıkla tutup sürükle → grup birlikte taşınır, bırakınca yeri kaydedilir. Build paneli de aynı şekilde.
      (Yedek yol: Tepsi → On screen → **Move objective timers** → sürükle veya ok tuşları, Enter ile kilitle.)
- [ ] **Oyun içi ayarlar (⚙, yeni):** objektif karelerinin solundaki çark ikonuna tıkla → ayar paneli yukarı açılır; solda kategoriler var,
      bir satıra tıklayınca o özellik açılır/kapanır (tepsi menüsüyle aynı anda güncellenir); çarka tekrar ya da
      panel dışına tıklayınca kapanır. Alt-tab gerekmez.
- [ ] **Overlay boyutu (yeni):** ⚙ → On screen → **Overlay size − / +** ile %60–200 arası (10'ar); kareler,
      noktalar, lane göstergesi, build paneli ve ejderha yazısı birlikte büyür/küçülür. Kareler yukarı doğru büyür,
      item paneline binmez. Tepside de On screen → **Overlay size** alt menüsünde hazır boyutlar var.
- [ ] **Ekran paylaşımı (yeni):** Discord/OBS paylaşımında ve ekran görüntüsünde overlayler görünüyor; sadece
      minimapteki jungler işaretleri görünmez (takip kendi çizimini okumasın diye). Ayarlar → **Hide from screen
      capture** açılınca hepsi paylaşımdan gizlenir.
- [ ] **Objektif kareleri:** varsayılan yer item panelinin hemen üstü. Ejderha karesi saat yönünde açılan karartmayla
      geri sayıyor; 8:00'de böcek karesi "UP"; böceklerden sonra Herald, sonra Baron.
- [ ] **Düşman durum noktaları (yeni):** karelerin hemen sağında **TOP · JNG · MID · BOT · SUP**, her birinin altında
      bir nokta — 🟢 kendi lane'inde (jungler: son 5 sn içinde görüldü), 🟠 MISS (5 sn görünmedi / lane'den çıktı),
      🔴 ölü, ⚪ gri = henüz bilgi yok. Jungler oynarken de görünmeli. Tepsi → On screen → **Lane status dots** ile aç/kapat.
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
      (Tepsi → Sound → **Jungler spotted sound**).
- [ ] **Lane göstergeleri** (bir lane şampiyonuyla): karelerin **üstünde** "NEXT WAVE m:ss" (cannon dalgasında
      "· CANNON"), "PUSH SAFE / PUSH RISKY / WAVE INCOMING / EVEN WAVE", altın yetince "ITEM …g · <item>", canın
      azalınca / dalga itilmişken "BACK" + sebep. Ölüyken ve üste dönmüşken öneri yok.
- [ ] **MISS uyarısı:** herhangi bir lane'deki rakip koridordan çıkıp 5 sn görünmeyince (⚙ → **MISS after** ile 3–30 sn) "MID MISSING" (TOP/BOT/SUP)
      + ses — sadece kendi lane'in için değil, hepsi için.
- [ ] **Build paneli:** Ctrl+Alt+B ile aç/kapat; karşı takımın itemlarına göre önerilen itemler. Item üzerine gelince
      isim, fiyat ve açıklama. Tepsi → On screen → **Move build panel** ile yerini değiştir.
- [ ] **Yerleşim:** kareler, noktalar ve lane göstergesi 16:9, 21:9 ve 32:9'da ekranın içinde ve yetenek çubuğunun
      yanında kalıyor mu? (Farklı çözünürlüğe geçince yeniden yerleşmeli.)
- [ ] **Maç sonu raporu (yeni):** maç bitip istatistik ekranı gelince ~5–30 sn içinde istemcinin yanında POST-GAME paneli
      çıkmalı (sonuç, KDA, notlar, altta TEAM listesi). **Open the full report** tarayıcıda sayfayı açar; takım tablosunda bir
      şampiyona tıklayınca o oyuncunun bölümü açılır, "↑ All players" geri getirir. Yeni maça girince panel kaybolur.
      Tepsi → **Last game report** son raporu açar. Panel 2 dakikada gelmezse feeder.log'u gönder.
- [ ] **Orman çağrıları (yeni, v0.2.0):** jungler oynarken (Smite ya da JUNGLE pozisyonu) karelerin **üstünde** tek satır
      çağrı + altında dayanağı. Rakip jungler üst tarafta / top'a gank atarken: yeşil **INVADE THEIR BOT SIDE** +
      "jungler ganking top 3s ago · blue, gromp, wolves" (kamplar rakibin o taraftaki kampları — doğru mu bak).
      Rakip jungler ölüyken (12 sn+): **INVADE · JUNGLER DEAD 23s**. Senin ormanındayken kırmızı
      **JUNGLER IN YOUR TOP JUNGLE**. Mid'deyken / 15 sn'den eski görülmüşse gri bilgi satırı. 1:40'tan önce ve
      jungler hiç görülmemişken satır yok. Tepsi / ⚙ → **Jungle calls** ile aç/kapat. Minimap takibi açık olmalı.
- [ ] **Yeni görünüm (v0.2.0):** ⚙ paneli gruplu (Alerts / On screen / League client / System), fare üstüne gelince
      satır aydınlanır, açık anahtarlar turkuaz. Objektif geri sayımı son 30 sn'de altın renge döner, "UP" altın etiket.
      Uyarı yazısının arkasında yanlara sönen koyu bant var — parlak dövüşlerde okunuyor mu? Tepsi ikonu artık altın "F".
- [ ] **MISS düzeltmesi (v0.2.0):** kendi laner'ın rakibin yanında dururken rakip kaybolursa artık ~6 sn sonra MISS
      sayacı başlamalı (eskiden hiç uyarmıyordu). Aynı şampiyon iki takımda da varsa (blind/Swiftplay) MISS yine çalışmalı.
- [ ] **Boyutlandırma (yeni, v0.2.0):** herhangi bir elemanın üstünde **Shift + sağ tık basılı** tutup **sağa çek → büyür,
      sola çek → küçülür** (her ~24 px bir adım, %10; %50–%300). Dene: objektif kareleri (noktalar ve ⚙ birlikte),
      şerit/orman satırı, Next items paneli, şampiyon seçimi paneli, oyun sonu paneli. Bırakınca kaydediliyor mu
      (yeniden başlatınca aynı boyut)? Oyunda Shift + sağ tık oyuna da gidiyor — rahatsız ediyor mu, not al.
      Şampiyon seçimi ve oyun sonu panelleri artık varsayılan **%150**.
- [ ] **Tanıtım balonları (yeni, v0.2.0):** her eleman ekranda ilk göründüğünde yanında ~10 sn'lik açıklama balonu
      (sırayla, tek tek; bir kez gösterilir). Yazılar okunuyor mu, bir şeyin üstünü kapatıyor mu? Tepsi →
      **Show the intro tips again** hepsini sıfırlar.
- [ ] **Minimap'te MISS işareti (yeni, v0.2.0):** MISS çağrısı gelen rakibin **son görüldüğü yerde** minimap üzerinde sarı
      **?** (yalnızca sende görünür, oyuna ping gitmez). Rakip yeniden görününce / ölünce / 45 sn sonra kalkmalı.
      Yer doğru mu? Tepsi → Alerts → Miss alerts kapalıyken işaret de yok.
- [ ] **Minimap aynası (yeni, v0.2.0):** Tepsi / ⚙ → **Minimap mirror** aç (varsayılan kapalı; minimap kalibre edilmiş
      olmalı, Ctrl+Alt+M). Oyunda minimap'in canlı kopyası çıkar. **Shift + sol sürükle** ile taşı, **Shift + sağ tık
      sürükle** ile büyüt/küçült. Bak: görüntü akıcı mı (~20 kare/sn), gecikme var mı, jungler çemberi ve sarı **?**
      kopyada da görünüyor mu, alt-tab'de kayboluyor mu, FPS etkisi. Tıklamalar aynadan oyuna geçer (ayna yalnızca
      gösterir, üstüne tıklayıp kamera oynatılamaz).
- [ ] **Objektif fırsatı çağrıları (yeni, v0.2.0):** rakipten en az 2 kişi fazla ölüyken ve objektif ayaktayken (ya da
      onlar dönmeden çıkacaksa) ortada sesli uyarı: **5v3 · 24s · TAKE BARON** (süre = ilk rakibin dönmesine kalan).
      Baron/Elder için en az 20 sn, diğerleri için 10 sn pencere gerekir. Rakip jungler haritanın öbür tarafında
      yeni görülmüşse ya da ölüyse: **DRAGON FREE · JUNGLER TOP** / **DRAGON IN 22s · JUNGLER TOP** /
      **BARON FREE · JUNGLER DEAD 20s**. Aynı çağrı 60 sn içinde tekrarlanmaz; sen ölüyken çıkmaz.
      Bak: doğru anda mı geliyor, fazla mı sık? Tepsi / ⚙ → **Objective calls**.
- [ ] **Güç sıçraması akışı (yeni, v0.2.0):** ekranın **sol üst köşesinde** küçük satırlar, ortada değil. Rakip ilk üç
      büyük itemini (2000+ altın) tamamladığında solda **item görseli**, sağında şampiyon adı + item adı (Draven /
      Bloodthirster); 6 / 11 / 16 olduğunda şampiyon görseli + **Level 6**. Sessiz, satır ~7 sn kalır, en fazla 5 satır.
      Oyunun ortasında uygulamayı açarsan eskileri saymaz. Bak: köşede fark ediliyor mu, oyunun kendi sol üst
      göstergeleriyle çakışıyor mu? Tepsi / ⚙ → **Power spikes**.
- [ ] **Şampiyon seçimi — ban önerisi (yeni, v0.2.0):** ban sıran gelmeden / gelirken panelin üstünde **Worth banning**:
      en çok oynadığın (ustalık listesi, o role uygun) şampiyonlara karşı en çok kazanan 3 şampiyon, altında onların
      kazanma oranı; fare üstüne gelince "wins 54% against your Lee Sin". Üzerine geldiğin (hover) şampiyon iki kat sayılır.
      Banını yapınca bölüm kalkar. Bansız modlarda (Swiftplay/blind) hiç çıkmaz.
- [ ] **Şampiyon seçimi — takım notu (yeni, v0.2.0):** takımdan en az 3 seçim belliyken turuncu satır:
      "Team is all physical damage…", "Team is all magic damage…", "No front line: a tank would help".
      Notlar mantıklı mı?
- [ ] **Akışı taşıma / boyutlama (yeni, v0.3.0):** sol üstteki akış boşken de **Shift basılıyken fareyi o köşeye
      getir** → örnek satır görünür. Shift + sol sürükle ile taşı, Shift + sağ tık sürükle ile büyüt/küçült. Yeri ve
      boyutu yeniden başlatınca korunuyor mu?
- [ ] **Sıradaki item yolu (yeni, v0.3.0):** Next items panelinde ilk itemin altında **ara itemler** (yeşil çerçeve =
      sende var, altın = şu anki altınla alınır, gri = henüz değil) ve yanında **"2,150g to go · buy Pickaxe"**;
      altın yetince yeşil **"Buy now · 1,200g"**. Altın arttıkça rakam canlı düşüyor mu, ara item alınca çerçeve
      yeşile dönüyor mu, rakamlar dükkânla aynı mı?
- [ ] **Skill sırası oku (v0.3.3):** seviye atlayıp puan boştayken, verilecek yeteneğin üzerinde harfiyle parlak bir
      ok. HUD ölçeği 100 iken kendiliğinden oturmalı (Q, W, E ve R'nin hepsinde). **Oturmuyorsa:** Shift basılıyken fareyi yetenek çubuğuna getir → dört kesikli
      hücre (Q W E R) görünür; Shift + sol sürükle ile yeteneklerin üstüne oturt, Shift + sağ tık sürükle ile boyutla.
      Puanı verince ok kalkmalı; sıra op.gg'deki en çok oynanan sırayla aynı mı (şampiyon seçimindeki Q › W › E)?
      Sırayı bozarsan kalan puanları doğru öneriyor mu? Tepsi / ⚙ → **Skill order marker**.
      Not: istemcide skill sırası "import" diye bir şey yok; sıra build ile birlikte otomatik gelir.
- [ ] **Görüş hatırlatmaları (yeni, v0.3.0):** objektif çıkmadan ~75 sn önce sol üst akışta kontrol wardı görseliyle
      **"Dragon in 1:10"** + çantanda kontrol wardı varsa "Place your control ward at the pit", yoksa "No control
      ward: buy one and sweep the pit". 5:00'ten sonra kontrol wardsız ölürsen: **"No control ward — Buy one before
      you leave base"**. Her doğuş için bir kez. Fazla mı, az mı? Tepsi / ⚙ → **Vision reminders**.
- [ ] **Takım notu — CC (yeni, v0.3.0):** 3+ seçimde takımda güvenilir CC'si olan şampiyon yoksa "No crowd control…",
      4+ seçimde yalnızca bir tane varsa "Little crowd control…". Liste elle tutuluyor: yanlış sayılan şampiyon
      görürsen not al.
- [ ] **Maç geçmişi ve eğilimler (yeni, v0.3.0):** her biten maç `history\` klasörüne kaydedilir. Tepsi →
      **Trends: last 20 games**: istemci açıksa son 20 maçtan eksik olanları istemciden tamamlar, tarayıcıda sayfa
      açar: galibiyet oranı, ortalamalar, **"Keeps happening: work on these"** (ör. "12 of 20 · Low CS per minute"),
      iyi gidenler, şampiyon tablosu, maç listesi (kayıtlı raporu olan maçlar tıklanır). Rakamlar mantıklı mı,
      sayfa düzgün görünüyor mu?
- [ ] **Kurulum dosyası (yeni, v0.3.0):** `Feeder.io-0.3.0-Setup.exe` tek dosya; çalıştırınca
      `%LOCALAPPDATA%\Programs\Feeder.io` içine kurar, Başlat menüsüne kısayol koyar, uygulamayı açar. Eski zip
      kopyandaki `settings.json`'u oraya kopyalarsan ayarların gelir. Üstüne yeniden kurunca ayarlar, cache,
      raporlar ve geçmiş korunuyor mu?
- [ ] **Güncelleme (yeni, v0.3.0):** `settings.json` → `"update_repo": "sahip/depo"` yazılıysa açılışta GitHub'daki son
      sürüme bakar; yenisi varsa tepsi bildirimi + menüde **Install update X**. Tıklayınca indirir, SHA-256'yı
      doğrular, kapanır, kurar, yeniden açılır. Oyun sırasında kurmaz. Boşsa hiçbir yere bağlanmaz.
- [ ] FPS: özellikler açık/kapalıyken karşılaştır (Ctrl+F oyun içi FPS göstergesi).

## Kayıt (isteğe bağlı, sonraki iyileştirmeler için çok faydalı)

```powershell
cd "E:\AI PROJECTS\LoL Addon"; .venv\Scripts\python tools\record_game.py
```

Bir maç boyunca açık bırak; `recordings\` altına kayıt düşer. Böcek/Herald olay adlarını ve dalga zamanlarını gerçek
veriyle doğrulamak için kullanacağım.

## Claude review after a game (v0.3.0, off by default)

1. Claude Code must be installed and signed in on this PC (`claude` works in a terminal). Without it the app
   falls back to the Claude Code that the Claude desktop app keeps for itself (not yet confirmed on a PC that
   only has the desktop app).
2. Tray → League client → **Claude review after each game**.
3. Finish a game. The post-game panel appears as before; one to three minutes later it gains
   **Claude's verdict** (a one-line roast, who carried, who fed) and
   **One thing to fix · Claude**. The saved page gets the verdict at the top and, for each of the ten players
   (click a row in the team tables), a nickname, a summary, did well / to fix and the one thing to fix.
4. With Claude Code missing or signed out nothing breaks: the report stays as it was and the log says why.

## Jungle route on the minimap (v0.3.0)

1. Play a game as the jungler (Smite). From loading in until 4:30 the minimap shows the first clear as numbered
   discs 1–7 joined by a dashed line: 1 is the starting buff, 7 the scuttle.
2. Check that every disc sits on its camp. They were placed from known map coordinates and checked only against
   the map image, not in a game.
3. Tray → Map & jungle → **Route starts at red buff** flips the order; **Jungle route (first clear)** turns it off.
4. Clear a camp and walk away: its disc disappears and the rest are numbered again, 1 being the next camp.
   This reads your own icon on the minimap (at a camp for 4 seconds, then gone) and has not been tried in a
   game: check that camps are ticked off, and that walking past one does not tick it.
5. Without Smite, or after 4:30, nothing is drawn. The minimap mirror shows the same route.

## 10 and 20 minute check (v0.3.0)

1. At 10:00 and at 20:00 the feed (top left) shows two lines: your CS against a target for your rank, your own
   average once three games in that role are saved, and your opponent's CS; then your item gold against theirs.
2. The rank targets are round numbers kept by hand, not measured averages. Supports get the item line only.
3. Tray → Alerts → **10 and 20 minute check** turns it off.

## Player scouting

1. Start a game. Over the loading screen a panel lists both teams by champion: rank, season win rate and games,
   a win or loss streak, and how many of the last 10 games were on this champion. It stays until you close it.
2. This reads other players' ranked and match-history pages from the client and has not been tried against a
   live client: check that the rows fill in. Rows that cannot be read stay "Unranked".
3. In the game: Shift + drag moves the panel and the place is kept for the next game; **–** folds it to a bar, a click
   on the bar unfolds it; **X** closes it for this game; Ctrl+Alt+S brings it back.
4. The rows are in role order; your row has a gold edge and your opponent's a red one. A "?" after a role means it
   was worked out from where the champion is usually played: it should go once the game itself has started.
5. Tray → League client → **Player scouting** turns it off.

## Claude game plan (v0.3.0, off by default)

1. Tray → League client → **Claude game plan in champion select**. Needs Claude Code, like the review.
2. When the picks are locked, the champion-select panel gains **Game plan · Claude** (five short lines) after
   about 10 seconds; the same lines show under the players on the loading screen.

## Voice calls (not yet tried in a game)

1. In a game with sound on, a lane opponent going missing says "Top miss" / "Mid miss" / "Bottom miss" instead of
   the chime; the enemy jungler showing on the minimap says "Jungler top / mid / bottom"; a free objective says
   "Baron is free"; the vision reminders say "Baron, one minute" and "Buy a control ward".
2. The dragon roar still plays for the dragon timers. "Dragon, one minute" and "Elder, one minute" are off by
   default; switched on, they play together with the roar.
3. Tray → Sound → **Voice calls** has a switch for each of the 20 calls; Sound → **Voice** picks Skye or Juno.
   The in-game settings panel has the same list under **Voice calls**, the voice artist under **Sound**.
4. ⚙ → Sound → **Alert volume** / **Voice volume** − / +: each click plays a short sample at the new volume.
5. Tray → Sound → **Spoken calls** off: every alert goes back to its usual sound.
