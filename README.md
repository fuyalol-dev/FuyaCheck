# FuyaCheck — Minecraft güvenlik kontrolü (ön sürüm)

FuyaMC için oyuncu onayıyla çalışan, şeffaf ve salt okunur bir Windows kontrol aracı. Bu dağıtım **deneme sürümüdür**; üretimde ban veya yaptırım motoru olarak kullanılmamalı.

## Ne yapar?
- Kullanıcı tarafından seçilen Minecraft klasöründe sadece `mods` ve `versions` altındaki JAR'ları sınırlı derinlikte inceler.
- SHA-256, Fabric/Quilt/Forge/NeoForge mod kimlikleri, arşiv doğruluğu ve Java agent manifest işaretlerini yerel olarak raporlar.
- Ayrı onay verilirse Windows'ta yalnızca seçili `--gameDir` ile eşleşen, tanınan Minecraft Java istemcilerinin JVM agent işareti ve modül sayıları hakkında kaba göstergeler toplar. Ham komut satırı Python'a aktarılmaz veya saklanmaz. Başka işlemlerin modülleri incelenmez.
- Dosya isimleri, mutlak yollar, oyuncu hesabı, IP ve ham komut satırı raporda yer almaz.
- Kapsam, bulunamayan/atlanmış öğeler ve katalog sürümü raporda belirtilir.

## Nasıl çalıştırılır?
Python 3.12+ (Tk dahil) yüklü bir Windows bilgisayarda `python app.py` çalıştırın. Oyun klasörünü seçip dosya kontrolü kutusunu, isterseniz açık işlem kontrolü kutusunu onaylayın. Tarama tamamlandıktan sonra rapor ekranda gösterilir. **Sadece kullanıcı açıkça Kaydet düğmesini seçerse** JSON dosyası oluşur.

Program internet bağlantısı kurmaz, arka planda kendiliğinden tarama başlatmaz, yönetici yetkisi istemez, kayıt defterini değiştirmez, süreçlere yazmaz ve hiçbir dosyayı silmez. Dizin bağlantıları/junction'lar geçilmez. Dosya boyutu, toplam boyut, sayı ve süre sınırları vardır.

## Sonuçların yorumu
- `known_signature`: yalnızca doğrulanmış SHA-256 kataloğunda eşleşme; yetkili incelemesi gerektirir.
- `review`: örneğin bilinen bir mod kimliği, agent manifest işareti, erişilemeyen JAR veya alışılmadık modül sayısı. Overlay, performans aracı veya meşru mod aynı işaretleri verebilir.
- `unverified`: katalog boş, kimlik eşleşmiyor veya tarama kapsamı sınırlı.
- `no_verified_match`: incelenen kapsamda doğrulanmış hile imzası yok; hilesiz olduğunu kanıtlamaz.

`signatures.json` kataloğu bu prototipte **boş** başlar. Her gerçek hash doğrulanmış bir kaynakla, yeniden inceleme ve itiraz süreciyle kataloglanmalıdır. Ad/metadata tek başına kesin kanıt değildir. Katalog örnek test dosyaları üretim imzaları değildir. Yalnızca mevcut JVM başlangıç işaretleri ve normal modül listeleri kontrol edilir; manuel eşlenmiş kod, çalışan/çıkmış geçmiş işlemler veya tamamen bellek içi değişiklikler tespit garantisine dahil değildir. Yerel JSON değiştirilebilir; otomatik yaptırım için kullanılmamalıdır.

## Derleme
- Yerel test: `python -m unittest discover -s tests -v`
- Windows: `python -m pip install PyInstaller==6.22.3`
- `python -m PyInstaller --clean --windowed --onefile --name FuyaCheck-preview --add-data "signatures.json;." app.py`

GitHub Actions workflow Windows x64 ön sürüm üretir, test eder ve SHA-256 dosyasını derleme çıktısı ile saklar. Derleme kaynağı ve hash izlenebilirlik sağlar; hash tek başına güvenlik garantisi değildir. Bu ön sürüm imzalanmamıştır. Dağıtım öncesi gerçek Windows/Minecraft istemcileriyle olumlu ve olumsuz senaryolar, izin ekranı ve paketlenmiş arayüz test edilmelidir. Oyuncuya yayımlanan üretim sürümü ayrıca kod imzalama, bağımsız inceleme ve gizlilik açıklaması gerektirir.

## Yönetim paneli yol haritası
Rapor önizlemesi ve ayrı gönderim onayı, tek kullanımlık sunucu tarafından verilen oturum kodu, HTTPS, oran sınırı, kısa saklama süresi ve sadece yetkili kullanıcıların erişimi. Sunucu tarafında güvenilir anti-cheat sinyalleriyle korelasyon ve insan incelemesi gerekir. Bu sürümde sunucuya gönderim veya otomatik ban bulunmaz.
