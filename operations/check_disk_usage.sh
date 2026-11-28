#!/bin/bash

STATE_FILE="memory/disk_usage_state.json"
THRESHOLDS=(50 70 85 95)

# Durum dosyası yoksa varsayılan değerle oluştur
if [ ! -f "$STATE_FILE" ]; then
  echo '{"last_notified_threshold": 0}' > "$STATE_FILE"
fi

# Mevcut disk kullanım yüzdesini al
current_usage=$(df -h / | awk 'NR==2 {print $5}' | sed 's/%//')
current_usage_int=${current_usage%.*} # Tam sayıya dönüştür

# Son bildirilen eşiği oku
last_notified_threshold=$(jq -r '.last_notified_threshold' "$STATE_FILE")

# Eşikleri kontrol et
for threshold in "${THRESHOLDS[@]}"; do
  if (( current_usage_int >= threshold )) && (( threshold > last_notified_threshold )); then
    TITLE="Disk Kullanımı Uyarısı!"
    MESSAGE="Diskiniz %${current_usage_int} dolu. Eşik: %${threshold} aşıldı."
    ntfy-send "$TITLE" "$MESSAGE" "urgent"

    # Durum dosyasını güncelle
    jq ".last_notified_threshold = $threshold" "$STATE_FILE" > temp.json && mv temp.json "$STATE_FILE"
    # Sadece en yüksek aşılan eşik için bildirim gönder
    break
  fi
done
