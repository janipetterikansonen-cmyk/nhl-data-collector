# TEST_ONLY – yhdeksäntoista NHL-jäännöstapahtuman kohdistusauditointi

Ajon 52534458325 alkuperäisten 34 hylätyn ottelun v11-jäännökset.
Sama SHA-lukittu aamun 29.12.2026 aineisto, ei alkuperäistä
iltapäivän MP-raakaversiota eikä uusia lähdehakuja. V11:n
lähdetarkistukset ja v9:n fyysiset täsmäparit lasketaan uudestaan.
Seitsemän verrokkia sisältyy erikseen otteluraporttiin.

## Menetelmä

Jokainen täsmäpariton NHL:n REG-blokiton yritys tarkistetaan
kaikkia saman ottelun MP-rivejä vastaan, myös jo täsmäkohdistettuja.
Hypoteesiluokat (tutkimusparametreja, ei hyväksymisehtoja):
- sama erä, joukkue, sekunti ja koordinaatit: vain ampuja eri
- sama erä, joukkue, ampuja ja koordinaatit: kellonaika eri
  enintään 10 sekuntia
- sama erä, joukkue, sekunti ja ampuja: koordinaatit eri
- muuten saman joukkueen ja erän enintään 5 sekunnin lähirivi:
  heikko monitietokenttähypoteesi.
Ei yhdistetä erien, joukkueiden tai otteluiden yli. Laukausluokka
ja xG eivät osallistu hypoteesin valintaan. Jos täsmäparituksessa
käytetty rivi esiintyy hypoteesina, sitä ei irroteta täsmäparista.

Vahvempi yksikenttähypoteesi vaatii lisäksi käyttämättömän rivin,
yhden vahvan ehdokkaan molempiin suuntiin (myös jo käytetyt
NHL-tapahtumat ja blokit huomioiden) ja kahden ympäröivän
täsmäankkurin sisällä yksin jäävän MP- ja NHL-jäännöstapahtuman.
Tämäkään ei todista lähdekorjauksen oikeellisuutta; vaihtoehtoisten
hypoteesien haku rajautuu edellä oleviin sääntöihin. Esimerkiksi
suurempaa kellonaikamuutosta tai usean kentän muutosta ei voi
poissulkea. MP-id:n ja NHL:n sortOrderin järjestystä käytetään
vain paikallisena lisänäyttönä.

## Tulokset

19 erillistä REG-NHL-jäännöstapahtumaa:
- 1 yksikenttähypoteesi vahvalla kontekstinäytöllä
- 4 ratkaisematonta ehdokasjoukkoa, joissa vapaa MP-rivi
- 3 tapausta, joissa paikallinen ehdokas on jo täsmäkohdistettu
- 11 ei ehdokasta valituilla säännöillä

0437 NHL 159 / MP 27: sama erä, sekunti, joukkue, sijainti
ja luokka, eri ampuja (8486103 vs 8475200). Yksikäsitteiset
ympäröivät ankkurit MP 22/NHL 152 ja MP 30/NHL 169.
Julkaistu MP-xG 0.00145, ei korjausdelta. Ottelussa jää myös
muita puuttuvia tapahtumia. 0517 NHL 1002 / MP 284:
seitsemän sekunnin muutos; kilpaileva NHL 962 (jo täsmäkohdistettu),
eikä MP 284 sijaitse oikeassa ankkurivälissä. Ei kohdisteta.
0533 NHL 156 ja 822: sama MP 252 ehdolla; ei jaeta tai
monisteta xG:tä. 0449 NHL 341 / MP 89: samanaikainen mutta
sekä ampuja että sijainti eri, heikko ehdotus.
5 erillistä MP -> NHL-blokki-hypoteesia raportoitu, ei poisteta
MP-rivejä. 1 aiempi lähipari 0554 raportoidaan erikseen eikä
lasketa uudelleen 19 jäännökseen.

Lisätesti: jos samaan luokkaan kuuluva vahva yksikenttähypoteesi
olisi todellinen, voisiko peli kokonaisuutena täyttää v11:n
rakenteelliset ehdot? Ei yhtään uutta peliä. Aiemmat 9 eivät
muutu. Hypoteeseja ei hyväksytä, mallia ei lasketa uudelleen,
0 xG-korjausta, 0 OddsPapi-krediittiä. Ei tuotantoon, arkistoihin,
malleihin, hyväksymisehtoihin tai ajastuksiin muutoksia.

## Toisto

Python 3 standardikirjasto, sisarhakemistot xg-v8–v11.
```sh
sha256sum -c SHA256SUMS
python test_residual.py
python residual.py --archive MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --out /tmp/residual-new.json
cmp report.json /tmp/residual-new.json
```
