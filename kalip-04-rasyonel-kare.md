# Kalıp 4 — Rasyonel Fonksiyon: Kareyi Tamamlama + Kısmi Kesirler

> 03.jpeg'in kalıbı. PDF'de 7 farklı kısmi kesir sorusu var.

---

## Soruyu Tanıma

İki alt tip var — önce hangisi olduğunu belirle:

### Tip A — Kareyi Tamamlama (arctan)
Payda: **bölünemeyen ikinci dereceli** (discriminant < 0)
```
∫ 1/(x² + 5x + 1) dx   ← 03.jpeg
∫ 1/(x² + 4) dx
∫ 1/(2x² + 3x + 5) dx
```
→ Kareyi tamamla → arctan formülü

### Tip B — Kısmi Kesirler
Payda: **çarpanlara ayrılabiliyor** (lineer veya tekrarlı çarpanlar)
```
∫ 1/((x-1)(x+2)) dx
∫ (3x-2)/((x-1)²(x+1)) dx
∫ (2x+7)/((x+1)(x²+4)) dx
```
→ Payı çarpanlara böl → A/(x-a) + B/(x-b) + ... → her birini integral al

---

## Tip A — Kareyi Tamamlama

**Soru:** ∫ 1/(x² + 5x + 1) dx

**Adım 1:** Paydayı kareyi tamamlayarak yaz.
```
x² + 5x + 1

x² + 5x + (5/2)² - (5/2)² + 1

(x + 5/2)² - 25/4 + 4/4

(x + 5/2)² - 21/4
```

**Adım 2:** Formüle bak:
- Eğer (x+a)² - b² → **ln formülü** (log)
- Eğer (x+a)² + b² → **arctan formülü**

Burada: (x+5/2)² - **21/4** → eksi işareti → **ln formülü**

**Adım 3:** Ln formülü:
```
∫ 1/(x²-a²) dx = 1/(2a) · ln|(x-a)/(x+a)| + C
```

Burada u = x + 5/2, a = √(21)/2:
```
= 1/(2·√21/2) · ln|(x+5/2 - √21/2)/(x+5/2 + √21/2)| + C
= 1/√21 · ln|(2x+5-√21)/(2x+5+√21)| + C
```

**Alternatif — eğer payda + işaretli olsaydı:**
```
∫ 1/((x+a)² + b²) dx = 1/b · arctan((x+a)/b) + C
```

---

## Tip B — Kısmi Kesirler

**Temel mantık:** 1/((x-1)(x+2)) = A/(x-1) + B/(x+2)

**Adım 1:** Çarpanlara ayır, kesri yaz.
```
1/((x-1)(x+2)) = A/(x-1) + B/(x+2)
```

**Adım 2:** Her iki tarafı (x-1)(x+2) ile çarp.
```
1 = A(x+2) + B(x-1)
```

**Adım 3:** x'e uygun değer ver (paydayı sıfır yapan değer).
- x=1: 1 = A·3 → A = 1/3
- x=-2: 1 = B·(-3) → B = -1/3

**Adım 4:** İntegral al.
```
∫ [1/3·1/(x-1) - 1/3·1/(x+2)] dx
= 1/3·ln|x-1| - 1/3·ln|x+2| + C
= 1/3·ln|(x-1)/(x+2)| + C
```

---

## Kısmi Kesir Tipleri (PDF'den 7 Tip)

| Tip | Örnek payda | Ayrışım |
|-----|-------------|---------|
| Farklı lineer | (x-1)(x+2)(2x+3) | A/(x-1) + B/(x+2) + C/(2x+3) |
| Tekrarlı lineer | (x-2)² | A/(x-2) + B/(x-2)² |
| Tekrarlı + lineer | (x-1)²(x+1) | A/(x-1) + B/(x-1)² + C/(x+1) |
| Lineer + karmaşık karesel | (x+1)(x²+4) | A/(x+1) + (Bx+C)/(x²+4) |
| Karmaşık karesel | (3x+2)(4x²+5x+6) | A/(3x+2) + (Bx+C)/(4x²+5x+6) |
| Yüksek dereceli pay | pay derecesi ≥ payda derecesi | Önce bölme yap |

---

## Formül Kartı

```
∫ 1/(x²+a²) dx = 1/a · arctan(x/a) + C

∫ 1/(x²-a²) dx = 1/(2a) · ln|(x-a)/(x+a)| + C

∫ 1/(x+a) dx = ln|x+a| + C

Kareyi tamamlama:
x² + bx + c = (x + b/2)² + (c - b²/4)
```

---

## Sık Yapılan Hatalar

- Discriminant kontrolü yapmadan kısmi kesire geçmek — önce paydanın ayrışıp ayrışmadığına bak
- Tekrarlı kökte (x-a)² için sadece A/(x-a) yazmak — **her kuvvet için ayrı terim lazım**: A/(x-a) + B/(x-a)²
- Karmaşık karesel faktörde pay **sabit değil, Bx+C** olmalı
- Kareyi tamamlarken b/2 hesabını yanlış yapmak (b'nin yarısının karesi alınır)
