"""Train and evaluate both sentence models with separate validation and test meetings."""

import argparse
from dataclasses import dataclass, replace
import gzip
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import sklearn
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_recall_fscore_support

from .linear_model import ACTIONS_FILE, SUMMARY_FILE, LinearModel, sentence_features
from .pipeline import LABELS, Sentence, rank_sentences, rule_label, sentences
from .training_data import synthetic_corpus

SPLITS = ("train", "validation", "test")
LANGUAGES = ("fr", "en")
TASKS = {
    "summary": ("Résumé extractif", "Résumé", SUMMARY_FILE),
    "actions": ("Actions et décisions", "Classification des phrases", ACTIONS_FILE),
}


@dataclass
class Meeting:
    language: str
    items: list[Sentence]
    summary: list[str]
    actions: list[str]


def prepare_corpus(raw):
    meetings = {split: [] for split in SPLITS}
    identities, transcripts = set(), set()
    for split in SPLITS:
        for record in raw[split]:
            identifier, language = record["id"], record["language"]
            items, categories, selected = [], [], []
            if identifier in identities or language not in LANGUAGES:
                raise ValueError(f"Identifiant répété ou langue invalide : {identifier}")
            identities.add(identifier)
            for line in record["sentences"]:
                text, speaker = line["text"].strip(), line.get("speaker")
                source = f"{speaker}: {text}" if speaker else text
                parsed = list(sentences(source))
                if (
                    len(parsed) != 1 or parsed[0].text != text or parsed[0].speaker != speaker
                    or line["category"] not in LABELS or type(line["summary"]) is not bool
                ):
                    raise ValueError(f"Phrase ou annotation invalide dans {identifier} : {source}")
                items.append(parsed[0])
                categories.append(line["category"])
                selected.append("include" if line["summary"] else "omit")
            content = tuple(item.text.casefold() for item in items)
            if not content or content in transcripts:
                raise ValueError(f"Transcription vide ou répétée : {identifier}")
            transcripts.add(content)
            meetings[split].append(Meeting(language, items, selected, categories))
        if {meeting.language for meeting in meetings[split]} != set(LANGUAGES):
            raise ValueError(f"Le lot {split} doit contenir des réunions en français et en anglais.")
    return meetings


def fit(meetings, task, name):
    features, targets = [], []
    for meeting in meetings:
        features.extend(sentence_features(meeting.items, meeting.language, task))
        targets.extend(getattr(meeting, task))
    vectorizer = DictVectorizer()
    matrix = vectorizer.fit_transform(features)
    classifier = LogisticRegression(C=2.0, class_weight="balanced", max_iter=400, random_state=17)
    classifier.fit(matrix, targets)
    labels = tuple(classifier.classes_.tolist())
    expected = {"include", "omit"} if task == "summary" else set(LABELS)
    if set(labels) != expected:
        raise ValueError(f"Les données d’entraînement doivent couvrir toutes les classes de {task} : {sorted(expected)}")
    intercepts = classifier.intercept_
    coefficients = classifier.coef_
    if len(labels) == 2:
        intercepts = np.concatenate(([0.0], intercepts))
        coefficients = np.vstack((np.zeros(coefficients.shape[1]), coefficients[0]))
    weights = {
        name: column.tolist()
        for name, column in zip(vectorizer.get_feature_names_out(), coefficients.T.round(9))
        if column.any()
    }
    return LinearModel(name, labels, tuple(intercepts.round(9).tolist()), weights, 0.5)


def predict(meeting, task, model):
    if task == "actions":
        return (
            [label for label, _ in model.categories(meeting.items, meeting.language)] if model
            else [rule_label(item.text) for item in meeting.items]
        )
    selected = (
        model.summary_selection(meeting.items, meeting.language) if model
        else rank_sentences(meeting.items)[0][:5]
    )
    included = set(selected)
    return ["include" if index in included else "omit" for index in range(len(meeting.items))]


def evaluate(meetings, task, model=None):
    expected, predicted = [], []
    for meeting in meetings:
        expected.extend(getattr(meeting, task))
        predicted.extend(predict(meeting, task, model))
    if task == "summary":
        precision, recall, f1, _ = precision_recall_fscore_support(
            expected, predicted, average="binary", pos_label="include", zero_division=0
        )
        return {"F1": float(f1), "Précision": float(precision), "Rappel": float(recall)}
    return {
        "F1 macro": float(f1_score(expected, predicted, labels=LABELS, average="macro", zero_division=0)),
        "F1 actions": float(f1_score(expected, predicted, labels=["action"], average="macro", zero_division=0)),
        "F1 décisions": float(f1_score(expected, predicted, labels=["decision"], average="macro", zero_division=0)),
    }


def select_threshold(model, meetings, task):
    label = "F1" if task == "summary" else "F1 macro"
    candidates = [replace(model, threshold=step / 100) for step in range(35, 81, 5)]
    return max(candidates, key=lambda candidate: (evaluate(meetings, task, candidate)[label], candidate.threshold))


def save_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def report_metrics(meetings, task, model):
    results = {}
    for language, label in [(None, "Global"), ("fr", "FR"), ("en", "EN")]:
        sample = [meeting for meeting in meetings if language is None or meeting.language == language]
        results[f"{label} · modèle"] = evaluate(sample, task, model)
        results[f"{label} · référence"] = evaluate(sample, task)
    return {key: {name: round(value, 4) for name, value in metrics.items()} for key, metrics in results.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, help="JSON contenant les partitions train, validation et test")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent, help="Dossier de sortie")
    options = parser.parse_args()
    raw = json.loads(options.corpus.read_text(encoding="utf-8")) if options.corpus else synthetic_corpus()
    corpus = prepare_corpus(raw)
    counts = {
        split: {"meetings": len(meetings), "sentences": sum(len(meeting.items) for meeting in meetings)}
        for split, meetings in corpus.items()
    }
    dataset = "Corpus annoté fourni" if options.corpus else "Réunions fictives annotées (FR/EN)"
    outputs = []
    for task, (name, description, filename) in TASKS.items():
        model = select_threshold(fit(corpus["train"], task, name), corpus["validation"], task)
        metrics = report_metrics(corpus["test"], task, model)
        artifact = {
            "format": 1, "name": model.name, "labels": model.labels, "intercepts": model.intercepts,
            "weights": model.weights, "threshold": model.threshold,
        }
        checkpoint = options.output / "checkpoints" / filename.name
        payload = json.dumps(artifact, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        outputs.append((checkpoint, gzip.compress(payload, mtime=0)))
        report = {
            "name": name, "dataset": dataset, "task": description,
            "rows": counts["test"]["sentences"], "metrics": metrics,
            "meetings": counts["test"]["meetings"], "splits": counts,
            "checkpoint": checkpoint.name, "threshold": model.threshold,
            "algorithm": "LogisticRegression", "scikit_learn": sklearn.__version__,
        }
        report_path = options.output / "experiments" / task / "report.json"
        outputs.append((report_path, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")))
        print(f"{name}: {metrics['Global · modèle']} (reference: {metrics['Global · référence']})")
    for path, data in outputs:
        save_bytes(path, data)
    print(f"Reunions et phrases par partition : {counts}")


if __name__ == "__main__":
    main()
