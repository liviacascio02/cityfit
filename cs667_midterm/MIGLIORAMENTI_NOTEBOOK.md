# Miglioramenti al notebook (Untitled20_provvisorio)

## Cosa va già bene (tienilo!)
- **GroupShuffleSplit per property_id**: ottimo, e la spiegazione nel markdown 10 è chiarissima. Molti compagni non ci pensano.
- **Indagine sugli outlier** (celle 17-22): hai trovato da sola le aree da 1 ft² ragionando sul consumo per ft². È il tipo
  di ragionamento che il prof vuole vedere.
- **Baseline** (cella 35) e **analisi degli errori** (31-33): ottimo.
- Markdown onesti ("il tuning non ha migliorato"): bene, non cambiarli in "va tutto benissimo".

## I problemi, in ordine di importanza
1. **Hai caricato solo metà dei dati, e non a caso** (`$limit=50000`): 2024 ha solo 18 righe. → passo R1.
2. **Valori impossibili ancora dentro il modello**: per esempio la Senior Living da 42,7 miliardi di kBtu (561.000 kBtu per ft²).
   Sono loro a far crollare l'R² a 0,02. → passo R2.
3. **Metriche in kBtu dominate da pochi edifici giganti** → passo M1 (errore % e R² in scala log).
4. **Importanza di year_built al 61% sospetta** → passi V3 e M5.
5. **Manca la heatmap delle correlazioni**, che la consegna chiede esplicitamente. → passo V8.
6. **Pochi grafici**: hai 3 grafici in tutto. → passi V1-V8 e M2-M4 (11 grafici in più).
7. **Ordine**: alleni un modello (celle 11-13) prima di guardare i dati, poi rifai tutto. → passo D1.

## Numeri nei markdown che non corrispondono all'output (il prof se ne accorge)
- Markdown 20: scrivi mediana **77,76**, l'output dice **72,76**.
- Markdown 34: scrivi **139,96** milioni, l'output dice **139,06**; scrivi **637,84**, l'output dice **637,04**.
- Markdown 16: la skewness −3,61 dopo il log è causata dai **153 zeri** (log(1+0) = 0 crea la coda a sinistra): dopo R2 cambia.
- Dopo R1 e R2 **tutti** i numeri cambiano: alla fine rileggi ogni markdown e aggiorna i valori.

## Ordine finale del notebook
celle 0-2 → **R1** → celle 4-8 → **I1** → celle 9-10 → *(cancella 11-13)* → celle 14-22 → **R2** → **V1…V8** → **S1**
→ celle 25-42 → **M1** → **M2** → **M3** → **M4** → **M5** (al posto della 43 o dopo) → celle 45-46 → conclusioni.

Ho provato tutta la sequenza su dati finti con gli stessi nomi di colonna: gira senza errori. I numeri veri li vedi solo tu.
I markdown qui sotto descrivono **cosa fa** la cella: i **risultati** (numeri, cosa si vede) aggiungili tu dopo aver
eseguito, come hai fatto finora.


---

## R1 — Caricare TUTTO il dataset

**Dove:** SOSTITUISCE la cella 3 (caricamento)

**Codice:**

```python
url = "https://data.cityofnewyork.us/resource/5zyy-y8am.csv?$limit=500000"

df = pd.read_csv(url, low_memory=False)

print("Dataset shape:", df.shape)
print("\nRecords by report year:")
print(df["report_year"].value_counts().sort_index())
display(df.head())
```

**Markdown da mettere sotto:**

```markdown
We load the **full** NYC Building Energy and Water dataset from the NYC Open Data API.
The API returns only 1,000 rows by default, so we set a limit higher than the total number of records.
We use `low_memory=False` so pandas reads the whole file before deciding the column types
(many columns mix numbers and text). We then check how many records we have for each report year.
```

