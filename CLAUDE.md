# CityFit — contesto del progetto

## Cos'è
Piattaforma che aiuta persone di 18–35 anni a scegliere in quale città trasferirsi,
confrontando il loro profilo (cittadinanza, professione, budget, preferenze) con dati
sulle città. Nasce come progetto portfolio di Data Science, con l'obiettivo di poter
diventare un prodotto reale.

Autrice: Livia Cascio (GitHub `liviacascio02`, repo privato `cityfit`).
Sistema: Windows, PowerShell, Python 3.13, ambiente virtuale `.venv`.
L'utente sta imparando: spiega i passaggi in modo semplice e in italiano.

## Principi di progetto (non negoziabili)
1. **Ogni numero ha fonte, licenza, data e metodo.** Tutto passa dal registro
   `config/sources.yaml` e dalla tabella `source_snapshots` (con hash del file).
2. **Licenze:** una fonte con `commercial_use: unknown` o `false` non va in produzione.
   Niente scraping di LinkedIn, Glassdoor, Indeed.
3. **Copertura ampia ma onesta, a tre livelli:**
   - Tier A (~40–60 città): dati economici ufficiali verificati, tasse esatte;
   - Tier B (~300–600): statistiche regionali armonizzate (OCSE, Eurostat, BLS...);
   - Tier C (migliaia): lifestyle globale; costi e stipendi *stimati* da un modello
     gerarchico, sempre con intervallo.
   I dati di lifestyle (clima, OSM, aria) sono globali per tutte le città.
4. **Valori `modelled`/`estimated` devono avere `value_low`/`value_high`**: lo impone lo schema.
5. **Scarti di dati sempre contati e stampati, mai silenziosi.** Controlli di plausibilità
   che fermano la pipeline invece di caricare dati sbagliati.
6. **Il database è un prodotto derivato:** si ricostruisce da zero dai file in `data/raw/`.
7. **Meglio nessun dato che un dato fuorviante.**

## Architettura
- Pipeline batch in Python (pandas), niente real-time.
- Database: DuckDB (`data/cityfit.duckdb`), formato "lungo" per le osservazioni.
- Più avanti: frontend Next.js, scoring precalcolato; Streamlit solo come dashboard interna.
- Visti: regole curate a mano per percorso e Paese di destinazione, mai ML (vedi Recommender).
- Tasse: motore a regole con parametri per Paese/anno e test contro calcolatori ufficiali.

