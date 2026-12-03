# Rakip analizi: LoL yardımcı uygulamaları (3 Aralık 2026)

**Güven notu.** Blitz ve Mobalytics siteleri otomatik okumayı engelledi; OP.GG ve DeepLoL ana sayfaları içerik
vermedi. Bu ürünlerin ayrıntıları Overwolf mağaza sayfalarından, OP.GG'nin overlay sayfasından ve bir kısmı
rakiplerin yazdığı karşılaştırma yazılarından geliyor. Fiyatlar özellikle ikinci elden; satın almadan önce
üreticinin sitesinden bakılmalı.

## 1. Ürünler

| Ürün | Şampiyon seçimi | Oyun içi | Maç sonu | Fiyat | Ayırt eden |
|---|---|---|---|---|---|
| **Mobalytics** (Overwolf) | Rün/build aktarma, tüm oyuncuları oyun tarzı rozetleriyle tarama | Güç sıçraması bildirimi, canlı altın farkı, orman sayaçları, büyü sayacı, sıradaki iteme kalan altın | GPI beceri profili, öne çıkan anlar, LP grafiği | Ücretsiz + reklam; Plus ~9,99 $/ay (doğrulanmadı) | En güçlü maçlar arası eğilim analizi |
| **Blitz** (bağımsız) | Rün, büyü, item ve skill sırası aktarma; yükleme ekranı taraması | Minimap sayaçları, orman rotası, kıyaslama, takım arkadaşı ulti/büyü sayaçları | İstatistik ve kıyaslar | Ücretsiz + yoğun reklam; Premium 3–5 $/ay (doğrulanmadı) | En geniş overlay seti |
| **Porofessor** | Counter, ban önerisi, rün aktarma, etiketli oyuncu taraması (seri, tek şampiyoncu) | Orman/objektif sayaçları, takım altın farkı, 10 ve 20. dakika CS/altın/ward kıyası | Grafikli maç analizi | Ücretsiz + reklam | En iyi oyuncu etiketleme |
| **OP.GG Desktop** | Rün/build aktarma | Orman rotası, rütbe ortalamasına karşı canlı istatistik, skill sırası, item kıyası, iyileşme (anti-heal) takibi, kontrol wardı sayısı, sesli "AI Agent" | Bulunamadı | Ücretsiz + reklam | Sesli ajan, anti-heal takibi |
| **U.GG** | Seçim, counter, sinerji, tarama | Build, skill sırası, koridor/takım altın farkı | Maç sonu analiz, LP takibi | Plus 3,99 $/ay | Kişisel counter listesi |
| **iTero** | İki takıma ve kendi geçmişine göre AI draft önerisi | Orman sayaçları, skill sırası, altın ve hasar takibi | Kişisel "playbook" çıkaran AI makro koçu | Ücretsiz; ücretli sürüm reklamı kaldırır | En iyi draft AI |
| **Hexgate** | Ban hedefleri, counter, rün aktarma | Rakip beşliye göre yeniden sıralanan itemler, koridor item altın farkı | Ölüm/öldürme klipleri, son 10 maçta alışkanlık takibi | 3 maç/gün ücretsiz; 9,99 € ve 14,99 €/ay | Ölüm klipleri |
| **GameCoach.ai** | Lobi rütbeleri | Sesli çağrılar (objektif, rotasyon, ward), sayaçlar | Özet + "düzeltilecek tek şey" | 9,99 €/ay | "Riot onaylı" iddiası sayfadaki notla çelişiyor |
| **Scoutr** | Build ve tarama | Görüntü işleme ile minimap takibi, tehlike/roam uyarısı, jungler paneli, yerel TTS, bas-konuş soru | Otomatik klip | Ücretsiz katman + ücretli katmanlar | Mimarisi bize en yakın olan |
| **Facecheck, LoLwiz** | Tarama, öneri, aktarma | Temel sayaç ve ipuçları | Sınırlı | Ücretsiz | LoLwiz için 2026 güncellemesi bulunamadı |

Doğrulanamayanlar: DeepLoL'ün masaüstü uygulaması, Senpai/ProBuilds tarzı uygulamaların hâlâ var olduğu. Buff bir
ödül puanı platformu, koçluk aracı değil.

## 2. Riot'un kuralları

| Tarih | Değişiklik |
|---|---|
| 10 Şubat 2025 | Destek yazısı: gizlenmiş bilgiyi açan, oyuncu yerine hareket eden ya da "oyun sırasında oyuncu adına sonuç çıkaran" uygulamalar yasak. |
| Mart 2025 | Düşman ulti takibi, otomatik de elle de yasak. Geliştirici belgeleri bunu "istemcide olmayan bilgi" örneği olarak veriyor. |
| 29 Mayıs 2025 | Overlay'de üçüncü taraf reklam yok, Riot arayüzüne benzeyen tasarım yok, özel MMR yok, ücretsiz katman zorunlu (ikincil kaynak). |
| 29 Eylül 2026 | 6 Ekim 2026'dan itibaren Vanguard bilinmeyen uygulamaların oyun belleğine erişimini engelliyor; "veri almanın tek izinli yolu resmi API". Ekran yakalamadan söz edilmiyor. |

