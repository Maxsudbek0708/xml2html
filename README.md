# 📝 xml2test — MyTestX (.xml) → Interaktiv Oflayn Test (.html)

**`xml2test.py`** — bu **MyTestX** dasturida yaratilgan `.xml` formatidagi test fayllarini hech qanday internet ulanishisiz ishlaydigan, zamonaviy va interaktiv bitta `.html` faylga aylantiruvchi Python skripti.

---

## ✨ Asosiy imkoniyatlar

* 🌐 **100% Oflayn va mustaqil:** Natija sifatida bitta `.html` fayl hosil bo‘ladi — uni istalgan qurilmada (kompyuter, telefon, planshet) internet va qo‘shimcha dasturlarsiz ochish mumkin.
* 🎯 **3 xil test rejimi:**
  * **Mashq (Practice):** Har bir savoldan so‘ng javob to‘g‘ri yoki noto‘g‘ri ekanligini darhol tekshirish imkoniyati.
  * **Imtihon (Exam):** Haqiqiy sinov muhiti — barcha savollarga javob berilgach yakuniy natija chiqariladi.
  * **Yodlash (Memorize):** Savollar va ularning to‘g‘ri javoblarini tezkor o‘rganish hamda takrorlash rejimi.
* 🔀 **Aralashtirish (Randomize):** Har safar test boshlanganda savollar va javob variantlari tartibi tasodifiy aralashtiriladi.
* 💾 **Avtomatik saqlash:** Test jarayoni va natijalar brauzer xotirasida (`localStorage`) saqlanib qoladi.
* 🌙 **Tungi rejim (Dark Mode):** Ko‘zni charchatmaslik uchun yorug‘ va qorong‘i mavzular o‘rtasida almashish.
* 🗺️ **Savollar xaritasi:** Test davomida istalgan savolga tezkor o‘tish va holatini kuzatish paneli.
* 📊 **Xatolar tahlili:** Test yakunida noto‘g‘ri belgilangan savollarni alohida ko‘rib chiqish va xatolar ustida ishlash imkoniyati.
* ⚡ **Nol bog‘liqlik (Zero Dependencies):** Faqat Python standart kutubxonalaridan foydalanadi — `pip install` orqali hech narsa o‘rnatish shart emas.

---

## 🚀 O‘rnatish va talablar

1. Kompyuteringizda **Python 3.8+** o‘rnatilgan bo‘lishi kifoya.
2. Repozitoriyni yuklab oling yoki `xml2test.py` faylini kompyuteringizga saqlang:

```bash
git clone https://github.com/username/xml2test.git
cd xml2test
```

---

## 💻 Ishlatish (Foydalanish)

### 1. Grafik oyna orqali (eng oson usul)
Hech qanday argument bermasdan ishga tushiring — fayl tanlash oynasi ochiladi va bir yoki bir nechta `.xml` faylni tanlashingiz mumkin:
```bash
python xml2test.py
```

### 2. Buyruqlar satri (CLI) orqali bevosita
Aniq bir faylni HTML formatiga o‘girish:
```bash
python xml2test.py misol.xml
```

### 3. Test sarlavhasini o‘zgartirib yaratish (`-t` / `--title`)
HTML sahifa ichida ko‘rinadigan test nomini qo‘lda belgilash:
```bash
python xml2test.py misol.xml -t "Bu xml faylining mavzusi sifatida saqlanadi"
```

### 4. Bir nechta faylni birdaniga o‘girish va variantlarni saqlab qolish (`--keep-all`)
Papkadagi barcha `.xml` fayllarni variantlarni tozalamasdan konvertatsiya qilish:
```bash
python xml2test.py *.xml --keep-all
```

---

## ⚙️ Parametrlar ro‘yxati

| Parametr | Qisqa | Tavsifi |
| :--- | :--- | :--- |
| `files` | — | Konvertatsiya qilinadigan `.xml` fayl(lar) yo‘li (bo‘sh qoldirilsa, tanlash oynasi ochiladi) |
| `--title` | `-t` | Yaratiladigan HTML test uchun maxsus sarlavha nomi |
| `--keep-all` | — | Variantlardagi ortiqcha belgi yoki raqamlarni tozalamasdan asl holicha saqlash |

---

## 📂 Natija

Dastur ishga tushirilgandan so‘ng, tanlangan `.xml` fayl yonida xuddi shu nomda `.html` fayl yaratiladi:
* `misol.xml` ➔ `misol.html`

Hosil bo‘lgan `.html` faylni Telegram orqali yuborish, telefon xotirasiga tashlash yoki istalgan brauzerda (Chrome, Edge, Safari, Firefox) ochib foydalanish mumkin.

---

## 📄 Litsenziya

Ushbu loyiha ochiq kodli bo‘lib, shaxsiy va ta’lim maqsadlarida erkin foydalanish mumkin.
