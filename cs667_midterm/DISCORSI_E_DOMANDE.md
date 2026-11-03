# Discorsi e domande — Random Forest (CS667 Midterm)

**Come usarlo.** I discorsi sono gli stessi testi che trovi nelle **note del relatore** di ogni slide (in PowerPoint: Visualizza → Normale, riquadro "Note"; in presentazione: Visualizzazione Relatore).
- Tecnica: ~460 parole ≈ **3,5 minuti**. Business: ~520 parole ≈ **4 minuti**.
- Se dovete stare in 15 minuti in tre, il business è un po' lungo: le frasi tra **[parentesi quadre]** si possono saltare.
- Consiglio per memorizzare in 2 giorni: non imparare parola per parola. Impara **la prima frase di ogni slide** e **i numeri** (sono nella tabella sotto); il resto lo dici con parole tue guardando la slide. Suona più naturale e, se ti blocchi, la slide ti aiuta.

## I numeri da sapere a memoria

| Numero | Cos'è |
|---|---|
| 50,000 | righe dell'estratto (2022–2023, niente 2024) |
| 47,025 | righe con energia valida |
| 138 / 125 | righe tolte con area < 100 ft² / di cui con area esattamente 1 ft² |
| 37,521 → 37,457 | training prima / dopo aver tolto i 64 record > 1,000 kBtu/ft² |
| 9,366 | edifici nel test set (mai puliti) |
| 6 → 87 | variabili → colonne dopo il one-hot encoding |
| 12.99M → 9.02M | MAE baseline → Random Forest (−30.6%) |
| 0.017 / 0.645 | R² su tutto il test / sui 9,353 edifici ≤ 1,000 kBtu/ft² |
| 1.26M | errore assoluto mediano |
| 13 → 52.5% | edifici estremi nel test → quota dell'errore totale |
| 71% / 12% | importanza della superficie / del tipo di edificio |
| 0.78 / 0.98 | correlazione superficie–energia / emissioni–energia |
| 73 | mediana kBtu per ft² |

---

## Discorso 1 — Technical

### Slide 1 — Random Forest Model  _(~11 s)_

Hi, I'm Livia. I'll present our first predictive model: a Random Forest that estimates how much energy a New York building uses in one year.

### Slide 2 — Problem and model setup  _(~38 s)_

This is a regression problem. Our target is site energy use in kBtu, and we use six building characteristics: area, property type, borough, year built, occupancy and number of buildings. We worked on a 50,000-record extract from NYC Open Data, covering 2022 and 2023; 47,025 records have a valid energy value. After one-hot encoding the categorical features, the six features become 87 columns. We chose Random Forest because it captures non-linear relationships, handles numerical and categorical data together, and doesn't need feature scaling.

### Slide 3 — Data quality before modeling  _(~48 s)_

Before modeling, we checked data quality. 125 buildings reported an area of exactly one square foot, so we removed the 138 records below 100 square feet. Then we split by property ID with GroupShuffleSplit: the same building can appear in both 2022 and 2023, and we didn't want it in training and test at the same time. Zero properties are shared. We also found records above 1,000 kBtu per square foot, more than ten times the median of 73. We removed the 64 in the training set, but kept the test set untouched, so the evaluation stays honest. All preprocessing is fitted on training data only.

### Slide 4 — Results: 30% lower error than the baseline  _(~29 s)_

Compared with a baseline that always predicts the median, the Random Forest reduces the mean absolute error from 13 to 9 million kBtu: about 30% better. But the R squared on the full test set is only 0.02. If we look at the 9,353 buildings below 1,000 kBtu per square foot, R squared rises to 0.65, and the median error is 1.26 million kBtu.

### Slide 5 — 13 buildings cause half of the error  _(~23 s)_

Why such a gap? Just 13 test buildings with extreme values produce 52.5% of the total error. In the actual-versus-predicted plot, most points follow the diagonal; the model overestimates very small values and underestimates the extreme ones. So the problem is concentrated in a few reports, which are probably wrong.

### Slide 6 — Building size drives the predictions  _(~24 s)_

Feature importance confirms what the heatmap shows: building area accounts for 71% of the model's decisions, and its correlation with energy use is 0.78. Property type follows with 12%. We excluded emissions and ENERGY STAR score from the features, because they are calculated from energy use itself: that would be data leakage.

### Slide 7 — Project management: Agile, three sprints  _(~37 s)_