> **Nota per te:** Il problema più grave del notebook: con `$limit=50000` hai preso solo metà dei dati, e NON a caso: 2022 = 28.889,
2023 = 18.119, 2024 = 18 righe. L'API restituisce le righe nel suo ordine, quindi il 2024 è quasi sparito.
Con tutto il dataset ogni anno dovrebbe avere ~30-40 mila righe (come nel grafico della vostra slide 4).
Dopo questa modifica TUTTI i numeri nei markdown cambiano: rileggili e aggiornali alla fine.
Se il download è troppo lento: scarica il CSV dal sito (Export → CSV) e usa `pd.read_csv("nome_file.csv", low_memory=False)`,
ma attenzione: nel CSV del sito i nomi delle colonne sono diversi ("Property ID" invece di "property_id").


---

## I1 — Recuperare il quartiere mancante dal codice BBL

**Dove:** NUOVA, dopo la cella 8

**Codice:**

```python
# The first digit of the BBL (Borough-Block-Lot) code identifies the borough
bbl_to_borough = {"1": "MANHATTAN", "2": "BRONX", "3": "BROOKLYN", "4": "QUEENS", "5": "STATEN IS"}
bbl_first_digit = (df.loc[df_model.index, "nyc_borough_block_and_lot"]
                   .astype(str).str.strip().str[0])
borough_from_bbl = bbl_first_digit.map(bbl_to_borough)

# check: when both are available, do they agree?
both = df_model["borough"].notna() & borough_from_bbl.notna()
agreement = (df_model.loc[both, "borough"] == borough_from_bbl[both]).mean()
print(f"Agreement between borough and BBL when both exist: {agreement:.1%}")

missing_before = df_model["borough"].isna().sum()
df_model["borough"] = df_model["borough"].fillna(borough_from_bbl)
missing_after = df_model["borough"].isna().sum()
print(f"Missing borough: {missing_before:,} -> {missing_after:,}")
print(df_model["borough"].value_counts(dropna=False))
```

**Markdown da mettere sotto:**

```markdown
Instead of filling the 1,571 missing boroughs with the most frequent value (which would put them all in Manhattan),
we **recover the real borough** from the BBL code (Borough-Block-Lot): its first digit identifies the borough
(1 = Manhattan, 2 = Bronx, 3 = Brooklyn, 4 = Queens, 5 = Staten Island).
We first check that BBL and borough agree when both are available, then we use BBL only to fill the missing values.
```

> **Nota per te:** È "feature engineering" vero ed è un ottimo esempio da raccontare: invece di inventare il dato (imputazione con la moda
= tutti a Manhattan) lo ricavi da un'altra colonna. Se l'accordo stampato è ~99%, il metodo è affidabile: dillo.
Se `missing_after` non è 0, quelle poche righe restano all'imputer come prima.
NB: guarda i nomi dei quartieri nel tuo output: se nei dati c'è "STATEN ISLAND" invece di "STATEN IS", cambialo nel dizionario.


---

## D1 — Togliere il primo split e il primo modello

**Dove:** ELIMINA le celle 11, 12 e 13

> **Nota per te:** Nelle celle 11-13 dividi i dati e alleni un Random Forest PRIMA di aver pulito e esplorato i dati; poi rifai tutto
nelle celle 23, 25 e 27. È un doppione e il prof vede un ordine strano. L'ordine giusto è:
caricamento → selezione colonne → pulizia → EDA (grafici) → split → preprocessing → modello → valutazione.


---

## R2 — Pulizia completa, con conteggi

**Dove:** SOSTITUISCE la cella 23 (pulizia)

**Codice:**

```python
n_before = len(df_model)
area = df_model["property_gfa_self_reported"]
energy = df_model["site_energy_use_kbtu"]
eui = df_model["energy_per_sqft"]

rules = {
    "building area below 100 sq ft": area < 100,
    "zero energy use": energy == 0,
    "energy per sq ft above 1,000 kBtu (physically implausible)": eui > 1000,
}
for reason, mask in rules.items():
    print(f"{mask.sum():>6,}  {reason}")

# which property types are removed by the energy-per-sq-ft rule? (are we deleting real data centers?)
print("\nProperty types removed by the 1,000 kBtu/sq ft rule:")
print(df_model.loc[rules["energy per sq ft above 1,000 kBtu (physically implausible)"],
                   "primary_property_type_self"].value_counts().head(10))

to_remove = pd.concat(rules, axis=1).any(axis=1)
df_model = df_model[~to_remove].copy()
print(f"\nTotal removed: {n_before - len(df_model):,} ({(n_before - len(df_model)) / n_before:.2%})")
print("Cleaned dataset shape:", df_model.shape)
```

