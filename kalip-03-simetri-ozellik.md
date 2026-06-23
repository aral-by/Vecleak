# Kalıp 3 — Simetri Özelliği ile Belirli Trigonometrik İntegral

> ★★★ KESİN ÇIKACAK — 05.jpeg ile bire bir aynı soru PDF'de de var

---

## Soruyu Tanıma

Şunu görünce bu kalıp:
- Belirli integral, sınır **0'dan π/2'ye**
- Payda sin·cos veya (1 + sinxcosx) gibi bir ifade
- Pay: **(cosx - sinx)** veya **(sinx - cosx)** — yani biri eksi biri artı

**Anahtar işaret:** Pay'da cos ve sin fark olarak var, payda simetrik görünüyor.

---

## Temel Özellik

0'dan π/2'ye integral için:

```
∫₀^(π/2) f(x) dx  =  ∫₀^(π/2) f(π/2 - x) dx
```

x yerine (π/2 - x) yazınca:
- sin(π/2 - x) = cos(x)
- cos(π/2 - x) = sin(x)

Yani **sin ve cos yer değiştirir**.

---

## Adım Adım Şablon

**Soru:** I = ∫₀^(π/2) (cosx - sinx) / (1 + sinxcosx) dx

**Adım 1:** I'ya isim ver.
```
I = ∫₀^(π/2) (cosx - sinx) / (1 + sinxcosx) dx
```

**Adım 2:** x yerine (π/2 - x) yaz.
- cos(π/2-x) = sinx
- sin(π/2-x) = cosx
- sin(π/2-x)·cos(π/2-x) = cosx·sinx (aynı kalır)

```
I = ∫₀^(π/2) (sinx - cosx) / (1 + cosxsinx) dx
```

**Adım 3:** Bu ifade **tam olarak -I'dır**.

```
I = -∫₀^(π/2) (cosx - sinx) / (1 + sinxcosx) dx = -I
```

**Adım 4:** I = -I ise:
```
2I = 0
I = 0
```

**Sonuç:**
```
∫₀^(π/2) (cosx - sinx) / (1 + sinxcosx) dx = 0
```

---

## Bu Mantık Neden Çalışır?

Fonksiyon **0 ile π/2 arasında antisimetrik** — yani yarısı pozitif, yarısı negatif ve alanlar birbirini götürür. Simetri özelliği bunu ispatlı şekilde gösteriyor.

---

## Sık Yapılan Hatalar

- "Payda da değişiyor mu?" diye sorulur. Evet ama sinxcosx = cosxsinx yani **değişmez**.
- "Sınırlar da değişmeli mi?" → Hayır. x=0→π/2-0=π/2, x=π/2→0 ama integral ters çevrilince **dx işareti de değişir**, net sonuç aynı.
- Doğrudan integral almaya çalışmak — bu yöntemle dakikalar alır, kalıpla 3 satır.

---

## Formül Kartı

```
∫₀^(π/2) f(x) dx = ∫₀^(π/2) f(π/2 - x) dx

sin(π/2 - x) = cos(x)
cos(π/2 - x) = sin(x)

Eğer f(π/2 - x) = -f(x) ise → ∫₀^(π/2) f(x) dx = 0
```

---

## Varyant — Hoca Nasıl Farklı Sorabilir?

Sonuç **0 çıkan** varyantlar:
- ∫₀^(π/2) (sinx - cosx) / (1 + sinxcosx) dx → aynı, sadece işaret farklı → 0
- ∫₀^(π/2) ln(tanx) dx → ln(tan(π/2-x)) = ln(cotx) = -ln(tanx) → 0
- ∫₀^(π/2) (sinx - cosx) · f(sinxcosx) dx → genel olarak 0

Sonuç **0 çıkmayan** ama aynı teknikle başlayan:
- ∫₀^(π/2) (sinx + cosx) / (1 + sinxcosx) dx → bu sefer I = +I → iptal olmaz, farklı yöntem lazım
