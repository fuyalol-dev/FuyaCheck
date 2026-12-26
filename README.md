# FuyaCheck — Minecraft güvenlik kontrolü (ön sürüm)

FuyaMC için oyuncu onayıyla çalışan, şeffaf ve salt okunur bir Windows kontrol aracı. Bu dağıtım **deneme sürümüdür**; üretimde ban veya yaptırım motoru olarak kullanılmamalı.

## Ne yapar?
- Tek tuşla bilinen Minecraft launcher profillerini, İndirilenler, Masaüstü, mevcut kullanıcı klasörü ve erişilebilir yerel sabit disklerde JAR uzantılı dosyaları arar. Sistem, diğer kullanıcı, tarayıcı ve bazı özel/cache klasörleri, ağ sürücüleri, symlink ve junction'lar atlanır.
- JAR'ları **çalıştırmadan veya çıkarmadan** Java sınıf adları, sabit havuzundaki sınırlı ASCII tanımlayıcıları, mod metadata ve modül kaynak tanımlayıcıları ve sınırlı derinlikte gömülü JAR'lar açısından inceler. Geniş modül/istemci kataloğu (KillAura, AimAssist, ElytraTarget, AutoCrystal, StashESP, StashFinder, BlockESP, XRay, Meteor, Anubis, Nursultan vb.) bulunur. Speed, Fly, Flight, Aura, Reach, Fullbright gibi genel sözcükler Minecraft mod JAR'larında da listelenir; yalnız isim eşleşmeleri bağlamsal göstergelerden ayrı işaretlenir.
- Bilinen istemci adı taşıyan JAR/EXE/DLL/ZIP/7Z/RAR dosyalarını isim göstergesi olarak işaretler. JAR dışındaki dosyaların içeriğini açmaz. Minecraft ile ilgisi veya şüpheli işareti olmayan JAR rapordan çıkarılır; rastgele metin veya özel dosya içeriği rapora yazılmaz.
- Açık Minecraft Java işlemlerinin JVM agent işaretini, modül sayılarını ve sabit istemci/modül adı göstergelerini, tanınmış Minecraft ana sınıfı ve oyun klasörü eşleşmesiyle kontrol eder. Bilinen sabit adlar başlangıç agent/classpath parametresinde veya yüklenmiş yerel modüllerde aranır; bellek içi Java sınıflarını veya etkin modül durumunu kanıtlamaz. Başka işlemlerin modülleri veya ham komut satırları raporlanmaz.
- Özel dosya adları, mutlak yollar, oyuncu hesabı, IP, ham komut satırı ya da rastgele sınıf metni raporda yer almaz. Yalnızca sabit modül/istemci göstergesi, ilgili JAR hash'i, mod kimlikleri, kapsam ve sayılar raporlanır.

## Nasıl çalıştırılır?
Python 3.12+ (Tk dahil) yüklü Windows bilgisayarda `python app.py` çalıştırın. Kapsamı okuyup **Onayla ve taramayı başlat** düğmesine basın. Klasör seçimi gerekmez. İptal her zaman mümkündür. Tarama tamamlandığında Hile Eşleşmesi, Hile Modülleri (Combat, Movement, Render/World, Utility, İstemciler), Açık Hileler ve İncelenen JAR tıklanabilir kontrollerinde, aranabilir kompakt sonuç tablolarında bulgular ve kapsam görünür; Veritabanı sekmesi statik isim/desen kataloğunu da listeler; sadece Kaydet düğmesi kullanıldığında JSON dosyası oluşturulur.

İnternet bağlantısı, yönetici yetkisi, otomatik gönderim, dosya çıkarma/silme, kayıt defteri değiştirme ve süreçlere yazma yoktur. Süre, dosya sayısı, arşiv açılmış boyut, dizin ve iç arşiv derinliği sınırları bulunur. Bu nedenle tüm diskin tarandığı veya tüm hilelerin bulunabildiği garanti edilmez. Erişilemeyen ve atlanan kapsam ayrıca belirtilir.

## Sonuçların yorumu
- `known_signature`: yalnızca doğrulanmış SHA-256 kataloğunda eşleşme; yetkili incelemesi gerektirir.
- `review`: örneğin bilinen modül adı, sınıf sabit havuzunda eşleşme, istemci adı, agent manifest işareti, erişilemeyen JAR veya alışılmadık modül sayısı. Overlay, performans aracı veya meşru mod aynı işaretleri verebilir.
- `unverified`: katalog boş, kimlik eşleşmiyor veya tarama kapsamı sınırlı.
- `no_verified_match`: incelenen kapsamda doğrulanmış hile imzası yok; hilesiz olduğunu kanıtlamaz.

`signatures.json` kataloğu bu prototipte **boş** başlar. Her gerçek hash doğrulanmış bir kaynakla, yeniden inceleme ve itiraz süreciyle kataloglanmalıdır. Ad, sınıf veya sabit havuzu eşleşmesi tek başına kesin kanıt değildir; yeniden adlandırma, gizleme, şifreleme veya bellek içi yüklemeler tespiti engelleyebilir. Katalog örnek test dosyaları üretim imzaları değildir. Yalnızca mevcut JVM başlangıç işaretleri ve normal modül listeleri kontrol edilir; manuel eşlenmiş kod, çalışan/çıkmış geçmiş işlemler veya tamamen bellek içi değişiklikler tespit garantisine dahil değildir. Yerel JSON değiştirilebilir; otomatik yaptırım için kullanılmamalıdır.

## Derleme
- Yerel test: `python -m unittest discover -s tests -v`
- Windows: `python -m pip install PyInstaller==6.22.3`
- `python -m PyInstaller --clean --windowed --onefile --name FuyaCheck-preview --add-data "signatures.json;." app.py`

GitHub Actions workflow Windows x64 ön sürüm üretir, test eder ve SHA-256 dosyasını derleme çıktısı ile saklar. Derleme kaynağı ve hash izlenebilirlik sağlar; hash tek başına güvenlik garantisi değildir. Bu ön sürüm imzalanmamıştır. Dağıtım öncesi gerçek Windows/Minecraft istemcileriyle olumlu ve olumsuz senaryolar, izin ekranı ve paketlenmiş arayüz test edilmelidir. Oyuncuya yayımlanan üretim sürümü ayrıca kod imzalama, bağımsız inceleme ve gizlilik açıklaması gerektirir.

## Yönetim paneli yol haritası
Rapor önizlemesi ve ayrı gönderim onayı, tek kullanımlık sunucu tarafından verilen oturum kodu, HTTPS, oran sınırı, kısa saklama süresi ve sadece yetkili kullanıcıların erişimi. Sunucu tarafında güvenilir anti-cheat sinyalleriyle korelasyon ve insan incelemesi gerekir. Bu sürümde sunucuya gönderim veya otomatik ban bulunmaz.
