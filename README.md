# FuyaCheck — Minecraft güvenlik kontrolü

FuyaCheck 1.0.0, oyuncunun kendi Windows cihazında açık onayıyla çalışan, yerel ve salt okunur bir Minecraft dosya/işlem inceleme aracıdır. Bir yaptırım veya kesin hile tespit motoru değildir. Uygulamayı gönüllü çalıştırın; hiçbir cezayı yalnızca rapor sonucuna dayandırmayın.

## Ne yapar?
- Tek tuşla bilinen Minecraft launcher profillerini, İndirilenler, Masaüstü, mevcut kullanıcı klasörü ve erişilebilir yerel sabit disklerde JAR uzantılı dosyaları arar. Sistem, diğer kullanıcı, tarayıcı ve bazı özel/cache klasörleri, ağ sürücüleri, symlink ve junction'lar atlanır.
- JAR'ları **çalıştırmadan veya çıkarmadan** Java sınıf adları, sabit havuzundaki sınırlı ASCII tanımlayıcıları, mod metadata ve modül kaynak tanımlayıcıları ve sınırlı derinlikte gömülü JAR'lar açısından inceler. Geniş modül/istemci kataloğu (KillAura, AimAssist, ElytraTarget, AutoCrystal, StashESP, StashFinder, BlockESP, XRay, Meteor, Anubis, Nursultan vb.) bulunur. Speed, Fly, Flight, Aura, Reach, Fullbright gibi genel sözcükler Minecraft mod JAR'larında da listelenir; yalnız isim eşleşmeleri bağlamsal göstergelerden ayrı işaretlenir.
- Bilinen istemci adı taşıyan JAR/EXE/DLL/ZIP/7Z/RAR dosyalarını isim göstergesi olarak işaretler. JAR dışındaki dosyaların içeriğini açmaz. Minecraft ile ilgisi veya şüpheli işareti olmayan JAR rapordan çıkarılır; rastgele metin veya özel dosya içeriği rapora yazılmaz.
- Açık Minecraft Java işlemlerinin JVM agent işaretini, modül sayılarını ve sabit istemci/modül adı göstergelerini, tanınmış Minecraft ana sınıfı ve oyun klasörü eşleşmesiyle kontrol eder. Bilinen sabit adlar başlangıç agent/classpath parametresinde veya yüklenmiş yerel modüllerde aranır; bellek içi Java sınıflarını veya etkin modül durumunu kanıtlamaz. Başka işlemlerin modülleri veya ham komut satırları raporlanmaz.
- Özel dosya adları, mutlak yollar, oyuncu hesabı, IP, ham komut satırı ya da rastgele sınıf metni raporda yer almaz. Yalnızca sabit modül/istemci göstergesi, ilgili JAR hash'i, mod kimlikleri, kapsam ve sayılar raporlanır.

