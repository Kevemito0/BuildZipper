# buildZipper

Unity'de **tek tıkla** Windows ve macOS build'i alır, zipler ve:

- **Google Drive**'a versiyon klasörüne yükler,
- **GitHub → Releases** sayfasına `v1.2.0` gibi versiyonlu bir release olarak ekler.

```
Unity: Tools ▸ Build Zipper ▸ "Build Al + Yükle"
        │
        ├─ Builds/1.2.0/Windows/Oyun.exe
        └─ Builds/1.2.0/macOS/Oyun.app
                │
                ▼  (terminal penceresinde çalışır)
          zip ──► Google Drive                    ──► GitHub Releases
                  Oyun Buildleri/                     v1.2.0
                    v1.2.0/                             ├─ Oyun_v1.2.0_Windows.zip
                      Oyun_v1.2.0_Windows.zip           └─ Oyun_v1.2.0_macOS.zip
                      Oyun_v1.2.0_macOS.zip
```

Release açıklamasına her platformun Drive linki ve dosya boyutu otomatik yazılır. Aynı versiyonu
tekrar yüklersen dosyalar **güncellenir** (kopya oluşmaz). Windows'u bir bilgisayardan, macOS'u
başka bir bilgisayardan yüklersen ikisi de aynı release'te toplanır.

---

## 1. Gerekenler

