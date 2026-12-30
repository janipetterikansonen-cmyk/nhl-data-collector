# v9: turvallinen laukaustapahtumien uudelleenkohdistin (TEST_ONLY)

Ajon 52534458325 yhdeksän ottelun jatkotutkimus ja koko kauden kahden
tallennetun MoneyPuck-version regressio. Ei muuttuneita hyväksymisehtoja,
mallia, tuotantoketjua, arkistoa, ajastusta tai OddsPapi-kutsua.

## Menetelmä

Ottelun sisäinen fyysinen tunniste: erä, kulunut sekunti, ampujan joukkue,
pelaajatunniste ja alkuperäiset x/y-koordinaatit. Tapahtuma-ID, shotID, xG
ja laukausluokka eivät vaikuta kohdistusvalintaan. Molemmilla puolilla
yksikäsitteinen täsmällinen osuma raportoidaan; useat identtiset vaihtoehdot
jätetään avoimiksi. Lähiehdotus (enintään 2 sekuntia ja 3
koordinaattiyksikköä kummallakin akselilla) on vain tutkimushypoteesi:
molempiin suuntiin yksi mahdollinen vastine, myös täsmällisiä ankkureita
vastaan. Rajat ovat tässä itse valittuja konservatiivisia testiparametreja,
eivät hyväksymisrajoja tai empiirisesti validoitua toleranssia.
Pelaajatunniste 0, poikkeava koordinaatti, puuttuvat/ristiriitaiset viralliset
tunnisteet, kaksinkertaiset tapahtumat ja muut epäselvät tilanteet eivät
johda hyväksyntään. Virallisten tapahtumien ampujajoukkue tulee rosterista.
Näiden yhdeksän ottelun NHL-syötteissä myös blokin eventOwnerTeamId on
ampujajoukkue; blokkaajan rosteri ja reason varmennetaan erikseen.
Muu omistajakonventio pysäyttää kyseisen analyysin.
Jatkoaika erotetaan varsinaisesta peliajasta; shootout ohitetaan.
XG:tä ei arvata, siirretä toiselle tapahtumalle eikä lasketa uudelleen.

## Toistaminen

Python 3, standardikirjasto, sisarhakemisto xg-v8 (tai paikallisesti v8).
Aja tässä hakemistossa:
```sh
sha256sum -c SHA256SUMS
python test_realign.py
python prepare.py --old MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip \
  --new MoneyPuck_v5_uusi_lahdenaytto_TEST_ONLY_2026-12-30.zip --out scratch-new
python replay.py --inputs scratch-new --out full-new.json
python compact.py full-new.json compact-new.json
cmp report.json compact-new.json
```
Syötteet ovat aiempia SHA-lukittuja paikallisia lähdepaketteja, eivät uusi
verkkohaku. Historiallisen ennen-MP-tositteen HTTP-tila sovitetaan 200:ksi
onnistuneesti tallennetun ZIP:n perusteella kuten v8:ssa; alkuperäisessä
tositteessa ei ole eksplisiittistä status-kenttää. Uudet vertailut tarvitsevat
aidon tositteen. Tulostiedostojen ja scratch-hakemiston tulee olla uusia.
Raportti sisältää kaikki kohdistus-ID-parit yhdeksälle ottelulle,
poikkeamat, molempien ajankohtien lähdetositteet ja koko raportin SHA:n;
normaalien blokkien täydet rivit voi toistaa full-raporttiin.

## Havaittu tulos

- 630 ottelua MP-versioissa: 52 065 yksikäsitteistä fyysistä paria,
  ei yhtään muuttunutta xG:tä niissä. Vanhoista riveistä viisi jää avoimeksi
  (neljä samankaltaista fyysistä tunnistetta ja yksi ampuja 0); uudemmalla
  puolella 520, joista 515 on kuuden uuden ottelun rivejä.
- 9 ottelun molemmissa lähdepareissa 742 REG + 17 OT MP-riviä
  yhdistyy yksikäsitteisesti NHL-tapahtumaan. 13 REG-luokkaristiriitaa:
  10 MISS -> SHOT, 3 SHOT -> MISS. Näiden rivien aiemmin julkaistu
  yhteenlaskettu MP-xG 0.59024 on altistuma, EI korjausdelta.
- Virallisen PBP:n 253 blokkia ilman MP-riviä ovat odotettuja; kahdella
  ylimääräisellä OT-laukauksella ei ole omaa MP-vastinetta (toisella
  kilpaileva ehdokas, toisella ei fyysistä ehdokasta).
  Virallisen PBP:n laukauslaskut täsmäävät molempiin virallisiin
  päätepisteisiin kaikissa yhdeksässä ottelussa.
- Ei yhtään todellisessa aineistossa hyväksyttävää lähikohdistusehdotusta.
  Toleranssirajat, tunnistevaihdot ja epäselvät lähikohdistukset testattu
  synteettisesti, ei väitetä aidon muuttuneen tapahtuman ratkenneen.
- Alkuperäisen ajon MP-lähdeversiota ja mallin tarkkaa rekonstruktiota ei ole.
  0/9 korjattua xG:tä, ei automaattista hyväksyntää.

Kaikki tulokset ovat diagnostisia. Ei tuotantoon yhdistämistä.