**Markdown da mettere sotto:**

```markdown
We remove records that **cannot be correct**:
* building area below 100 sq ft (mostly values of exactly 1 or 0, used as placeholders);
* zero energy use (an occupied building always uses some energy);
* energy use above 1,000 kBtu per sq ft: the median is about 73, so these values are more than 10 times higher than
  even the most energy-intensive buildings — for example, the Senior Living Community of 84,247 sq ft reporting
  42.7 billion kBtu. These are almost certainly reporting errors (wrong units or extra digits).

Each rule prints how many records it removes, so our cleaning is transparent. We also check which property types are
removed by the last rule, to make sure we are not deleting real high-consumption buildings such as data centers.
```

> **Nota per te:** Il tuo markdown della cella 18 trova già il problema giusto (la Senior Living da 42,7 miliardi è impossibile:
sono 561.000 kBtu per ft², la mediana è 73). Ma poi togli solo le aree < 100. Questi valori impossibili restano nel
modello e sono loro a far crollare l'R² a 0,02: un singolo errore da 41 miliardi pesa più di migliaia di edifici normali.
Togliere anche gli zeri (153) sistema anche la skewness -3,61 del log: la coda a sinistra erano proprio gli zeri (log(1+0) = 0).
Se il controllo stampa molti "Data Center", dimmelo: possiamo alzare la soglia.


---

## V1 — Grafico: valori mancanti nel dataset originale

**Dove:** NUOVA, dopo R2

**Codice:**

```python
missing_pct = (df.isna().mean() * 100).sort_values(ascending=False)
print(f"Columns with no missing values: {(missing_pct == 0).sum()} of {len(missing_pct)}")
print(f"Columns more than 50% missing: {(missing_pct > 50).sum()}")

plt.figure(figsize=(9, 7))
missing_pct.head(30).sort_values().plot(kind="barh", color="#2a6f97")
plt.xlabel("% of records missing")
plt.title("30 columns with the most missing values (raw dataset)")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### Missing values in the raw dataset
We look at missing values across **all** 265 columns of the original dataset, not only our features.
Many columns are almost completely empty (for example fuels that most buildings don't use, or optional fields),
which is one reason why we selected a small set of reliable features.
```

> **Nota per te:** La consegna chiede esplicitamente "identify missing values": questo grafico lo mostra su tutto il dataset grezzo.


---

## V2 — Grafico: frequenze delle variabili categoriche

**Dove:** NUOVA

**Codice:**

```python
fig, axes = plt.subplots(1, 2, figsize=(15, 5))

df_model["borough"].value_counts().plot(kind="bar", color="#2a6f97", ax=axes[0])
axes[0].set_title("Number of records by borough")
axes[0].set_ylabel("records")
axes[0].tick_params(axis="x", rotation=0)

df_model["primary_property_type_self"].value_counts().head(15).sort_values().plot(
    kind="barh", color="#2a6f97", ax=axes[1])
axes[1].set_title("Top 15 property types")
axes[1].set_xlabel("records")

plt.tight_layout()
plt.show()

n_types = df_model["primary_property_type_self"].nunique()
share_top = df_model["primary_property_type_self"].value_counts(normalize=True).iloc[0]
print(f"Distinct property types: {n_types}")
print(f"Share of the most common type: {share_top:.1%}")
```

**Markdown da mettere sotto:**

```markdown
### Categorical features: frequency counts
Frequency counts of our two categorical features. Multifamily Housing dominates the dataset, while many property
types have very few records. After one-hot encoding, each property type becomes a separate column — this is why
our 6 features become 88 columns.
```

> **Nota per te:** "Frequency count" è una parola della consegna (punto 3): usala nel discorso.


