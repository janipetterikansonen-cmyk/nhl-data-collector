# TEST_ONLY – erillinen korjausehdotus lähderistiriitojen käsittelyyn

Ajo 52534458325. Ehdotus on erillinen jälkidiagnostiikka (sidecar),
ei tuotannon korjaus tai hyväksymisehtojen muutos. Varsinaisen
tuotantotyönkulun nykyinen tarkistus säilytetään muuttumattomana:
Regulaatiojaksojen maalit, tulos, full-game SOG, xGoal-validointi
ja muut tarkistukset. Tuotantotyönkulku luettu main-commitista
ead05c4a37e531dfd97718cb617125f4bea77718:
.github/workflows/nhl-moneypuck-xg.yml. Nykyinen summarize()
hylkää full-game SOG -ristiriidan, eikä luokkavarjotulos
täytä tätä ehtoa automaattisesti. Varsinaisessa tuotantoajossa
hylättyjen rivien olemassaolo johtaa nykyiseen virhetilaan.
Tätä käyttäytymistä ei muuteta.

## Ehdotettu tekninen työnjako (ei kytketty tuotantoon)

1. Nykyinen keräin ja sen status sekä arkistot säilyvät sellaisenaan.
2. Erillinen jälkidiagnostiikka lukee lähdetositteet ja viralliset
   tapahtumat sekä historiallisen keräimen havainnot muuttamatta
   niitä. Sama ottelu sidotaan historialliseen fixture_id:hen ja
   lähde-/havaintohajautteeseen.
3. Ristiriidat luokitellaan moniarvoisilla syykoodeilla.
   Pääryhmien etusija: NHL-lähderistiriita, tapahtumakattavuus,
   REG-SOG:n rakenteellinen luokkavarjotulos, muut puutteet,
   ei havaittua ristiriitaa. Kaikki HOLD, myös verrokit.
   Luokittelun järjestys on tässä valittu tutkimuskäytäntö, ei
   uusi hyväksymissääntö.
4. Näytetään REG-varjolaskuri, mutta sitä ei käytetä tuotannon
   full-game SOG -ehdon korvaamiseen. OT-tapahtumien ristiriidat
   raportoidaan erikseen. Puuttuvia tapahtumia ei täytetä eikä
   hypoteeseja muuteta tapahtumiksi.
5. Diagnostiikan julkaistu xG on erillinen, uudelleen laskematon
   havainto. Ei tuotantoyhteensopivia records/status/xg_home_60/
   xg_away_60-kenttiä. xg_for_production=null,
   eligible_for_production=false, auto_accept=false.
   Historiallinen status säilytetään nimetyssä historiallisessa
   alirakenteessa. Sivuraporttia ei lueta research mergeen.
6. Tuleva mahdollinen kytkentä vain erillisellä hyväksynnällä:
   ensin oikea nykyisen ajon lähdetosite (sis. raw ZIP SHA sekä
   viralliset payloadit), sitten eristetty, vain luku -diagnostiikka.
   Ei data/moneypuck_xg -hakemistoon, ei workflow-dispatchia,
   ei uutta ajastusta tai automaattista hyväksyntää tällä versiolla.

## Todellinen testi

V11–v13 SHA-varmennetut lähdepaketit + ajon alkuperäinen
backup-artifakti (SHA 6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1).
Ajon 34 hylättyä riviä on sidottu alkuperäiseen 29.12. iltapäivän
arkistohavaintoon. Seitsemän verrokin historiallinen status tulee
28.12. tallennetusta snapshotista (joka on mukana vanhassa
lähdepaketissa); ne eivät ole uuden ajon hyväksymiä rivejä.
Tuore MP/NHL-havainto on 31.12.2026 (v13).
Alkuperäisen iltapäivän MP-raakaversio puuttuu edelleen, joten
tuore diagnostiikka ei väitä alkuperäistä raakaa toistetuksi.

| Pääryhmä (toisensa poissulkeva) | Hylätyt | Verrokit |
|---|---:|---:|
| NHL:n virallinen lähderistiriita | 6 | 0 |
| Puutteellinen tapahtumakattavuus | 19 | 2 |
| REG-luokkavarjotulos | 9 | 0 |
| Ei havaittua ristiriitaa | 0 | 5 |
| Uusia hyväksyttyjä | 0 | 0 |

Kaksi aiemmin varmennettua verrokkia (0613/0614) ovat
tuoreessa diagnostiikassa kattavuuspuutteisia. Alkuperäisiä
verified-statuksia ei muuteta. Viisi muuta verrokkia
HOLD_NO_DISCREPANCY_OBSERVED tarkoittaa vain tutkittujen
tarkistusten täyttymistä tässä aineistossa, ei uutta hyväksyntää.

Kahden lähdepaketin ja backupin SHA-pinnit, uuden ZIP:n
sisäinen manifesti, lähdekenttien SHA ja byte count, ottelu-
identiteetti sekä kronologia tarkistetaan. Virhe pysäyttää
työn tai tuottaa HOLD_INVALID_EVIDENCE-diagnostiikan.
Suojaus ei väitä olevan käyttöjärjestelmätason eristys:
tuotantoon pääsyn estää myös käyttötapa (ei workflow-kytkentää).
Aineisto ei saa hyväksyntää pelkästään diagnostiikkatiedoston
sisällön perusteella.

## Toisto

Python 3 standardikirjasto, sisarhakemistot xg-v8–v13.
```sh
sha256sum -c SHA256SUMS
python test_sidecar.py
python sidecar.py --old MoneyPuck_34_ja_7_kontrollin_tapahtumavarmennus_2026-12-29.zip --artifact run-artifact.zip --new MoneyPuck_v13_uusi_lahdenaytto_41_TEST_ONLY_2026-12-31.zip --out /tmp/diagnostics_TEST_ONLY.json
cmp diagnostics_TEST_ONLY.json /tmp/diagnostics_TEST_ONLY.json
```
Tuore ZIP Library libfile_9057a607c388819195e4bde3ca8d73e0.
Ei verkkohakuja uusinnassa. Ei OddsPapi-krediittejä.
