# Kalıp 2 — King's Property ile Belirli İntegral

> ★★★ KESİN ÇIKACAK — 04.jpeg ile bire bir aynı soru PDF'de de var

---

## Soruyu Tanıma

Şunu görünce bu kalıp:
- Belirli integral (sınırlar var, örn. 0'dan π'ye)
- Payda trigonometrik, pay ise **hem x hem trig** içeriyor
- Örnek: ∫₀^π **x** / (1 + cos²x) dx → pay'da x var, paydada cos²x var

**Anahtar işaret:** Payda saf trig, pay'da yalnız **x** veya **x · trig(x)** var.

---

## King's Property Nedir?

```
∫₀^a f(x) dx  =  ∫₀^a f(a - x) dx
```

Yani: integralin içindeki **x'in yerine (a - x) yazabilirsin**, sonuç değişmez.

---

## Adım Adım Şablon

**Soru:** I = ∫₀^π x / (1 + cos²x) dx

**Adım 1:** I'ya isim ver.
```
I = ∫₀^π x / (1 + cos²x) dx
```

**Adım 2:** King's Property uygula — x yerine (π - x) yaz.
```
I = ∫₀^π (π - x) / (1 + cos²(π - x)) dx
```

**Adım 3:** cos(π - x) = -cos(x) olduğundan cos²(π - x) = cos²(x).
```
I = ∫₀^π (π - x) / (1 + cos²x) dx
```

**Adım 4:** İki I'yı topla (sol taraf 2I, sağ taraf birleşir).
```
I + I = ∫₀^π x/(1+cos²x) dx + ∫₀^π (π-x)/(1+cos²x) dx

2I = ∫₀^π π / (1 + cos²x) dx

2I = π · ∫₀^π 1/(1 + cos²x) dx
```

**Adım 5:** ∫₀^π 1/(1 + cos²x) dx hesapla.

Simetri nedeniyle: ∫₀^π = 2 · ∫₀^(π/2)

```
∫₀^π 1/(1 + cos²x) dx = 2 · ∫₀^(π/2) 1/(1 + cos²x) dx
```

Payı ve paydayı cos²x'e böl:
```
= 2 · ∫₀^(π/2) sec²x / (sec²x + 1) dx
= 2 · ∫₀^(π/2) sec²x / (tan²x + 2) dx
```

**t = tan(x)** koy, dt = sec²x dx, sınırlar: x=0→t=0, x=π/2→t=∞
```
= 2 · ∫₀^∞ 1/(t² + 2) dt
= 2 · [1/√2 · arctan(t/√2)]₀^∞
= 2 · 1/√2 · (π/2 - 0)
= π/√2
```

**Adım 6:** Geri koy.
```
2I = π · π/√2 = π²/√2

I = π²/(2√2) = π²√2/4
```

**Sonuç:**
```
∫₀^π x/(1 + cos²x) dx = π²√2/4
```

---

## Sık Yapılan Hatalar

- cos(π - x) = **-cos(x)** ama cos²(π - x) = **+cos²(x)** — eksi kaybolur!
- ∫₀^π 1/(1+cos²x) dx'i hesaplarken direkt substitution yapamazsın, önce [0,π/2] + [π/2,π] olarak böl
- t = tan(x) koyunca sınır: x=π/2 → t = **∞** (sonsuz, değil 0)

---

## Formül Kartı

```
∫₀^a f(x) dx = ∫₀^a f(a-x) dx          ← King's Property

cos(π - x) = -cos x
sin(π - x) =  sin x

∫₀^∞ 1/(t² + a²) dt = π/(2a)
```

---

## Varyant — Hoca Nasıl Farklı Sorabilir?

Aynı kalıp, farklı trig:

- ∫₀^π x · sin(x) / (1 + cos²x) dx
- ∫₀^π x / (a²cos²x + b²sin²x) dx
- ∫₀^(π/2) x / (sinx + cosx) dx → burada a = π/2

Tanıma ipucu aynı: **pay'da x var, payda saf trig**.