| | |
|---|---|
| **Python 3.9+** | Windows: [python.org](https://www.python.org/downloads/) → kurulumda **"Add python.exe to PATH"** kutusunu işaretle. Mac: Terminal'de `python3 --version` yaz; yoksa python.org'dan kur. |
| **Unity 2021.3+** | |
| **Build modülleri** | Unity Hub → Installs → Unity sürümün → ⚙ → *Add modules*: Windows'taysan **Mac Build Support (Mono)**, Mac'teysen **Windows Build Support (Mono)**. |

> **Önemli:** Bir bilgisayardan diğer işletim sistemine build alırken *Player Settings → Other Settings →
> Scripting Backend* **Mono** olmalı. IL2CPP ile Windows'tan Mac build'i (ve tersi) alınamaz.

## 2. Kurulum (bir kerelik)

### 2.1 buildZipper'ı indir ve kur

Bu repoyu kalıcı bir yere indir (Code → Download ZIP ya da `git clone`). Örnek: `C:\Tools\buildZipper`
veya `~/Tools/buildZipper`.

- **Windows:** `setup.bat` dosyasına çift tıkla.
- **Mac:** Terminal'i aç → `cd ~/Tools/buildZipper` → `bash setup.sh`

Bu adım Python paketlerini kurar, `config.json` ve `secrets/` klasörünü oluşturur.

### 2.2 Google Drive bağlantısı

Google'a "bu program benim Drive'ıma dosya yükleyebilir" iznini vermek için bir kerelik bir OAuth
anahtarı oluşturman gerekiyor (ücretsiz):

1. [console.cloud.google.com](https://console.cloud.google.com/) → üstteki proje seçicisi → **New project** → ad: `buildZipper` → *Create*. Oluşan projeyi seç.
2. Üstteki arama kutusuna **Google Drive API** yaz → **Enable**.
3. Sol menü **APIs & Services → OAuth consent screen** (*Google Auth Platform*) → **Get started**:
   - App name: `buildZipper`, support email: kendi Gmail'in
   - Audience: **External**
   - Contact information: kendi e-postan → kabul et → **Create**
4. **Audience** sayfası → **Publish app** → *Confirm*.
   (Yayınlamazsan "Test users" kısmına kendi Gmail'ini eklemen gerekir ve Google **7 günde bir** yeniden giriş ister.)
5. **Clients** sayfası → **Create client** → Application type: **Desktop app** → *Create* →
   **Download JSON**. İnen dosyanın adını `credentials.json` yap ve `buildZipper/secrets/` klasörüne koy.
6. Giriş yap: Unity penceresindeki **Google'a Giriş Yap** butonu (bkz. 2.5) ya da
   `buildzipper.bat auth` (Mac: `./buildzipper.sh auth`). Tarayıcı açılır → hesabını seç → izin ver.
   - *"Google hasn't verified this app"* uyarısı çıkarsa: **Advanced → Go to buildZipper**. Uygulama senin, güvenli.

> Araç sadece `drive.file` iznini ister: **yalnızca kendi oluşturduğu** dosya ve klasörleri görebilir,
> Drive'ındaki diğer dosyalara erişemez. Ana klasörü Drive'da istediğin yere taşıyabilirsin.

### 2.3 GitHub token

Release'ler hangi repoya gidecekse (genelde oyunun reposu) o repo için bir token oluştur:

1. GitHub → sağ üst profil fotoğrafı → **Settings** → en altta **Developer settings** →
   **Personal access tokens → Fine-grained tokens** → **Generate new token**.
2. Token name: `buildZipper`, Expiration: istediğin süre (dolunca yenisini oluşturursun).
3. Repository access: **Only select repositories** → oyununun reposunu seç.
4. Permissions → Repository permissions → **Contents: Read and write**.
5. **Generate token** → `github_pat_...` ile başlayan token'ı kopyala.

> Oyunun GitHub'da değilse release'ler için ayrı bir repo açabilirsin (ör. `OyunAdi-builds`).
> Repoda en az bir commit olmalı (README ile oluşturman yeterli).

### 2.4 `config.json`'u düzenle

`buildZipper/config.json` dosyasını not defteriyle aç:

```json
{
  "product_name": "",
  "output_dir": "dist",
  "google_drive": {
    "enabled": true,
    "root_folder": "Oyun Buildleri",
    "share_with_link": true,
    "credentials_file": "secrets/credentials.json",
    "token_file": "secrets/token.json"
  },
  "github": {
    "enabled": true,
    "repo": "Kevemito0/OYUN-REPON",
    "token": "github_pat_BURAYA_YAPISTIR",
    "tag_prefix": "v",
    "target": "",
    "draft": false,
    "prerelease": false
  }
}
```

| Alan | Açıklama |
|---|---|
| `product_name` | Boşsa Unity'deki *Product Name* kullanılır. |
| `output_dir` | Komut satırından kullanırken zip'lerin konacağı klasör. (Unity'den çalışınca zip'ler `Builds/<versiyon>/` içine konur.) |
| `google_drive.root_folder` | Drive'daki ana klasör. İçinde her versiyon için `v1.2.0` gibi bir klasör açılır. |
| `google_drive.share_with_link` | `true`: linke sahip herkes indirebilir (test edenlere link atmak için). |
| `github.repo` | `kullanici/repo` (ya da repo linki). |
| `github.token` | 2.3'te oluşturduğun token. Boş bırakırsan `GITHUB_TOKEN` ortam değişkeni kullanılır. |
| `github.tag_prefix` | Versiyonun önüne eklenir: `1.2.0` → `v1.2.0`. |
| `github.target` | Boş: varsayılan branch'in son commit'i etiketlenir. İstersen branch adı yaz. |
| `github.draft` | `true`: release taslak olarak oluşur, GitHub'da sen "Publish" dersin. |
| `github.prerelease` | `true`: release "Pre-release" olarak işaretlenir. |
| `*.enabled` | `false` yaparak Drive'ı ya da GitHub'ı tamamen kapatabilirsin. |

Birden fazla oyunun varsa `config-oyun2.json` gibi ayrı dosyalar oluşturup Unity penceresindeki
**Ayar dosyası** alanından seçebilirsin. `config*.json` ve `secrets/` git'e **eklenmez** (token içerir).

### 2.5 Unity'ye ekle

Oyun projende **Window → Package Manager → `+` → Add package from disk...** →
`buildZipper/unity/com.kevemito.buildzipper/package.json` dosyasını seç.

Sonra **Tools → Build Zipper → Pencereyi Aç**. Pencerede **"Hazır: ..."** mesajını görmelisin.
**Ayarları Kontrol Et** butonuna bas: açılan terminalde Drive ve GitHub için ✓ görmelisin.

> Alternatif: repo public ise **Add package from git URL...** →
> `https://github.com/Kevemito0/buildZipper.git?path=/unity/com.kevemito.buildzipper`.
> Bu durumda pencerede **buildZipper klasörü** alanından indirdiğin klasörü seçmen gerekir.

Oyun reposunun `.gitignore` dosyasına `Builds/` satırını eklemeyi unutma.

## 3. Kullanım

**Tools → Build Zipper → Pencereyi Aç**

1. **Versiyon**: `1.2.0` yaz ya da **+ Patch / + Minor / + Major** butonlarıyla artır
   (Unity'nin *Player Settings → Version* alanıyla aynıdır).
2. Platformları seç (Windows / macOS), istersen release notu yaz.
3. **Build Al + Yükle** → Unity iki build'i de alır, sonra bir **terminal penceresi** açılır ve
   zipleme + yükleme ilerlemesini orada görürsün. Bittiğinde Drive klasörü ve GitHub release linki yazılır.

| Buton | Ne yapar |
|---|---|
| **Build Al + Yükle** | Seçili platformların build'ini `Builds/<versiyon>/` içine alır, zipler, yükler. |
| **Sadece Build Al** | Sadece build alır, yüklemez. |
| **Mevcut Build'i Yükle** | Bu versiyonun daha önce alınmış build'lerini yükler (build tekrar alınmaz). |
| **Google'a Giriş Yap** | Bir kerelik Google girişi. |
| **Ayarları Kontrol Et** | Drive ve GitHub erişimini test eder. |
| **Build Klasörünü Aç** | `Builds/<versiyon>/` klasörünü açar. |

**"File > Build Settings'ten alınan build'leri de yükle"** seçeneğini açarsan, Unity'nin normal
*Build* butonuyla aldığın her Windows/macOS build'i de otomatik olarak yüklenir. Bu durumda
build'i **boş bir klasöre** al: Windows'ta .exe'nin bulunduğu klasördeki her şey zip'e girer.

Release'ler: `https://github.com/<kullanici>/<repo>/releases` (repo ana sayfasında sağdaki **Releases** kısmı).

## 4. Komut satırından kullanım

Unity olmadan, elindeki build klasörlerini de yükleyebilirsin:

```bat
:: Windows
buildzipper.bat upload --version 1.2.0 --windows "D:\Buildler\Windows" --mac "D:\Buildler\Mac\Oyun.app"
```

```bash
# Mac
./buildzipper.sh upload --version 1.2.0 --windows ~/Buildler/Windows --mac ~/Buildler/Mac/Oyun.app
```

| Seçenek | |
|---|---|
| `--version` | Zorunlu. `1.2.0` → release `v1.2.0` |
| `--windows` | Windows build klasörü (ya da içindeki `.exe`) |
| `--mac` | `.app` ya da onu içeren klasör |
| `--name` | Oyun adı (zip adlarında ve release başlığında kullanılır) |
| `--notes` / `--notes-file` | Release notu |
| `--no-drive` / `--no-github` | Birini atla |
| `--zip-only` | Sadece zip oluştur |
| `--config` | Farklı ayar dosyası |

Diğer komutlar: `auth` (Google girişi, `--force` ile hesabı değiştir), `check` (ayarları kontrol et).

## 5. Sorunlar ve çözümleri

- **Mac'te "Oyun hasar görmüş / açılamıyor" uyarısı** — İmzasız (notarize edilmemiş) uygulamalar
  internetten indirilince macOS bunu söyler. Test eden kişi Terminal'de bir kere
  `xattr -cr ~/Downloads/Oyun.app` çalıştırmalı (ya da sağ tık → **Aç**). Zip, Windows'ta alınan
  Mac build'lerinde bile çalıştırma iznini doğru ayarlar.
- **Google her hafta yeniden giriş istiyor** — 2.2'deki *Publish app* adımını yap, sonra
  `auth --force` ile tekrar giriş yap.
- **GitHub 404 / 403** — `github.repo` adını ve token'ın o repo için *Contents: Read and write*
  izni olduğunu kontrol et. Token'ın süresi dolmuşsa yenisini oluştur.
- **"2 GB'tan küçük olmalı"** — GitHub her release dosyası için 2 GB sınırı koyar. Bu durumda dosya
  sadece Drive'a yüklenir.
- **Bir yer hata verirse** — diğeri yine de yüklenir; sorunu düzeltip aynı işlemi tekrar çalıştır,
  zaten yüklenmiş dosyalar güncellenir.
- **Build modülü yüklü değil** — 1. bölümdeki modülleri Unity Hub'dan ekle.
- **Terminalde Türkçe karakterler bozuk** — sadece görüntü sorunu, yüklemeyi etkilemez.

## 6. Proje yapısı

```
buildZipper/
├─ buildzipper/                 Python aracı
│  ├─ cli.py                    komutlar (upload / auth / check)
│  ├─ zipper.py                 zipleme (macOS izinleri, gereksiz Unity klasörlerini atlama)
│  ├─ gdrive.py                 Google Drive yükleme
│  ├─ github_release.py         GitHub Releases yükleme
│  └─ notes.py                  release açıklaması
├─ unity/com.kevemito.buildzipper/   Unity editör eklentisi (Tools ▸ Build Zipper)
├─ tests/                       testler: .venv/bin/python -m pip install pytest && .venv/bin/python -m pytest
├─ config.example.json          örnek ayar dosyası
├─ setup.bat / setup.sh         kurulum
└─ buildzipper.bat / .sh        komut satırı kısayolu
```

Zip'lerken Unity'nin dağıtılmaması gereken `*_BurstDebugInformation_DoNotShip` ve
`*_BackUpThisFolder_ButDontShipItWithYourGame` klasörleri otomatik atlanır.
