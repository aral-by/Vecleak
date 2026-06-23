# Kalıp 1 — Trigonometrik u-Substitution

> 02.jpeg'in kalıbı. PDF'de çok sayıda benzer soru var.

---

## Soruyu Tanıma

Şunu görünce bu kalıp:
- İntegral içinde **trig fonksiyon** var (sin, cos, tan)
- O trig fonksiyonun **kendisi veya karesi** başka bir ifadenin argümanında geçiyor
- Örnek: sin(4x) · e^(sin²x) → e'nin içinde sin²x var

**Anahtar soru:** "Bu ifadenin türevi integralin içinde (bir yerde) var mı?"

---

## u-Substitution Nedir?

İntegral içinde **iç içe fonksiyon** varsa:
```
∫ f(g(x)) · g'(x) dx = F(g(x)) + C
```

Yani: iç fonksiyonu **u** diye isimlendir, türevini bul, integralin içinde arıyorsan buldun.

---

## Adım Adım Şablon

**Soru:** ∫ sin(4x) · e^(sin²x) dx

**Adım 1:** e'nin içine bak → **sin²x** var. Bunu u yap.
```
u = sin²x
```

**Adım 2:** du/dx hesapla.
```
du/dx = 2sinx · cosx = sin(2x)
du = sin(2x) dx
```

**Adım 3:** sin(4x)'i sin(2x) cinsinden yaz (çift açı formülü).
```
sin(4x) = 2sin(2x)cos(2x)
```

Hmm, burada doğrudan tam gelmez. Alternatif: **u = sin²x değil, u = cos x** dene.

---

## Alternatif — PDF'deki Gerçek Çözüm Yolu

**Soru:** ∫ sin(4x) · e^(sin²x) dx

sin(4x) = 2sin(2x)cos(2x) = 4sinxcosx · (1 - 2sin²x) → karmaşıklaşır.

Daha temiz yol:
```
sin(4x) = 2 · sin(2x) · cos(2x) = 2 · 2sinxcosx · (1-2sin²x)
```

Veya doğrudan:
```
sin(4x) = -2 · d/dx[cos(2x)] / 2  ... 
```

**Pratikte:** Bu tip soruların PDF'deki tam çözümünü adım adım takip et. Ana mantık:

1. e^(trig ifadesi) varsa → trig ifadesini u yap
2. Dışındaki trig'in türev olup olmadığını kontrol et
3. Çift açı formülleriyle sadeleştir

---

## Temel Formüller — Ezber Listesi

```
sin(2x) = 2sinxcosx
cos(2x) = 1 - 2sin²x = 2cos²x - 1 = cos²x - sin²x
sin(4x) = 2sin(2x)cos(2x)

sin²x = (1 - cos2x) / 2
cos²x = (1 + cos2x) / 2

d/dx [sinx]  = cosx
d/dx [cosx]  = -sinx
d/dx [tanx]  = sec²x
d/dx [sin²x] = 2sinxcosx = sin(2x)
d/dx [cos²x] = -sin(2x)
d/dx [tan²x] = 2tanx · sec²x
```

---

## u-Substitution Genel Şablon

```
∫ f(u) · u' dx

→ u = [iç fonksiyon]
→ du = u' dx
→ integral → ∫ f(u) du → çöz → u'yu geri koy
```

---

## PDF'den Başka Örnekler (Aynı Kalıp)

**Örnek A:** ∫ sin4x · e^(tan²x) dx
- u = tan²x → du = 2tanx · sec²x dx
- sin4x ile bağlantı kurmak için çift açı formülleri

**Örnek B:** ∫ 1/(sinx - sin2x) dx
- sin2x = 2sinxcosx yaz
- sinx - sin2x = sinx(1 - 2cosx)
- Kısmi kesirler veya substitution

**Örnek C:** ∫ (sinx + cosx)/(9 + 16sin2x) dx
- u = sinx - cosx → du = (cosx - sinx)dx
- sin2x = 1 - (sinx-cosx)² formülünü kullan
- u² = sin²x - 2sinxcosx + cos²x = 1 - sin2x → sin2x = 1 - u²

---

## Sık Yapılan Hatalar

- u seçiminde aceleci davranmak — e'nin içine, karekökün içine bak önce
- du hesaplarken zincir kuralını unutmak (d/dx[sin²x] = **2**sinxcosx)
- Substitution sonrası sınırları değiştirmeyi unutmak (belirli integrallerde)