### Recommender (quando lo costruiremo)
1. Vincoli rigidi prima (dove si può lavorare legalmente, budget).
   **Accesso legale per percorsi, "chiuso per default":** il vincolo non è "ha già un visto" ma
   "esiste un percorso di cui il profilo ha i requisiti". Per ogni cittadinanza × Paese di
   destinazione si curano a mano i percorsi (es. Working Holiday Australia, F-1 USA, visto di lavoro
   qualificato, libera circolazione UE), ognuno con: requisiti (età, cittadinanza, studi, offerta di
   lavoro, fondi), cosa permette (vivere / studiare / lavorare, limiti come il lavoro solo on-campus
   dell'F-1), durata, e quanto è certo ottenerlo (quasi certo vs lotteria H-1B).
   - Visto già posseduto dall'utente (es. Livia ha un F-1 a New York) = percorso attivo, con i suoi limiti.
   - Requisiti soddisfatti = città suggerita, mostrando quale percorso usare.
   - Nessun percorso possibile, o percorso non ancora scritto = città non suggerita
     ("non lo sappiamo ancora", non "vietato"). Nessun Paese è escluso a priori.
   - L'incertezza del percorso (lotterie, quote) entra nel Monte Carlo.
   Ostacoli pratici che non sono legali (sanzioni, pagamenti, voli) = avvisi mostrati accanto al
   suggerimento, non esclusioni.
2. Funzioni di utilità su scale assolute (non min-max sul dataset).
3. Pesi ricavati da domande a coppie (trade-off), non da slider.
4. Monte Carlo su pesi e intervalli dei dati → "Sydney è nella tua top 3 nell'82% degli scenari".
   Evitare la precisione falsa tipo "Sydney 91%".

## Struttura del repo
```
config/sources.yaml       registro fonti e licenze
config/ucdb_columns.yaml  mappatura colonne UCDB (foglio GENERAL_CHARACTERISTICS)
config/countries.yaml     nome paese UCDB -> ISO3 (il build si ferma se ne manca uno)
db/schema.sql             tabelle: sources, source_snapshots, cities, variables, observations
src/cityfit/ucdb.py       build della tabella cities
src/cityfit/climate.py    carica 7 variabili climatiche in observations
config/climate_columns.yaml  foglio/colonne/periodi del clima nell'UCDB
src/cityfit/era5.py       temperatura e pioggia mensili da ERA5-Land -> observations
config/era5.yaml          periodo 1991-2020, riquadri, distanza max dalla terra
src/cityfit/coast.py      distanza dal mare da Natural Earth (pubblico dominio)
src/cityfit/osm.py        locali e trasporti da OSM via Overpass (una richiesta `out count` per città)
config/osm.yaml           categorie OSM, server Overpass, range di plausibilità
config/environment_columns.yaml  verde e PM2.5 dall'UCDB, caricati con `climate load --config`
src/cityfit/pathways.py   accesso legale per percorsi: profilo -> Paesi raggiungibili e con quale visto
config/pathways.yaml      percorsi curati a mano (requisiti, limiti, certezza, link ufficiale, verified_on)
config/profiles/          profili utente; solo esempio.yaml è versionato (i profili veri sono personali)
tests/                    pytest (ucdb, climate, era5, coast, osm, pathways)
data/raw/                 file scaricati (non versionati)
data/processed/           output (non versionati)
```

## Comandi
```powershell
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
pytest
python -m cityfit.ucdb build      # tutte le regioni GHS_UCDB_*.xlsx (+ .gpkg) in data\raw
python -m cityfit.climate load    # clima UCDB, una regione dopo l'altra
python -m cityfit.climate report
python -m cityfit.era5 download   # solo la prima volta (o per città nuove); riprende se interrotto
python -m cityfit.era5 load
python -m cityfit.coast download ; python -m cityfit.coast load
python -m cityfit.osm download    # ~1-3 ore per 587 città; riprende se interrotto
python -m cityfit.osm load
python -m cityfit.climate load --config environment_columns.yaml
python -m cityfit.pathways check --profile config\profiles\esempio.yaml   # non tocca il database
```
Il `build` ricrea il database: dopo vanno sempre rilanciati tutti i `load` (i download no).
Per comandi Python multi-riga in PowerShell usare un here-string: `@' ... '@ | python -`
(le virgolette con `\"` dentro `python -c "..."` non funzionano in PowerShell).

## Fonte principale: GHS Urban Centre Database R2024A (versione V1-2)
- Commissione Europea, JRC. Licenza CC BY 4.0 (uso commerciale ok, citare la fonte).
- Una coppia di file (.xlsx + .gpkg) per regione in `data/raw`, tutte lette dal `build`
  (04/10/2026: aggiunto il supporto multi-regione). Ogni file ha il suo snapshot
  (`ghsl_ucdb_r2024a:<REGIONE>@<data>`) e `climate load` cancella/ricarica solo i valori del suo
  snapshot, quindi una regione non sovrascrive le altre.
  **Regioni caricate (04/10/2026): 830 città** = Europa 587, Northern America 214 (USA, Canada),
  Australia and New Zealand 21 (Sydney, Melbourne...), Oceania 8. Attenzione: per l'UCDB "Oceania"
  sono solo le isole del Pacifico (Papua Nuova Guinea, Isole Salomone, Fiji...); Australia e Nuova
  Zelanda sono un file a parte (`GHS_UCDB_REGION_AUSTRALIA_AND_NEW_ZEALAND_R2024A`).
  Asia e America Latina più avanti: migliaia di città ≥100.000 abitanti, il download OSM durerebbe giorni.
- L'`.xlsx` ha 17 fogli tematici; il `.gpkg` ha 16 layer, tra cui `UC_centroids`.
  **Attenzione:** il layer `UC_centroids` di ogni `.gpkg` regionale contiene i centroidi di TUTTO il
  mondo (stessi valori in Europa, Nord America, Oceania): il build tiene solo gli id dell'Excel della regione.
- Stranezze già gestite:
  - le coordinate non sono nell'Excel ma nel layer `UC_centroids` del `.gpkg`,
    colonne `GC_UCC_LAT_2025`/`GC_UCC_LON_2025` in **metri Mollweide (ESRI:54009)**,
    convertite in WGS84 → `coord_method = 'pop_weighted'`;
  - accenti corrotti (mojibake) nella lista dei nomi, riparati da `fix_mojibake`;
  - esclusi 3 centri con plausibilità JRC "Low".
- Gli "urban centre" sono nuclei densi che fondono città contigue
  (es. "Essen" = Ruhr, Milano include Monza). Per affitti e stipendi servirà un livello più fine
  (aree funzionali/FUA).

## Stato attuale
- **Fase 0 completata:** 587 città europee (≥100.000 abitanti) con coordinate verificate,
  commit su GitHub. Estesa il 04/10/2026 a 830 città in 4 regioni (vedi sopra): clima UCDB, verde,
  aria e distanza dal mare già caricati per tutte (0 mancanti nelle regioni nuove tranne 1 PV in
  Nord America). ERA5 e OSM completati per tutte le 830 città il 06/10/2026 (vedi sotto).
- **Clima caricato sui dati veri** (27/09/2026): 3.513 valori, 6 variabili × 587 città, 9 mancanti
  (1 Köppen, 8 PV). Report controllato: estremi credibili (Funchal/Las Palmas/Valletta i più caldi,
  Yakutsk il più freddo, Bergen il più piovoso, Almería col più sole). `climate.py`, 12 test.
  Foglio `CLIMATE` dell'xlsx UCDB; colonne con suffisso per epoca (`CUR_1970`…`CUR_2010` osservato,
  `P45`/`P85` proiezioni RCP, non usate). Usiamo l'epoca osservata più recente:
  `temp_mean_annual` = CL_B01_CUR_2010, `temp_seasonality` = CL_B04_CUR_2010 / 100 (°C),
  `precip_annual` = CL_B12_CUR_2010, `precip_seasonality` = CL_B15_CUR_2010 × 100 (nel file è una
  frazione, non %), `koppen_code` = CL_KOP_CUR_2025 (codici 1–30), `pv_potential` = CL_REN_PVO_2020
  (0/vuoto = mancante).
  Fonti originali (dal foglio Index): bioclimatiche = Wouters (2021), rianalisi, media del decennio
  (per "2010" circa 2010–2018); Köppen = Beck et al. (2018), periodo 1980–2016 (ma le colonne SSP
  esistono solo nella versione 2023: citazione JRC forse imprecisa); PV = Global Solar Atlas 2.0.
  **L'UCDB non contiene UTCI / giorni di stress da caldo**: `heat_stress_days` resta `enabled: false`
  finché non troviamo un'altra fonte (es. ERA5-HEAT, licenza da verificare). C'è solo HZ_CEV_HEW
  (conteggio di eventi heatwave), che è un'altra cosa. Nel foglio CLIMATE ci sono anche il vento
  (CL_REN_W01/W05, m/s), per ora non usato.
  Escluse di proposito: B07 (escursione termica, valori 3–9 °C, incoerenti) e WDS.
  Il sito GHSL è bloccato dalla rete delle sessioni cloud: i comandi sui dati veri si lanciano sul PC di Livia.
  I dati sono a bassa risoluzione: città vicine possono avere valori identici.
  Con l'Oceania (04/10/2026): pioggia annua oltre 5.000 mm in Papua Nuova Guinea e Isole Salomone
  (Lae, Mount Hagen 6.234, Mendi, Honiara): range alzato a 12.000. La rianalisi sovrastima sulle
  montagne tropicali (Honiara reale ~2.000 mm, è in ombra pluviometrica).
