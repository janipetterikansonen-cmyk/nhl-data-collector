# TEST_ONLY – 31.12.2026 riippumaton lähdeuusinta, 34+7 ottelua

Ajo 52534458325. Oikea uusi julkinen primäärinouto tehtiin
31.12. noin klo 08.58 Suomen aikaa. Ei OddsPapi-kutsuja.
MoneyPuckin kausitiedosto ja 41 NHL-ottelun landing + play-by-play
(82/82 onnistunutta noutoa) talletettiin muuttamatta aiempia arkistoja.
Lähdetiedostojen SHA, koko, HTTP-status, Date, ETag ja mahdollinen
Last-Modified/Age tallennettiin. HTTP Date ei todista datan
muutoksen tapahtumahetkeä; välimuistista toimitettu aineisto
on sallittu lähdeversio, ei väite välimuistin ohittamisesta.

## Uusi lähdepaketti

MoneyPuck_v13_uusi_lahdenaytto_41_TEST_ONLY_2026-12-31.zip
Library ID libfile_9057a607c388819195e4bde3ca8d73e0
9186150 bytes, SHA-256:
5f68e9ef19789d129946284780619df32fb81e4bf09668c002f8416a9b943299

Uusi MP ZIP SHA:
820d8cadee8f1d5b942761ef70f480d152efde78bd9adab85a9b6e3f4815c814
Last-Modified 31.12.2026 03:29:21 UTC.
Vanha lähdepaketti 29.12.2026 aamulta on v11:n SHA-lukittu syöte,
ei alkuperäisen iltapäivän ajon raaka. Vanhasta MP-tositteesta
puuttuva HTTP-status on sovitettu 200:ksi v11:ssa, ei uusi
HTTP-havainto.

## Tulos

Koko kauden MP: 52 070 -> 53 346 riviä.
51 564 entistä riviä identtisiä, 506 vain shotID-muutosta,
1 276 uutta kausiriviä, 0 havaittua yhteisen fyysisen
tapahtuman xG-muutosta. Vertailu v8:n menetelmällä.

| Tarkistus | Alkuperäiset 34 | 7 verrokkia |
|---|---:|---:|
| Tutkittu uudella raaka-aineistolla | 34 | 7 |
| MP-rivit kaikkien 124 kentän osalta identtisiä | 34 | 7 |
| Virallinen SOG-revisio | 0 | 0 |
| NHL:n laukaustapahtumaidentiteetti/luokka/tyyppi muuttunut | 0 | 0 |
| V11-diagnostiikka muuttunut | 0 | 0 |
| Rakenteelliset ehdokkaat (ennen -> jälkeen) | 9 -> 9 | 5 -> 5 |
| REG-NHL-jäännöstapahtumat (ennen -> jälkeen) | 19 -> 19 | 1 -> 1 |

Molempien NHL-päätepisteiden semanttiset JSON-sisällöt pysyivät
kaikissa 41 ottelussa samoina. Aiemman v12:n vahva ampujahypoteesi
ei muuttunut varmennetuksi korjaukseksi. Uusi lähdeversio on
koko kauden tasolla muuttunut mutta kohdeotteluissa ei.
Tulos ei todista, ettei uutta korjausta joskus tulisi, eikä
poista alkuperäisen lähdeversion puuttumista. 0/34 varmennettua
xG-korjausta. Ei lähdehyväksynnän muuttamista, ei tuotantoajoa,
ei arkistojen, mallien tai ajastusten muokkausta.

## Toisto

Python 3 standardikirjasto, sisarhakemistot xg-v8–v12.
Pura yllä oleva uusi SHA-lukittu ZIP uuteen hakemistoon;
tarkista sen SHA256SUMS ennen uusintaa.
```sh
sha256sum -c SHA256SUMS
python test_compare.py
python compare.py --old MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --fresh /path/to/new-extracted --out /tmp/compare-new.json
cmp report.json /tmp/compare-new.json
```
collect.py on erillinen käsin ajettava julkisten lähteiden
lukuhaku, ei tuotantoketju eikä ajastus. Uusinta vertaa
jo talletettuja lähteitä, eikä tarvitse verkkoa.
