# MoneyPuck / NHL lähdeversioiden erotin v8 — TEST_ONLY

Ajon 52534458325 jälkidiagnostiikka. Ei tuotantokytkentää, hyväksyntää,
mallimuutosta, arkiston korvausta, ajastusta tai OddsPapi-kutsua.

## Käyttö

Python 3, vain standardikirjasto. Varmista ensin `sha256sum -c SHA256SUMS`
ja aja `python test_detector.py` tässä hakemistossa.

```sh
python compare_cli.py --before-mp before.zip --after-mp after.zip \
  --before-receipt before.json --after-receipt after.json \
  --before-nhl before_nhl --after-nhl after_nhl --out new-report.json
```

MoneyPuck-tosite: sha256, bytes, status, utc, url. NHL-hakemistossa
receipts.json (lista samoista kentistä sekä game ja kind) sekä
GAME-landing.json ja GAME-play-by-play.json. NHL-hakemistot valinnaisia;
puuttuvaa näyttöä ei tulkita muuttumattomaksi. Tulostiedoston pitää olla uusi.
Ohjelma ei nouda verkosta mitään eikä kirjoita syötteisiin.

Historiallinen uusinta (neljä SHA-lukittua syötettä):
```sh
python replay.py --old MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip \
  --new MoneyPuck_v5_uusi_lahdenaytto_TEST_ONLY_2026-12-30.zip \
  --backup run-artifact.zip --projection ../xg-v7/official-projection.json \
  --out replay-new.json
```
Tiedostopolut sovitettava paikalliseen aineistoon. Kaksi ensimmäistä ovat
aiemmin säilytettyjä lähdepaketteja, kolmas alkuperäisen ajon artefakti.
Historiallinen vanhempi MP-tosite ei sisällä eksplisiittistä HTTP-tilaa;
uusinta sovittaa sen 200:ksi aiemmin onnistuneesti tallennetun ZIP-tiedoston
perusteella, ei uutena HTTP-havaintona. Yleinen CLI vaatii eksplisiittisen
tilakentän. Kummankin version ZIP ja historiallinen projektio tarkistetaan
SHA-256:lla.

## Tulokset ja rajat

- report.json: 393 historiallista vierekkäisen otteluversion vertailua,
  9 virallista SOG-siirtymää 8 ottelussa, 6 aiemmin varmennetun MP-rivin
  siirtymää hylkäykseen. Alkuperäisen ajon tarkka MP-raaka-aineisto puuttuu.
- Kaksi nykyistä MP-lähdeversiota: 52 070 ja 52 585 riviä.
  51 564 ennallaan, 506 vain shotID-vaihdosta, 515 uutta riviä.
  Yhteisissä tapahtumissa ei xG-muutoksia. Kaikki 34 kohdeottelua ja
  7 kontrollia ennallaan näissä kahdessa versiossa.
- cli-results.json: yleisen CLI:n oikea uusinta, 630 ottelua, mutta
  viralliset molempien ajankohtien lähdeparit vain 9 ottelulle; 621 merkitty
  puutteellisiksi. Molempien NHL-päätepisteiden SOG ja semanttinen sisältö
  pysyivät näissä 9 ottelussa ennallaan. Tämä ei osoita alkuperäisen ajon
  ristiriitojen ratkenneen.
- 27 yksikkö- ja integraatiotestiä. Synteettinen muuttunut xG havaitaan
  myös silloin kun ottelusumma ei muutu. Jatkoaika erotetaan 60 minuutista.

Luokittelu on diagnostinen, ei itsenäinen lähdehyväksyntä eikä puuttuvan
xG:n rekonstruointi. Yhtään korjattua xG:tä ei hyväksytä. SHA osoittaa
tiedoston yhtäpitävyyden tositteen kanssa, ei itsessään lähteen aitoutta.
