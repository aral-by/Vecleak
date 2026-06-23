# Mat2 Bütünleme Hazırlık

## Klasör Yapısı

```
mat2/
├── README.md
├── materials/
│   ├── source/
│   │   └── main.pdf       ← hocanın verdiği ders/soru PDF'i
│   └── imgs/              ← final sınavında çıkmış soru görselleri
│       ├── soru1.jpg
│       └── ...
└── kalip-01.md            ← Claude'un ürettiği kalıp ders dosyaları
    kalip-02.md
    ...
```

---

## Materyaller

### `materials/source/main.pdf`
Hocanın verdiği ana PDF. İçinde final ve bütünleme sınavı kapsamındaki **tüm konular** var, her konudan çözülmüş örnekler içeriyor. Bu PDF'e bakarak hangi konulardan soru gelebileceği anlaşılıyor.

### `materials/imgs/`
`main.pdf` kapsamındaki konulardan **gerçek final sınavında çıkmış** sorular. Görseller ya direkt aynı soru ya da aynı kalıptan gelmiş varyantlar. Bütünlemede de aynı kalıptan sorulması bekleniyor.

---

## Çalışma Sistemi

Claude, `main.pdf` ve `imgs/` içindeki soruları analiz ederek sınavda çıkabilecek soru kalıplarını tespit eder. Her kalıp için ayrı bir `kalip-XX.md` dosyası oluşturulur.

### Her `kalip-XX.md` İçeriği

- **Tanıma** — Bu soruyu görünce ne düşünmen lazım
- **Şablon** — Adım adım mekanik çözüm yolu
- **Dikkat** — Sık yapılan hatalar
- **Varyantlar** — Hoca bunu nasıl farklı sorabilir
- **Örnek** — Gerçek soru + tam çözüm

---

## Başlarken

1. `main.pdf` dosyasını `materials/` altına koy
2. Final sorusu görsellerini `materials/imgs/` altına koy
3. Claude'a yaz: **"materyalleri yükledim, analiz et"**

---

## Çalışma Planı (7-8 Saat)

| Zaman | Ne |
|-------|----|
| 0–1 saat | Materyal analizi → kaç kalıp var, öncelik sırası |
| 1–6 saat | Kalıp başına ~1 saat: ders + anlama + varyant |
| 6–7.5 saat | Karışık test soruları |
| 7.5–8 saat | Zayıf kalan kalıpları tekrar |
