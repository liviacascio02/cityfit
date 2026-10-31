# CS667 Midterm — notebook cella per cella

Per ogni passo: **1)** nuova cella *Code* con il codice, **2)** sotto, nuova cella *Markdown* con il testo in inglese
(in Jupyter: tasto `M` sulla cella per trasformarla in Markdown). La **nota per te** non va nel notebook.

Esegui ogni cella prima di passare alla successiva (`Shift + Invio`). Se una cella dà errore, fermati e mandami il messaggio.

All'inizio del notebook aggiungi tu una cella Markdown con titolo, dataset e problem statement.

---

## Passo 1 — Import delle librerie

**Codice:**

```python
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.model_selection import (train_test_split, StratifiedKFold,
                                     RandomizedSearchCV, validation_curve)
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import (accuracy_score, f1_score, roc_auc_score, roc_curve,
                             classification_report, ConfusionMatrixDisplay,
                             mean_absolute_error, r2_score)

RANDOM_STATE = 42            # fixed seed so results are reproducible
MAIN = "#2a6f97"             # one color for all single-series charts
sns.set_theme(style="whitegrid")
pd.set_option("display.max_columns", 60)
```

**Markdown da mettere sotto:**

```markdown
### Setup
I import the libraries I need: **pandas/numpy** for data manipulation, **matplotlib/seaborn** for charts and
**scikit-learn** for preprocessing and modeling. I fix a random seed (`RANDOM_STATE = 42`) so that every run
gives the same results.
```

> **Nota per te:** Carica gli strumenti. Il "seed" fisso serve perché il Random Forest usa il caso: con lo stesso seed ottieni
sempre gli stessi numeri (importante: i numeri nelle slide devono essere riproducibili).

---

## Passo 2 — Caricare il dataset

**Codice:**

```python
DATA_PATH = "NYC_Building_Energy_and_Water_Data_Disclosure_for_Local_Law_84_2022-Present.csv"

raw = pd.read_csv(DATA_PATH, low_memory=False)
print(f"Rows: {raw.shape[0]:,}   Columns: {raw.shape[1]}")
raw.head()
```

**Markdown da mettere sotto:**

```markdown
### 1. Loading the raw data
I load the **raw** CSV exported from NYC Open Data (Local Law 84 benchmarking, 2022–present).
Each row is one property in one calendar year. `low_memory=False` makes pandas read the whole file
before deciding column types, because many numeric columns also contain text like "Not Available".
```

> **Nota per te:** Metti il nome esatto del tuo file in DATA_PATH. Annota il numero di righe e colonne: va nella slide del dataset.

---

## Passo 3 — Controllare i nomi delle colonne

**Codice:**

```python
COLUMNS = {
    "Property ID": "property_id",
    "Calendar Year": "year",
    "Borough": "borough",
    "Largest Property Use Type": "property_type",
    "Property GFA - Self-Reported (ft²)": "gfa",
    "Year Built": "year_built",
    "Number of Buildings": "num_buildings",
    "Occupancy": "occupancy",
    "ENERGY STAR Score": "energy_star",
    "Site EUI (kBtu/ft²)": "site_eui",
    "Total (Location-Based) GHG Emissions (Metric Tons CO2e)": "ghg",
    "Site Energy Use (kBtu)": "site_energy",
    "Electricity Use - Grid Purchase (kBtu)": "elec_kbtu",
    "Natural Gas Use (kBtu)": "gas_kbtu",
    "District Steam Use (kBtu)": "steam_kbtu",
    "Water Use (All Water Sources) (kgal)": "water_kgal",
}

not_found = [c for c in COLUMNS if c not in raw.columns]
print("Columns not found:", not_found)

# help: show raw columns that contain a keyword (change the keyword if something is missing)
print([c for c in raw.columns if "energy star" in c.lower()])
```

**Markdown da mettere sotto:**

```markdown
### 1.1 Selecting the relevant columns
The raw file has 250+ columns. I select only the ones I need and give them short names.
I check that every name exists in the file, so that an error stops the analysis instead of silently
using the wrong column.
```