We organized the work with an Agile approach in three two-week sprints, shown in this Gantt chart. First we chose the dataset and the problem statement together; then the EDA, the data cleaning and the two models ran in parallel; in the last sprint we built the slides and the business story. At the end of each sprint we reviewed the results together and adjusted the plan: for example, the outliers we found while modeling sent us back to data cleaning.


---

## Discorso 2 — Business

### Slide 1 — What the Model Means for NYC Buildings  _(~7 s)_

Now let's look at what this model means outside the notebook, and who can use it.

### Slide 2 — Who needs this model  _(~35 s)_

Four groups care about these results. The city, through the Department of Buildings and the Mayor's Office of Climate and Environmental Justice, enforces Local Law 84 and Local Law 97 and has to decide which buildings to audit first. Owners and managers want to know if their building uses more energy than similar ones, and how to avoid fines. Energy auditors need to know where to look first. [And tenants pay the bills and breathe the air.]

### Slide 3 — The data story in three steps  _(~35 s)_

Our data story has three steps. First, size explains most of a building's energy use: building area is 71% of what the model relies on. Second, what size does not explain is where waste can hide: a building that uses much more than predicted for its size and type is a candidate for an audit. Third, a few bad reports can distort everything: just 13 buildings out of more than 9,000 cause half of our error.

### Slide 4 — What we did with the data, in plain words  _(~38 s)_

Before trusting the data, we checked it, like a teacher who checks that homework is complete before grading it. Some buildings were recorded as one square foot, smaller than a closet, so we removed them. One senior home of 84,000 square feet reported 47 billion kBtu: that is 561,000 per square foot, when a typical building uses 73. We kept reports like this out of the training. And we made sure that no building was both in the study set and in the exam.

### Slide 5 — The model, explained simply  _(~51 s)_

How does the model work? Imagine 100 experts, each asking simple yes-or-no questions, like: is it bigger than 100,000 square feet? Is it a hotel? Then we average their answers. To evaluate it, we compared it with a simple rule: every building uses the typical amount. Our errors are 30% smaller, on buildings the model had never seen. That test protects us from overfitting: a student who memorizes last year's exam and fails on new questions. Underfitting is the opposite: a student who didn't study at all. And a bad model has a real cost: a false alarm wastes audit money, while a missed building keeps its emissions and avoids LL97 fines.

### Slide 6 — Scope, time, team and risks  _(~36 s)_

Our scope was NYC benchmarking data for 2022 and 2023, predicting yearly energy use from six building characteristics. Three people worked for about six weeks in Agile sprints, following the CRISP-DM steps [: business understanding, data understanding, preparation, modeling and evaluation]. The main risks are errors in self-reported data, a sample that is not random, too few features, and the model being used as proof instead of as a guide. For each one we have a mitigation, shown in the table.

### Slide 7 — Recommendations  _(~32 s)_

So we recommend three things. First, check reports when they are submitted, so impossible values never enter the data. Second, use the model as a screening tool, not as a punishment: rank the buildings that use more than predicted and audit those first. Third, retrain it on the full dataset with richer features. Size tells us how much a building should use; the gap tells us where to look. Thank you.


---

## Domande probabili — parte tecnica

**1. Why Random Forest and not linear regression?**
Energy use doesn't grow in a straight line with every feature, and we have categorical variables like property type. A Random Forest captures non-linear relationships and interactions, works with numerical and one-hot encoded features together, and doesn't need scaling. Averaging 100 trees also makes it more stable than a single decision tree.

**2. Your R² is 0.017. Isn't the model useless?**
No. R² is dominated by 13 extreme buildings that cause 52.5% of the error: one error of 41 billion kBtu weighs more than thousands of normal buildings. On the 9,353 typical buildings R² is 0.645, and the MAE is 30% lower than the baseline. The low R² mainly tells us about data quality problems.

> *In italiano:* l'R² è un voto da 0 a 1 su quanto il modello spiega le differenze tra edifici. Guarda gli errori al quadrato, quindi pochi errori enormi (i 13 record assurdi) lo fanno crollare, come un "−1000" scritto per sbaglio che rovina la media di una classe.

**2b. What does R² mean, in simple words?**
R squared is like a grade from 0 to 1: it shows how much of the difference between buildings the model can explain. 0 means no better than giving the same number to every building; 1 means perfect. Without the 13 impossible records, our R² is 0.65: the model explains about two thirds of the differences.

