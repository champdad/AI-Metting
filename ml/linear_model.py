"""Inference for the small, locally trained sentence models."""

from dataclasses import dataclass
import gzip
import json
import math
from pathlib import Path
import re

from .pipeline import BLOCKER, HEDGE, rank_sentences, rule_label, terms

CHECKPOINT_DIR = Path(__file__).resolve().parent / "checkpoints"
SUMMARY_FILE = CHECKPOINT_DIR / "summary-fr-en.json.gz"
ACTIONS_FILE = CHECKPOINT_DIR / "actions-decisions-fr-en.json.gz"

TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)
CUES = {
    "action": re.compile(
        r"\b(?:prendr\w* en charge|s[’']occup\w* de|chargé\w* de|mission pour|a pour mission|"
        r"responsible for|in charge of|task(?:ed with| for)|has agreed to deliver|committed to|assigned to)\b", re.I
    ),
    "decision": re.compile(
        r"\b(?:adopt\w*|approuv\w*|option retenue|retenons|feu vert|décision est prise|"
        r"proposal.{0,50}passed|voted to|option selected|go-ahead|approved|ratified|agreed to (?:launch|select))\b", re.I
    ),
    "status": re.compile(
        r"\b(?:retard|essais|retours|prévisions|signalé|budget|test(?:ing|s)?|trial|delay|feedback|forecast|reported)\b", re.I
    ),
    "filler": re.compile(
        r"\b(?:bonjour|merci|bonne journée|micro|ordre du jour|lien de la réunion|"
        r"hello|thank(?:s| you)|unmute|agenda|shared (?:file|document)|meeting link)\b", re.I
    ),
    "future": re.compile(
        r"\b(?:avant|demain|publier|préparer|transmettre|mettre à jour|by (?:monday|tuesday|wednesday|"
        r"thursday|friday|tomorrow)|deliver|updat(?:e|ing)|publish(?:ing)?|send(?:ing)?|prepar(?:e|ing))\b", re.I
    ),
}
NON_ASSERTED = re.compile(
    r"\b(?:rien n[’']a|pas (?:encore )?(?:été )?(?:décidé|validé|approuvé)|"
    r"sans vote|sans décision|no (?:vote|decision|agreement)|not (?:yet )?(?:decided|approved|agreed))\b",
    re.I,
)


def sentence_features(items, language, task):
    speakers = {item.speaker for item in items if item.speaker}
    speaker_names = {
        word for name in speakers for word in TOKEN.findall(name.casefold())
    }
    if task == "summary":
        ordering, frequency = rank_sentences(items)
        ranks = {index: rank for rank, index in enumerate(ordering)}
    rows = []
    for index, item in enumerate(items):
        text = item.text[:4000]
        words = [
            "participant" if word in speaker_names else word
            for word in TOKEN.findall(text.casefold())
        ]
        features = {
            f"lang:{language}": 1.0,
            f"rule:{rule_label(text)}": 1.0,
            "length": min(len(words), 30) / 30,
            "question": float(text.rstrip().endswith("?")),
            "uncertain": float(bool(HEDGE.search(text) or NON_ASSERTED.search(text))),
            "blocker": float(bool(BLOCKER.search(text))),
            **{f"cue:{name}": float(bool(pattern.search(text))) for name, pattern in CUES.items()},
        }
        if task == "summary":
            concepts = set(terms(text))
            features["relevance"] = 1 - ranks[index] / max(len(items), 1)
            features["repeated_terms"] = sum(frequency[word] > 1 for word in concepts) / max(len(concepts), 1)
        features.update({f"word:{word}": 0.5 for word in words if len(word) > 1})
        features.update({f"pair:{first} {second}": 0.5 for first, second in zip(words, words[1:])})
        rows.append(features)
    return rows


@dataclass(frozen=True)
class LinearModel:
    name: str
    labels: tuple[str, ...]
    intercepts: tuple[float, ...]
    weights: dict[str, list[float]]
    threshold: float

    @classmethod
    def load(cls, checkpoint, expected_labels):
        with gzip.open(checkpoint, "rt", encoding="utf-8") as stream:
            artifact = json.load(stream)
        labels = tuple(artifact["labels"])
        if artifact["format"] != 1 or set(labels) != set(expected_labels):
            raise ValueError(f"Checkpoint incompatible : {checkpoint}")
        return cls(artifact["name"], labels, tuple(artifact["intercepts"]), artifact["weights"], artifact["threshold"])

    def probabilities(self, rows):
        for features in rows:
            logits = list(self.intercepts)
            for name, value in features.items():
                weights = self.weights.get(name)
                if weights is not None:
                    for index, weight in enumerate(weights):
                        logits[index] += value * weight
            largest = max(logits)
            scores = [math.exp(logit - largest) for logit in logits]
            total = sum(scores)
            yield tuple(score / total for score in scores)

    def summary_selection(self, items, language, limit=5):
        probabilities = self.probabilities(sentence_features(items, language, "summary"))
        relevant = self.labels.index("include")
        ranked = sorted(enumerate(probabilities), key=lambda row: (-row[1][relevant], row[0]))
        selected = [index for index, probabilities in ranked[:limit] if probabilities[relevant] >= self.threshold]
        return sorted(selected or [index for index, _ in ranked[:1]])

    def categories(self, items, language):
        rows = sentence_features(items, language, "actions")
        for item, probabilities in zip(items, self.probabilities(rows)):
            rule = rule_label(item.text)
            if NON_ASSERTED.search(item.text):
                yield "other", None
                continue
            best = max(range(len(probabilities)), key=probabilities.__getitem__)
            prediction, score = self.labels[best], probabilities[best]
            if rule != "other":
                yield rule, score if rule == prediction else None
            elif prediction != "other" and score >= self.threshold and not HEDGE.search(item.text) and not item.text.rstrip().endswith("?"):
                yield prediction, score
            else:
                yield "other", None
