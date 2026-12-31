# MoneyPuck v19 – laukaisua edeltävän kontekstin riippumaton tarkastus (TEST_ONLY)

## Rajaus

Ajon 52534458325 alkuperäiset 34 ristiriitaottelua, 7 kontrollia ja erityisesti aiemmat 9 rakenteellista ehdokasta. Varjo-63-keruuloki tarkistettiin nykyisestä Librarysta: v1, 0/63, ei uutta keruuerää. Retrospektiivinen offline-testi, ei uutta riippumatonta prospektiivista näyttöä. Kaikki 41 v14-havaintoa tuotettiin uudelleen täsmälleen 31.12. SHA-lukitusta lähdepaketista; alkuperäisen iltapäivän ajon raakaversio puuttuu edelleen. Ei uusien lähteiden noutoa tai OddsPapi-krediittejä.

## Menetelmä

Tarkista jokaiselle täsmälleen yksikäsitteisesti kohdistetulle REG-laukaukselle MoneyPuckin laukaisua edeltävän tapahtuman kentät (lastEventCategory, lastEventTeam, lastEventxCord, lastEventyCord, timeSinceLastEvent) NHL:n koko tapahtumajärjestyksestä, ei vain edellisen riitaisen laukauksen jälkeläisille kuten v11:ssa. Etsi edeltäjä samalla erällä, kellolla, tapahtuman omistavalla joukkueella ja fyysisillä koordinaateilla. Luokkaa ei käytetä identiteetin valintaan. Vaadi yksikäsitteinen ehdokas välittömästi ennen nykyistä virallista tapahtumaa ennen luokkavertailua. Epäyksikäsitteiset, ei-välittömät, puuttuvat ja tunnistamattomat kontekstit eivät ole varmennettuja vastineita. Epäselvissä tapauksissa raportoidaan välittömän virallisen edeltäjän fyysisten kenttien puuttuminen tai ero; ei vaihdeta identiteettiä, koordinaatteja tai luokkaa.

Verrataan myös nykyisen laukauksen luokkaa ja shotType-kenttää. Laukauksen SHOT/MISS on toteutunut luokka; tästä ei voida päätellä MoneyPuckin xG-mallin todellista syötevektoria tai varmistaa pisteen muuttumattomuutta. Edeltäjän konteksti ja laukaisutyyppi ovat mahdollisia mallipiirteitä, eivät varmennettu tuotantomallin ominaisuusluettelo. Ei mallin rekonstruointia, pisteytystä eikä korjausta.

## Yhdeksän rakenteellista tapausta

| Havainto | REG-rivejä | Julkaistu xG |
|---|---:|---:|
| Tarkat blokkaamattomat vastineet | 742/742 | 52.82888 |
| Vaaditut edeltäjäkentät täsmäävät ja luokka sama | 732 | – |
| Tarkka välitön edeltäjä, luokka poikkeaa | 2 | 0.09843 |
| Laukaisutyyppi MP:ssä tyhjä, NHL:ssä tiedossa | 8 | 1.06787 |
| SHOT/MISS, edeltäjän identiteetti ja luokka sekä laukaisutyyppi täsmäävät | 13 | 0.59024 |
| Aiempi uniikki 23-rivin altistus | 23 | 1.75654 |
| Uusi edeltäjän identiteetin varmennusaukko (erilliset rivit) | 8 | 0.45523 |

Täsmälliset edeltäjän luokkaristiriidat toistuivat samoina kuin v11: 2026020445 MTL, MP-rivi 26 (0.07167), SHOT -> MISS; 2026020447 UTA, MP-rivi 294 (0.02676), MISS -> SHOT. 13 nykyisen laukauksen luokkaeroa ovat muissa tarkastetuissa kentissä yhdenmukaisia. Ei näyttöä uusista tarkasti varmennetuista edeltäjäluokkavirheistä.

8 uutta edeltäjän identiteetin varmennusaukkoa: viisi viivästetyn rangaistuksen edeltäjää ilman NHL:n koordinaatteja (0.29444 julkaistua xG:tä) ja kolme välittömän edeltäjän fyysisten kenttien eroa (0.16079): 2026020451 MP 137 HIT x/y; 2026020459 MP 335 FAC joukkue; 2026020542 MP 218 HIT x/y. Ne ovat näyttöaukkoja tai ehdokkaita jatkotutkimukselle, eivät vahvistettuja muutoksia tai mittareita mallin virheestä. Laajennettu, aiempaa tiukempi näyttöaukkojen ja ristiriitojen unioni: 31 erillistä MP-riviä, 2.21177 julkaistua xG:tä (4.1867% 52.82888:sta); ei mitattu xG-virhe eikä v18:n vertailukelpoinen uusi korjausväli.

## Koko otos ja verrokit

34 ottelua: 2798 tarkkaa REG-vastinetta, 18 muuta MP-riviä. 2763 varmennetun välittömän edeltäjän luokkaa yhteneviä; 7 eroa (0.56463) identtiset aiemman v11:n kanssa; 27 ilman fyysistä vastinetta, yksi ei-välitön hypoteesi. Ennestään merkittyihin 80 riviin nähden 27 erillistä uutta epävarmaa kontekstiriviä (2.9433 julkaistua xG:tä); tiukempi unioni yhteensä 107 riviä ja 11.05893 julkaistua xG:tä. 7 kontrollia: 567 tarkkaa REG-vastinetta, nolla vahvistettua edeltäjäluokkaeroa, mutta 7 epävarmaa edeltäjäkontekstia (0.44973). Näyttöaukko ei siis itsessään erottele alkuperäisiä hylättyjä ja verrokkeja; uutta hyväksymisehtoa ei muodosteta.

## Päätös

Ei automaattista laukausluokka-, edeltäjä- tai shotType-kentän muutosta. Yhdeksän ottelun xG-korjaus edelleen 0/9. Oikea pisteytys edellyttää lähteen uudelleenjulkaisua tai dokumentoitua, täsmällistä ja riippumattomasti varmennettua pisteytysmenetelmää. Tämä testi ei vahvista kaikkia mallin piirteitä (esim. jäähyt, maalivahti, rebound-piirteet, areenakorjaukset tai malliparametrit). Malliin, tuotantoon, hyväksymisehtoihin, arkistoihin, ajastukseen tai hyväksyttyyn varjokeruuseen ei tehty muutoksia.

## Toisto

15 testiä; tavuntarkka uusinta. report_TEST_ONLY.json sisältää 41 ottelun yhteenvedot sekä kaikki merkityt ja tunnistamattoman edeltäjän rivit, ei koko raakadataa eikä tuotantokenttiä. Sisarhakemistot xg-v8–v14 ja SHA-lukitut aiemmat lähdepaketit:
```sh
python context_audit.py --old /path/to/MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --artifact /path/to/run-artifact.zip --new /path/to/MoneyPuck_v13_uusi_lahdenaytto_41_TEST_ONLY_2026-12-31.zip --sidecar ../xg-v14/diagnostics_TEST_ONLY.json --out /tmp/context_TEST_ONLY.json
cmp report_TEST_ONLY.json /tmp/context_TEST_ONLY.json
python test_context_audit.py
sha256sum -c SHA256SUMS
```