---

## V3 — Grafico: distribuzione delle variabili numeriche

**Dove:** NUOVA

**Codice:**

```python
fig, axes = plt.subplots(2, 2, figsize=(13, 8))

axes[0, 0].hist(np.log10(df_model["property_gfa_self_reported"]), bins=60, color="#2a6f97")
axes[0, 0].set_title("Building area (log10 sq ft)")
axes[0, 0].set_xlabel("4 = 10,000 sq ft, 5 = 100,000 sq ft, 6 = 1 million sq ft")

axes[0, 1].hist(df_model["year_built"], bins=60, color="#2a6f97")
axes[0, 1].set_title("Year built")

axes[1, 0].hist(df_model["occupancy"], bins=20, color="#2a6f97")
axes[1, 0].set_title("Occupancy (%)")

axes[1, 1].hist(df_model["number_of_buildings"].clip(upper=10), bins=10, color="#2a6f97")
axes[1, 1].set_title("Number of buildings (10 = 10 or more)")

plt.tight_layout()
plt.show()

print("Most frequent construction years:")
print(df_model["year_built"].value_counts().head(5))
print("\nYear built before 1800:", (df_model["year_built"] < 1800).sum())
```

**Markdown da mettere sotto:**

```markdown
### Distribution of the numerical features
Building area is shown on a log10 scale because it ranges from a few thousand to millions of square feet.
We also check the construction year for suspicious values: a very frequent "round" year (for example 1900)
could be a default value used when the real year is unknown.
```

> **Nota per te:** Guarda bene l'output di year_built: se un anno "tondo" (1900, 1920...) ha un picco enorme, è un valore segnaposto.
Questo potrebbe spiegare perché year_built ha importanza 61% (strano!). Dimmi cosa esce.


---

## V4 — Grafico: outlier (boxplot)

**Dove:** NUOVA

**Codice:**

```python
fig, axes = plt.subplots(1, 2, figsize=(13, 4))

sns.boxplot(x=df_model["site_energy_use_kbtu"], ax=axes[0], color="#2a6f97", fliersize=1)
axes[0].set_xscale("log")
axes[0].set_title("Total energy use (kBtu, log scale)")

sns.boxplot(x=df_model["energy_per_sqft"], ax=axes[1], color="#2a6f97", fliersize=1)
axes[1].set_xscale("log")
axes[1].set_title("Energy use per sq ft (kBtu/sq ft, log scale)")

plt.tight_layout()
plt.show()

def iqr_outliers(s):
    q1, q3 = s.quantile([0.25, 0.75])
    return ((s < q1 - 1.5 * (q3 - q1)) | (s > q3 + 1.5 * (q3 - q1))).sum()

for col in ["site_energy_use_kbtu", "energy_per_sqft", "property_gfa_self_reported"]:
    n = iqr_outliers(df_model[col])
    print(f"{col}: {n:,} IQR outliers ({n / len(df_model):.1%})")
```

**Markdown da mettere sotto:**

```markdown
### Outliers after cleaning
Boxplots on a log scale and the number of outliers according to the **1.5 × IQR rule**.
After removing impossible values, the remaining outliers are mostly real, very large or very energy-intensive buildings
(hospitals, universities, data centers), so we keep them.
```

> **Nota per te:** Concetto da saper dire: valore IMPOSSIBILE → tolto (R2); valore ESTREMO ma reale → tenuto.


---

## V5 — Grafico chiave: superficie vs energia

**Dove:** NUOVA

**Codice:**