- **Clima mensile ERA5-Land, tutte le regioni** (06/10/2026): 19.920 valori (830 × 24), 148 riquadri,
  40 città spostate sulla costa, 7 intervalli allargati; rispetto all'UCDB temperatura −0,33 °C e
  pioggia ×1,00 di mediana. Differenze di pioggia più grandi in California: il decennio UCDB
  contiene la siccità 2012–16, la normale ERA5 1991–2020 no.
- **Clima mensile ERA5-Land caricato sui dati veri** (28/09/2026): 14.088 valori (587 città × 24),
  88 riquadri, 0 città senza cella di terra, 27 spostate sulla costa, 0 anni incompleti.
  Confronto con UCDB: temperatura −0,24 °C di mediana (ERA5 1991–2020 un po' più fresco del
  decennio 2010: coerente col riscaldamento), pioggia ×1,00 di mediana. Differenze più grandi
  sulla pioggia in isole e montagne (Funchal ×1,84, Salerno ×1,64, Las Palmas ×1,60, Baia Mare ×1,60,
  Grozny ×0,52): risoluzione e orografia diverse tra le due fonti, non un errore di unità.
  `era5.py`, 15 test.
  24 variabili: `climate.temp_mean_m01..m12` (°C) e `climate.precip_m01..m12` (mm nel mese),
  normale 1991–2020, `method = modelled` con intervallo = percentili 10–90 tra gli anni
  (allargato quando la media esce dai percentili, contato). Gotcha: in ERA5-Land monthly la pioggia
  è in **metri al giorno** (media del mese) → ×1000 × giorni del mese; temperatura in K.
  ERA5-Land è vuoto sul mare: le città costiere usano la cella di terra più vicina (max 25 km),
  altrimenti dato mancante contato. Download a riquadri di 5° (una richiesta ciascuno), resumable,
  `manifest.json` con sha256. `load` confronta con il clima UCDB e si ferma se le unità sembrano
  sbagliate. La media mensile mescola giorno e notte: le massime pomeridiane non ci sono.