> **Nota per te:** DEVE stampare `Columns not found: []`. Se c'è un nome nella lista, cerca quello giusto con l'ultima riga
(cambia "energy star" con una parola della colonna mancante) e correggilo nel dizionario. Il nome a sinistra
deve essere IDENTICO a quello nel file (spazi, parentesi, ² compresi).

---

## Passo 4 — Tabella di lavoro e conversione in numeri

**Codice:**

```python
df = raw[list(COLUMNS)].rename(columns=COLUMNS)

# fuel oil is split into several columns (#1, #2, #4, #5 & 6): I add them up
oil_cols = [c for c in raw.columns if "Fuel Oil" in c and "(kBtu)" in c]
print("Fuel oil columns:", oil_cols)
df["oil_kbtu"] = raw[oil_cols].apply(pd.to_numeric, errors="coerce").sum(axis=1, min_count=1)

# text like "Not Available" -> NaN; I count how many values were converted
text_cols = ["property_id", "borough", "property_type"]
for c in df.columns:
    if c in text_cols or c == "oil_kbtu":
        continue
    before = df[c].notna().sum()
    df[c] = pd.to_numeric(df[c], errors="coerce")
    print(f"{c:14s}: {before - df[c].notna().sum():>7,} text values -> NaN")

df["borough"] = df["borough"].astype(str).str.strip().str.upper()
df["property_type"] = df["property_type"].astype(str).str.strip()
df.info()
```

**Markdown da mettere sotto:**

```markdown
### 1.2 Converting data types
Many numeric columns are stored as text because missing values are written as "Not Available".
I convert them to numbers: anything that is not a number becomes `NaN` (missing).
I **print how many values were converted** in each column, so no data is lost silently.
I also add up the different fuel oil columns into one `oil_kbtu` column.
```

> **Nota per te:** Questo è il punto "Do NOT select cleaned data": il dataset è grezzo e lo dimostri qui. I conteggi stampati
sono numeri da mettere nella slide "Data Cleaning".

---

## Passo 5 — Prima occhiata: statistiche

**Codice:**

```python
print("Records per calendar year:")
print(df["year"].value_counts().sort_index())
print(f"\nUnique properties: {df['property_id'].nunique():,}")
df.describe().T
```

**Markdown da mettere sotto:**

```markdown
### 2. Summary statistics
Records per year, number of unique buildings, and the main statistics (count, mean, std, min, quartiles, max)
for each numerical column. The difference between **mean and median (50%)** already shows that some variables
are very skewed.
```

> **Nota per te:** Guarda soprattutto: max molto più grande del 75% = outlier; media molto più grande della mediana = distribuzione
asimmetrica (giustifica il logaritmo dopo).

---

## Passo 6 — Valori mancanti

**Codice:**

```python
missing = (df.isna().mean() * 100).sort_values(ascending=False)
print(missing.round(1))

missing.sort_values().plot.barh(figsize=(8, 5), color=MAIN)
plt.xlabel("% of rows missing")
plt.title("Missing values by column")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 2.1 Missing values
Percentage of missing values per column. Fuel columns (steam, oil, gas) are missing for many buildings simply
because **those buildings don't use that fuel** — missing here often means "zero", not "unknown".
The ENERGY STAR score is missing for property types that the EPA does not score.
```

> **Nota per te:** Controlla sui numeri veri se la frase sui combustibili regge (es. vapore mancante per la maggior parte = normale,
solo Manhattan ha la rete del vapore).

---

## Passo 7 — Pulizia: duplicati e valori impossibili

**Codice:**

```python
n_start = len(df)
removed = {}

def drop(mask, reason):
    global df
    removed[reason] = int(mask.sum())
    df = df[~mask].copy()

drop(df.duplicated(), "exact duplicate rows")
drop(df.duplicated(subset=["property_id", "year"], keep="last"), "same property twice in one year")
drop(df["gfa"].isna() | (df["gfa"] <= 0), "floor area missing or <= 0")
drop((df["year_built"] < 1800) | (df["year_built"] > df["year"]), "year built < 1800 or after report year")
drop(df["site_eui"] <= 0, "site EUI <= 0")
drop(df["site_eui"] > 1000, "site EUI > 1,000 kBtu/ft2 (reporting error)")
drop(~df["borough"].isin(["MANHATTAN", "BROOKLYN", "QUEENS", "BRONX", "STATEN IS", "STATEN ISLAND"]),
     "borough missing or invalid")

for reason, n in removed.items():
    print(f"{n:8,}  {reason}")
print(f"{n_start - len(df):8,}  TOTAL removed ({(n_start - len(df)) / n_start:.1%})")
print(f"{len(df):8,}  rows kept")
```