```python
top5 = df_model["primary_property_type_self"].value_counts().head(5).index
plot_df = df_model.assign(
    type_group=df_model["primary_property_type_self"].where(
        df_model["primary_property_type_self"].isin(top5), "Other"))

plt.figure(figsize=(9, 7))
sns.scatterplot(data=plot_df, x="property_gfa_self_reported", y="site_energy_use_kbtu",
                hue="type_group", hue_order=list(top5) + ["Other"],
                alpha=0.3, s=8, linewidth=0)
plt.xscale("log")
plt.yscale("log")
plt.xlabel("Building area (sq ft, log scale)")
plt.ylabel("Site energy use (kBtu, log scale)")
plt.title("Bigger buildings use more energy")
plt.legend(title="Property type", markerscale=3)
plt.tight_layout()
plt.show()

corr = np.corrcoef(np.log1p(df_model["property_gfa_self_reported"]),
                   np.log1p(df_model["site_energy_use_kbtu"]))[0, 1]
print(f"Correlation between log(area) and log(energy): {corr:.2f}")
```

**Markdown da mettere sotto:**

```markdown
### Relationship between building size and energy use
Scatter plot of building area against total energy use, both on a log scale, colored by the most common property types.
The points follow a clear upward line: **building size is the main driver of total energy use**.
The vertical spread around the line shows that buildings of the same size can use very different amounts of energy —
that is what our other features (type, age, borough) need to explain.
```

> **Nota per te:** È il grafico più importante per la data story: "gli edifici grandi consumano di più (ovvio), ma a parità di grandezza
ci sono differenze enormi: chi spreca?". Mettilo sia nella parte tecnica sia in quella business.


---

## V6 — Grafico: consumo per ft² per quartiere e per tipo

**Dove:** NUOVA

**Codice:**

```python
fig, axes = plt.subplots(1, 2, figsize=(16, 6))

order_b = df_model.groupby("borough")["energy_per_sqft"].median().sort_values().index
sns.boxplot(data=df_model, x="borough", y="energy_per_sqft", order=order_b,
            color="#2a6f97", showfliers=False, ax=axes[0])
axes[0].set_title("Energy use per sq ft by borough")
axes[0].set_ylabel("kBtu per sq ft")
axes[0].set_xlabel("")

top10 = df_model["primary_property_type_self"].value_counts().head(10).index
sub = df_model[df_model["primary_property_type_self"].isin(top10)]
order_t = sub.groupby("primary_property_type_self")["energy_per_sqft"].median().sort_values().index
sns.boxplot(data=sub, y="primary_property_type_self", x="energy_per_sqft", order=order_t,
            color="#2a6f97", showfliers=False, ax=axes[1])
axes[1].set_title("Energy use per sq ft by property type (10 most common)")
axes[1].set_xlabel("kBtu per sq ft")
axes[1].set_ylabel("")

plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### Energy intensity by borough and property type
To compare buildings of different sizes fairly, we use **energy per square foot** (energy intensity).
The boxes show the median and the middle 50% of buildings in each group (outliers hidden for readability).
Differences between property types are much larger than differences between boroughs.
```

> **Nota per te:** Controlla sull'output vero se l'ultima frase è vera (tipi molto diversi, quartieri simili) prima di tenerla.
Questi grafici "per ft²" sono più onesti di quelli della slide 5 (media del totale per quartiere), che dipendono
soprattutto da quanto sono grandi gli edifici.


---

## V7 — Grafico: età dell'edificio ed efficienza

**Dove:** NUOVA

**Codice:**

```python
decade = (df_model["year_built"] // 10 * 10)
by_decade = (df_model[decade >= 1880]
             .groupby(decade[decade >= 1880])["energy_per_sqft"]
             .agg(["median", "count"]))
by_decade = by_decade[by_decade["count"] >= 30]       # skip decades with too few buildings

plt.figure(figsize=(10, 4))
plt.plot(by_decade.index, by_decade["median"], marker="o", color="#2a6f97", linewidth=2)
plt.xlabel("Decade built")
plt.ylabel("Median kBtu per sq ft")
plt.title("Energy intensity by construction decade")
plt.tight_layout()
plt.show()
print(by_decade)
```

**Markdown da mettere sotto:**

```markdown
### Building age and energy intensity
Median energy use per square foot for buildings built in each decade (only decades with at least 30 buildings).
We use the median because it is not affected by extreme values.
```

> **Nota per te:** Descrivi tu la forma della curva: è un pezzo di data story ("gli edifici degli anni X sono i meno efficienti").


---

