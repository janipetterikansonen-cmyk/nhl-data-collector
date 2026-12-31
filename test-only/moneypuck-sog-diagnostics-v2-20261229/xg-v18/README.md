# MoneyPuck v18 — xG-vaikutuksen herkkyysanalyysi (TEST_ONLY)

## Todellinen tulos 31.12.2026

Ajon 52534458325 alkuperäiset 34 ristiriitaottelua ja 7 kontrollia. Varjo-63-keruuloki tarkistettiin nykyisestä Librarysta (v1), 0/63, ei uutta keruuerää. Tämä on retrospektiivinen offline-analyysi, ei prospektiivinen validointi. Uusia lähdehakuja, OddsPapi-krediittejä, hyväksyttyjä xG-korjauksia ja tuotantokirjoituksia: 0.

Kaikki 41 v14-diagnostiikkatulosta toistettiin täsmälleen 31.12. SHA-lukitusta lähdepaketista, SHA 5f68e9ef19789d129946284780619df32fb81e4bf09668c002f8416a9b943299. Alkuperäinen ajon arkisto sidottu SHA 6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1. Ajon alkuperäinen iltapäivän MP-raakaversio puuttuu edelleen, eli julkaistut xG-summat kuvaavat varmennettua 31.12. otosta eivätkä väitä alkuperäisen raakasumman toistoa. 29.12. ja 31.12. tutkitut kohderivit olivat aiemmassa v13-vertailussa identtiset.

## Uusi laskenta: ei uudelleenpisteytystä

Tarkastelemme vain 60 minuutin tapahtumia. Tarkka yksikäsitteinen fyysinen vastine (v9) sekä NHL:n pelitapahtumalistan blokkaamaton laukaus määrittävät täsmäjoukon. Läheiset ja muut hypoteesit eivät kelpaa vastineiksi. Joukkuekohtainen julkaistu xG P jaetaan täsmäjoukon summaan R sekä muiden MP-rivien summaan U, P=R+U. M = NHL:n blokkaamattomat REG-rivit ilman tarkkaa MP-vastinetta. F = v11:n epävarmoiksi merkitsemät täsmäjoukon rivit, S = niiden julkaistu xG-summa. Muut havaitut epävarmat MP-rivit ja kattavuuspuutteet yhdistetään ID-joukkojen unionina, ei tuplalaskentaa.

- Skenaario A (ehdollinen tapahtumajoukon muutos): pidetään kaikki tarkasti kohdistettujen NHL-blokkaamattomien tapahtumien julkaistut arvot ennallaan, jätetään U pois ja sallitaan jokaiselle M tapahtumalle vain teoreettinen arvo väliltä [0,1]. xG-muutoksen väli [-U, M-U].
- Skenaario B (ehdollinen lisäherkkyys): lisäksi F tarkasti kohdistettua mutta merkittyä riviä saa muuttua välillä [0,1], muut pisteet ennallaan. xG-muutoksen väli [-(U+S), M+F-(U+S)].
- Nämä ovat skenaariokohtaisia aritmeettisia äärirajoja, eivät ennusteita, tilastollisia luottamusvälejä tai todellisen korjatun xG:n virherajoja. Soveltaminen edellyttäisi, että PBP:n blokkaamattomien tapahtumien joukko olisi oikea ja muuttumattomiksi oletetut MP-rivit säilyisivät oikein pisteytettyinä. Erityisesti 6 NHL:n sisäisessä ristiriidassa PBP on vain yhden lähdenäkymän hypoteettinen tapahtumajoukko. Mahdollista laajempaa feature- tai mallivaikutusta ei rajoiteta näillä väleillä.
- Puuttuvalle laukaukselle ei valita, täytetä tai arvata xG-arvoa. Ei tuotantoyhteensopivia xG-kenttiä. corrected_xg=null, eligible_for_production=false.

## Yhteenveto

| Ryhmä | Ottelut | Julkaistu REG-xG | Epävarmojen ja kattavuusrivien unionin julkaistu xG | Osuus |
|---|---:|---:|---:|---:|
| Alkuperäinen 34 | 34 | 214.27898 | 8.11563 | 3.7874% |
| Tapahtumakattavuus | 19 | 121.96027 | 3.22231 | 2.6421% |
| NHL-lähderistiriita | 6 | 39.48983 | 3.13678 | 7.9433% |
| Rakenteellinen laukausluokan varjotulos | 9 | 52.82888 | 1.75654 | 3.3250% |
| Kontrollit | 7 | 38.818993 | 0.0782 | 0.2014% |

34 ottelua: 18 MP-riviä ilman tarkkaa blokkaamatonta NHL-vastinetta (0.84966 xG), 20 NHL:n blokkaamatonta riviä ilman tarkkaa MP-vastinetta (xG tuntematon), 62 tarkasti kohdistettua epävarmaa MP-riviä (7.26597 xG). Lukuihin sisältyy yksi aiempi near-hypoteesi kummallakin puolella, jota ei hyväksytä. 80 MP-rivin uniikki unioni = 8.11563 xG; EI mitattu xG-muutos.

Kaikissa 9 rakenteellisessa ottelussa A-väli [0,0] molemmille joukkueille, koska tapahtumakattavuus on täydellinen. B epävarma kaikissa yhdeksässä (23 merkittyä tarkkaa riviä, 1.75654 julkaistua xG:tä). Suurin altistunut julkaistu xG tässä ryhmässä 2026020542 STL–WPG (0.58569). Koko 34 joukossa suurimmat havaitut altistukset (ei todellinen virhe): 2026020530 STL–TBL, 0.94449; 2026020491 STL–COL, 0.88701; 2026020502 TBL–BOS, 0.70633. Kaikki kolme ovat NHL-lähderistiriitoja.

## Toisto ja tiedostot

report_TEST_ONLY.json sisältää kaikki 41 ottelua: joukkuekohtaiset rivit, puuttuvat/epäselvät ID:t, julkaistu xG, skenaariovälit sekä ottelun summa- ja kotijoukkue miinus vierasjoukkue -muutoksen skenaariovälit. team_sensitivity_TEST_ONLY.csv sisältää 82 joukkuehavaintoa (68 alkuperäistä ja 14 kontrollia). Excel-yhteensopiva CSV on vain tutkimusaineiston sivuraportti, ei syöte yhdistämisohjelmaan. 14 testiä ja tavuntarkka uusinta.

Python 3 standardikirjasto. Sisarhakemistot xg-v8–v14; aiemmat kolme varmennettua lähdepakettia:
```sh
python sensitivity.py --old /path/to/MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --artifact /path/to/run-artifact.zip --new /path/to/MoneyPuck_v13_uusi_lahdenaytto_41_TEST_ONLY_2026-12-31.zip --sidecar ../xg-v14/diagnostics_TEST_ONLY.json --out /tmp/impact_TEST_ONLY.json --csv /tmp/impact_TEST_ONLY.csv
cmp report_TEST_ONLY.json /tmp/impact_TEST_ONLY.json
cmp team_sensitivity_TEST_ONLY.csv /tmp/impact_TEST_ONLY.csv
python test_sensitivity.py
sha256sum -c SHA256SUMS
```

Ei muutoksia tuotantoon, hyväksymisehtoihin, malleihin, arkistoihin, varjokeruuseen tai automaatioon. Ei korjattuja xG-arvoja. Seuraava todellinen ratkaisu vaatii lähdekorjauksen tai riittävän varmennetun pisteytysmenetelmän, ei pelkkää oletusta.
