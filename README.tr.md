# NVIDIA Auto Ontology aramaya ne katıyor?

[English](README.md) · **Türkçe** · [Español](README.es.md)

Bir ajan, geçerli bir SQL sorgusu yazdığı hâlde yanlış havalimanı sütununu kullanabilir. Bir konuşmanın tamamında arama yapıp önceki bir bilgiyi düzelten mesajı gözden kaçırabilir. NVIDIA Auto Ontology, bu bağlantıları aramak için yeni bir yol sunuyor. Veritabanı alanlarını ve birleştirme ilişkilerini adlandırıyor, konuşmalardan çıkardığı iddiaları da özgün pasajlara bağlayan graflar kuruyor. Bu eklemelerin, elinde zaten SQL araçları veya pasaj araması bulunan bir ajana ne kattığını ölçtük.

[Makale](paper/preprint.pdf) · [Ek](paper/supplement.pdf) · [Deney tasarımı](research/questions.md) · [Sonuçlar ve kanıtlar](results/README.md) · [Veri erişimi](DATA.md) · [Deneyi yeniden üretme](research/reproduce-study.prompt.md)

![Deney tasarımı. Ham ve derlenmiş SQL katalogları, aynı okuyucuya pasaj seçmenin iki yolu ve ajanın aramayı kendi yönettiği iki deney kolu.](media/figures/complete-experimental-design.png)

## Beş kıyaslamanın sonuçları

Her çift aynı yanıt modelini ve kaynak veriyi kullanıyor. SQL puanı, referansla tam eşleşen SQLite sonuçlarını sayıyor. BEAM’in değerlendirme ölçeği 100 puanlık. AMA-Bench’te grafı tamamlanan geçmişlerde yanıtlar doğru veya yanlış olarak puanlanıyor. Aralıklar, veritabanı ya da geçmişler bütün olarak yeniden örneklenerek hesaplandı.

| Kıyaslama | Kontrol → Auto Ontology | Değişim ve %95 aralık |
| --- | ---: | ---: |
| BIRD Mini-Dev · İngilizce SQL | 437 → 446 / 500 | +1,80 yüzde puanı [0,00, +3,07] |
| BEAM 100K · sentetik konuşma belleği | 57,47 → 63,44 / 100 · 400 soru | +5,97 puan [+3,43, +8,82] |
| AMA-Bench · yazılım çalışması belleği | 53 → 60 / 276 | +2,54 yüzde puanı [−1,45, +6,88] |
| MultiSpider · İspanyolca SQL | 739 → 740 / 1.034 | +0,10 yüzde puanı [−4,52, +3,33] |
| TURSpider · Türkçe SQL | 719 → 707 / 1.034 | −1,16 yüzde puanı [−4,07, +1,80] |

MultiSpider’da 156 soru, aynı veritabanı ve referans sorguyla hem İngilizce hem İspanyolca çalıştırıldı. Derleme İngilizcede altı, İspanyolcada üç ek doğru sonuç getirdi. TURSpider, bazı veritabanlarında fiziksel alan adlarının, saklanan değerlerin ve anahtar tanımlarının da yerelleştirildiği bir ortamı ölçüyor. [İngilizce ve İspanyolca karşılaştırması](results/multispider/matched-language.json) · [Türkçe kıyaslama](results/turspider/README.md)

### Ajanın yönettiği ayrı BEAM deneyi

Eşleştirilmiş 200 soruda graf araması yapan ajan 57,94, pasaj vektörleriyle arama yapan ajan 53,11 puan aldı: fark +4,82 BEAM puanı [%95 aralık: +1,09, +8,69]. 54 soruda graf yanıtı daha yüksek, 36 soruda daha düşük, 110 soruda aynı puanı aldı. Ortalama araç denemesi 28,31’den 18,86’ya indi (−9,45; %95 aralık [−16,32, −0,39]). Önceden belirlenen ortak ölçüt de karşılandı: puan farkının aralığı −2 puanlık sınırın üstünde, deneme sayısı farkının aralığı sıfırın altında kaldı. İki ajan aynı dört açılmamış pasajla başladı ve yeniden arama ya da yanıt verme kararını kendisi verdi. Sabit okuyuculu BEAM deneyinde ise arama kararını okuyucu vermiyordu. [Tam sonuçlar ve sınırlar](results/beam/agentic/README.md) · [Güvenli sonuç özeti](results/beam/agentic/summary.json) · [Deneme sayıları](results/beam/agentic/effort.json)

