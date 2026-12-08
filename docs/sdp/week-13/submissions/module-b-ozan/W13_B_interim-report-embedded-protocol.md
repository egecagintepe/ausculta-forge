
# W13 Module B · Gömülü sistem, firmware ve USB

**Akademik sahip ve fiziksel doğrulama** Ozan
**Bu çalışmadaki yazılım ve firmware uygulaması** Ege
**Durum** Ara rapor taslağı

## Mimari

INMP441 verisi I²S üzerinden 48 kHz mono olarak alınır. Firmware 256 örneklik blokları zaman damgası ve örnek indeksiyle Canonical Profile B üzerinden USB CDC'ye taşır. Kontrol akışı HELLO, START ve STOP ile yürür. STOP_ACK üretilen, kuyruğa alınan ve düşürülen örnekleri bildirir.

## Doğrulama

G2 geri dönüş tabanı olarak saklanır. G3, kendi ESP-IDF projesinde derlenir ve oturum çekirdeği sanal zaman, STOP, zaman damgası, taşma ve toparlanma senaryolarıyla sınanır. Cihazdaki 30 dakikalık kabul için WAV, STOP_ACK, CRC, indeks ve fiziksel UART/USB kanıtı birlikte saklanır. [G3 aday projesi](../../../../../firmware/candidates/g3_endurance/README.md)

## Açık işler

Ozan kart üzerindeki I²S profilini, USB stresini, elle flash ve geri dönüşü, fiziksel 30 dakikayı ve ortak saat tabanlı gecikme ölçümünü doğrular. Ege yazılım/firmware değişikliklerini ve host kayıt aracını teknik incelemeye sunar.