- **Stile di vita caricato sui dati veri** (risultati in fondo a questo punto):
  - `coast.py`: distanza dal centroide alla costa marina (Natural Earth 1:10m, versione 5.0.0),
    `environment.coast_distance_km`. Provato qui sul file vero con coordinate note: Milano 118 km,
    Madrid 305, Ginevra 278 (i laghi non contano), Mosca 637, Genova 0,1. Limiti: il Caspio conta come
    mare (Astrachan 54 km) e gli estuari come costa (Londra 36 km: foce del Tamigi).
  - `osm.py`: per città, cerchio con la stessa area del centro urbano UCDB attorno al centroide;
    ristoranti/bar/caffè per 10k abitanti, stazioni metro, fermate tram, stazioni treno, fermate bus
    per km². `method = harmonised`. Città con ristoranti < 25% della mediana nazionale segnalate
    come "possibile mappatura incompleta" (non scartate). Overpass è raggiungibile solo dal PC di
    Livia (dalla sessione cloud la connessione viene chiusa anche con il dominio consentito).
  - Verde e aria dall'UCDB invece che da OSM (CC BY, stesso confine, niente share-alike):
    fogli GREENNESS (GR_SHB_GRN_2025, GR_SHB_HGR_2025 = frazioni → ×100; GR_AVG_GRN_2025 = NDVI),
    SDG (SD_POP_HGR_2025, già in %), EMISSIONS (EM_PM2_CON_2020, µg/m³, interi; Shen et al. 2024:
    licenza originale da verificare). Verificati il 28/09/2026 su `tutte_colonne.txt`.
    Esclusa internet (Ookla: CC BY-NC-SA, niente uso commerciale).
  - Distanza dal mare caricata sui dati veri (28/09/2026): 587 città, mediana 122 km, 145 entro 10 km,
    più lontane Angarsk/Zhilkino/Irkutsk (~1.800 km).
  - Verde e aria caricati (02/10/2026): 2.935 valori (587 × 5), 0 mancanti. NDVI più alto 0,62
    (High Wycombe, Wuppertal, Walton-on-Thames, Oldenburg), più basso Cadice −0,04 (penisola: il
    satellite vede acqua), Roquetas e Almería (serre), Las Palmas. PM2.5 peggiore Sarajevo 25,
    Slesia (Tychy, Sosnowiec, Katowice); migliore Murmansk 3, Reykjavik/Bergen/Trondheim 4 (OMS: 5).
  - OSM caricato (04/10/2026): 4.109 valori (587 × 7), 0 città mancanti. 31 città grandi hanno
    richiesto il ripiego "una domanda per categoria". 17 segnalate come possibile mappatura
    incompleta: in parte sobborghi/satelliti contati dall'UCDB come centri a sé (Acilia, Handen,
    distretti industriali russi: pochi locali è vero, non un errore), in parte zone poco mappate
    (Russia, Bielorussia), in parte zone di guerra (Makiivka, Melitopol).
  - OSM su tutte le regioni (06/10/2026): 5.810 valori (830 × 7), 0 città mancanti, 21 segnalate
    (nuove anche fuori Europa, es. Butler = periferia di Perth). Con 243 città in più i server
    Overpass rispondono spesso "occupato" (429/504): basta rilanciare `download` dopo qualche
    minuto. Su Windows un clic nella finestra di PowerShell mette in pausa il programma (Esc riprende).
    Controllo: metro New York 507 (gonfiata da nodi doppi, come Parigi), Chicago 152, Washington 92,
    Vancouver 53 (credibili); Atlanta 23 (reali ~38: il cerchio non arriva alle stazioni periferiche).
    Boston, San Francisco e Los Angeles quasi assenti: BART/Green Line sono mappate come treno o
    tram, non `station=subway`. Ristoranti: in testa Richmond, Wellington, Ottawa ma anche Lubbock e
    Amarillo, perché il conteggio include i `fast_food` (catene lungo le statali di città-polo
    regionali). Da valutare: fast food in una variabile separata.