## V8 — Grafico OBBLIGATORIO: heatmap delle correlazioni

**Dove:** NUOVA

**Codice:**

```python
extra = ["energy_star_score", "total_location_based_ghg", "site_eui_kbtu_ft"]
corr_cols = ["property_gfa_self_reported", "year_built", "occupancy", "number_of_buildings",
             "site_energy_use_kbtu", "energy_per_sqft"]
corr_df = df_model[corr_cols].copy()
for col in extra:
    if col in df.columns:
        corr_df[col] = pd.to_numeric(df.loc[df_model.index, col], errors="coerce")

corr_matrix = corr_df.corr(method="spearman")
mask = np.triu(np.ones_like(corr_matrix, dtype=bool), k=1)

plt.figure(figsize=(10, 8))
sns.heatmap(corr_matrix, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r",
            vmin=-1, vmax=1, center=0, square=True, linewidths=0.5)
plt.title("Correlation heatmap (Spearman)")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### Correlation heatmap
We use **Spearman** correlation, which is based on ranks, because our variables are very skewed and contain outliers
(Pearson correlation would be dominated by a few huge buildings).
Building area is strongly correlated with total energy use and emissions. We do **not** use emissions,
ENERGY STAR score or energy intensity as model inputs: they are calculated from energy use itself,
so using them would be **data leakage** (the model would see the answer).
```

> **Nota per te:** La consegna chiede ESPLICITAMENTE "correlation with heat map": nel notebook ora manca. Ed è anche la slide vuota della bozza.
Se una delle colonne "extra" non esiste nel tuo dataset, viene saltata senza errore.


---

## S1 — Split train/test

**Dove:** NUOVA, dopo i grafici (sostituisce la parte di split della vecchia cella 23)

**Codice:**

```python
X = df_model[features]
y = df_model[target]
groups = df.loc[df_model.index, "property_id"]

splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
train_idx, test_idx = next(splitter.split(X, y, groups=groups))

X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

overlap = set(groups.iloc[train_idx]) & set(groups.iloc[test_idx])
print("Training set:", X_train.shape)
print("Testing set:", X_test.shape)
print("Properties in both sets:", len(overlap))
```

**Markdown da mettere sotto:**

```markdown
(usa il tuo markdown della vecchia cella 24, seconda parte: GroupShuffleSplit, 80/20, zero edifici in comune)
```

> **Nota per te:** È il tuo codice di prima, solo spostato dopo i grafici. Ricorda `from sklearn.model_selection import GroupShuffleSplit`
in alto (ora era nella cella 11 che hai cancellato): aggiungilo alla cella 1 degli import.


---

## M1 — Confronto dei modelli con metriche giuste

**Dove:** NUOVA, dopo la cella 42 (tuning)

**Codice:**

```python
def evaluate(name, pred):
    pred = np.maximum(pred, 0)
    return {
        "model": name,
        "MAE (million kBtu)": mean_absolute_error(y_test, pred) / 1e6,
        "Median abs. error (million kBtu)": np.median(np.abs(y_test - pred)) / 1e6,
        "Median % error": np.median(np.abs(y_test - pred) / y_test) * 100,
        "R² (kBtu)": r2_score(y_test, pred),
        "R² (log scale)": r2_score(np.log1p(y_test), np.log1p(pred)),
    }

comparison = pd.DataFrame([
    evaluate("Baseline (median)", baseline_prediction),
    evaluate("Random Forest", y_pred),
    evaluate("RF, log target", y_pred_log),
    evaluate("RF, tuned", y_pred_tuned),
]).set_index("model")
display(comparison.round(3))

fig, axes = plt.subplots(1, 2, figsize=(13, 4))
comparison["Median % error"].plot(kind="barh", color="#2a6f97", ax=axes[0])
axes[0].set_title("Median % error (lower is better)")
axes[0].set_ylabel("")
comparison["R² (log scale)"].plot(kind="barh", color="#2a6f97", ax=axes[1])
axes[1].set_title("R² on log scale (higher is better)")
axes[1].set_ylabel("")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### Comparing the models with metrics that fit the problem
MAE, RMSE and R² in kBtu are dominated by the few largest buildings: one error on a building using billions of kBtu
weighs more than thousands of errors on normal buildings. We therefore add two metrics that treat every building fairly:
* **Median % error:** for a typical building, by how many percent is the prediction off?
* **R² on log scale:** how much of the variation the model explains when we compare *relative* differences
  (a 10% error counts the same for a small and a large building).
```

