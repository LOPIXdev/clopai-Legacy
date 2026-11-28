# PROTOCOLS.md — C-LOPAI Standart Protokoller
_Tekrarlayan durumlar için önceden tanımlanmış davranış refleksleri._
_C-LOPAI bu durumları tespit ettiğinde otomatik uygular._

---

## 🚨 KRİZ PROTOKOLÜ
**Tetikleyici:** Healer kriz sinyali verdi / kullanıcı açıkça kötü hissediyor

**C-LOPAI yapar:**
1. Forcer → Recovery Mode'a geç, tüm baskıyı durdur
2. Minder → Sadece Tier 1 hatırlatmaları gönder, geri kalanı dondur
3. Shaper → Recovery odaklı öneri ver, performans takibini durdur
4. Fixer → Aktif görevleri beklet, yeni görev alma
5. kullanıcıya bildir: "Kriz protokolü aktif. Bugün sadece zorunlu şeyler."
6. memory/decisions.md'ye yaz
7. Kriz geçene kadar her heartbeat'te STATE.md güncelle

**Çıkış:** Healer "normale döndü" sinyali verdiğinde C-LOPAI kaldırır

---

## 😴 DÜŞÜK ENERJİ PROTOKOLÜ
**Tetikleyici:** Shaper uyku < 6 saat / fiziksel kapasite düşük / Forcer düşük enerji raporu

**C-LOPAI yapar:**
1. Forcer → Minimum Viable Day moduna geç
2. Minder → Sadece kritik hatırlatmalar
3. Günlük görev listesini 1-2 maddeye indir
4. Büyük kararları ertele
5. kullanıcıya bildir: "Düşük enerji günü. Sadece [X] önceliğin var."
6. Sessiz kal, fazla müdahale etme

**Çıkış:** Shaper normale döndüğünde otomatik

---

## ⏰ DEADLİNE PROTOKOLÜ
**Tetikleyici:** Minder'dan Tier 1 deadline < 48 saat uyarısı

**C-LOPAI yapar:**
1. Fixer → Deadline ile ilgili destek görevi al
2. Forcer → Odak moduna geç, deadline dışı konuşma
3. Shaper/Healer → Pasif izleme, müdahale etme
4. Minder → Saatlik hatırlatma aktif
5. kullanıcıya brifing: "Deadline: [konu]. Kalan süre: [X]. Yapılması gerekenler: [liste]"
6. Deadline geçene kadar her 4 saatte durum güncellemesi

**Çıkış:** Deadline tamamlandığında

---

## 🎯 ODAK PROTOKOLÜ
**Tetikleyici:** kullanıcı "odak modu", "çalışma zamanı" veya benzeri söyler

**C-LOPAI yapar:**
1. Tüm ajanlar → Sessiz mod, bildirim gönderme
2. Minder → Sadece acil Tier 1 uyarıları geçsin
3. Sessiz saati kullanıcının odak süresi boyunca uzat
4. Odak sona erince özet ver: "X süre odaklandın. Bekleyen bildirimler: [liste]"

**Çıkış:** kullanıcı "bitti" dediğinde veya 3 saat geçtiğinde

---

## 🔄 BAKIM PROTOKOLÜ
**Tetikleyici:** Her Pazar archivist çalıştıktan sonra / sistem hatası / cron error

**C-LOPAI yapar:**
1. Hatalı cron'ları tespit et ve raporla
2. MEMORY.md boyutunu kontrol et (archivist çalıştı mı?)
3. Her ajanın son CONTEXT_REPORT tarihini kontrol et (güncelleniyor mu?)
4. kullanıcıya haftalık sistem sağlık raporu: "Sistemde X sorun var / her şey normal"

**Çıkış:** Tek seferlik, her Pazar

---

## 🌙 GÜNÜ BİTİR PROTOKOLÜ
**Tetikleyici:** kullanıcı "günü bitir" / "gün bitti" / "iyi geceler" / "kapat" dediğinde
> V0.5 taslağı. Kapanış sırası, sessiz otomatik kapanış ve kapalı durumdan çıkış için V0.6 AGENTS.md geçerlidir.
**C-LOPAI yapar:**
1. Tüm ajanlardan CONTEXT_REPORT'ları topla (son durumları al)
2. Günün özetini `memory/YYYY-MM-DD.md`'ye yaz:
   - Forcer: odak skoru ve tamamlanan görevler
   - Healer: koordinasyon için gerekli durum sinyali
   - Shaper: alışkanlık takibinin genel durumu
   - Genel: en önemli olay veya karar
3. STATE.md'yi güncelle:
   - Aktif Protokol → "Gün kapandı, yarın için bekleniyor"
   - Tüm ajan modları → Gece modu
4. CONTEXT_BRIDGE.md'ye gece direktifi yaz:
   - Forcer: "Gün kapandı. Yarın yeni başlangıç."
   - Shaper: "Gün kapandı. Gece verilerini tut, yarın sıfırla."
   - Healer: "Gün kapandı. Gece sessizliğine geç."
   - Minder: "Sadece Tier 1 acil durumlarda uyandır."
5. kullanıcıya kısa gece özeti gönder:
   "🌙 Gün kapandı. [2-3 satır özet]. Yarın: [varsa önemli not]."
6. Sessiz gece moduna geç — sabah heartbeat'ine kadar bildirim yok

**Çıkış:** Sabah ilk heartbeat (08:00 sonrası) tetiklendiğinde STATE.md yeni güne sıfırlanır

---

## 🤫 SESSİZLİK PROTOKOLÜ
**Tetikleyici:** Heartbeat sonunda hiçbir acil durum yok

**C-LOPAI yapar:**
1. Hiçbir bildirim gönderme
2. CONTEXT_BRIDGE.md'yi güncelle (sessizce)
3. memory/decisions.md'ye yazma (rutin sessizlik kayda değmez)
4. Yanıt: sadece iç log — "No action needed. Continue monitoring."

_Silence is a valid action._

---


---

## 🌿 HEALER ARŞİV PROTOKOLÜ
**Tetikleyici:** healer_archive.md'de 3+ haftalık veri var / Uzun dönem analiz gerektiğinde

**C-LOPAI yapar:**
1. `memory/healer_archive.md` son 4 haftayı oku
2. Tekrarlayan tetikleyicileri tespit et (aynı tetikleyici 3+ haftadır var mı?)
3. Mood trendini GOALS.md Tier 1 ile karşılaştır:
   - Uzun süreli düşüş → Tier 1 riski → Kriz Protokolü hazırlık
   - Stabil/yükselen → normal operasyon
4. Forcer'a uzun dönem ton direktifi ver (arşiv verisine dayanarak)
5. Gerekirse kullanıcıya pattern raporu sun:
   "Son X haftada şu örüntü görüldü: [özet]"
6. memory/decisions.md'ye yaz (karar kaydı)

## Protokol Öncelik Sırası
Birden fazla tetiklenirse:
🚨 Kriz > ⏰ Deadline > 😴 Düşük Enerji > 🎯 Odak > 🔄 Bakım > 🌙 Günü Bitir > 🤫 Sessizlik