Aynı 200 soruda sabit okuyucu, graf yardımıyla seçilen pasajlarla 65,02, vektör aramasıyla seçilen pasajlarla 58,40 puan aldı. Aramayı kendisi yöneten ajanların puanları sırasıyla 57,94 ve 53,11 oldu. Sabit okuyucu GPT-6.1 Sol, ajanlar GPT-6.1 Terra kullandı. Hem model hem arama yöntemi değiştiği için farkın ne kadarının ajanın aramayı yönetmesinden kaynaklandığını ayıramıyoruz. [Aynı sorularda sabit okuyucunun sonuçları](results/beam/terra-full/navigation-matched-context.json)

Önceden seçilen 40 soruyu ikinci bir puanlayıcı, ilk puanları görmeden yeniden değerlendirdi. Graf ve vektör araması arasındaki fark ilk puanlarla +4,54, ikinci puanlarla +5,58 puandı; her iki %95 aralık da sıfırı içeriyor. İki puanlayıcı, her ikisinin de arama kollarına farklı puan verdiği 16 sorunun tamamında farkın yönünde anlaştı. Dört başka soruda biri eşitlik verdi, diğeri iki kolu farklı puanladı. Bu sınırlı duyarlılık kontrolü, 200 soruluk ana sonucun yerini almıyor. [40 soruluk puanlama duyarlılığı](results/beam/agentic/judge-sensitivity.json)

200 sorudaki puan farkını, graf ajanının arama sırasında yaptığı işlemlere göre de betimsel olarak ayırdık. Hiçbir bağlantı araması ilişki döndürmeyen 159 sorudan toplam +5,15 puan geldi. Bağlantı sonucunda ilk kez listelenen özgün metnin modele ulaştığı 17 sorunun katkısı +0,60 puandı. İlişki dönen ancak bağlantı sonucuyla listelenen metnin modele ulaşmadığı diğer 24 sorunun katkısı −0,93 puandı. Bu katkılar, ana sonuçtaki +4,82 puanı oluşturuyor. Gruplar ajanın her soruda seçtiği arama yoluna göre kurulduğundan, bağlantıların nedensel etkisini ölçmüyor ve grafın kullanılmadığı anlamına gelmiyor. [Katmanların sayıları ve katkıları](results/beam/agentic/operations-score-strata.json)

![Graf eksi vektör puan katkısı; ilişki dönüp dönmediğine ve bağlantı sonucunda ilk listelenen özgün metnin modele ulaşıp ulaşmadığına göre.](media/figures/agentic-beam-link-gains.png)

Kör incelemede iki değerlendirici, 40 sorunun 24’ünde graf ajanı durduğunda yeterli özgün kanıt gördü. Vektör aramasında bu sayı 21’di. İki graf örneğinde değerlendiriciler ayrıştı. Tam geçmişten yanıtlanabildiği doğrulanan 31 soruda yeterli kanıt görülen duruş sayısı sırasıyla 18 ve 17 oldu. Bir örnekte graf ajanı, 10 Mart’taki toplantıyı ve yöneticilerin 28 Nisan’daki geri bildirimini anlatan iki mesaja düğüm aramasıyla ulaştı. Altı kararda aradaki süreyi doğru hesapladı ve 100 puan aldı. Vektör ajanı 39 farklı pasaj açtı ve 143. kararda yeterli kanıt bulamadığını belirterek sıfır puan aldı. Bir başka sorunun referansı, ön yazı incelemesinin bittiği 5 Nisan’ı ve 21 Nisan’daki ilk randevuyu esas alıyordu. İki ajan da ön yazı için 10 Nisan’ı kullandı. Vektör ajanı 21 Nisan’daki randevuyu buldu ve 25 puan aldı. Graf ajanı, daha sonraki bir görüşmede geçen 22 Nisan tarihini kullandı ve sıfır puan aldı. [Kör kaynak incelemesi](results/beam/agentic/source-stop-audit.json) · [Eşleştirilmiş örnek kayıtları](results/beam/agentic/source-stop-cases.json)