Overwolf'un LoL uyum sayfası en açık yasak listesini veriyor: güç sıçraması bildirimleri (ör. rakip 6 oldu),
oyun durumundan hareketle eylem öneren bildirimler (ör. gank öner), düşman yetenek ya da sihirdar büyüsü
bekleme sürelerinin takibi **ve bunu sayaçla kolaylaştırmak**, ulti sayaçları.

**Bizi ilgilendiren sonuç.** Güç sıçraması akışı ve objektif fırsat çağrıları, Overwolf'un yayınlanan
uygulamalarda yasakladığı kategorilere giriyor (Mobalytics güç sıçraması bildirimini hâlâ tanıtıyor). Ekran
yakalamayla jungler takibini ele alan bir Riot metni bulunamadı. Yayınlanmayan kişisel bir araç için bunlar
"kesin yasak" değil, gri alan. Otomatik orman sayaçlarını ya da düşman ward takibini yasaklayan birincil bir
Riot metni de bulunamadı.

## 3. Düşman sihirdar büyüsü takibi

Bunu **otomatik** yapan onaylı bir uygulama bulunamadı; oyunun yerel API'si büyü adlarını verir ama bekleme
süresini vermez. OP.GG'nin bir dönem tıklayarak başlatılan sayacı vardı, güncel listede görünmüyor. Blitz yalnızca
takım arkadaşlarını gösteriyor. Overwolf'un metni elle başlatılan sayacı bile yasaklıyor. Bu yüzden bu özellik
eklenmedi.

## 4. Onlarda olup bizde olmayanlar (jungle oyuncusu için önem sırasıyla)

| # | Özellik | Kimde | Veri | Risk |
|---|---|---|---|---|
| 1 | Rütbe ortalamasına karşı canlı kıyas (10/20. dakikada CS, altın, katılım) | OP.GG, Blitz, Porofessor | Yerel API + hazır ortalamalar | Sorunsuz |
| 2 | Minimap'te önerilen ilk temizlik rotası | OP.GG, Blitz | Maç zaman çizelgesi ortalamaları | Sorunsuz |
| 3 | Yükleme ekranı taraması: rütbe, şampiyon galibiyet oranı, seri, tek şampiyoncu, rakip jungler eğilimi | Porofessor, Blitz, Facecheck | İstemci API'si + maç geçmişi | Sorunsuz (dereceli seçim ekranında isim gösterilemez) |
| 4 | Tek somut düzeltme öneren AI maç sonu incelemesi | GameCoach, iTero | Maç zaman çizelgesi + LLM | Sorunsuz |
| 5 | Ölümlerin ve objektif dövüşlerinin otomatik klipleri | Hexgate, Scoutr, Mobalytics | Ekran kaydı + oyun olayları | Sorunsuz |
| 6 | Rakip iyileşmesi ile bizim anti-heal'in takibi | OP.GG | Yerel API | Sorunsuz |
| 7 | Zaten hesapladığımız sayaç ve uyarılar için sesli okuma (TTS) | GameCoach, Scoutr, OP.GG | Yerel API | Sayaçlar için sorunsuz; yönlendirici cümleler gri |
| 8 | Oyun içinde bas-konuş ile AI koça soru | Scoutr, OP.GG | Yerel API + LLM | Gri |
| 9 | Draft kazanma olasılığı / dodge önerisi | iTero | İstemci API'si + maç geçmişi | Gri |
| 10 | Elle başlatılan düşman büyü sayacı | OP.GG (kaldırılmış olabilir) | Elle giriş | Gri, yasağa yakın |

Bu turda eklenenler listeden çıkarıldı: maçlar arası eğilim sayfası, skill sırası göstergesi, sıradaki iteme
kalan altın ve ara item yolu, kontrol wardı hatırlatması. Düşman ulti sayacı kesin yasak olduğu için hiç
önerilmiyor.

## Kaynaklar

- https://developer.riotgames.com/docs/lol
- https://support.riotgames.com/en-us/riot/events/third-party-applications
- https://support.riotgames.com/en-us/riot/performance/game-memory-access-removed-for-third-party-apps
- https://dev.overwolf.com/ow-electron/guides/game-compliance/league-of-legends/
- https://lolnow.gg/riot-cracks-down-on-overlays-in-league-of-legends-a-long-overdue-clean-up/
- https://hexgate.app/blog/best-lol-overlays-2026/
- https://buildzcrank.com/en/blog/mobalytics-vs-blitz-vs-porofessor/
- https://op.gg/desktop/en/overlays
- https://overwolf.com/app/Mobalytics
- https://u.gg/plus
- https://itero.gg
- https://gamecoach.ai/
- https://scoutr.gg/
