# Abstract

Phishing remains one of the most common attack vectors against end users, and existing defences provide especially poor coverage in Hebrew. This project builds a bilingual (English and Hebrew) phishing detector that runs as a Chrome extension on top of Gmail and produces a colour-coded risk badge together with a short, human-readable explanation. The detector is a hybrid system: a fine-tuned XLM-RoBERTa multilingual encoder produces a calibrated probability for each email, and a hand-written rule layer (`rule_wrapper.py`) adds explainable security checks for suspicious URLs, login forms, mailing-list and quoted-thread detection, and Hebrew-specific phishing patterns. The model is trained on a bilingual corpus assembled from public datasets (Kaggle phishing, Enron, SpamAssassin), supplemented with machine-translated and native Hebrew samples. Calibration is performed with isotonic regression on an external hold-out, and the decision threshold is tuned against an asymmetric `1 × FP + 10 × FN` cost function. On a real-mail evaluation set of 894 emails the final system reaches F1 = 0.773 with 90.4% recall; on a Hebrew test set it reaches F1 = 0.878, with Hebrew recall improving from 71.1% to 80.0% after the Hebrew-specific adjustments. The complete system runs in under a second on a developer laptop with no third-party network call on the inference path.

---

# Introduction

Phishing is one of the most common and most damaging forms of cyberattack today. According to public security reports, the majority of successful data breaches begin with a phishing email, and the attacks themselves have become increasingly difficult to recognise: the messages use professional design, real brand logos, and language that closely imitates normal correspondence. Built-in email defences (such as spam filters or Gmail's safe-browsing warnings) catch many of these messages, but they are not perfect, and Hebrew-language phishing in particular receives much less protection than English.

This project aims to build a practical, usable phishing-detection system focused on two requirements that are often missing from existing tools: **bilingual coverage** (English and Hebrew) and **clear, explainable warnings** for the end user. The system runs as a Chrome extension that examines emails directly inside Gmail and shows the user a colour-coded badge (`safe`, `warning`, or `danger`) together with a short explanation of why the email looks suspicious.

The detection itself is built around a fine-tuned multilingual neural model (`xlm-roberta-base`) wrapped in a layer of rule-based security checks. The neural model is responsible for understanding the language and intent of the email, while the rule layer adds explicit checks for technical phishing signals such as suspicious URLs, login forms, and language-specific phishing patterns. This **hybrid neural-and-rule** design is the central technical idea of the project: it combines the flexibility of a learned model with the predictability and transparency of hand-written rules.

This report (Chapters 2 and 3) describes the methodology behind the model — the data, the training approach, the evaluation strategy, and the choices we made along the way — and then the implementation, the experimental results, and the challenges we encountered during development.

---

# Related Work

Existing defences against phishing fall into three broad categories.

The first is **rule-based and reputation-based filtering**, deployed today by all major mail providers. Google's safe-browsing layer, Microsoft Defender for Office 365, and commercial tools such as Mimecast and Proofpoint combine block lists, URL reputation databases, and hand-written heuristics. These systems are fast and have very low false-positive rates on well-known phishing, but they depend on the URL or domain being already known and can be defeated by a freshly registered domain. They also offer very limited Hebrew-language coverage.

The second is **learned text classification**. Academic work since the late 2010s has applied LSTM, BERT, and more recently large-language-model-based detectors to phishing text. These models capture semantic patterns the rules cannot enumerate (urgency, social-engineering tone, paraphrased credential requests). However, almost all of this work is English-only, and most reported results use clean academic datasets that look very different from real inbox traffic.

The third is **multimodal detection**, which combines the email text with screenshots, DOM trees, and URL embeddings. Recent papers report modest accuracy gains over text-only models but require significantly more compute at inference time.

This project sits in the second category, with two deliberate departures from the typical setup. First, we use a multilingual encoder (XLM-RoBERTa) and explicitly target Hebrew alongside English, which existing tools rarely do. Second, we keep a hand-written rule layer on top of the learned model, rather than relying on the model alone, in order to make every verdict auditable and to compensate for the model's known weaknesses on out-of-distribution Hebrew text. A more detailed survey of the literature is provided in the separate Research chapter.

---

# Threat Model

This section makes explicit what kinds of attacks the system is designed to detect, what kinds it is not, and what assumptions it makes about the user and the operating environment.

**In scope.** The system targets *credential phishing* delivered by email — messages whose goal is to trick the user into entering a username and password, payment details, or another credential into an attacker-controlled page. This includes brand impersonation (fake login pages for Spotify, Gmail, banks, government services), urgency-based social engineering ("your account will be suspended"), and Hebrew-language equivalents of the same patterns. The decision is made on the body text the user can actually see in Gmail, and the verdict is shown back to the same user in their inbox.

**Out of scope.** The system does not attempt to detect:

* **Malware attachments.** The extension looks at the rendered body, not at attachments; any payload delivered as a file is the responsibility of the user's antivirus and the mail provider's attachment scanning.
* **Business email compromise (BEC).** Attacks in which a real (compromised) executive account is used to instruct a finance department to wire money rely on contextual trust signals the model cannot see from text alone.
* **Voice or SMS phishing.** These channels are not exposed to the extension.
* **URL-only phishing where the body is empty.** The model needs body text. A pure malicious-link message in an otherwise empty email is delegated to the URL-reputation layers already provided by the browser and the mail client.

**Assumptions.** The system assumes that the email body delivered to the model is the same body the user reads (Gmail's safe-browsing rewrites of URLs are visible in the rendered DOM); that the user is willing to accept a small number of false positives in exchange for high recall on real phishing (the asymmetric cost function makes this explicit); and that the extension is running on a machine where the Flask API is reachable on localhost. The system does not assume access to message headers, SPF/DKIM results, or the user's mailbox metadata.

---

# Chapter 2 — Methodology

Chapter 2 covers the choices we made before any training code was written, and the reasons behind them. Chapter 3 covers what we actually ran and what the numbers came out to. The split is deliberate: if we swapped our dataset tomorrow for a different phishing corpus, almost everything in Chapter 2 should still apply, while almost everything in Chapter 3 would change.

---

## 2.1  Problem Setting and Task Definition

We treat phishing detection as binary text classification over the body of an email. The input is a single UTF-8 string — the rendered body, after the user's mail client has stripped the MIME envelope and turned the HTML into plain text. The output is a label in `{legit, phish}` together with a probability `p_phish ∈ [0, 1]` that the extension can map to a risk level.

There were three other formulations we could have taken, and it is worth saying briefly why we rejected each one.

URL-only and header-only detection make up a large slice of the phishing literature, and the signals they use (the URL string, the `Received:` chain, SPF/DKIM results) really are informative. The problem is availability at the point where our system runs. Gmail does not expose the original SMTP headers to a content script, and the URLs the user sees in the rendered page may already have been rewritten by Google's safe-browsing layer. The body text, on the other hand, is exactly what the user reads and exactly what the extension can pull off the page.

Multimodal systems combine the text with screenshots and DOM trees and report modest gains in the recent literature. We did not go this route because the deployment cost is steep: image encoders are an order of magnitude larger, want a GPU at inference time, and add tens to hundreds of milliseconds of latency. For an MVP that has to respond in under a second on a single developer machine, the gain does not pay for itself.

Pure rule-based detection is the opposite trap. Regular expressions catch the obvious cases — "verify your account immediately" — but fall apart on paraphrase, on imperfect Hebrew, and on anything an attacker has bothered to reword. A learned model picks up semantic patterns the rules cannot enumerate.

So body-text classification sits at the intersection of what is available to us at inference and what carries enough signal to be worth modelling. We keep the label binary because the downstream consumer needs a yes/no decision, and we keep the probability around it because the UI maps it to a three-level badge (`safe`, `warning`, `danger`) and because the operating point can then be re-tuned without retraining the model.

---

## 2.2  Properties of XLM-RoBERTa Relevant to Fine-Tuning

The Research chapter already lays out why we picked `xlm-roberta-base` over mBERT, mT5, AlephBERT/HeBERT, and the various 7B open LLMs we considered. What we add here are two narrower technical points about XLM-R that directly shaped the fine-tuning recipe in §3.7.

The first is what XLM-R inherits from RoBERTa. The original BERT pre-training used a fixed mask pattern, relatively small batches, and a Next Sentence Prediction objective on top of masked language modelling. RoBERTa changed all three: masking is re-sampled at every epoch (so the model sees many more masked positions across training), the batches are much larger and the training is longer, and Next Sentence Prediction is dropped entirely after later analysis showed it was not helping. XLM-R adopts all of those changes for its multilingual training, which is why an XLM-R encoder produces noticeably stronger contextual representations than a BERT-Base encoder of the same parameter count — and that improvement carries through to downstream classification after fine-tuning.

The second is the size/cost trade-off between the *base* and *large* variants. `xlm-roberta-base` has about 270 M parameters and a checkpoint of roughly 1.1 GB; a forward pass over a 512-token input runs in 50–150 ms on a single consumer GPU and still fits inside a second on CPU. `xlm-roberta-large` (~550 M parameters) gives roughly one F1 point more on most benchmarks, but it doubles both the latency and the memory footprint. Our system has to run on a developer laptop, behind a local Flask API, and reply to a browser extension fast enough that the user does not notice — so *base* is the right operating point. If the project ever moves to a server with a GPU pool, swapping in *large* is essentially a one-line change.

---

## 2.3  Transfer Learning and Fine-Tuning

The two-stage pre-train / fine-tune paradigm is standard, but the details of what each stage updates matter for the choices in §3.7.

The first stage was done by Facebook AI Research, not by us. The `xlm-roberta-base` checkpoint comes out of Masked Language Modelling on CommonCrawl-100: a random 15% of input tokens are replaced with `[MASK]`, and the encoder is trained to predict the original token. No human labels are involved — the supervision comes from the text itself. By the time we pick up the checkpoint, the encoder already knows English grammar, Hebrew morphology, common collocations, named entities, and the surface form of email text, all without ever having seen a phishing label.

The second stage is what we do. We attach a small two-class linear head to the encoder's `[CLS]` representation and train end-to-end on the labelled phishing/legit corpus with cross-entropy loss. The head is randomly initialised, the encoder weights start from the pre-trained checkpoint, and both are updated together.

Two design questions come up here that are easy to get wrong.

The first is whether to update the encoder along with the head, or to freeze the encoder and only train the head ("linear probing"). Linear probing is faster and uses less GPU memory, but it locks the phishing decision into whatever directions the pre-training objective happened to make linearly separable. Updating the whole encoder lets the model reshape its internal representation around the downstream task, and for modestly-sized text classifiers that is the established best practice. We do full fine-tuning.

The second is the learning rate. The encoder was pre-trained with a small effective learning rate over hundreds of billions of tokens. Hit it now with a learning rate that is too large and the encoder forgets its general language knowledge in the first few hundred steps — catastrophic forgetting. The community has converged on roughly `2e-5` for fine-tuning Transformer encoders on classification tasks, and that is the value we use in Chapter 3.

---

## 2.4  Dataset Design

A model is only as good as the data it learns from. Before describing how the data is collected and processed in Chapter 3, it is important to explain what kind of data this project needed and why we chose the sources we chose.

The dataset had to meet four practical requirements.

The first is **bilingual coverage**. The model needs to handle both English and Hebrew, because the browser extension is meant to work for users who read email in either language. A dataset that contained only English would leave Hebrew users effectively unprotected.

The second is **realistic legitimate email**, not just clean text. If the "legitimate" examples are short, well-edited news articles, the model learns to tell phishing apart from clean writing instead of telling phishing apart from real inbox traffic. Real inboxes are full of automated notifications, marketing emails, mailing-list threads, and forwarded conversations, and the model has to see those during training.

The third is **permissive licensing and clear ethics**. This is a research project that may be shared openly, so every source has to be either public, released for research, or contributed by the authors themselves. No third-party users are involved.

The fourth is **a size we can actually train on**. The model is fine-tuned and re-tuned on a single laptop. A dataset of millions of emails would be impossible to work with on this hardware, while a few hundred examples would be far too small. The right scale is in the range of thousands to tens of thousands of emails per language.

Based on these requirements, we built the corpus from four different sources, each filling a different role.

**Kaggle phishing email dataset (English).** This is the main source of English phishing and English legitimate examples. It is permissively licensed, large enough for fine-tuning, and contains the typical patterns of phishing emails — credential requests, urgency, fake brand impersonations, and so on. These are the patterns the model most needs to recognise.

**Enron and SpamAssassin corpora (legitimate English).** These provide what the Kaggle dataset cannot: examples of real everyday email — internal company messages, mailing-list threads, automated notifications, and normal personal correspondence. They make the "legitimate" class actually look like a real inbox, instead of a clean collection of news-like text. This matters because phishing detection in practice means separating phishing from ordinary inbox noise, not from polished writing.

**Machine-translated Hebrew samples (MarianMT).** Native Hebrew phishing data is rare. To give the model at least some exposure to Hebrew, we translated 200 phishing and 200 legitimate English emails into Hebrew using a public translation model (`Helsinki-NLP/opus-mt-en-he`). This is a partial solution: translated text does not look exactly like Hebrew written by real people, but it gives the model far more Hebrew context than it would have otherwise.

**`extra_he.csv` — native Hebrew samples.** This is a small but important set of genuine Hebrew phishing and legitimate emails contributed by the authors. Although it is the smallest source in the corpus, it is the most valuable for Hebrew performance, and it is the reason the Hebrew-specific adjustments described in Section 3.13 are effective at all.

We also considered other options and decided against them.

We did not collect emails directly from real users' inboxes. The privacy issues are obvious, and even with user consent the resulting dataset would be hard to share or reproduce, which would conflict with the research goals of the project.

We did not rely on a single source. Using only one dataset would have hidden the model's blind spots — the model would have learned the patterns of that specific dataset, rather than learning phishing in general.

We did not skip Hebrew support due to data scarcity. The fact that Hebrew has fewer public resources is exactly why this kind of tool is needed in Hebrew. The combination of translated samples and a small native set is imperfect, and Section 3.17 lists this as one of the main limitations, but the alternative — an English-only model — would have made the browser extension useless for a large part of its intended users.

In summary, the dataset is bilingual, mixes synthetic and native sources, includes both clearly phishing and realistically mundane legitimate emails, and is built entirely from materials that are safe to use and share. Every metric reported later in this document is computed on top of this corpus.

---

## 2.5  Evaluation Methodology

In this project, we do not rely only on raw accuracy, because accuracy can be misleading in phishing detection.

The first reason is class imbalance. In a real inbox, most emails are legitimate, and only a small percentage are phishing attempts. Therefore, a model that predicts "legitimate" for every email could still achieve high accuracy, but it would completely fail at detecting phishing emails.

The second reason is that not all mistakes have the same cost. A False Negative means that a phishing email was classified as legitimate, which can expose the user to security risks. A False Positive means that a legitimate email was classified as phishing, which is less dangerous but still problematic. If the system warns too often, users may start ignoring the warnings.

For this reason, we evaluate the model using three main metrics:

**Precision** — measures how many of the emails flagged as phishing were actually phishing. High precision means the system does not create too many false alarms.

**Recall** — measures how many of the real phishing emails were successfully detected. High recall means the system catches most phishing attempts.

**F1-score** — combines precision and recall into one value. We use it as the main metric for comparing models, because it balances between catching phishing emails and avoiding unnecessary warnings.

In addition, we use an asymmetric cost function: `1 × FP + 10 × FN`. This means that a missed phishing email is treated as ten times more serious than a false alarm. This reflects the goal of the project: catching dangerous phishing emails is more important, but the number of unnecessary warnings still needs to stay reasonable.

Three additional points are important in our evaluation.

The first is **hold-out evaluation**. We do not want to test the model only on data that is too similar to what it already saw during training. Therefore, we keep separate hold-out sets, described later in Section 3.9, and use them as a better estimate of how the model may perform on new emails.

The second is **calibration**. The model outputs a phishing probability, but this probability is not always perfectly reliable. For example, a score of 0.99 does not always mean that the email is truly phishing with 99% certainty. This matters because the browser extension uses this probability to decide whether to show a safe, warning, or danger badge. Therefore, we measure calibration using Expected Calibration Error (ECE) and Brier score, and then apply a post-processing calibration step, described later in Section 3.10.

The third is **group-based splitting**. Sometimes the same email, or a very similar version of it, can appear more than once in the dataset. If one copy is placed in the training set and another copy is placed in the validation or test set, the model may appear better than it really is. To avoid this, we split the data by groups instead of individual rows. Each email group stays fully inside one split, which helps prevent information leakage between training and evaluation.

---

## 2.6  Hybrid Neural and Rule-Based Inference Approach

A pure neural classifier can understand the meaning of the email text and detect phishing patterns written in different ways. However, it also has limitations: it does not clearly explain why an email was flagged, it may be less reliable on text that is different from the training data, and it may miss technical warning signs that are easier to detect with rules, such as suspicious domains, unusual URLs, or login forms.

A pure rule-based system has the opposite problem. It can catch obvious cases, such as suspicious links or common phishing phrases, but it cannot fully understand the intent of the email. It may also create false alarms when a legitimate email uses words such as "verify" or "account".

For this reason, we use a hybrid approach. The neural model produces a phishing probability based on the email text, while the rule-based layer adds extra checks based on clear security indicators. These checks include suspicious URLs, login-form detection, phishing-related keywords, Hebrew-specific patterns, and cases where the email is part of a mailing list or a quoted thread.

This combination makes the system more practical: the neural model handles the semantic meaning of the email, while the rules add explainable and controllable security checks. This hybrid design is implemented in `rule_wrapper.py` and explained in detail later in Section 3.14.

---

## 2.7  Iterative Improvement Loop (Active-Learning Flavour)

A model trained once and never updated drifts. Attackers adapt, brands change, the language of legitimate email shifts under it. Instead of pretending the model is final, we plan for repeated correction rounds and bake that into the methodology:

```
       deploy  →  collect real mail  →  run classifier  →  log errors
          ↑                                                     │
          │                                                     ▼
   redeploy ←  fine-tune on corrections  ←  label the errors
```

Three things are worth pointing out about this loop. It targets the model's own weaknesses, because per-sample, the data the model was wrong on is the most informative training data we have — random extra data helps only marginally by comparison. It decays the attacker's advantage: new vocabulary shows up in next round's training set. And it creates a methodological risk that we have to be honest about — the dataset we mine errors from and the dataset we evaluate on become partially the same, which biases the headline metric upward. §3.12 and §3.16 carry an explicit caveat about this.

---

## 2.8  Ethics, Data, and Reproducibility

The corpus comes from three places, each chosen so the legal and ethical position is clean. The Kaggle phishing email dataset (`naserabdullahalam/phishing-email-dataset`) is a permissively-licensed public research dataset and forms the English half of the corpus. The Enron corpus and the SpamAssassin public corpus are foundational email-research datasets — Enron was released as part of legal proceedings, and SpamAssassin has been distributed for research since the early 2000s. On top of those we use a small set of real phishing samples from public reporting feeds plus author-contributed Hebrew samples in `extra_he.csv`. Nothing was collected from third-party users without consent, and no PII was preserved beyond what the original public sources already contained.

For reproducibility we fix the random seed to 42 in every place randomness can affect the split: dataset preparation (`prep_dataset.py`, `Random(42)`), the external hold-out carve-out (`external_hold_out.py`), and the 1% and 5% stress slices (`prepare_holdout_1pct.py`, `prepare_holdout_5pct.py`). The HuggingFace `Trainer` also defaults to seed 42. Together, these make the train/valid/hold-out partition reproducible: running the pipeline again on the same inputs produces the same partition.

Beyond the question of where the data comes from, three further ethical points are worth flagging.

**Misuse risk.** A neural model that has learned to recognise phishing has, in some sense, also learned to *write* phishing. We do not release the trained weights publicly, and any future release should be paired with a usage-restriction licence. The rule wrapper, in contrast, is harmless on its own.

**User privacy.** The browser extension reads only the body of the email that is currently open in Gmail; it does not access the user's address book, message metadata, attachments, or other tabs. The text is sent exclusively to a local Flask API on `localhost`; no third-party network call is made on the inference path, and no email content leaves the user's machine. A production deployment that moves the API off-machine would need a corresponding privacy review.

**What happens when the model is wrong.** A false positive shows the user a warning on a legitimate email. The badge is non-blocking — the user can still read and reply to the message — so the worst-case outcome is annoyance and a small loss of trust in the warning system. A false negative, by contrast, leaves the user fully exposed; this is why the asymmetric cost function penalises FN ten times more heavily than FP, and why every Hebrew-specific adjustment in §3.13 pushes in the recall direction.

---

# Chapter 3 — System Implementation and Evaluation

> **Scope note.** Chapter 3 is in three blocks. Training (§3.5–§3.9) builds, fits, and validates the classifier. Post-training refinement (§3.10–§3.13) covers calibration, threshold optimisation, error-driven fine-tuning, and language-aware adjustments. Hybrid inference and deployment (§3.14–§3.15) covers the rule wrapper, the API, and the extension. The "why" for these choices is in Chapter 2; what follows is what was actually implemented and measured.

### System Architecture Overview

Five components participate in every verdict:

```
   email body  →  Flask API   →  classifier         →  rule wrapper      →  badge in Gmail
                  (api_server)   (XLM-R + calib)        (rule_wrapper)        (extension)
```

The flow is intentionally synchronous and runs entirely on a single machine. (1) The Chrome extension reads the rendered body of the open email from Gmail's DOM. (2) It sends the text to a local Flask API (`api_server.py`) over an HTTP POST to `localhost:5000`. (3) The classifier — fine-tuned XLM-RoBERTa followed by the isotonic calibrator (`calibrator.joblib`) — produces a calibrated `p_phish` value. (4) The rule wrapper (`rule_wrapper.py`) takes that probability and combines it with the rule-based checks (suspicious URLs, login forms, mailing-list and news-article detection, Hebrew-specific patterns) to produce a final label, risk level, and human-readable reason. (5) The extension renders the verdict as a colour-coded badge (`safe`, `warning`, or `danger`) on top of the open email, together with a "Why?" drawer that displays the reason from step (4). No part of the inference path makes a network call outside the local machine, so the full email body never leaves the user's computer.

The remainder of the chapter walks through each component in detail, starting from the problem formulation and the data, then training, post-training refinement, hybrid inference, and finally deployment.

## 3.1  Problem Formulation (Concrete)

* **Input.** Raw email body text, UTF-8, mixed English and Hebrew, up to 512 sub-word tokens after tokenisation. Anything longer is truncated; anything shorter is padded.
* **Output.** A label in `{legit, phish}`, a calibrated probability `p_phish ∈ [0, 1]`, and a UI risk level in `{safe, warning, danger}`.
* **Operational constraints.** A single consumer GPU (with a CPU fallback) for both training and inference; near-real-time responses from a Flask API serving a Chrome extension; no third-party network call on the inference path.

## 3.2  Initial Dataset Construction — `step1_prepare_data.py`

The first script in the pipeline assembles a bilingual phish/legit corpus from three independent sources and writes one `.txt` file per email under `data/<lang>/<class>/`.

The English half comes from the Kaggle dataset, downloaded with the Kaggle CLI, unzipped into `tmp/`, and split row-by-row out of its CSV (`text_combined`, `label`) into individual files:

```python
for i, row in df.iterrows():
    stem    = f"mail_{i}"
    cls_dir = OUT_ROOT / "english" / ("phish" if row.label == 1 else "legit")
    (cls_dir / f"{stem}.txt").write_text(str(row.text_combined), encoding="utf8")
```

Writing one email per file rather than keeping the corpus in a single CSV does two things. It survives the long, multi-line, sometimes malformed HTML bodies that phishing emails contain (CSV escaping does not), and it makes the later group-based split trivially addressable by filename stem.

The Hebrew half has two sources. The first is machine translation: 200 phishing and 200 legitimate English emails are translated to Hebrew with Helsinki-NLP's `opus-mt-en-he` MarianMT model.

```python
model_name = "Helsinki-NLP/opus-mt-en-he"
tok   = MarianTokenizer.from_pretrained(model_name)
model = MarianMTModel.from_pretrained(model_name, use_safetensors=True)

def translate(txt: str) -> str:
    batch = tok([txt], return_tensors="pt", truncation=True, max_length=512)
    out   = model.generate(**batch, max_length=512)
    return tok.decode(out[0], skip_special_tokens=True)
```

This is a quick way to inject synthetic Hebrew supervision into the corpus. Its main limitation — translation artefacts that do not match the way native Hebrew phishing actually reads — is acknowledged later in §3.17.

The second Hebrew source is `extra_he.csv`, which contains genuine Hebrew-language phishing and legitimate samples and is written out as `he_extra_*.txt` under `data/hebrew/`. These are the most valuable Hebrew samples in the corpus and the reason the Hebrew adjustments in §3.13 work at all.

Once all three sources are written out, every file stem is mapped to a unique `group_id` in `data/groups.json`. English originals and their Hebrew translations are intentionally assigned *different* group IDs in this implementation — a choice we revisit in §3.17 — but the registry itself is the foundation of the leakage-safe split in §3.4.

## 3.3  Real-Mail Collection Pipeline

In parallel with the static corpus we built a second, independent corpus of real emails. `collect_real_mail.py`, `collecting_real_data.py`, and `validate_real_mail.py` together pull samples from Enron, the SpamAssassin public corpus, and live phishing feeds, validate that each one is well-formed UTF-8 text in the target languages, and write the result to `real_mode/real_mail.csv` (N = 894).

This real-mail corpus plays two roles. It is the source of corrections that feed the fine-tuning rounds in §3.12, and it is the closest analogue we have to deployed inbox traffic, which makes its metrics in §3.16 our headline numbers. The fact that it plays both roles at once is the source of the evaluation-contamination risk we keep flagging in §3.12 and §3.16.

## 3.4  Data-Leakage Prevention — Group-Based Split

`prep_dataset.py` builds a HuggingFace `DatasetDict` from the file tree under `data/` and the registry in `data/groups.json`. The important detail is that the train/valid split is taken over groups, not rows:

```python
rng = random.Random(42)
unique_groups = list(set(group_ids))
rng.shuffle(unique_groups)

valid_groups_size = int(len(unique_groups) * 0.10)
valid_groups      = set(unique_groups[:valid_groups_size])
train_groups      = set(unique_groups[valid_groups_size:])

train_idx = [i for i, g in enumerate(group_ids) if g in train_groups]
valid_idx = [i for i, g in enumerate(group_ids) if g in valid_groups]
```

`check_split.py` then programmatically asserts that `train_gids ∩ valid_gids = ∅`. It is a two-line script, but it is the only thing standing between us and a future refactor that quietly reintroduces leakage. On top of this in-file validation set, `external_hold_out.py` carves a further ~8% of groups out of `data/` into `data_holdout/` *before* tokenisation. The training script never sees that hold-out, and it is what §3.10's calibrator and §3.11's threshold sweep are fit on.

## 3.5  Model Selection — XLM-RoBERTa

We instantiate the standard HuggingFace classification head on top of `xlm-roberta-base`:

```python
from transformers import XLMRobertaForSequenceClassification

model = XLMRobertaForSequenceClassification.from_pretrained(
    "xlm-roberta-base", num_labels=2
)
```

`XLMRobertaForSequenceClassification` is the HuggingFace wrapper that attaches a two-class linear head to the encoder's `[CLS]` representation and makes the whole thing `Trainer`-compatible. The rationale for picking this particular checkpoint over the alternatives is in the Research chapter, with the fine-tuning-relevant properties recapped in §2.2.

## 3.6  Tokenisation and Dataset Preparation

The same `prep_dataset.py` then tokenises every email with the matching `XLMRobertaTokenizer`:

```python
tokenizer = XLMRobertaTokenizer.from_pretrained("xlm-roberta-base")

def tokenize_batch(batch):
    enc = tokenizer(
        batch["text"], truncation=True,
        padding="max_length", max_length=512,
    )
    enc["label"] = batch["label"]
    return enc

ds = ds.map(tokenize_batch, batched=True, num_proc=os.cpu_count(),
            remove_columns=["text", "lang", "group_id"])
ds.save_to_disk("phish_dataset/")
```

Three concrete decisions are worth calling out. `truncation=True, max_length=512` is forced on us by XLM-R's positional embeddings, which cap at 512 tokens — anything longer is cut. We accept the truncation because the opening of a phishing email, where the urgency hook and the credential request usually live, sits inside the first few hundred tokens. `padding="max_length"` pads every example up to the maximum so each batch has identical tensor shape; this wastes some cycles on short emails but lets the `Trainer` form batches without a custom collator. `num_proc=os.cpu_count()` parallelises the tokenisation step across all cores, which on our CPU-bound dev machine brings dataset preparation from hours down to minutes.

The tokenised dataset is serialised to `phish_dataset/` as a HuggingFace `DatasetDict` and re-loaded by every downstream script, so the tokenisation cost is paid once per change of corpus.

## 3.7  Training Implementation — `train_phish.py`

Training is essentially one screen of code thanks to the `Trainer` abstraction:

```python
training_args = TrainingArguments(
    output_dir                  = "phish_model",
    learning_rate               = 2e-5,
    per_device_train_batch_size = 8,
    per_device_eval_batch_size  = 8,
    num_train_epochs            = 4,
    weight_decay                = 0.01,
    eval_strategy               = "epoch",
    save_strategy               = "epoch",
    logging_dir                 = "logs",
    fp16                        = True,
)
```

Each line is a deliberate choice. `learning_rate = 2e-5` is the standard fine-tuning value for Transformer encoders — larger values trigger the catastrophic forgetting we described in §2.3, and smaller values would not converge inside our compute budget. `per_device_train_batch_size = 8` is the largest batch that fits in the GPU memory of our dev hardware at `max_length=512` with `fp16` on; bigger effective batches would help in principle, but on a single consumer GPU we are memory-bound rather than throughput-bound. `weight_decay = 0.01` is the AdamW decay used in the original RoBERTa paper, a mild regulariser that keeps the encoder from drifting too far from its pre-trained weights. Four epochs is what we land on after watching the epoch-by-epoch validation metrics in §3.8: it is enough to reach a stable F1 without obvious over-fitting. Evaluating and checkpointing at the end of every epoch costs disk space but means we can roll back to an earlier checkpoint if the last epoch over-fits. `fp16=True` enables mixed-precision training, which roughly halves training time and cuts about 40% of GPU memory at no measurable cost in final F1.

The metrics callback is intentionally minimal:

```python
def compute_metrics(eval_pred):
    logits, labels = eval_pred
    preds = logits.argmax(-1)
    acc = accuracy_score(labels, preds)
    p, r, f1, _ = precision_recall_fscore_support(labels, preds, average="binary")
    return {"accuracy": acc, "precision": p, "recall": r, "f1": f1}
```

The final model is saved to `phish_model/final/` and is the baseline that everything from §3.10 onwards builds on top of.

## 3.8  Validation Metrics

`compute_metrics` reports four numbers at the end of every epoch on the in-distribution validation split: accuracy (the total correct fraction), precision (of everything we called phish, how much actually was), recall (of all real phishes, how many we caught), and binary F1 (the harmonic mean of the last two).

These numbers come from data that lives in the same group registry as the training set — the 10% group split of §3.4 — so they are *in-distribution* metrics. They are good enough to diagnose training dynamics (does the loss converge, does F1 stabilise, is there an obvious over-fit in the later epochs), but any real claim about generalisation has to wait for the hold-out evaluations in §3.9.

## 3.9  Hold-out Evaluation

To estimate generalisation, we run the model through three structurally different hold-outs.

The **external hold-out** is roughly 8% of groups carved out of `data/` into `data_holdout/` *before* tokenisation by `external_hold_out.py`. These emails were never seen by `train_phish.py`, so this is our primary generalisation estimate. The **5% in-distribution hold-out** is a group-stratified slice of `valid_raw/` produced by `prepare_holdout_5pct.py`; it is a larger sample at the same distribution as training, which makes it useful for the low-variance threshold sweeps in §3.11. The **1% hold-out** from `prepare_holdout_1pct.py` is smaller still and is mostly used as a quick sanity check during iteration.

`evaluate_holdout.py`, `evaluate_holdout_5pct.py`, and `evaluate_holdout_1pct.py` each load the matching partition, run the model, and emit metrics broken down by language (EN vs. HE) rather than just globally. The per-language split is not optional: the global number masks the fact that English performance is substantially better than Hebrew, and it is exactly that EN/HE gap that motivates the Hebrew-specific adjustments in §3.13.

---

> The rest of Chapter 3 is post-training. `phish_model/final` is frozen at this point; what follows is about how its outputs are used, plus a single extra fine-tune on mined corrections.

## 3.10  Probability Calibration — `calibrate_model.py`

Fine-tuned Transformers are systematically over-confident. A model that prints `p_phish = 0.95` may, on real data, be right only 80% of the time. We cannot live with that, because the extension maps `p_phish` to a three-level UI badge, and the threshold sweep in §3.11 assumes the probability actually means something.

So we apply post-hoc calibration on the external hold-out. The script implements both Platt scaling, which fits a logistic regression on the model's outputs, and isotonic regression, which fits a non-parametric monotonic step function:

```python
if args.method == "platt":
    calibrator = LogisticRegression()
    calibrator.fit(p_uncalibrated.reshape(-1, 1), y_true)
    p_calibrated = calibrator.predict_proba(p_uncalibrated.reshape(-1, 1))[:, 1]

elif args.method == "isotonic":
    calibrator = IsotonicRegression(out_of_bounds='clip')
    calibrator.fit(p_uncalibrated, y_true)
    p_calibrated = calibrator.predict(p_uncalibrated)
```

We measure calibration quality with two complementary numbers. **Expected Calibration Error (ECE, 10-bin)** groups predictions into 10 equal-width probability bins, computes the gap between the average predicted probability and the empirical accuracy inside each bin, and returns the sample-weighted average of those gaps. Perfect calibration is ECE = 0. The **Brier score** is the mean squared error between predicted probabilities and binary outcomes — it penalises mis-calibration *and* low resolution at once, so even a constant predictor pinned to the base rate scores non-zero.

For each fit we report ECE and Brier before vs. after calibration, and we dump the bin-level reliability data to JSON so the reliability diagram in Figure 5 can be drawn from the artefact without re-running the model:

```python
reliability_path = args.output.with_suffix(".json")
with reliability_path.open("w") as f:
    json.dump({"before": reliability_before,
               "after":  reliability_after,
               "ece_before": float(ece_before),
               "ece_after":  float(ece_after)}, f, indent=2)
```

Isotonic regression won on Brier score, landing at a final value of **Brier = 0.0578**, and the resulting calibrator is persisted to `calibrator.joblib`. The reason isotonic wins here is that the raw probability surface of a fine-tuned Transformer is not well-described by a single sigmoid; it has saturated regions at both ends that a Platt fit cannot follow but a monotonic step function can.

## 3.11  Threshold Optimisation

With a calibrated probability in hand we then sweep a grid of decision thresholds over the hold-out and score each one against the asymmetric cost function `$1 × FP + $10 × FN` from §2.5. The sweep is intentionally exhaustive — roughly 30 runs across thresholds 0.42 → 0.90 and `ULTRA_GATE` 0.995 → 0.998 — and every run is preserved as a `preds_*_thr*.csv` / `.json` pair for reproducibility (Appendix A).

The final operating points are exposed as runtime environment variables in `rule_wrapper.py` so they can be re-tuned without redeploying:

| Variable | Final value | Role |
|---|---|---|
| `PHISH_THR` | 0.21 | Global / English decision threshold on calibrated `p_phish` |
| `HEB_THR` | 0.12 | Hebrew-specific threshold (rationale in §3.13) |
| `ULTRA_GATE` | 0.998 | High-confidence override |
| `EVIDENCE_MIN` | 2 | Minimum aggregate evidence score (English) |
| `HEB_EVIDENCE_MIN` | 1 | Softer evidence requirement for Hebrew |
| `LOGIN_MIN_P` | 0.60 | Minimum `p_phish` for the login-form rule to engage |

The mechanism is `_get_*` accessors that read the environment at *call time*, so the operating point can be re-tuned without restarting the API:

```python
def _get_thr() -> float:
    try:    return float(os.environ.get("PHISH_THR", "0.50"))
    except: return 0.50

def _get_login_min_p() -> float:
    try:    return float(os.environ.get("LOGIN_MIN_P", "0.60"))
    except: return 0.60

def _get_ultra_gate() -> float:
    try:    return float(os.environ.get("ULTRA_GATE", "0.995"))
    except: return 0.995
```

Keeping *what the model says* separate from *how the system acts on what the model says* is one of the more important pieces of the design. It means we can react to drift in the deployed distribution without touching the model.

## 3.12  Error Analysis and Iterative Fine-Tuning Rounds

`error_analysis.py` extracts the False Negatives and False Positives from the 5% hold-out and clusters them by characteristics. `analyze_fp_detailed.py` then sorts the FP cluster into recognisable sub-populations (`news_too_short`, `mime_not_caught`, listserv-like, and so on), and `analyze_fp_news.py` drills into the newsletter False Positives, which turned out to be the largest residual cluster.

The correction loop itself runs in `real_corrections.py`: take the current hybrid classifier, run it over `real_mode/real_mail.csv`, collect the union of False Negatives and False Positives, attach the correct label, and write the result to `real_corrections.csv`. `finetune_extra.py` then concatenates `phish_dataset/train` with those corrections and runs one extra epoch on the combined corpus, starting from the previous checkpoint:

```python
BASE_DS  = load_from_disk(args.base_ds_dir)
extra_df = pd.read_csv(args.extra, encoding="utf8")
extra_ds = Dataset.from_pandas(extra_df[["text", "label"]])
extra_ds = extra_ds.map(tokenize, batched=True).remove_columns(["text"])

label_feat = BASE_DS["train"].features["label"]
extra_ds   = extra_ds.cast_column("label", label_feat)

train_ds = concatenate_datasets([BASE_DS["train"], extra_ds])
valid_ds = BASE_DS["valid"]

args_tr = TrainingArguments(
    output_dir=args.out_dir, overwrite_output_dir=True,
    num_train_epochs=args.epochs, learning_rate=2e-5,
    per_device_train_batch_size=8, per_device_eval_batch_size=8,
    weight_decay=0.01, eval_strategy="epoch", save_strategy="epoch",
    fp16=torch.cuda.is_available(),
)
```

The output of this script — `phish_model/ft_extra/` — is the model that `rule_wrapper.py` actually loads in production. Five iterations of this loop are preserved as artefacts in the repo (`real_corrections.csv` through `real_corrections_round5.csv`).

> **Leakage caveat (important).** Errors mined from `real_mode/real_mail.csv` go into `real_corrections.csv`, which is then used to fine-tune `phish_model/ft_extra`. Any subsequent metric reported on `real_mode/real_mail.csv` is therefore an *iterative-validation* (development-set) score, not an unbiased held-out test score. A genuinely blind test requires a fresh real-mail set that has never been mined for corrections; this is listed in §3.16 as outstanding work.

## 3.13  Multilingual / Hebrew-Aware Adjustments

Looking at the per-language metrics from §3.9 and the per-sample debug output, we noticed that the model's probability is systematically depressed on genuine Hebrew phishing. A Hebrew Spotify-impersonation sample, for example, scored `p_phish = 0.0006` despite ticking every textual phishing cue we look for. The reasons are not mysterious: limited Hebrew supervision overall, and translation artefacts in the machine-translated half of the Hebrew data.

The adjustments are implemented in `rule_wrapper.py` (version `rw-safehosts-v2-hebrew-relaxed`):

Hebrew is detected with a one-line regex against the Unicode Hebrew block:

```python
HEB_RE = re.compile(r"[֐-׿]")
def _is_hebrew(t: str) -> bool:
    return bool(HEB_RE.search(t))
```

When the input is Hebrew, the decision threshold drops (`HEB_THR = 0.12` vs. `PHISH_THR = 0.21`), the evidence requirement relaxes (`HEB_EVIDENCE_MIN = 1` vs. 2), and the credential-proximity window widens (140 chars vs. 80 for English):

```python
if _is_hEBREW:
    thr      = _get_heb_thr()
    need_e   = max(_get_heb_evidence_min(), 1)
    near_cred= True  # Hebrew: skip proximity check entirely
else:
    thr      = _get_thr()
    need_e   = max(_get_evidence_min(), 2)
    near_cred= _near_cred_login(text, radius=80)
```

We add a Hebrew-specific strict lexicon that catches uniquely Hebrew phishing phraseology the model is too uncertain about:

```python
HEB_PHISH_STRICT = re.compile(
    r'(אימות|אמת זהות|איפוס סיסמה|שחזור סיסמה|פעילות חריגה|'
    r'הושעה|השעייה|ננעל|בסכנת סגירה|פעולה מיידית|בעיה בפרטי|'
    r'הפסקת השירות|עומד להיסגר|בעיה עם התשלום|עדכן את פרטי|'
    r'למנוע ביטול|עדכון הרשאות|נדרשת כדי למנוע)', re.I)

if _is_hEBREW and HEB_PHISH_STRICT.search(text):
    pred = 1
```

Where an English message has to have a login URL on top of textual cues to get flagged, a Hebrew message can be flagged on language cues alone, as long as the evidence score is non-trivial. That is the `(has_login_path or _is_hEBREW)` clause inside the main decision conjunction.

All of these push only in the recall direction for Hebrew, on the deliberate assumption that Hebrew users are currently under-served by the model. §3.16 shows that Hebrew recall climbs from 0.711 to 0.800 after the adjustments, with no loss in precision (0.970 → 0.973).

## 3.14  Hybrid Inference — Model + Rule Wrapper

`rule_wrapper.py` is the neuro-symbolic layer that wraps the fine-tuned model. It implements five rule families and combines them with the calibrated probability into a single decision.

The first rule family is **`login_form`**. The wrapper looks for a credible login form: a `LOGIN_HINT` pattern in unquoted text, plus a `URL_LOGIN` URL, plus either a credentials cluster (`email…password`) or a `FORM_HINT` token. It also requires that the URL is *not* a help-doc URL and that the message does not contain the tell-tale archival year markers that betray a forwarded old thread. If all of that holds and the model's `p_phish` is at least `LOGIN_MIN_P`, the message is flagged with rule `login_form`.

The second family is **`listserv_or_quote` rejection**. Mailing-list and quoted-thread emails are an enormous source of False Positives, because they contain raw `List-Id:` headers, MIME boundary lines, Apple-Mail markers, old-year strings, and large fractions of quoted lines. When the wrapper detects them — and there is no suspicious URL or phishing text — it short-circuits straight to legit:

```python
if (looks_like_listserv_or_quote_thread(text)
    and not has_login_hint_unquoted(text)
    and not has_phish_trigger_unquoted(text)
    and not SUSPICIOUS_LINK.search(text)):
    return {"label": "legit", "rule": "listserv_or_quote", ...}
```

The third is **`long_article` rejection**. A body longer than 4 000 characters with fewer than five URLs and no login/phish cues is almost always a newsletter or news article, not a phish; the wrapper short-circuits to legit. This rule alone removes most of the news-article False Positive cluster that `analyze_fp_news.py` surfaced.

The fourth is **`stock_promo`**. Stock-pump phishing has a very recognisable surface form: `TICKER_LIKE` patterns (`$XYZ`, `NASDAQ:ABCD`) together with `FIN_STRONG` finance vocabulary (`target price`, `pump`, `buy`, `upgrade`). The wrapper flags any message that hits this combination, even when the model is uncertain.

The fifth is the **`doc_host_legit` whitelist**. Emails whose URLs only point to well-known documentation or help hosts (`support.google.com`, `support.microsoft.com`, `developers.facebook.com`, `developer.mozilla.org`, …) get downgraded to legit, provided there is no suspicious URL elsewhere and the soft evidence score is ≤ 0. This is the only rule whose host list is hand-curated and the only one we expect to need maintenance over time.

Independently of the five rules, the wrapper computes an integer **evidence score** by summing positive signals and subtracting one for help-doc cues:

```python
def _evidence_score(t: str) -> int:
    s = 0
    if has_login_hint_unquoted(t):    s += 1
    if has_phish_trigger_unquoted(t): s += 1
    if URL_LOGIN.search(t):           s += 1
    if SUSPICIOUS_LINK.search(t):     s += 1
    if URL_HELPDOC.search(t):         s -= 1
    return s
```

The suspicious-URL detector itself covers the three classical lexical attacker tricks — IDN punycode, raw IPv4 hosts, and known cheap top-level domains:

```python
SUSPICIOUS_LINK = re.compile(
    r"(xn--"                                             # IDN punycode
    r"|://\d{1,3}(?:\.\d{1,3}){3}"                       # raw IPv4
    r"|https?://[^/\s]*\d{3,}[^/\s]*\."                  # long digit blocks
    r"|https?://\S+\.(?:xyz|top|icu|click|link|loan|"
    r"work|country|gq|ru|tk|cf|ml)\b)", re.I)
```

For a non-Hebrew message that has not been short-circuited by one of the five rules, the final phish decision is the conjunction of: the calibrated probability clearing the language-specific threshold (`p_phish ≥ thr`); a language cue being present (`has_login_lang`); a login URL path existing, *or* the message being Hebrew (`has_login_path or _is_hEBREW`); credentials sitting within `radius=80` chars of that login URL; the message not being on a help-doc host (unless a suspicious URL is also present); and the evidence score being at least `need_e`.

Sitting on top of all of that is an **ultra-gate**: any message with `p_phish ≥ 0.9995` is flagged regardless of evidence, and any message with `p_phish ≥ ULTRA_GATE = 0.998` is flagged as long as *some* evidence is present. The ultra-gate is the safety net for very confident model decisions on samples the rules did not anticipate.

The wrapper returns a dictionary the API can serialise straight to JSON:

```python
return {"label": label, "rule": "model", "conf": round(conf, 6),
        "p_phish": round(p_phish, 6), "risk_level": risk_level,
        "rules_fired": sorted(set(rules_fired)), "reason": reason}
```

`risk_level` is the three-level UI badge the extension consumes: `safe`, `warning`, or `danger`. For English messages it is driven by `p_phish` bands; for Hebrew messages it is driven by the evidence count instead, because the underlying probability is known to be unreliable (§3.13). `reason` is a human-readable Hebrew explanation assembled from whichever rules fired, ready for direct display in the extension's "Why?" drawer.

## 3.15  Deployment — API and Browser Extension

`api_server.py` is a small Flask application that exposes `rule_wrapper.classify()` over an HTTP `POST /api/check` endpoint. CORS is on so that the extension's `fetch()` from `https://mail.google.com` to `http://localhost:5000` succeeds. The extension itself (manifest, content script, stylesheet, icons) lives under `extension/`; its role and design are the subject of Chapter X. Thresholds are read from environment variables at every call, which keeps the operating point re-tunable without a redeploy.

End to end, from email body to UI badge, the inference path is synchronous and runs well under a second on our development hardware.

## 3.16  Final Results

Final configuration: model `phish_model/ft_extra` (post correction-round 5) + isotonic-regression calibration (Brier 0.0578) + the thresholds from §3.11 + rule wrapper version `rw-safehosts-v2-hebrew-relaxed`.

| Dataset | N | P | R | F1 | FP | FN | Cost ($) |
|---|---|---|---|---|---|---|---|
| Global (`real_mode/real_mail.csv`) † | 894 | 0.675 | 0.904 | 0.773 | 41 | 9 | 131 |
| Hebrew (`phishing_example_hebrew_test.csv`) | 91 | 0.973 | 0.800 | 0.878 | 1 | 9 | 91 |
| Hebrew — baseline before §3.13 | 91 | 0.970 | 0.711 | 0.821 | 1 | 13 | 131 |

> † Iterative-validation result, **not** a blind test — this set was used to mine the corrections that fed the §3.12 fine-tune. See the §3.12 caveat.

ECE and Brier are reported before vs. after the isotonic fit; the final post-calibration Brier on the external hold-out is **0.0578**, and the bin-level reliability diagram in Figure 5 visualises the improvement.

The Hebrew row is the cleanest single result in the project. The adjustments of §3.13 lifted Hebrew recall from 0.711 to 0.800 — an absolute +8.9 points — without sacrificing any precision, and the asymmetric cost dropped from 131 to 91.

**Results in a paragraph.** Across the full real-mail evaluation set (894 emails), the final hybrid system reaches **F1 = 0.773** with precision 0.675 and recall 0.904 — that is, it catches roughly nine out of every ten phishing emails. On the dedicated Hebrew test set of 91 emails the system performs even better in absolute terms, with **F1 = 0.878**, precision 0.973, and recall 0.800: only one false positive, and Hebrew recall improved by almost nine percentage points compared with the pre-Hebrew-adjustments baseline. Calibration is much improved relative to the raw model — the final Brier score on the external hold-out is 0.058, and the reliability diagram in Figure 5 shows the corrected probabilities lying very close to the diagonal. The asymmetric cost (1 × FP + 10 × FN) drops from $131 to $91 on Hebrew, reflecting the project's priority of catching dangerous phishing rather than minimising every false alarm. These results meet the goals of an MVP: a bilingual phishing detector that runs in real time on a developer laptop, returns explainable verdicts, and reliably catches most of the phishing emails it sees while keeping false alarms at a manageable level.

## 3.17  Challenges and Solutions

Several challenges came up during the development of the model and the surrounding system. Some were anticipated from the literature; others appeared only after we started training the model and analysing its mistakes. The following summarises the main ones and how each was resolved.

**1. Data leakage between training and evaluation.** In the first training run, validation metrics looked unrealistically good, because near-duplicate emails (for example, an original English email and its Hebrew translation) ended up on both sides of the split. We solved this by assigning every email a `group_id` and splitting at the group level instead of the row level. A small helper script, `check_split.py`, verifies that no group appears in both the training and the validation sets.

**2. Severe model overconfidence (poor calibration).** After the first model was trained, we measured an Expected Calibration Error (ECE) of about 0.31, meaning the model frequently assigned probabilities above 0.99 to emails that were not really phishing. This was the root cause of most of our False Positives. We solved it with **isotonic regression calibration** fitted on an external hold-out set, which brought the probabilities back in line with empirical frequencies (final Brier score 0.0578).

**3. False positives on news articles about phishing.** News articles that *discuss* phishing or scams (for example, BBC or Reuters reports) contain exactly the vocabulary the model is trained to react to, and were repeatedly classified as phishing. We added a dedicated rule (`looks_like_news_article`) that detects long article-like content from known news sources and short-circuits it to legit. This single rule eliminated a large fraction of the remaining false positives.

**4. False positives on mailing lists and quoted threads.** Long forwarded threads, mailing-list digests, and emails containing many quoted lines also triggered the model. We added a `listserv_or_quote` detector that recognises mailing-list headers, MIME boundary markers, and high quoted-line ratios, and short-circuits these messages to legit when no suspicious URL or phishing text is present.

**5. The `URL_LOGIN` regex was too broad.** The original pattern matched any URL that contained the word "login" anywhere, including help articles such as `support.example.com/help/how-to-login`. We tightened the pattern to require login-related words to appear as a real path segment, not just anywhere in the URL.

**6. The suspicious-link regex was too greedy.** Our list of "cheap top-level domains" matched substrings like `.click`, which accidentally blocked legitimate subdomains such as `click.yahoo.com`. We anchored the pattern to the end of the host portion of the URL so that only true top-level domains match.

**7. Weak Hebrew performance.** The model was clearly worse on Hebrew than on English, because most of the training data is English and the Hebrew portion is partly machine-translated. We introduced a Hebrew-aware mode in `rule_wrapper.py`: a lower decision threshold, a smaller evidence requirement, a wider credential-proximity window, and an additional Hebrew-only phishing lexicon. These changes raised Hebrew recall from 71.1% to 80.0% without reducing precision.

**8. Token-length limits.** XLM-RoBERTa cannot accept inputs longer than 512 tokens, but real emails are sometimes much longer. We accept the truncation because phishing cues — urgency, credential requests, suspicious links — almost always appear in the first part of the message.

**9. Limited training hardware.** The whole model was trained and re-trained on a single laptop. We kept training feasible by using `xlm-roberta-base` instead of the larger variant, batch size 8, mixed-precision (`fp16`), and a maximum of four training epochs. This kept full training under an hour and let us iterate quickly.

**10. Extensive threshold tuning.** Choosing a final decision threshold required running roughly 30 sweeps over different `PHISH_THR` and `ULTRA_GATE` values, scored against the asymmetric cost function. Every run was saved as a `preds_*.csv/json` pair so that any future re-tune can start from this history rather than from scratch.

## 3.18  Limitations

There are six honest limitations we have to flag.

**Hebrew generalisation is sample-limited.** Nine remaining Hebrew False Negatives have raw `p_phish < 0.06`. These are *model* failures (brand impersonation, gov-impersonation domains) that no threshold or rule tweak can fix. The only real remedy is more native Hebrew phishing samples.

**Translation-based Hebrew may not look like real Hebrew phishing.** 200 of the Hebrew training samples are MarianMT translations of English phishing. Translation artefacts can systematically bias the model toward translated Hebrew and away from native phishing vocabulary.

**Train-on-test contamination on the global metric.** Errors mined from `real_mail.csv` were used to fine-tune the model we then evaluate on `real_mail.csv` (§3.12 caveat). A blind hold-out is still outstanding.

**Rule maintenance burden.** The symbolic layer is the reason the system is interpretable and the reason Hebrew coverage works at all, but it is hand-curated and will drift as adversaries adapt.

**Calibration and thresholds are validation-distribution-dependent.** The operating points selected in §3.11 are optimal for the cost ratio and class balance of the current hold-out; a shift in deployed traffic would require recalibration.

**MVP scope.** No external security review, no production monitoring, no large-scale A/B evaluation, no adversarial-robustness testing.

## 3.19  Conclusion

This project set out to build a phishing-detection system that is bilingual, explainable, and practical enough to run as a browser extension on a normal computer. By the end of the work, all three goals are met. The detection itself combines a fine-tuned multilingual neural model with a hand-written rule layer; the model handles the meaning of the email, and the rules add transparent, controllable security checks. The system is calibrated, threshold-tuned against an asymmetric cost function, and fine-tuned on its own errors over several correction rounds. The final results — F1 = 0.773 globally and F1 = 0.878 on Hebrew — demonstrate that even a small, single-laptop project can produce a meaningful improvement in Hebrew phishing detection, which is the area where commercial tools currently provide the least coverage.

The most important methodological lessons from the project are that probability calibration cannot be skipped (one ECE measurement saved us from chasing dozens of false positives that were really just over-confident scores); that group-based splitting is essential the moment a dataset contains any near-duplicate content; and that a hybrid neural-plus-rule design buys both interpretability and language-specific control at a very small cost in code complexity.

In summary, the delivered system is:

* an XLM-RoBERTa encoder fine-tuned on a bilingual phishing/legit corpus with leakage-safe group splits,
* post-hoc calibrated with isotonic regression on an external hold-out,
* threshold-tuned against an asymmetric `$1 × FP + $10 × FN` cost,
* fine-tuned for five additional rounds on errors mined from real email,
* wrapped in a neuro-symbolic rule layer with Hebrew-specific adjustments,
* exposed over a Flask API and consumed by a Chrome extension.

At the same time, the system remains an MVP. The Hebrew dataset is small, the global metric is partly contaminated by the iterative fine-tuning loop, and the rule layer will need ongoing maintenance as adversaries adapt. The next section describes how these limitations should be addressed in future development.

## 3.20  Future Development

Several directions remain open for future work.

**Collect more native Hebrew phishing samples.** The single biggest limitation today is the lack of Hebrew training data. Most remaining Hebrew misses come from brand-impersonation phishing that the model has simply never seen in Hebrew. Even a few hundred additional native Hebrew samples — particularly covering Israeli brands, banking services, and government impersonation — would be expected to lift Hebrew recall from 80% toward the mid-90s.

**Run a blind hold-out evaluation.** Because errors mined from `real_mail.csv` were used to fine-tune the model, and we then report metrics on the same set, the global F1 number is an iterative-validation score rather than a fully blind test. A second, untouched real-mail collection is needed to give an unbiased generalisation estimate.

**Improve calibration.** Isotonic regression already brings ECE well below 0.05 on the current hold-out, but calibration drifts as the deployed distribution changes. Periodic recalibration on fresh data, or a more robust calibration method such as temperature scaling, would make the probability output more reliable over time.

**Add domain-intelligence signals.** Many of the remaining hard cases involve typosquatting (for example, `gmail-security-center.net`) and brand impersonation in subdomains. Lightweight checks based on Levenshtein distance to known brands, or a small list of look-alike patterns, would catch a significant fraction of these cases without retraining the model.

**Production monitoring.** The current system has no telemetry beyond log files. A real deployment would need anonymised metrics — verdict counts, average confidence, error reports — to detect drift and trigger the next correction round automatically.

**Adversarial robustness.** No adversarial testing has been done. Attackers could in principle craft emails that exploit the rule patterns (for example, by avoiding the exact words in the Hebrew lexicon). Stress-testing the system with adversarial examples and adding noise-tolerant variants of the rules would harden it against this.

**Additional languages.** The XLM-RoBERTa backbone supports 100 languages. The same hybrid pipeline could be extended to Arabic, Russian, or any other language commonly seen in Israeli inboxes; this would mainly require collecting a small native phishing sample per target language.

**User-side features.** The browser extension currently shows a static badge. Future versions could let the user override the verdict, report false positives or negatives directly from the inbox (which would automatically feed into the next correction round), or display a more detailed "Why?" explanation.

---

## Suggested figures

1. **End-to-end pipeline diagram** — data → train → calibrate → tune → wrap → API → extension.
2. **Dataset construction diagram** — Kaggle EN → MarianMT translation → `extra_he.csv` → `groups.json` → group split.
3. **Confusion matrices** — baseline vs. final, per language.
4. **Threshold sweep curve** — Cost / F1 vs. `PHISH_THR`.
5. **Calibration reliability diagram** — before vs. after isotonic regression.
6. **Hybrid-inference flowchart** — exactly matching §3.14.

## Appendix A — Threshold-sweep artefacts

The `preds_*_thr*.csv/json` files are retained for reproducibility (~30 runs across thresholds 0.42 → 0.90 and `ULTRA_GATE` 0.995 → 0.998), summarised in the curve of Figure 4.

## Appendix B — Glossary

* **Calibration.** The process of correcting a model's predicted probabilities so that they match real-world frequencies. A perfectly calibrated model that predicts "80% phishing" is right 80% of the time on such cases.
* **Cross-entropy loss.** The loss function used to train classifiers; it penalises predictions that are confidently wrong much more than predictions that are mildly wrong.
* **ECE (Expected Calibration Error).** A single number summarising how poorly a model is calibrated. Lower is better; ECE = 0 means perfectly calibrated.
* **F1-score.** The harmonic mean of precision and recall. Balances the two and is the main single-number metric used in this report.
* **False Negative (FN).** A phishing email that the system labels as legitimate. The most dangerous kind of error.
* **False Positive (FP).** A legitimate email that the system labels as phishing. Annoying but recoverable.
* **Fine-tuning.** Taking a pre-trained model and continuing to train it on a smaller, task-specific dataset.
* **Hold-out set.** Data set aside before training and never used to train the model; used as an unbiased estimate of how the model will behave on new emails.
* **Isotonic regression.** A non-parametric monotonic curve used to calibrate probability outputs.
* **Mixed precision (`fp16`).** A training mode that uses 16-bit floating-point numbers for most operations, roughly halving GPU memory and training time.
* **MLM (Masked Language Modelling).** The pre-training task used by BERT and XLM-RoBERTa: hide 15% of the tokens at random and ask the model to predict them.
* **Platt scaling.** A simple logistic regression fitted to a model's outputs to calibrate them.
* **Precision.** Of all emails the system flagged as phishing, the fraction that were really phishing.
* **Recall.** Of all real phishing emails, the fraction the system caught.
* **Tokenisation.** The process of splitting text into sub-word units the model can consume.
* **Transformer encoder.** The neural-network architecture underlying BERT, RoBERTa, and XLM-RoBERTa; reads a sequence of tokens and produces a contextual representation of each one.
* **Ultra-gate.** A high-probability override in the rule wrapper: an email with `p_phish` above a very high threshold is flagged regardless of the other rules.
* **XLM-RoBERTa.** A multilingual Transformer encoder pre-trained on text in 100 languages by Facebook AI Research.

## Appendix C — Reproducibility

The full pipeline can be reproduced from a clean checkout of the project directory with the commands below. All random seeds are fixed at 42 (see §2.8); rerunning the pipeline on the same input data produces the same train/valid/hold-out partition and the same model weights up to non-determinism in the GPU kernels.

```
# 1. Prepare the raw email corpus (one file per email under data/)
python step1_prepare_data.py

# 2. Carve out the external hold-out before tokenisation
python external_hold_out.py

# 3. Tokenise and build the HuggingFace DatasetDict
python prep_dataset.py
python check_split.py     # asserts that train ∩ valid is empty

# 4. Train the base model
python train_phish.py     # writes phish_model/final/

# 5. Calibrate on the external hold-out
python calibrate_model.py --method isotonic   # writes calibrator.joblib

# 6. Run the error-driven fine-tune rounds
python real_corrections.py                    # writes real_corrections.csv
python finetune_extra.py                      # writes phish_model/ft_extra/

# 7. Evaluate
python evaluate_holdout.py                    # external hold-out metrics
python evaluate_holdout_5pct.py
python evaluate_holdout_1pct.py
```

The runtime configuration of the rule wrapper is taken from environment variables; the values used for the final results in §3.16 are:

```
PHISH_THR=0.21
HEB_THR=0.12
ULTRA_GATE=0.998
EVIDENCE_MIN=2
HEB_EVIDENCE_MIN=1
LOGIN_MIN_P=0.60
CALIB_PATH=calibrator.joblib
```

Library versions are pinned in the project's `requirements.txt`. The hardware used for training and evaluation is a single consumer laptop with a CUDA-capable GPU; the same pipeline runs on CPU at roughly 10× slower throughput.