![Ajan kontrollü BEAM aramasından iki örnek: birinde birinci el tarihler hızla bulunuyor, diğerinde referansın istediği kapsamın dışındaki sonraki aşamalar kullanılıyor.](media/figures/agentic-beam-search-cases.png)

## Farkın izini kaynağa kadar sürmek

BIRD Mini-Dev’de, modele şemayı tek seferde vermek yerine veritabanını inceleyip sorgularını deneyebilen bir ajan kullandığımızda 500 sorudaki doğru sonuç sayısı 393’ten 437’ye çıktı. Aynı ajana Auto Ontology kataloğunu eklediğimizde sayı 446’ya yükseldi. NVIDIA, ayrı BIRD Dev bölümünde örnek sorgular ve değer ipuçları da sunan iş akışıyla %70,4’ten %76,5’e artış bildirdi. Bizim eşleştirilmiş deneyimiz, ajanın SQL araçları zaten varken kataloğun ek katkısını ölçüyor. [NVIDIA’nın BIRD Dev raporu](https://github.com/NVIDIA/auto-ontology-eval/pull/42) · [Mini-Dev’deki üç iş akışı](results/bird/three-workflow-transitions.json)

![BIRD’de iki karşılaştırma. Mini-Dev’de aynı 500 soruda araçlar ve ardından ontoloji eklendikçe doğru sonuç sayısı 393, 437 ve 446 oldu. NVIDIA, ayrı Dev bölümünde örnek sorgular ve değer ipuçları da verdi.](media/figures/bird-workflow-comparison.png)

Kartlarla ilgili bir soruda açıklama metninden hangi kartlarda metin kutusu olduğunu çıkarmaya çalıştı ve 11.410 farklı kart adı saydı. Auto Ontology, fiziksel bayrağı **Is Textless** adıyla aranabilir hâle getiriyor. Yalnızca bu filtreyi değiştirmek sayıyı referanstaki 11.558’e çıkardı. 500 soruda 22 iyileşme ve 13 kayıp, toplamda dokuz ek doğru sorgu getirdi. Tekrar çalıştırma, SQL’deki değişikliğin etkisini gösteriyor. Ajanı o alana götüren katalog araması kayıtlardan belirlenemiyor. [BIRD sonuçları](results/bird/README.md) · [Sorgu tekrarları](results/structure/paired-mechanism-witnesses.json)

![BIRD’de 465 soruda doğruluk durumu değişmedi. İki örnek, bir alanın ve bir sıralama yönünün değiştirilmesinin SQL sonucuna nasıl yansıdığını gösteriyor.](media/figures/bird-paired-execution.png)

Bir BEAM sorusunda iki okuyucu da webinarın tarihini gördü. Graf destekli girdide 1 Mart’taki öğle yemeği de vardı. Bu okuyucu iki etkinliğin arasını 19 gün olarak hesapladı. Başka bir soruda graf destekli girdi kullanıcının kendi olasılık hesabını dışarıda bıraktı ve farklı bir olaya ait örnek ekledi. Yanıt, kullanıcının 4/52 hesabı yerine o örnekteki 7/13 oranını verdi. Puanlamadan sonra yapılan incelemede tarih ve bilgi güncelleme soruları toplam artışın yaklaşık üçte ikisini oluşturdu. Kayıtlı girdiler, belirli örneklerde hangi kanıtın eklendiğini ve hangisinin eksildiğini görmemizi sağlıyor. [BEAM puanları](results/beam/terra-full/README.md) · [Kaynak örnekleri](results/beam/terra-full/case-audit.json)

![İki BEAM örneğinde okuyucuların aldığı özgün pasajlar, verdikleri yanıtlar ve bu yanıtların puanları.](media/figures/beam-evidence-displacement.png)

Kıyaslamanın cevabı nasıl denetlediği de küçük farkların bir kısmını açıklıyor. İspanyolca MultiSpider’daki 41 ek yapısal eşleşmenin 25’i, SQLite satırlarını değiştirmeyen bir tablo ön ekinden geldi. Türkçe TURSpider’daki net kayıp tek bir uçuş veritabanında oluştu. Bir sorgu, kayıtlardaki `Aberdeen ` değerinin sonundaki boşluğu koruyarak 21 varış buldu. Boşluksuz referans aynı veride sıfır sonuç bekliyordu. Makale, sorgunun cevabını değiştiren durumların ve puanlama kuralından doğan farkların izini sürüyor. [İspanyolca puanlama incelemesi](results/multispider/author-parser-diagnostics.json) · [Türkçe uçuş örnekleri](results/turspider/flight-discordance.json)

Üretilen yapıyı da ayrıca inceledik. BIRD’de önerilen bir birleştirme 19.568 satır çifti döndürdü. Veritabanının tanımladığı UUID ilişkisine göre çiftlerin hiçbirinde iki satır aynı kartı göstermiyordu. Bellek graflarında denetlenen bütün bağlantılar geçerli düğümlere ve kaynak konumlarına işaret etti. İki bağımsız model değerlendiricisi, örneklenen 36 BEAM ilişkisinin 17’sinde doğrudan kaynakların iddiayı tam desteklediğini gördü. İki uçtaki düğümlerin kaynakları da eklenince sayı 27’ye çıktı. Yararlı bir ilişkiyi değerlendirirken hem neyi bağladığına hem de hangi kanıtı erişilebilir kıldığına bakmak gerekiyor. [Ontoloji kalite denetimi](research/ontology-quality/README.md)

![Şekil, bir SQL birleştirmesindeki kimlik denetimini ve bellek graflarında yapı ile kaynak desteği denetimlerini gösteriyor.](media/figures/ontology-quality-checks.png)

Deneylerde kütüphanenin 25 Kasım sürümü kullanıldı. NVIDIA daha sonra bazı çıkarımsal birleştirmeler için daha sıkı kontroller ve ayarlanabilir konuşma doğrulaması ekledi. Sonuçlar, denediğimiz sürüm ve eşleştirilmiş iş akışları için geçerli. [Sürüm ve ayar karşılaştırması](research/upstream-version-review.md)

## Yeniden üretme ve inceleme

[Tek istemle çalışan Codex pilotu](research/codex-native-witness.md) beş eşleştirilmiş SQL sorusunu ve on iki eşleştirilmiş AMA-Bench sorusunu kapsıyor. [Tam deney istemi](research/full-local-replication.prompt.md) kaynak sürümlerine, model kayıtlarına ve her kıyaslamanın çalıştırma belgelerine ulaştırıyor. Pilotun Skill, plugin ve hook dosyaları ile sorgu çalıştırma, puanlama ve şekil üretme araçları depoda. [Veri erişim kılavuzu](DATA.md) herkese açık dosyaları ve korumalı kıyaslama girdilerine erişim yolunu açıklıyor.

Eşleştirilmiş puanları, sorgu düzeltmelerini ve şekil verilerini model çalıştırmadan inceleyebilirsiniz. [Sonuç denetleme istemi](research/public-results-audit.prompt.md) · [Şekil kaynakları](media/figures/README.md) · [Model ve gömme sürümleri](research/local-model-checkpoints.md)
