# TEST_ONLY – 34+7 ottelun yhtenäinen lähtömuuttuja- ja kattavuustarkistus

Ajo 52534458325. v9:n fyysisen kohdistuksen ja v10:n
lähtömuuttuja-auditoinnin laajennus kaikkiin 34 ajon hylättyyn
otteluun ja seitsemään aiemmin varmennettuun verrokkiin.
Käyttää ainoastaan SHA-lukittua 29.12.2026 aamun lähdepakettia.
Alkuperäisen iltapäivän ajon tarkka MP-raaka puuttuu; tämä ei ole
saman raakaversion uusinta. Edellisen v10:n yhdeksän ottelun
kahden lähdeversion tuloksia ei myöskään yleistetä muihin 32.
Vanhassa MP-tositteessa ei ole eksplisiittistä HTTP-tilaa;
200 on yhteensopivuussovitus aiemmin tallennetulle ZIP:lle.

## Diagnostiikka

Jokaisen ottelun raaka MP, NHL PBP ja NHL landing tarkistetaan
SHA:lla ja otteluidentiteetillä. Täsmällinen, yksi-yhteen fyysinen
tapahtumakohdistus ei käytä xG:tä eikä tapahtumaluokkaa valintaan.
Läheisiä tai monitulkintaisia tapahtumia ei hyväksytä. Raportoi
erillään:
- varmistettu SHOT/MISS-luokkaristiriita (sekä muu luokkaristiriita);
- dokumentoitu edeltävän tapahtuman luokkaristiriita: v10:n
  seitsemän ehdon linkkivarmennus;
- laukaisutyypin kenttäero, mukaan lukien puute molemmissa lähteissä;
- lähiehdotus, puuttuva MP-vastine ja puuttuva NHL-vastine;
- blokit, OT ja NHL:n kahden päätepisteen/full-PBP-laskennan ristiriita.

Varjolaskenta muuttaa vain täsmällisten SHOT/MISS-parien
SOG-laskuria, ei syötettä, xG:tä, malleja tai hyväksymisehtoja.
Rakenteellinen ehdokas edellyttää täydellistä REG-yritysten
yksi-yhteen täsmäparitusta, luokkien yhteensopivuutta tai
SHOT/MISS-vaihtoa sekä virallisen full-SOG:n kolmen laskurin
yhtäpitävyyttä ja REG-varjolaskurin täsmäämistä.
Kriteeri on tutkimusvalinta, ei uusi tuotantohyväksyntä.
Lähdevirhe pysäyttää kyseisen diagnostiikan eikä myönnä hyväksyntää.

## Todellinen tulos

| Tarkistus | 34 hylättyä | 7 verrokkia |
|---|---:|---:|
| Analysoitua | 34 | 7 |
| MP REG -yrityksiä | 2816 | 568 |
| NHL REG -blokittomia yrityksiä | 2818 | 568 |
| Fyysisiä täsmäpareja REG | 2798 | 567 |
| Täydellinen REG-tapahtumakattavuus | 12 | 5 |
| Viralliset full-SOG-lähteet täsmäävät | 28 | 7 |
| Varjo-REG-SOG täsmää | 22 | 6 |
| Kaikki rakenteellisen ehdokkaan ehdot | 9 | 5 |

Hylättyjen 34 ottelun REG-rivien altistuma (julkaistu xG, ei
korjausdelta tai virheen yläraja):
- 27 tarkkaa luokkaristiriitaa: 1.83979
- 7 varmennettua edeltävän tapahtuman ristiriitaa: 0.56463
- 29 tyyppitietopoikkeamaa (22 MP tyhjä, 6 molemmat tyhjiä,
  1 ei-tyhjä tyyppiero): 4.99327
- 17 MP-riviä ilman täsmävastinetta tai hyväksyttävää lähiehdotusta: 0.83913
- 1 lähiehdotus (ei täsmäpari): 0.01053
- 80 yksilöllistä MP-riviä, 8.11563 xG; verrokeissa yksi
  0.0782 xG:n MP-rivi. NHL:stä puuttuville MP-vastineille
  ei lasketa kuvitteellista xG:tä. Esimerkiksi vain NHL-riviä
  sisältävä puute ei näy MP-altistuman summassa.
Ryhmien tyypit ovat tutkimusluokituksia, ei todiste siitä, että
jokaisen rivin xG on väärin. 34:stä 22 jää vajaaksi REG-tapahtumien
täsmäkattavuudessa ja 6:ssa virallinen full-SOG on ristiriitainen
(ryhmät voivat olla päällekkäisiä).

9 rakenteellista ehdokasta ovat täsmälleen v10:n yhdeksän kohdetta.
Aiemmin varmennetut verrokit eivät ole virheetön totuusjoukko:
kaksi ei täytä rakenteellisen ehdokkaan ehtoja.
Ei tuotantohyväksyntää, ei xG-korjausta, 0 OddsPapi-krediittiä.

## Toisto

Python 3 standardikirjasto, sisarhakemistot xg-v8/v9/v10.
```sh
sha256sum -c SHA256SUMS
python test_audit41.py
python audit41.py --archive MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --out /tmp/diagnostics41-new.json
cmp report.json /tmp/diagnostics41-new.json
```
Raportti sisältää kaikki 41 ottelua, lähdetositteet, poikkeamien
tapahtumatunnisteet, seuraajalinkit, julkaistut REG-xG:t ja erilliset
SOG-laskurit. Ei uusia lähdehakuja.
