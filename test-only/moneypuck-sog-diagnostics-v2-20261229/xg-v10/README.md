# TEST_ONLY – yhdeksän ottelun xG-lähtömuuttujien auditointi v10

Ajo 52534458325. Vertailu vain aiemmin SHA-lukituista MoneyPuck- ja
NHL-lähdeversioista 29.12. ja 30.12.2026. Ei tuotantoon kytkentää,
malleihin, hyväksymisehtoihin, arkistoihin tai ajastuksiin muutoksia.
Ei OddsPapi-kutsua.

## Dokumentoitu mallirajaus

MoneyPuckin julkinen mallikuvaus (luettu 30.12.2026):
https://moneypuck.com/about.htm – 2026–27 kaudelle uudistettu
gradient boosting -malli. Kuvauksessa mainitaan mm. laukauksen
sijainti ja tyyppi, edeltävä tapahtuma (luokka, sijainti, aikaväli),
pelaajien jäälläoloaika, vahvuudet, kätisyys/sijainti ja tyhjä maali.
https://moneypuck.com/data.htm – laukausaineisto sisältää ohi menneet,
torjutut ja maaliksi menneet blokkaamattomat yritykset, 124 kenttää
sekä erillisiä mallien todennäköisyyksiä.

Julkinen kuvaus ei anna käytettävissä olevaa täsmällistä malliversiota,
kategoriakoodausta tai mallipainoja. Tästä ei voi päätellä, että
nykyinen SHOT/MISS-lopputulos varmasti on tai ei ole mallin syöte.
shotWasOnGoal on aineiston toteutunut luokka; xShotWasOnGoal on
erillinen julkaistu todennäköisyys, jota ei korjata toteutuneella
luokalla. Uusia xG-arvoja ei johdeta kummastakaan.

## Toteutus ja havainto

- v9:n fyysinen yksikäsitteinen kohdistus lasketaan kummallekin
  aineistoversiolle erikseen. Kaikki 759 MP-riviä yhdeksässä
  ottelussa (742 REG, 17 OT) sekä kaikki 124 kenttää ovat täysin
  samoja molemmissa. Historiallisen alkuperäisen ajon MP-raaka ei ole
  käytettävissä. Vanhasta onnistuneesta ZIP-tositteesta puuttuva HTTP
  status on v9:n prepare-ohjelmassa sovitettu 200:ksi, ei uusi HTTP-havainto.
- 13 luokkaristiriitaa: 10 MISS -> SHOT, 3 SHOT -> MISS.
  NHL:n tapahtumaluokkaan perustuva eristetty varjolaskenta
  (ei tiedostojen muuttamista) tuottaa oikeat REG-SOG-luvut 9/9.
  Kahden OT-laukauksen puuttuminen jää avoimeksi, eikä niitä
  lasketa 60 minuutin xG:hen.
- 2 vahvaa edeltävän tapahtuman luokkaristiriitaa todetaan
  riippumattomasti NHL:n suorasta tapahtumajärjestyksestä sekä
  MP:n peräkkäisestä ID:stä, samasta erästä, edeltävästä luokasta,
  joukkueesta, koordinaateista ja sekuntierosta: 0445 25 -> 26
  (SHOT -> MISS, 0.07167 xG), 0447 293 -> 294
  (MISS -> SHOT, 0.02676 xG). Muissa 11 tapauksessa virallinen
  välitapahtuma estää suoran linkin todistamisen; ei väitetä kaikki
  välilliset vaikutukset poissuljetuiksi.
- Laukaustyyppi täsmää 751/759, kahdeksalla REG-rivillä MP-tyyppi
  tyhjä ja NHL-tyyppi poke (4), bat (3), between-legs (1).
  Ei arvata, onko tyhjä mallin tarkoituksellinen kategorisointi vai
  syötepuute; ei täytetä arvoja. Kauden koko MP-aineistossa tyhjiä
  arvoja on 597/52070 ja 603/52585, ei pelkästään tässä kohortissa.

## xG-ryhmät (julkaistujen arvojen altistuma, ei korjausdelta)

| Ryhmä | Rivejä | Julkaistu xG |
|---|---:|---:|
| Toteutuneen luokan ristiriita | 13 | 0.59024 |
| Edeltävän tapahtuman varmennettu syöteristiriita | 2 | 0.09843 |
| Laukaustyypin tietokenttäero | 8 | 1.06787 |
| Yhdiste ilman päällekkäisyyksiä | 23 | 1.75654 |

Rakenteellinen SOG-korjaus on laskettavissa mallia käyttämättä.
Kun julkaistut xG-pisteet jäädytetään, pelkkä luokan vaihto ei
muuta niiden summia (aritmeettinen delta 0). Tämä ei kuitenkaan
todista uudelleen lasketun xG:n deltaa nollaksi. Etenkin kaksi
varmennettua edeltävän tapahtuman tyyppiä koskevaa eroa osuvat
julkisesti dokumentoituun mallikomponenttiin. Korjattuja xG-arvoja
0/9; kaikki HOLD. Altistuma ei ole virheen yläraja.

Toleranssit ja tyypin 7-luokkainen vastaavuustaulukko ovat
tutkimusvalintoja, eivät hyväksymisehtoja tai mallin koodaus.
Tuntemattomia tai tyhjiä tyyppejä ei muunneta.

## Toisto

Käytä v9 prepare -ohjelmaa ja samoja kahta arkistopakettia
uudessa paikallisessa scratch-hakemistossa. Seuraavat komennot
tässä hakemistossa (sisarhakemistot xg-v9 ja xg-v8):
```sh
sha256sum -c SHA256SUMS
python test_feature_audit.py
python feature_audit.py --inputs /path/to/scratch --out /tmp/v10-new.json
cmp report.json /tmp/v10-new.json
```
Report.json sisältää ottelukohtaiset luvut, molempien versioiden
lähdetositteet, ryhmät, tarkat tapahtumatunnisteet ja näyttöä
edeltävän tapahtuman linkeistä. Ei uusia lähdehakuja aineistolle.