## Nasıl çalıştırılır?
Windows x64 kullananlar [GitHub Releases](https://github.com/fuyalol-dev/FuyaCheck/releases) üzerinden yayın paketini indirebilir. SHA256SUMS.txt ile paketi doğrulayın; yayıncı imzası yoktur. Güvenlik uyarısını atlatma talimatı verilmez. Kaynaktan çalıştırmak için Python 3.12+ (Tk dahil) yüklü Windows bilgisayarda `python app.py` çalıştırın. Kapsamı okuyup **Onayla ve taramayı başlat** düğmesine basın. Klasör seçimi gerekmez. İptal her zaman mümkündür. Tarama tamamlandığında Hile Eşleşmesi, Hile Modülleri (Combat, Movement, Render/World, Utility, İstemciler), Açık Hileler ve İncelenen JAR tıklanabilir kontrollerinde, aranabilir kompakt sonuç tablolarında bulgular ve kapsam görünür; Veritabanı sekmesi statik isim/desen kataloğunu da listeler; sadece Kaydet düğmesi kullanıldığında JSON dosyası oluşturulur.

İnternet bağlantısı, yönetici yetkisi, otomatik gönderim, dosya çıkarma/silme, kayıt defteri değiştirme ve süreçlere yazma yoktur. Süre, dosya sayısı, arşiv açılmış boyut, dizin ve iç arşiv derinliği sınırları bulunur. Bu nedenle tüm diskin tarandığı veya tüm hilelerin bulunabildiği garanti edilmez. Erişilemeyen ve atlanan kapsam ayrıca belirtilir.

## Sonuçların yorumu
- `known_signature`: yalnızca doğrulanmış SHA-256 kataloğunda eşleşme; yetkili incelemesi gerektirir.
- `review`: örneğin bilinen modül adı, sınıf sabit havuzunda eşleşme, istemci adı, agent manifest işareti, erişilemeyen JAR veya alışılmadık modül sayısı. Overlay, performans aracı veya meşru mod aynı işaretleri verebilir.
- `unverified`: katalog boş, kimlik eşleşmiyor veya tarama kapsamı sınırlı.
- `no_verified_match`: incelenen kapsamda doğrulanmış hile imzası yok; hilesiz olduğunu kanıtlamaz.

`signatures.json` doğrulanmış SHA-256 kataloğu 1.0.0'da **boştur**. 297 sayısı isim/desen varyasyonlarının sayısıdır, doğrulanmış hile sayısı değildir. Her gerçek hash doğrulanmış bir kaynakla, yeniden inceleme ve itiraz süreciyle kataloglanmalıdır. Ad, sınıf veya sabit havuzu eşleşmesi tek başına kesin kanıt değildir; yeniden adlandırma, gizleme, şifreleme veya bellek içi yüklemeler tespiti engelleyebilir. Katalog örnek test dosyaları üretim imzaları değildir. Yalnızca mevcut JVM başlangıç işaretleri ve normal modül listeleri kontrol edilir; manuel eşlenmiş kod, çalışan/çıkmış geçmiş işlemler veya tamamen bellek içi değişiklikler tespit garantisine dahil değildir. Yerel JSON değiştirilebilir; otomatik yaptırım için kullanılmamalıdır.

## Derleme
- Yerel test: `python -m unittest discover -s tests -v`
- Windows: `python -m pip install PyInstaller==6.22.3`
- `python -m PyInstaller --clean --windowed --onefile --name FuyaCheck --add-data "signatures.json;." app.py`

GitHub Actions workflow Windows x64 paketi üretir, test eder ve SHA-256 dosyasını derleme çıktısı ile saklar. Derleme kaynağı ve hash izlenebilirlik sağlar; hash tek başına güvenlik garantisi değildir. Bu yayın kod imzalı değildir ve bağımsız güvenlik denetiminden geçtiği iddia edilmez. Windows veya güvenlik yazılımı uyarı verirse uyarıyı atlatmayın; kaynak kodunu, SHA-256 değerini ve yayın provenance'ını değerlendirin. Otomatik testler ve kullanıcı tarafından yapılan ilk işlev testi tüm Minecraft sürümlerinde veya cihazlarda doğruluk garantisi değildir.

## Gizlilik ve sınırlar
Uygulama yerel olarak çalışır. Tarama yalnızca kullanıcı açıkça başlatırsa gerçekleşir ve durdurulabilir. Rapor önizlemesini kullanıcı görür; ayrı bir Kaydet eylemi olmadan rapor oluşturulmaz ve uygulama kendi başına hiçbir veriyi göndermez. İsteğe bağlı rapor paylaşımı kullanıcının kararıdır. Bu araç cihazınıza veya hesabınıza uzaktan erişim sağlamaz; yönetici yetkisi gerektirmez. Başka birinin cihazında onun bilgilendirilmiş onayı olmadan kullanılmamalıdır.

## Microsoft Store hazırlığı
Store için `packaging/store_pack.py` dosyası MSIX staging yapısı üretir. Geliştirici hesabından alınan resmi Package Identity Name, Publisher ve PublisherDisplayName değerleri gerekir. `.github/workflows/msix.yml` manuel girişlerle paket üretir; normal push'ta sadece doğrulama kimliğiyle deneme paketi oluşturur. İmzasız doğrulama paketini son kullanıcılara dağıtmayın; Store inceleme ve imzalama yapmalıdır. [Gizlilik açıklaması](PRIVACY.md).