**Markdown da mettere sotto:**

```markdown
### 2.2 Data cleaning
I remove rows that **cannot be correct**: duplicates, buildings with zero or missing floor area,
impossible construction years, impossible energy intensity, invalid boroughs.
Every rule prints how many rows it removed, so the cleaning is transparent and reproducible.
```

> **Nota per te:** Le soglie (1800, 1000 kBtu/ft²) sono scelte nostre: ti chiederanno "perché 1000?". Risposta: oltre quel valore
sono quasi sempre errori di unità/inserimento; solo data center e laboratori ci arrivano, e sono pochissimi.
Controlla quanti ne togli: se sono tanti, dimmelo.

---

## Passo 8 — Outlier (regola IQR)

**Codice:**

```python
def count_iqr_outliers(s):
    s = s.dropna()
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    return ((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum()

cols = ["gfa", "site_eui", "ghg", "energy_star", "year_built", "water_kgal"]
outliers = pd.DataFrame({"non-missing": df[cols].notna().sum(),
                         "IQR outliers": [count_iqr_outliers(df[c]) for c in cols]})
outliers["%"] = (100 * outliers["IQR outliers"] / outliers["non-missing"]).round(1)
outliers
```

**Markdown da mettere sotto:**

```markdown
### 2.3 Outliers
I count outliers with the **1.5 × IQR rule** (values far below Q1 or far above Q3).
I do **not** delete them: a very large hospital or office tower is a real building, not an error.
Instead, I reduce their influence with a log transformation in the next steps.
```

> **Nota per te:** Differenza da saper dire: valore impossibile (errore → tolto, passo prima) vs valore estremo ma vero
(outlier → tenuto, trasformato col log).

---

## Passo 9 — Boxplot su scala logaritmica

**Codice:**

```python
fig, axes = plt.subplots(1, 3, figsize=(14, 4))
labels = {"gfa": "Floor area (ft²)", "site_eui": "Site EUI (kBtu/ft²)", "ghg": "GHG emissions (t CO2e)"}
for ax, (c, label) in zip(axes, labels.items()):
    sns.boxplot(x=df[c].dropna(), ax=ax, color=MAIN, fliersize=1)
    ax.set_xscale("log")
    ax.set_xlabel(label + " (log scale)")
fig.suptitle("Outliers: values span several orders of magnitude")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
Boxplots of floor area, energy intensity and emissions on a **log scale**: on a normal scale the few huge
buildings would squash all the others into a line.
```

> **Nota per te:** Scala log = ogni tacca dell'asse moltiplica per 10. Utile da spiegare nella parte business.

---

## Passo 10 — Distribuzioni: prima e dopo il logaritmo

**Codice:**

```python
fig, axes = plt.subplots(2, 3, figsize=(14, 7))
for i, (c, label) in enumerate(labels.items()):
    s = df[c].dropna()
    axes[0, i].hist(s, bins=60, color=MAIN)
    axes[0, i].set_title(f"{label} raw (skew {s.skew():.1f})")
    axes[1, i].hist(np.log1p(s), bins=60, color=MAIN)
    axes[1, i].set_title(f"log(1 + x) (skew {np.log1p(s).skew():.1f})")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 3. Distributions
Raw distributions are strongly **right-skewed** (many small buildings, few huge ones).
After a `log(1 + x)` transformation the distributions become close to symmetric (skewness near 0).
This is the **feature transformation** I will use for floor area.
```

> **Nota per te:** Skewness: 0 = simmetrica, >1 = coda lunga a destra. Annota i valori prima/dopo per la slide.

---

## Passo 11 — ENERGY STAR score e anno di costruzione

**Codice:**