**3. Why didn't you remove the extreme values from the test set too?**
To keep the evaluation honest. In the real world the model will also receive wrong reports, so the test set must look like real data. We removed them only from training, so the model doesn't learn from them, and we report results both with and without them.

**4. Why 1,000 kBtu per sq ft? Why 100 sq ft?**
The median is 73 and the 99th percentile about 320, so 1,000 is more than ten times a typical building. The worst case is a senior home with 561,000 kBtu per sq ft, which is physically impossible. For area, 125 of the 138 records below 100 sq ft are exactly 1 sq ft, a placeholder value. Both thresholds remove less than 0.3% of the data.

**5. Why GroupShuffleSplit?**
The same building can appear in 2022 and 2023 with almost identical characteristics. With a random split, the model could see a building in training and be tested on the same building, which would make results look better than they are. We split by property ID and checked: zero shared properties.

**6. Why didn't you use emissions or ENERGY STAR score as features?**
Emissions are almost the same as energy use, with a correlation of 0.98, because they are calculated from it. It's like kilometers and miles: the same thing, in a different unit. If we gave emissions to the model, we would give it the answer, so it wouldn't really learn anything. This is called data leakage. For the same reason, we didn't use the ENERGY STAR score, because it is also calculated from energy use.

> *In italiano:* le emissioni sono calcolate come energia × un numero fisso, quindi sono l'energia "tradotta" in tonnellate di CO₂. Darle al modello vorrebbe dire dargli la risposta.

**6b. How did you leave them out?**
We chose only six features as model inputs: building area, property type, borough, year built, occupancy and number of buildings. Emissions and ENERGY STAR score were never in that list, so the model never sees them. We only showed them in the heatmap, to explain why using them would be data leakage.

> *In italiano:* nel notebook, allo Step 4, la lista `features` contiene solo 6 colonne su 265. Le emissioni e l'ENERGY STAR score non ci sono: non c'era niente da togliere, bastava non metterle.

**7. Why is the baseline the median and not the mean?**
The mean is pulled up by a few huge values; the median represents a typical building. It's the simplest reasonable guess, and a model must beat it to be useful.

**8. Why do you show MAE and not only RMSE?**
RMSE squares errors, so a few huge mistakes dominate it (427 million). MAE treats every error the same and is easier to explain: "on average we are off by 9 million kBtu". The median error, 1.26 million, describes a typical building.

**9. Is feature importance reliable? Does area *cause* energy use?**
Feature importance shows what the model relies on, not causality. Impurity-based importance can also favor numerical features with many values. But here it agrees with the correlation heatmap (0.78), and it makes physical sense. A more robust check would be permutation importance on the test set.

**10. Did you tune hyperparameters? Did you try a log transformation?**
Yes, in an earlier version. Randomized search with grouped cross-validation chose max depth 10, but it was slightly worse on the test set; a log-transformed target improved MAE by about 2% but lowered R². The gains were small, so we kept the simpler model with 100 trees.

**11. What are the points on the left of the actual vs predicted plot?**
Buildings that reported zero energy use. The model predicts a normal value for them, so it overestimates. Zero energy for a whole year is suspicious too; investigating or removing those records is a next step.

**11b. How do you read the actual vs predicted plot?**
Each dot is a building. If the prediction were perfect, the dot would be on the red line. Most buildings are close to the line, so the model works well for typical buildings. For buildings that use very little energy, it predicts too much; for the few buildings with huge values, it predicts too little. The model pulls extreme values toward the middle.

> *In italiano:* sopra la linea = previsione troppo alta (overestimate), sotto = troppo bassa (underestimate). Il modello fa una media, quindi "avvicina" gli estremi ai valori normali.

**12. How do you know you're not overfitting?**
We evaluate only on buildings the model never saw, and they are separated by property ID. The Random Forest averages 100 trees, which reduces overfitting. A next step is to compare training and test scores directly, or plot a validation curve.

**13. Why only 50,000 records? Is the sample representative?**
To keep loading and training manageable. It's not random: the API returns records in its own order, so it covers 2022 and 2023 but not 2024. Results describe 2022–2023, and the next step is retraining on the full dataset.

**14. How did you handle the missing boroughs?**
With the most frequent value, inside the pipeline, fitted on training data only. Borough has only 2.3% importance, so the impact is small. An improvement would be recovering the borough from the BBL code, whose first digit identifies the borough.