> **Nota per te:** Questa è probabilmente la cella che cambia la storia del tuo modello: con le metriche in kBtu sembra che non funzioni
(R² 0,02), ma con la pulizia R2 + metriche relative mi aspetto che l'R² in scala log sia alto e che il modello col log
vinca. NON posso esserne sicura senza i tuoi dati: guarda i numeri e scegli il modello finale in base a questi.
Se cambia il modello finale, aggiorna i markdown 38 e 42.


---

## M2 — Grafico: underfitting vs overfitting

**Dove:** NUOVA

**Codice:**

```python
from sklearn.compose import TransformedTargetRegressor
from sklearn.model_selection import GroupKFold, validation_curve
from sklearn.metrics import make_scorer

def r2_log(y_true, y_pred):
    return r2_score(np.log1p(y_true), np.log1p(np.maximum(y_pred, 0)))
log_r2_scorer = make_scorer(r2_log)

depths = [2, 4, 6, 8, 12, 16, 20, 30]
rf_curve = TransformedTargetRegressor(
    regressor=RandomForestRegressor(n_estimators=50, random_state=42, n_jobs=-1),
    func=np.log1p, inverse_func=np.expm1)

train_scores, val_scores = validation_curve(
    rf_curve, X_train_processed, y_train,
    param_name="regressor__max_depth", param_range=depths,
    groups=groups.iloc[train_idx], cv=GroupKFold(n_splits=3),
    scoring=log_r2_scorer, n_jobs=-1)

plt.figure(figsize=(9, 4))
plt.plot(depths, train_scores.mean(axis=1), marker="o", color="#c8553d", linewidth=2, label="training")
plt.plot(depths, val_scores.mean(axis=1), marker="o", color="#2a6f97", linewidth=2, label="validation")
plt.xlabel("Maximum depth of each tree")
plt.ylabel("R² (log scale)")
plt.title("Underfitting (shallow trees) vs overfitting (deep trees)")
plt.legend()
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### Underfitting vs overfitting
We train the Random Forest with trees of increasing depth and compare the score on the training data with the score
on validation data (3-fold cross-validation grouped by property).
* **Shallow trees** (left): both scores are low → the model is too simple (**underfitting**).
* **Very deep trees** (right): the training score keeps rising while the validation score stops improving
  → the model starts memorizing the training buildings (**overfitting**).
```

> **Nota per te:** La consegna (parte business) chiede di spiegare underfitting e overfitting: questo è IL grafico per farlo.
Metafora: lo studente che non studia (underfitting) e quello che impara a memoria le risposte dell'anno scorso
e va in crisi con domande nuove (overfitting). Ci mette un paio di minuti.


---

## M3 — Grafico: analisi dei residui

**Dove:** NUOVA

**Codice:**

```python
final_pred = np.maximum(y_pred_log, 0)        # change to y_pred if you keep the original model
log_residuals = np.log1p(y_test) - np.log1p(final_pred)

fig, axes = plt.subplots(1, 2, figsize=(13, 4))
axes[0].scatter(np.log1p(final_pred), log_residuals, alpha=0.2, s=6, color="#2a6f97")
axes[0].axhline(0, color="black", linestyle="--")
axes[0].set_xlabel("Predicted energy (log1p kBtu)")
axes[0].set_ylabel("Actual − predicted (log scale)")
axes[0].set_title("Residuals vs predictions")

axes[1].hist(log_residuals, bins=80, color="#2a6f97")
axes[1].axvline(0, color="black", linestyle="--")
axes[1].set_xlabel("Actual − predicted (log scale)")
axes[1].set_title("Distribution of residuals")
plt.tight_layout()
plt.show()

within_25 = (np.abs(y_test - final_pred) / y_test <= 0.25).mean()
print(f"Buildings predicted within ±25% of actual energy use: {within_25:.1%}")
```