```python
fig, axes = plt.subplots(1, 2, figsize=(13, 4))
axes[0].hist(df["energy_star"].dropna(), bins=50, color=MAIN)
axes[0].axvline(75, color="black", linestyle="--")
axes[0].set_title("ENERGY STAR score (dashed line = 75, certification)")
axes[1].hist(df["year_built"].dropna(), bins=60, color=MAIN)
axes[1].set_title("Year built")
plt.tight_layout()
plt.show()

has_score = df["energy_star"].notna()
print(f"Rows with a score: {has_score.sum():,} ({has_score.mean():.1%})")
print(f"Share with score >= 75: {(df.loc[has_score, 'energy_star'] >= 75).mean():.1%}")
```

**Markdown da mettere sotto:**

```markdown
### 3.1 Target variable
Distribution of the ENERGY STAR score (1–100) — the basis of my target. A score of **75 or more** is the EPA
threshold for ENERGY STAR certification ("top 25% of similar buildings nationwide").
I also check the share of buildings above 75: if it is small, the classes are **imbalanced**.
```

> **Nota per te:** Annota la percentuale ≥ 75: ti servirà per spiegare perché l'accuracy da sola inganna (vedi passo 21).

---

## Passo 12 — Variabili categoriche: frequenze

**Codice:**

```python
print(df["borough"].value_counts(), "\n")
print(f"Distinct property types: {df['property_type'].nunique()}")

top15 = df["property_type"].value_counts().head(15)
top15.sort_values().plot.barh(figsize=(8, 5), color=MAIN)
plt.xlabel("records")
plt.title("Top 15 property types (frequency count)")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 3.2 Categorical features
Frequency counts of borough and property type. Multifamily housing dominates the dataset; many property
types appear only a handful of times — I will group the rare ones into "Other" before encoding.
```

> **Nota per te:** Frequency count è esplicitamente richiesto dalla consegna (punto 3).

---

## Passo 13 — Score per quartiere e per tipo di edificio

**Codice:**

```python
top10 = df["property_type"].value_counts().head(10).index
scored = df[df["energy_star"].notna()]

fig, axes = plt.subplots(1, 2, figsize=(15, 5))
order_b = scored.groupby("borough")["energy_star"].median().sort_values().index
sns.boxplot(data=scored, x="borough", y="energy_star", order=order_b, color=MAIN, ax=axes[0], fliersize=1)
axes[0].set_title("ENERGY STAR score by borough")

sub = scored[scored["property_type"].isin(top10)]
order_t = sub.groupby("property_type")["energy_star"].median().sort_values().index
sns.boxplot(data=sub, y="property_type", x="energy_star", order=order_t, color=MAIN, ax=axes[1], fliersize=1)
axes[1].set_title("ENERGY STAR score by property type")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 3.3 Relationships with the target
How the ENERGY STAR score changes across boroughs and property types. If the boxes are at different heights,
the feature carries information that the model can use.
```

