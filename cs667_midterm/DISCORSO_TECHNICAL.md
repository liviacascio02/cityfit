# Discorso — Technical presentation (Random Forest)

**Durata:** ~450 parole ≈ **3 minuti e mezzo** a velocità normale. Lo stesso testo è nelle **note del relatore** di ogni slide.

**Come pronunciare**
- **kBtu** → "kay-bee-tee-you" (oppure dì "thousand B-T-U")
- **R²** → "R squared"
- **ρ** → "rho" (ma nel discorso dico semplicemente "correlation")
- **GroupShuffleSplit** → "group shuffle split"
- **0.017** → "zero point zero one seven"
- **12.99M** → "twelve point nine nine million"

**Trucco per memorizzare:** impara a memoria la **prima frase di ogni slide** (in grassetto qui sotto). Il resto lo racconti guardando i numeri sulla slide.

---

### Slide 1 — Problem & Random Forest setup  _(~50 s)_

**In my part, I built a Random Forest to predict the total energy a New York building uses in one year, so this is a regression problem.** We worked on a 50,000-row extract from NYC Open Data, covering 2022 and 2023, and 47,025 rows have a valid energy value. We used six features: four numerical, building area, year built, occupancy and number of buildings, and two categorical, property type and borough. After one-hot encoding they become 87 columns. We chose Random Forest because it captures non-linear relationships, works with numerical and categorical features together, doesn't need scaling, and averaging 100 trees makes it more stable than a single tree.

### Slide 2 — Data quality before modeling  _(~43 s)_

**Before training, we checked data quality.** 125 buildings reported an area of exactly one square foot, so we removed the 138 records below 100 square feet. Then we split the data by property ID with GroupShuffleSplit, because the same building can appear in both years: zero properties are shared between training and test. Finally, we removed 64 training records above 1,000 kBtu per square foot, more than ten times the median of 73, but we left the test set unchanged, to keep the evaluation honest. Imputation and encoding are fitted on training data only.

### Slide 3 — Model training  _(~20 s)_

**This is the training code from our notebook:** a Random Forest Regressor with 100 trees and random state 42, so the results are reproducible. It learns from 37,457 buildings and 87 columns, and we evaluate it on 9,366 buildings it has never seen.

### Slide 4 — Correlation heatmap & feature importance  _(~27 s)_

**The correlation heatmap and the feature importance tell the same story.** Building area has a 0.78 correlation with energy use and accounts for 71% of the model's importance; property type is second, with 12%. Emissions have a 0.98 correlation with energy, but they are calculated from it, so we didn't use them as an input: that would be data leakage.

### Slide 5 — Model performance vs. baseline  _(~23 s)_

**Compared with a baseline that always predicts the median, our model reduces the mean absolute error from 12.99 to 9.02 million kBtu:** 30.55% lower. On the full test set, however, R squared is only 0.017. On the 9,353 buildings below 1,000 kBtu per square foot, R squared rises to 0.65.

### Slide 6 — Understanding prediction errors  _(~20 s)_

**The reason is here:** just 13 test records, 0.14% of the test set, cause 52.5% of the total error. In the actual versus predicted plot, most buildings are close to the red line; the model overestimates very low values and underestimates the extreme ones.

### Slide 7 — What did we learn about NYC building energy use?  _(~24 s)_

**So what did we learn?** Size drives energy use, and property type matters too. Energy use and emissions move together, and buildings that use more energy per square foot have lower ENERGY STAR scores. In short: size explains most of the energy use, and data quality explains most of the error. Thank you.



---

Le domande probabili con le risposte sono nel file `DISCORSI_E_DOMANDE.md` (domande 1–15 per la parte tecnica): valgono anche per questa versione.