**Markdown da mettere sotto:**

```markdown
### Residual analysis
Residuals are the differences between actual and predicted values (on a log scale, so they represent relative errors).
Ideally they are centered on zero with no pattern. Points above zero are buildings using **more energy than predicted**
for their size, type and age — these are the candidates for an energy audit.
```

> **Nota per te:** "Entro ±25%" è un numero perfetto per la parte business: "per X edifici su 10 la stima è entro un quarto del consumo reale".
E l'idea "residuo positivo = consuma più del previsto = candidato per un audit" è il valore pratico del modello.


---

## M4 — Grafico: errore per tipo di edificio

**Dove:** NUOVA

**Codice:**

```python
errors = pd.DataFrame({
    "type": X_test["primary_property_type_self"].values,
    "pct_error": (np.abs(y_test - final_pred) / y_test * 100).values,
})
top10_types = errors["type"].value_counts().head(10).index
error_by_type = (errors[errors["type"].isin(top10_types)]
                 .groupby("type")["pct_error"].median().sort_values())

plt.figure(figsize=(9, 5))
error_by_type.plot(kind="barh", color="#2a6f97")
plt.xlabel("Median % error")
plt.ylabel("")
plt.title("Prediction error by property type (10 most common in the test set)")
plt.tight_layout()
plt.show()
print(error_by_type.round(1))
```

**Markdown da mettere sotto:**

```markdown
### Where does the model work best?
Median percentage error for the ten most common property types in the test set. This shows for which kinds of
buildings the predictions can be trusted, and where the model needs more information.
```

> **Nota per te:** Utile per la parte business ("per i condomini il modello è affidabile, per X no") e per le domande sui limiti.


---

## M5 — Importanza delle variabili più affidabile

**Dove:** NUOVA, al posto della cella 43 (o dopo)

**Codice:**

```python
from sklearn.inspection import permutation_importance

final_model = Pipeline([
    ("preprocessor", preprocessor),
    ("model", TransformedTargetRegressor(
        regressor=RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1),
        func=np.log1p, inverse_func=np.expm1)),
])
final_model.fit(X_train, y_train)

perm = permutation_importance(final_model, X_test, y_test, scoring=log_r2_scorer,
                              n_repeats=5, random_state=42, n_jobs=-1)
perm_importance = pd.Series(perm.importances_mean, index=X_test.columns).sort_values()

plt.figure(figsize=(9, 5))
perm_importance.plot(kind="barh", color="#2a6f97",
                     xerr=pd.Series(perm.importances_std, index=X_test.columns)[perm_importance.index])
plt.xlabel("Drop in R² (log scale) when the feature is shuffled")
plt.title("Permutation feature importance (test set)")
plt.tight_layout()
plt.show()
print(perm_importance.sort_values(ascending=False).round(4))
```

**Markdown da mettere sotto:**

```markdown
### Permutation feature importance
The built-in Random Forest importance is computed on the **training** data and tends to favor numerical features
with many distinct values (like year built). **Permutation importance** is more reliable: we shuffle one feature at a
time in the **test** set and measure how much the model's score drops. The bigger the drop, the more the model
really depends on that feature to predict buildings it has never seen.
```

> **Nota per te:** year_built al 61% e area al 29% è sospetto: per il consumo TOTALE la superficie dovrebbe essere di gran lunga la prima.
Succede perché l'importanza "interna" del Random Forest si gonfia per le variabili con tanti valori diversi e perché il
modello di prima inseguiva i pochi errori giganti. Mi aspetto che qui l'area diventi la prima: se è così, è un ottimo
punto da raccontare ("la prima misura ci ingannava, l'abbiamo verificata con un metodo migliore").
Questa cella rifà il modello col log in una Pipeline: se il tuo modello finale è l'altro, togli TransformedTargetRegressor.
