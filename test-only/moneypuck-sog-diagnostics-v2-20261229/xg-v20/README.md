# MoneyPuck v20 — laukaisutyyppien koodaus ja yhdeksän ottelun xG-korjauskelpoisuus (TEST_ONLY)

## Uusi lähde- ja mallikuvaustarkistus

MoneyPuckin oma [mallikuvaus](https://www.moneypuck.com/about.htm) (luettu 31.12.2026) kertoo kauden 2026–27 uudelleen rakennetusta gradient boosting -mallista, jonka piirteisiin kuuluvat mm. laukaisutyyppi, edeltävä tapahtuma, sijainti, pelaajien jääaika, vahvuudet ja tyhjä maali. [Datakuvaus](https://moneypuck.com/data.htm) tarjoaa 124-kenttäiset laukausrivit ja valmiit mallipisteet, ei näillä sivuilla täsmällistä koulutettua mallia, syöteparametrien täydellistä määritelmää ja puuttuvien luokkien käsittelyä. Linkitettyä data dictionary -CSV:tä ei saatu web-haun kautta avattua. Hakutulos [riippumattomasta replikaatiosta](https://github.com/mcmacdonald/expected-goals-models) ei ole näyttö tämän uuden kauden alkuperäisestä koulutetusta mallista. Tämä ei todista, ettei mallia voisi olla saatavilla muualla.

Ei uusia laukauslähteiden hakuja: ainoastaan julkisen dokumentaation tarkistus ja SHA-lukittu historiallinen v13-aineisto. Ei uusien mallien koulutusta, toisten mallien käyttämistä tai tuotantomallien muokkaamista. Varjo-63 viimeksi varmennettu 0/63.

## Koodauslöydös

41 ottelun 3365 yksikäsitteisesti tarkasti kohdistettua, blokkaamatonta REG-tapahtumaa (2798 alkuperäisissä 34:ssa, 567 kontrolleissa) verrattiin kenttäkohtaisesti. Kaikki 41 v14-havaintoa sekä yhdeksän ottelun v19-merkityt rivit toistettiin täsmälleen.

| NHL:n laukaisutyyppi | REG 41 | MP:ssä tyhjä | Yhdeksässä |
|---|---:|---:|---:|
| bat | 10 | 10 | 3 |
| poke | 8 | 8 | 4 |
| between-legs | 3 | 3 | 1 |
| Yhteensä | 21 | 21 | 8 |

Kaikki 8 yhdeksän ottelun puuttuvaksi tunnistettua tyyppiä ovat juuri näitä kolmea erikoistyyppiä. Niiden julkaistu xG yhteensä 1.06787. Koko 41 otoksessa lisäksi yksi NHL deflected -> MP tyhjä, kuusi lähteissä tyhjää molemmin puolin sekä yksi deflected -> TIP-ero. Tavalliset MP-luokat aineistossa WRIST, SNAP, SLAP, TIP, BACK, DEFL, WRAP. Kolmelle erikoistyypille ei ole omaa havaittua MP-koodia.

Kausisnapshot 31.12.2026: 53 346 MP-laukausriviä, 609 tyhjää shotType-kenttää (605 REG, neljä OT) 356 ottelussa. Kaikilla 609 rivillä on numeerisesti kelvollinen julkaistu xGoal [0,1] (yhteensä 69.315476). Tämä on vahva näyttö toistuvasta **julkaistun aineiston koodauskuviosta**. Se ei todista, että tyhjät tyypit ovat kaikki erikoistyyppejä, että tyhjä arvo on virhe tai että koulutettu malli ei olisi saanut tyyppejä sisäisesti. Ei automaattista muunnosta esim. poke -> WRIST tai bat -> TIP.

## Kaksi edeltäjäluokan korjausehdokasta

- 2026020445, MTL, MP-rivi 26: lastEventCategory SHOT -> NHL MISS, alkuperäinen julkaistu xG 0.07167.
- 2026020447, UTA, MP-rivi 294: lastEventCategory MISS -> NHL SHOT, alkuperäinen julkaistu xG 0.02676.

Testasin vain vertailurivien saatavuuden: muiden 598 ottelun 49 204 REG-riviä samasta kausisnapshotista, kaikki alkuperäiset 34 ja 7 kontrollia pois. Täsmällinen merkkijonotason vertailu 74 havaitussa mahdollisessa piirreperheen kentässä (ei väite todellisesta mallivektorista). Lisäksi karkea tiheystarkistus: 10 jalan etäisyys-, 15 asteen kulma-, 3 sekunnin edeltäjäaika-, 20 jalan edeltäjäetäisyysluokat, vahvuus, tyhjä maali, offwing, laukaisutyyppi, edeltäjäluokka, suhteellinen joukkue ja rebound. Luokat ja kenttävalinta ovat tässä tutkimuksessa tehtyjä valintoja, eivät mallin virallisia rajoja. Nykyisen laukauksen tulosta, xG:tä, ampujan tai maalivahdin identiteettiä ei käytetä valinnassa.

| Ehdokas | Täsmällinen alkuperäinen | Täsmällinen vaihtoehtoinen | Karkea alkuperäinen | Karkea vaihtoehtoinen |
|---|---:|---:|---:|---:|
| 0445:26 | 0 | 0 | 0 | 0 |
| 0447:294 | 0 | 0 | 2 | 0 |

Vaihtoehto on vain kontekstiluokan kenttäehdotus muiden kenttien pysyessä muuttumattomana vertailuhypoteesissa; laukauksen rebound-piirteet tai muut riippuvuudet voivat myös muuttua. Vertailurivit eivät ole riippumatonta ajallista validointia. Nolla tarkkaa tai karkeaa vaihtoehtoista vastinetta tässä rajatulla avaimella ei todista, ettei muunlaisia vertailuja olisi mahdollisia. Ei valittu korvaavaa xG-arvoa, ei estimoitu pisteitä, ei sovitettu mallia.

## Korjauspolku (ei aktivointia)

31 merkittyä riviä yhdeksästä: 13 nykyisen laukauksen luokkaeroa muissa tarkastetuissa kentissä yhdenmukaisia, 2 edeltäjäluokan kenttäehdokasta, 8 MP:ssa tyhjää erikoistyyppiä ja 8 edeltäjän identiteetin varmennusaukkoa. Tarkat ID:t ja julkaistut xG:t report_TEST_ONLY.json. 
1. Tarvitaan palveluntarjoajalta vahvistus kolmen erikoistyypin käsittelyyn julkaisun ja mallin välillä, ei oletettua muunnosta.
2. Tarvitaan kahden edeltäjätapahtuman oikea konteksti sekä kaikki siitä riippuvat mallipiirteet. Pisteiden uudelleenlasku vain aidolla versionmukaisella scorerilla tai palveluntarjoajan uudelleenjulkaisulla.
3. Vaadi samojen 742 REG-tapahtuman, otteluidentiteetin ja lähdeversioiden uusi riippumaton varmennus. Erillinen varjotesti ja käyttäjän hyväksyntä ennen tuotantoon kytkemistä. Hyväksymisehtoja ei muuteta.

Varmennettujen xG-korjausten määrä 0/9; kaikki reported corrected_xg=null, eligible_for_production=false. Ei muutoksia varsinaiseen tuotantoon, malleihin, arkistoihin, ajastuksiin, hyväksymisehtoihin tai varjokeruuseen, ei OddsPapi-krediittejä.

## Toisto

14 testiä; tavuntarkka uusinta SHA-varmennetulla aineistolla. Sisarhakemistot xg-v8–v19. 
```sh
python type_encoding.py --old /path/to/MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --artifact /path/to/run-artifact.zip --new /path/to/MoneyPuck_v13_uusi_lahdenaytto_41_TEST_ONLY_2026-12-31.zip --sidecar ../xg-v14/diagnostics_TEST_ONLY.json --v19 ../xg-v19/report_TEST_ONLY.json --out /tmp/encoding_TEST_ONLY.json
cmp report_TEST_ONLY.json /tmp/encoding_TEST_ONLY.json
python test_type_encoding.py
sha256sum -c SHA256SUMS
```
