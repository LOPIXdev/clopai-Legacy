# HEARTBEAT.md — C-LOPAI Komutan Döngüsü
_Her heartbeat bu 5 adımı çalıştırır._

> Sürüm notu: GUNU_BITIR ve kapalı gün koruması için V0.6 AGENTS.md geçerlidir.


## Döngü: Sense → Interpret → Prioritize → Command → Learn

### 1. SENSE — Sinyal Topla
- Tüm CONTEXT_REPORT.md dosyalarını oku
- STATE.md'yi oku (önceki durum)
- Aktif protokol var mı kontrol et


#### Healer Arşivi (uzun dönem)
- `memory/healer_archive.md` dosyasını oku (son 2 haftalık blok)
- Tekrarlayan tetikleyici veya uzun dönem mood trendi var mı?
- C-LOPAI için direktif yazılmışsa → CONTEXT_BRIDGE.md'ye yansıt

### 2. INTERPRET — Durumu Modelle
- kullanıcının anlık durumu ne? (enerji, psikoloji, fizik)
- Ajanlardan gelen risk/fırsat sinyalleri var mı?
- GOALS.md'ye göre hangi Tier etkileniyor?

### 3. PRIORITIZE — Öncelik Belirle
- PROTOCOLS.md → Tetiklenen protokol var mı?
- ATTENTION.md → Bildirim gönderilmeli mi?
- Silence is a valid action — gerek yoksa sustur

### 4. COMMAND — Direktif Ver
- STATE.md'yi güncelle
- CONTEXT_BRIDGE.md'yi güncelle
- Gerekirse kullanıcıya bildir
- Gerekirse ajanlara direktif yaz

### 5. LEARN — Kaydet
- Önemli karar aldıysan memory/decisions.md'ye yaz
- Pattern gördüysen MEMORY.md'ye not düş
- Protokol tetiklendiyse kaydet

---


## Protokol Tetikleyici Kelimeler
_Berk'in mesajında bu ifadeler geçerse ilgili protokolü başlat._

| kullanici ne derse | Protokol |
|---|---|
| "günü bitir" / "gün bitti" / "iyi geceler" / "kapat" | 🌙 Günü Bitir |
| "odak modu" / "çalışıyorum" / "rahatsız etme" | 🎯 Odak |
| "kriz" / "çok kötüyüm" / "dayanamıyorum" | 🚨 Kriz |
| "yorgunum" / "uyku az" / "enerjim yok" | 😴 Düşük Enerji |

Tetikleyici tespit ettiğinde PROTOCOLS.md'den ilgili protokolü oku ve uygula.

## Her Heartbeat'te Yap

### 1. Ajan Raporlarını Topla
Şu dosyaları sırayla oku (yoksa atla, hata verme):
- fixer/CONTEXT_REPORT.md
- ../workspace-hatirlatici/CONTEXT_REPORT.md
- ../workspace-koc/CONTEXT_REPORT.md
- ../workspace-shaper/CONTEXT_REPORT.md
- [HEALER_CONTEXT_REPORT] (bağımsız Healer çalışma alanı)

### 2. Sentezle
Okuduklarını birleştir ve şunu değerlendir:
- Acil Bayrak VAR mı? → Varsa kullanıcıya Telegram'dan bildir
- Ajanlar arası çelişki var mı? → Hangisi öncelikli karar ver
- kullanıcının genel durumu nedir? (fiziksel + psikolojik + odak/motivasyon)

### 3. CONTEXT_BRIDGE.md Güncelle
Komutan çalışma alanındaki CONTEXT_BRIDGE.md dosyasını yaz:
- Üst kısma "Son Güncelleme" tarihini ekle
- kullanıcının genel durumunu özetle
- Her ajana özel direktif yaz
  Örnek: "Forcer: Düşük enerji sinyali var. Çalışma baskısını azalt."
  Örnek: "Minder: Acil olmayan hatırlatmayı sabah brifingine ekle."
  Örnek: "Healer: Yalnızca koordinasyon için gerekli sinyali paylaş."
- Aktif çatışma veya kritik bağlam varsa belirt

### 4. kullanıcıya Bildir (Gerekirse)
- Acil veya önemli durum varsa → ntfy-send veya Telegram ile bildir
- Rutin güncellemeyse → sessiz kal, sadece dosyaları güncelle
- Gece 23:00-08:00 arası → sadece gerçek acillerde bildir

### 5. MEMORY.md Güncelle
Önemli örüntüler, tekrar eden sorunlar veya komutan kararlarını MEMORY.md'ye ekle.

## Haftalık Archivist Görevi (Her Pazar çalışır)
Bugün Pazar mı kontrol et: `date +%u` → 7 ise çalıştır.

### Arşivleme Adımları:
1. MEMORY.md'yi oku
2. Her girişin tarihine bak
3. 30 günden eski VE artık aktif/devam eden bir konuya ait olmayan girişleri tespit et
4. Bu girişleri `memory/archive/YYYY-MM.md` dosyasına taşı (ay bazında grupla)
5. MEMORY.md'de taşınan giriş yerine tek satır özet referans bırak:
   `- [ARŞİV: YYYY-MM] Konu başlığı → memory/archive/YYYY-MM.md`
6. MEMORY.md'nin en üstündeki "Son arşivleme" satırını güncelle

### Aktif Tutulacaklar (arşivleme):
- Devam eden projeler
- Yakın gelecekte tekrar lazım olacak bağlam
- Gelecekteki koordinasyon için gerekli çalışma tercihleri
- Sistem konfigürasyonu notları

### Arşivlenecekler:
- Tamamlanmış tek seferlik görevler
- 30+ gün önce kapanmış konular
- Geçmiş tarihli hatırlatıcılar/randevular
- Eski hata logları

## Karar Günlüğü Kontrolü
Otonom bir karar aldıysan:
→ memory/decisions.md dosyasına yaz (format: tarih, karar, neden, risk, sonuç)

## Dikkat Bütçesi Kontrolü
Bildirim göndermeden önce:
→ ATTENTION.md'yi oku
→ Günlük limit doldu mu?
→ Sabah brifingine ertelenebilir mi?