**15. What does "after one-hot encoding they become 87 columns" mean? Why 87?**
One-hot encoding turns each category into its own column with 0 or 1, because the model only works with numbers and categories have no natural order. If we wrote Manhattan = 1, Brooklyn = 2, Queens = 3, the model would think Queens is "bigger" than Manhattan, which makes no sense. Our 4 numerical features stay as they are, borough becomes 5 columns and property type becomes 78, so 6 features become 87 columns: 4 + 5 + 78 = 87.

> *In italiano:* ogni categoria diventa una colonna con 1 se l'edificio appartiene a quella categoria e 0 se no ("one-hot" = in ogni riga c'è un solo 1 acceso). Esempio: un edificio a Queens ha 1 nella colonna QUEENS e 0 nelle altre quattro dei quartieri.

**15b. What do you mean by "Random Forest doesn't need scaling"?**
Scaling means putting all features on the same range, for example from 0 to 1. Models based on distances or weights, like linear regression or K-means, need it, because building area goes up to millions of square feet while occupancy goes from 0 to 100, and the bigger numbers would dominate. A decision tree only asks yes/no questions like "is the area bigger than 50,000 square feet?". Scaling changes the numbers but not their order, so the tree finds exactly the same splits. That's why we didn't scale.

> *In italiano:* scalare = mettere tutte le variabili sulla stessa scala (es. da 0 a 1). Serve ai modelli che fanno calcoli con le distanze o i pesi, non agli alberi, che chiedono solo "è più grande o più piccolo di…?": l'ordine dei valori non cambia, quindi le risposte nemmeno.

**15c. Why random_state = 42?**
Random Forest and the train-test split use randomness. Setting random_state fixes it, so every time we run the notebook we get exactly the same results, and anyone can reproduce them. The number 42 has no special meaning: any number works. It's just a common convention among programmers.

> *In italiano:* fissa il "caso", così i numeri sono sempre uguali a ogni esecuzione. Il 42 è una battuta tra programmatori (dalla *Guida galattica per autostoppisti*): va bene qualsiasi numero, purché sia sempre lo stesso.

**15d. Doesn't one-hot encoding create too many columns?**
For a Random Forest, 87 columns is not a problem: each tree only looks at a random subset of features at each split. With many more categories, we could group the rare property types into an "Other" category to reduce the number of columns.

## Domande probabili — parte business

**16. Who would actually use this?**
First the city, to decide which buildings to audit under Local Laws 84 and 97. Then owners and energy auditors, to compare a building with what's expected for its size and type.

**17. What is Local Law 97?**
A NYC law that sets carbon emission limits for most buildings over 25,000 sq ft, starting in 2024. Buildings above the limit pay fines, so knowing which buildings use more energy than expected has a direct financial value. Local Law 84 is the one that requires buildings to report their energy and water use every year: that's our dataset.

**18. What happens if the model is wrong?**
Two types of mistakes. A false alarm sends an auditor to an efficient building: wasted time and money. A missed building keeps its high energy use hidden until it faces fines. That's why we recommend using the model only to prioritize audits, not as proof to fine anyone.

**19. Can you trust self-reported data?**
Not completely, and that's one of our findings: impossible values like 1 sq ft buildings exist. Our first recommendation is to check reports at submission with simple rules, which is cheap and would remove most of the extreme errors.

**20. Is it fair to all boroughs and building types?**
Borough has very little influence on predictions (2.3%), but property types with few records are predicted less reliably. Before real use, we would check the errors by type and borough.

**21. Explain overfitting with an example.**
A student who memorizes last year's exam gets a perfect score on those questions but fails new ones: that's overfitting. A student who didn't study fails everything: that's underfitting. We test the model on buildings it has never seen, like a new exam.

---

## Da sistemare nel notebook prima di martedì
- **Markdown 22:** scrivi "42.7 billion kBtu", ma il valore è 4.727914e+10 = **47.3 billion** (e "almost 9,000 times" → "about 10,000 times" la mediana). Errore mio: l'avevo scritto anch'io nella guida.
- **Markdown dello Step 2:** manca la nota sul campione da 50.000 righe (te l'avevo preparata).

## Da adattare nelle slide
- **Gantt (slide 7 tecnica):** settimane, "Member 1" e "Member 3" sono segnaposto. Mettete i nomi veri e le settimane reali, e usate lo stesso Gantt in tutte e tre le presentazioni.
- **"About 6 weeks"** (slide 6 business): cambialo se il progetto è durato diversamente.