> **Nota per te:** Box più alti/bassi = quella categoria è più/meno efficiente. Se sono tutti uguali, quella variabile servirà poco
(lo vedremo nell'importanza delle variabili, passo 25).

---

## Passo 14 — Età dell'edificio ed efficienza

**Codice:**

```python
decade = (df["year_built"] // 10 * 10)
median_eui = df[decade >= 1880].groupby(decade)["site_eui"].median()

plt.figure(figsize=(10, 4))
plt.plot(median_eui.index, median_eui.values, marker="o", color=MAIN, linewidth=2)
plt.xlabel("decade built")
plt.ylabel("median Site EUI (kBtu/ft²)")
plt.title("Energy intensity by construction decade")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 3.4 Building age
Median energy use per square foot by decade of construction. I use the median because it is not
affected by outliers.
```

> **Nota per te:** Guarda la forma della curva sui dati veri e dimmela: è un buon pezzo di "data story" per la parte business.

---

## Passo 15 — Feature engineering

**Codice:**

```python
df["building_age"] = df["year"] - df["year_built"]
df["log_gfa"] = np.log1p(df["gfa"])

# fuel mix: share of the building's energy coming from each fuel (0 to 1)
for fuel in ["elec", "gas", "steam", "oil"]:
    share = df[f"{fuel}_kbtu"].fillna(0) / df["site_energy"]
    df[f"{fuel}_share"] = share.where(df["site_energy"] > 0).clip(0, 1)

df["water_intensity"] = df["water_kgal"] * 1000 / df["gfa"]     # gallons per ft²

# rare property types (< 200 records) -> "Other"
counts = df["property_type"].value_counts()
common = counts[counts >= 200].index
df["property_group"] = df["property_type"].where(df["property_type"].isin(common), "Other")
print(f"Property types: {df['property_type'].nunique()} -> {df['property_group'].nunique()} groups")

# TARGET: 1 = efficient (score >= 75), 0 = not efficient, NaN = no score
df["efficient"] = np.where(df["energy_star"].isna(), np.nan, (df["energy_star"] >= 75).astype(float))
print(df["efficient"].value_counts(dropna=False))
```

**Markdown da mettere sotto:**

```markdown
### 4. Feature engineering
| New feature | How | Why |
|---|---|---|
| `building_age` | report year − year built | more interpretable than a calendar year |
| `log_gfa` | log(1 + floor area) | removes the skew |
| `elec/gas/steam/oil_share` | fuel energy ÷ total energy | the **mix** of fuels, not the amount |
| `water_intensity` | water ÷ floor area | water use per ft² |
| `property_group` | rare types → "Other" | fewer one-hot columns |
| `efficient` (**target**) | 1 if ENERGY STAR ≥ 75 | EPA certification threshold |
```

> **Nota per te:** Il problema diventa: CLASSIFICAZIONE BINARIA (efficiente sì/no). Le quote di combustibile sono "come" si scalda
l'edificio, non "quanto" consuma: per questo non sono leakage.

---

## Passo 16 — Heatmap delle correlazioni

**Codice:**

```python
corr_cols = ["energy_star", "site_eui", "ghg", "log_gfa", "building_age", "elec_share", "gas_share",
             "steam_share", "oil_share", "water_intensity", "num_buildings", "occupancy"]
corr = df[corr_cols].corr(method="spearman")

plt.figure(figsize=(10, 8))
sns.heatmap(corr, mask=np.triu(np.ones_like(corr, dtype=bool), k=1), annot=True, fmt=".2f",
            cmap="RdBu_r", vmin=-1, vmax=1, center=0, square=True, linewidths=0.5)
plt.title("Correlation heatmap (Spearman)")
plt.tight_layout()
plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 4.1 Correlation heatmap
I use **Spearman** correlation (based on ranks) because the variables are skewed and have outliers.

**Data leakage:** the ENERGY STAR score is calculated by the EPA *from the building's energy use*, so `site_eui`
and `ghg` are strongly correlated with it. Using them as model inputs would give an artificially perfect model
that is useless in practice. I show them here, but **exclude them from the model features**.
```

> **Nota per te:** Aspettati una correlazione forte e negativa tra energy_star e site_eui: è la prova del leakage. Citala nel discorso.

---

## Passo 17 — PCA (riduzione della dimensionalità)

**Codice:**

```python
num_features = ["log_gfa", "building_age", "elec_share", "gas_share", "steam_share",
                "oil_share", "water_intensity", "num_buildings", "occupancy"]
X_num = df[num_features].dropna()
X_num = X_num.sample(min(len(X_num), 20000), random_state=RANDOM_STATE)   # sample for speed
X_scaled = StandardScaler().fit_transform(X_num)
print(f"Rows used: {len(X_num):,}")

pca = PCA().fit(X_scaled)
cumulative = np.cumsum(pca.explained_variance_ratio_)
plt.figure(figsize=(8, 4))
plt.bar(range(1, len(cumulative) + 1), pca.explained_variance_ratio_, color=MAIN, label="per component")
plt.plot(range(1, len(cumulative) + 1), cumulative, marker="o", color="black", label="cumulative")
plt.axhline(0.9, linestyle="--", color="grey")
plt.xlabel("principal component"); plt.ylabel("explained variance")
plt.title("PCA: explained variance"); plt.legend()
plt.tight_layout(); plt.show()
print(f"Components for 90% of variance: {np.argmax(cumulative >= 0.9) + 1} of {len(cumulative)}")
```

**Markdown da mettere sotto:**

```markdown
### 4.2 Dimensionality reduction: PCA
I **standardize** the numerical features (mean 0, std 1) because PCA is sensitive to scale, then check how
many principal components are needed to keep 90% of the information. If almost all components are needed,
the features are not redundant and dimensionality reduction would not help much.
```

> **Nota per te:** Se servono quasi tutte le componenti per il 90%, la conclusione è: "le variabili sono poco ridondanti, quindi
teniamo quelle originali (più facili da spiegare)". Va bene così, è una conclusione legittima.

---

## Passo 18 — Elbow graph (K-means)

**Codice:**

```python
ks = range(1, 11)
inertia = [KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit(X_scaled).inertia_ for k in ks]

plt.figure(figsize=(8, 4))
plt.plot(list(ks), inertia, marker="o", color=MAIN, linewidth=2)
plt.xlabel("number of clusters k"); plt.ylabel("inertia")
plt.title("Elbow graph (K-means)")
plt.tight_layout(); plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 4.3 Elbow graph
K-means on the same standardized features, for k = 1…10. **Inertia** measures how far buildings are from
the center of their cluster. The "elbow" — where adding clusters stops helping much — suggests a natural
number of building groups.
```

> **Nota per te:** Coordinati col gruppo: nella vostra bozza c'è già una slide "Elbow Graph", forse la fa qualcun altro. Se sì,
salta questo passo.

---

## Passo 19 — Dataset per il modello e divisione train/test

**Codice:**

```python
model_df = (df[df["efficient"].notna()]
            .sort_values("year")
            .drop_duplicates("property_id", keep="last"))      # one row per building: latest year
print(f"Buildings with a score: {len(model_df):,}")

FEATURES_NUM = num_features
FEATURES_CAT = ["property_group", "borough"]
X = model_df[FEATURES_NUM + FEATURES_CAT]
y = model_df["efficient"].astype(int)
print("Class balance:", y.value_counts(normalize=True).round(3).to_dict())

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, stratify=y, random_state=RANDOM_STATE)
print(f"Train: {len(X_train):,}   Test: {len(X_test):,}")
```

**Markdown da mettere sotto:**

```markdown
### 5. Modeling dataset
* Only buildings that **have** an ENERGY STAR score.
* The same building appears in 2022, 2023 and 2024. If it were in both training and test sets, the model would
  be tested on buildings it has already seen. I keep **one row per building (most recent year)**.
* **80/20 split, stratified**: the share of efficient buildings is the same in train and test.
```

> **Nota per te:** Domanda probabilissima: "come avete evitato che lo stesso edificio stia in train e test?" → questa cella.

---

## Passo 20 — Pipeline di preprocessing e funzione di valutazione

**Codice:**

```python
def make_preprocessor(scale):
    numeric_steps = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        numeric_steps.append(("scale", StandardScaler()))
    return ColumnTransformer([
        ("num", Pipeline(numeric_steps), FEATURES_NUM),
        ("cat", Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                          ("onehot", OneHotEncoder(handle_unknown="ignore"))]), FEATURES_CAT),
    ])

results = []
def evaluate(name, model):
    pred_train, pred_test = model.predict(X_train), model.predict(X_test)
    results.append({
        "model": name,
        "train accuracy": accuracy_score(y_train, pred_train),
        "test accuracy": accuracy_score(y_test, pred_test),
        "train F1": f1_score(y_train, pred_train),
        "test F1": f1_score(y_test, pred_test),
        "test ROC-AUC": roc_auc_score(y_test, model.predict_proba(X_test)[:, 1]),
    })
    return pd.DataFrame(results).set_index("model").round(3)
```

**Markdown da mettere sotto:**

```markdown
### 5.1 Preprocessing pipeline
* **Numerical:** missing values → median (robust to outliers) + an indicator column that records *that* the
  value was missing.
* **Categorical:** missing → most frequent value, then **one-hot encoding**.
* **Scaling** only for logistic regression: Random Forest splits on thresholds, so the scale does not matter.

Everything is inside a `Pipeline`, so medians and categories are learned **on the training set only**.
The `evaluate` function reports the same metrics for every model, on train and test.
```

> **Nota per te:** Metriche: accuracy = % giuste; F1 = equilibrio tra "quanti efficienti trovo" e "quanti di quelli che dico
efficienti lo sono davvero"; ROC-AUC = 0,5 a caso, 1 perfetto.

---

## Passo 21 — Modelli di confronto (baseline)

**Codice:**

```python
dummy = Pipeline([("prep", make_preprocessor(False)),
                  ("clf", DummyClassifier(strategy="most_frequent"))]).fit(X_train, y_train)
evaluate("Dummy (majority class)", dummy)

logreg = Pipeline([("prep", make_preprocessor(True)),
                   ("clf", LogisticRegression(max_iter=2000, class_weight="balanced"))]).fit(X_train, y_train)
evaluate("Logistic regression", logreg)
```

**Markdown da mettere sotto:**

```markdown
### 5.2 Baselines
A model is only useful if it beats simple alternatives:
* **Dummy:** always predicts the most frequent class. With imbalanced classes it can have high accuracy
  but F1 = 0 — that is why accuracy alone is misleading.
* **Logistic regression:** a simple linear model.
```

> **Nota per te:** Il dummy ti dà l'argomento perfetto: "un modello che dice sempre NO ha l'X% di accuracy, ma non trova
nessun edificio efficiente".

---

## Passo 22 — Random Forest (impostazioni di base)

**Codice:**

```python
rf = Pipeline([("prep", make_preprocessor(False)),
               ("clf", RandomForestClassifier(n_estimators=300, class_weight="balanced",
                                              n_jobs=-1, random_state=RANDOM_STATE))])
rf.fit(X_train, y_train)
evaluate("Random Forest (default)", rf)
```

**Markdown da mettere sotto:**

```markdown
### 5.3 Random Forest
A Random Forest trains many decision trees, each on a random sample of the rows and of the features,
and lets them **vote**. `class_weight="balanced"` gives more weight to the minority class.
With default settings each tree grows until its leaves are pure: a large gap between train and test scores
means **overfitting** (the model memorizes the training data).
```

> **Nota per te:** Guarda la differenza train vs test: probabilmente train ~1,00 e test più basso = overfitting. Il passo dopo
lo corregge.

---

## Passo 23 — Ottimizzazione degli iperparametri

**Codice:**

```python
param_grid = {
    "clf__n_estimators": [200, 300, 500],
    "clf__max_depth": [6, 10, 15, 20, None],
    "clf__min_samples_leaf": [1, 5, 10, 20],
    "clf__max_features": ["sqrt", 0.3, 0.5],
}
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
search = RandomizedSearchCV(rf, param_grid, n_iter=15, scoring="roc_auc", cv=cv,
                            n_jobs=-1, random_state=RANDOM_STATE)
search.fit(X_train, y_train)

print("Best parameters:", search.best_params_)
print(f"Best cross-validated ROC-AUC: {search.best_score_:.3f}")
best_rf = search.best_estimator_
evaluate("Random Forest (tuned)", best_rf)
```

**Markdown da mettere sotto:**

```markdown
### 5.4 Hyperparameter tuning
I try 15 random combinations of hyperparameters (number of trees, maximum depth, minimum samples per leaf,
features per split) with **5-fold cross-validation** on the training set only. The test set is never used
for these choices.
```

> **Nota per te:** Può metterci diversi minuti. Annota i parametri migliori e la tabella finale: è LA tabella della slide risultati.

---

## Passo 24 — Curva di validazione: underfitting vs overfitting

**Codice:**

```python
depths = [2, 4, 6, 8, 10, 15, 20, 30]
train_scores, val_scores = validation_curve(best_rf, X_train, y_train, param_name="clf__max_depth",
                                            param_range=depths, cv=cv, scoring="roc_auc", n_jobs=-1)
plt.figure(figsize=(8, 4))
plt.plot(depths, train_scores.mean(axis=1), marker="o", color="#c8553d", linewidth=2, label="training")
plt.plot(depths, val_scores.mean(axis=1), marker="o", color=MAIN, linewidth=2, label="cross-validation")
plt.xlabel("max_depth of each tree"); plt.ylabel("ROC-AUC")
plt.title("Underfitting (left) vs overfitting (right)"); plt.legend()
plt.tight_layout(); plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 5.5 Validation curve
Training and validation score as the trees get deeper. **Shallow trees underfit** (both scores low);
**very deep trees overfit** (training score keeps rising while validation stops improving).
The best depth is where the validation curve peaks.
```

> **Nota per te:** È il grafico per spiegare underfitting/overfitting agli stakeholder (richiesto nella parte business).

---

## Passo 25 — Valutazione finale sul test set

**Codice:**

```python
y_pred = best_rf.predict(X_test)
print(classification_report(y_test, y_pred, target_names=["not efficient", "efficient"]))

fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
ConfusionMatrixDisplay.from_predictions(y_test, y_pred, display_labels=["not efficient", "efficient"],
                                        cmap="Blues", colorbar=False, ax=axes[0])
axes[0].grid(False); axes[0].set_title("Confusion matrix (test set)")

prob = best_rf.predict_proba(X_test)[:, 1]
fpr, tpr, _ = roc_curve(y_test, prob)
axes[1].plot(fpr, tpr, color=MAIN, linewidth=2, label=f"Random Forest (AUC = {roc_auc_score(y_test, prob):.2f})")
axes[1].plot([0, 1], [0, 1], linestyle="--", color="grey", label="random guess")
axes[1].set_xlabel("false positive rate"); axes[1].set_ylabel("true positive rate")
axes[1].set_title("ROC curve (test set)"); axes[1].legend()
plt.tight_layout(); plt.show()
```

**Markdown da mettere sotto:**

```markdown
### 5.6 Final evaluation
Performance on the **test set**, which was never used for training or tuning.
* **Confusion matrix:** correct predictions on the diagonal; false positives (predicted efficient but not)
  and false negatives (efficient buildings the model missed) off the diagonal.
* **ROC curve:** the further above the diagonal, the better the model separates the two classes.
```

> **Nota per te:** Per la città un falso positivo è peggio: un edificio inefficiente "promosso" non riceve l'audit. Pensaci, te lo
chiederanno.

---

## Passo 26 — Importanza delle variabili

**Codice:**

```python
perm = permutation_importance(best_rf, X_test, y_test, scoring="roc_auc",
                              n_repeats=10, random_state=RANDOM_STATE, n_jobs=-1)
importance = pd.Series(perm.importances_mean, index=X_test.columns).sort_values()

importance.plot.barh(figsize=(8, 4.5), color=MAIN)
plt.xlabel("drop in ROC-AUC when the feature is shuffled")
plt.title("Permutation feature importance (test set)")
plt.tight_layout(); plt.show()
importance.sort_values(ascending=False).round(4)
```

**Markdown da mettere sotto:**

```markdown
### 5.7 Feature importance
**Permutation importance:** I shuffle one feature at a time in the test set and measure how much the
ROC-AUC drops. The bigger the drop, the more the model relies on that feature. It is more reliable than the
built-in impurity importance, which favors features with many distinct values.
```

> **Nota per te:** Le prime 3 variabili sono il cuore della data story: "cosa rende efficiente un edificio di New York".

---

## Passo 27 — (Opzionale) Lo stesso problema come regressione

**Codice:**

```python
y_score = model_df["energy_star"]
Xr_train, Xr_test, yr_train, yr_test = train_test_split(X, y_score, test_size=0.2, random_state=RANDOM_STATE)
rf_reg = Pipeline([("prep", make_preprocessor(False)),
                   ("reg", RandomForestRegressor(n_estimators=300, min_samples_leaf=5,
                                                 n_jobs=-1, random_state=RANDOM_STATE))]).fit(Xr_train, yr_train)
pred = rf_reg.predict(Xr_test)
print(f"MAE: {mean_absolute_error(yr_test, pred):.1f} points   R²: {r2_score(yr_test, pred):.3f}")
baseline = np.full(len(yr_test), yr_train.mean())
print(f"Baseline MAE (always predict the mean): {mean_absolute_error(yr_test, baseline):.1f}")
```

**Markdown da mettere sotto:**

```markdown
### 5.8 Optional: regression
Instead of "efficient yes/no" I predict the score itself (1–100) with a Random Forest **regressor**.
**MAE** = average error in score points; **R²** = share of the variation explained (0 = no better than the mean).
```

> **Nota per te:** Opzionale. Utile se ti chiedono "perché classificazione e non regressione?": puoi rispondere coi numeri.