- **Percorsi di visto, prima versione** (06/10/2026): `pathways.py` + `pathways.yaml`, 18 test.
  7 percorsi in BOZZA, tutti con `verified_on: null` (i siti governativi sono bloccati dalla sessione
  cloud: vanno controllati da Livia sul sito ufficiale): libera circolazione UE/SEE/CH, Working Holiday
  Australia 417, Nuova Zelanda, Canada IEC (lotteria), F-1 e H-1B (lotteria) USA, Skilled Worker UK.
  **417 Australia verificato da Livia il 28/10/2026** (scheda Eligibility della pagina ufficiale):
  Italia 18–35 (domanda entro il giorno prima dei 36, ora di Canberra), 19 cittadinanze ognuna col
  suo limite (`age_max_by_citizenship`, con doppia cittadinanza vale il più favorevole), ~5.000 AUD,
  una volta sola (`not_previously` + `previous_visas` nel profilo). Poi verificata anche la scheda
  "About this visa": niente figli al seguito, 6 mesi per datore, studio 4 mesi (17 settimane), 12 mesi
  dal primo ingresso (entrare entro 12 mesi), costo 840 AUD (`cost`), domanda solo da fuori Australia.
  Secondo/terzo Working Holiday = visti diversi, non ancora scritti. `to_verify` per verifiche parziali.
  **Nuova Zelanda verificata da Livia il 28/10/2026** (pagina Italia, link corretto
  immigration.govt.nz/visas/italy-working-holiday-visa/): 18–30, 4.200 NZD + biglietto di uscita, una
  volta sola, solo lavori temporanei e max 3 mesi per datore, studio 6 mesi, 12 mesi (+3 con lavoro
  stagionale), da 770 NZD. Famiglia ammessa con visto proprio (quindi niente `no_dependants`).
  Requisiti senza campo nel profilo (assicurazione, passaporto) vanno in `notes`, mostrate all'utente.
  **Canada IEC Working Holiday verificato da Livia il 28/10/2026** (pagina "Italy—Working Holiday"):
  18–35 inclusi, 2.500 CAD, niente persone a carico, **residenza in Italia** con certificato
  (`resident_in_citizenship` + `residence_country` nel profilo: chi è iscritto all'AIRE non può),
  dal 01/11/2022 massimo 2 partecipazioni IEC in qualsiasi categoria (`max_times`), 12 mesi, 184,75 CAD.
  Ancora da verificare: la probabilità di estrazione (pagina "Rounds of invitations"). Le categorie
  Young Professionals e International Co-op non sono ancora scritte.
  Il profilo può avere visti già posseduti (`held`, con scadenza): sono "attivi" senza rifare i requisiti.
  Esiti per città: nel tuo Paese / visto posseduto / requisiti soddisfatti / mancanti / "non lo sappiamo
  ancora" (Paese senza percorsi scritti). Per i percorsi con limite d'età calcola quando si chiude la
  finestra (base per l'idea "percorso nel tempo"). Cambi valuta approssimati in `fx_to_eur`.
  Cipro e Liechtenstein aggiunti a `countries.yaml` per completare i gruppi UE/SEE.
  Provato da Livia sul DB vero (06/10/2026, profilo di esempio): 37 in Italia, 332 con requisiti,
  77 Regno Unito senza offerta, 199 "non lo sappiamo" (Russia 131, Ucraina 37, Bielorussia 11, Balcani
  fuori UE, Pacifico). Poi aggiunto `scope: place` (F-1, H-1B, Skilled Worker): il visto vale solo
  nella città della scuola/del datore di lavoro (`city` in held/admissions/job_offers, nome o city_id,
  il programma si ferma se non la trova). Prima l'F-1 apriva tutte le 185 città USA.
  Esito `other_city` = esiste un percorso ma solo per un'altra città. OPT non ancora modellato.
- Sul PC di Livia il progetto è in `C:\Users\livia\OneDrive\Desktop\CityFit\cityfit`
  (il `.venv` è stato ricreato lì il 27/09/2026 perché quello vecchio puntava a un'altra cartella).

## Decisioni prese
- **Città russe (27/09/2026):** restano nel database e sono suggeribili come le altre, ma solo a chi
  può andarci legalmente (vedi "Accesso legale chiuso per default" nel recommender). Per i cittadini
  UE serviranno avvisi pratici (sanzioni, carte di pagamento, voli). La regione "Europe" dell'UCDB
  include tutta la Russia, anche Siberia ed Estremo Oriente (Yakutsk, Chita, Blagoveshchensk...).

- **OpenStreetMap e share-alike (28/09/2026):** Livia accetta la ODbL. I valori derivati da OSM
  restano identificabili (`source_id = openstreetmap`) e la loro tabella si potrà pubblicare con
  licenza ODbL; il resto di CityFit (modelli, recommender, visti, altre fonti) non è toccato.
  La distanza dal mare viene da Natural Earth (pubblico dominio), non da OSM.

## Decisioni aperte
- **Strato sicurezza:** servono gli avvisi di viaggio ufficiali (es. Farnesina "Viaggiare Sicuri",
  licenza da verificare) come vincolo rigido: città in zona di guerra o con "sconsigliato ogni
  viaggio" non vanno suggerite, qualunque sia il punteggio. Emerso da Makiivka/Melitopol.
- **Cosa rende CityFit unico (idee del 04/10/2026, da scegliere con Livia):** 1) percorso nel tempo
  ("dove puoi essere tra 1/3/5 anni", finestre dei visti che si chiudono con l'età, lotterie);
  2) quanto ti resta in tasca col tuo lavoro (stipendio − tasse − affitto, con intervallo);
  3) cosa cambierebbe la classifica (spiegazioni controfattuali); 4) analoghi climatici
  ("gennaio a Lisbona è come aprile a Torino"). Proposta: 1+2 come identità, 3 per la fiducia,
  4 per la condivisione.
