# Kalıp 5 — Alan Hesabı (Resimli Soru)

> 01.jpeg'in kalıbı. Sınavda şekil/grafik ile verilen integral sorusu.

---

## Soruyu Tanıma

Şunu görünce bu kalıp:
- Bir eğri (parabol, çember, doğru) çizili
- "Taralı bölgenin alanı kaçtır?" sorusu
- Veya iki eğri verilip aralarındaki alan sorulur

**Anahtar:** Alan = integral, ama **önce sınırları bulman lazım**.

---

## Temel Alan Formülleri

### Eğri ile x ekseni arası alan:
```
A = ∫_a^b |f(x)| dx
```
Dikkat: mutlak değer — eğri x ekseninin altındaysa eksi çıkar, mutlak değer al.

### İki eğri arasındaki alan:
```
A = ∫_a^b |f(x) - g(x)| dx
```
a ve b: eğrilerin **kesişim noktaları**

### Çember alanı (eğer resimde çember varsa):
```
A = πr²
```
Veya çemberin yarısı/çeyreği sorulursa: A/2 veya A/4

---

## Adım Adım Şablon

**Soru:** (01.jpeg) Parabol ile x ekseninin belirlediği bölgenin alanı

**Adım 1:** Kesişim noktalarını bul (integral sınırları bunlar).
```
f(x) = 0 → x'leri bul → a ve b değerleri
```

**Adım 2:** Aralıkta f(x) pozitif mi negatif mi kontrol et.
- Pozitifse: A = ∫_a^b f(x) dx
- Negatifse: A = -∫_a^b f(x) dx = ∫_a^b |f(x)| dx

**Adım 3:** İntegrali hesapla.

**Adım 4:** Sonuç pozitif çıkmalı — alan negatif olmaz.

---

## 01.jpeg Analizi

Soru: parabol ile x ekseni arasındaki alan, şıklar c, a, b parametreli.

Genel parabol: f(x) = c(x-a)(x-b) gibi bir ifade (kökler a ve b)

```
A = ∫_a^b c(x-a)(x-b) dx
```

Bu integralin standart sonucu:
```
A = |c| · (b-a)³ / 6
```

Bu formülü ezberle — parabol + x ekseni sorusunda direkt kullanılır.

**Formül:**
```
∫_a^b (x-a)(x-b) dx = -(b-a)³/6
```
Mutlak değer alınca: Alan = |c| · (b-a)³ / 6

---

## Belirli İntegral — Mutlak Değerli Sorular

PDF'de bu tip de var: ∫₀³ |(x-1)(x-2)| dx gibi

**Yöntem:**
1. |f(x)| = 0 olan noktaları bul (işaret değişim noktaları)
2. Her aralıkta işareti kontrol et
3. Negatif aralıklarda eksi çek, integra al
4. Topla

**Örnek:** ∫₀³ |(x-1)(x-2)| dx
- Kökler: x=1 ve x=2
- [0,1]: (x-1)(x-2) = (+)(-) = negatif → eksi çek
- [1,2]: (+)(+)... hayır (x-1)>0, (x-2)<0 → negatif → eksi çek
- [2,3]: pozitif

```
= -∫₀¹ (x-1)(x-2)dx - ∫₁² (x-1)(x-2)dx + ∫₂³ (x-1)(x-2)dx
```

---

## Formül Kartı

```
Parabol alanı (kökler a ve b arasında):
A = |c| · (b-a)³ / 6

∫_a^b (x-a)(x-b) dx = -(b-a)³/6

Çember alanı: πr²
Yarım çember: πr²/2
Çeyrek çember: πr²/4
```

---

## Sık Yapılan Hatalar

- Kesişim noktalarını bulmadan integrali yazmak — sınırlar olmadan olmaz
- İşaret kontrolü yapmamak — eğri x ekseninin altındaysa integral negatif çıkar, ama alan pozitif olmalı
- Mutlak değerli soruda aralıkları bölmemek — her aralığı ayrı hesapla
- Çember sorusunda integral almaya çalışmak — πr² formülünü direkt kullan