- Segmento iniziale suggerito: laureati 22–30 anni con passaporto UE/italiano, ambito tech/data/business.

## Problemi noti
- (Risolto il 27/09/2026) `to_ascii` scartava cirillico, greco e lettere come Ł/ß/ø
  (Łódź → `odz`, nomi russi → `city-rus-<id>`). Ora c'è una tabella di traslitterazione scritta a mano
  in `ucdb.py` (niente `unidecode`: licenza GPL). Russo e ucraino condividono le regole, quindi
  alcuni nomi ucraini escono approssimati (Київ → `kiyiv`).
- In PowerShell `>` salva i file in UTF-16 e può fallire con caratteri strani: usare `--out <file>`
  di `climate inspect`/`report`, che scrive in UTF-8.

## Prossimi passi
1. Trovare una fonte per i giorni di caldo (UTCI) con licenza compatibile.
2. (Fatto il 28/09/2026) Temperature e piogge mensili da ERA5-Land monthly (CC BY 4.0).
   Open-Meteo scartato: la versione gratuita non permette uso commerciale. Account CDS di Livia,
   chiave in `C:\Users\livia\.cdsapirc` (rigenerata il 27/09 dopo essere finita in chat).
   Possibile seguito: massime/minime mensili (servono i dati giornalieri, non i monthly means).
3. Lifestyle: eseguire coast/osm sul PC di Livia, verificare `environment_columns.yaml` sul file vero.
4. Scaricare le altre regioni UCDB (o il file globale) per la copertura mondiale.
5. Tier A: dati economici verificati per ~40 città + motore fiscale per ~10 Paesi.
6. Modello gerarchico costi/stipendi per i tier B e C, con validazione leave-one-out.
7. Percorsi visto: verificare i 4 ancora in bozza (Australia, Nuova Zelanda, Canada fatti; manca la probabilità IEC), poi aggiungerne altri (Giappone, Corea, Singapore,
   Regno Unito per laureati, Germania per non UE...) e altre cittadinanze.
8. Quiz, recommender con Monte Carlo, share card.
