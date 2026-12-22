import re
from collections import Counter
from dataclasses import dataclass

SPEAKER = re.compile(r"^([\wÀ-ÿ][\wÀ-ÿ .’'-]{0,49})\s*:\s+")
ACTION = re.compile(r"\b(?:je (?:vais|m'engage à|dois)|j[’'](?:enverrai|organiserai|examinerai)|(?:va|doit|devra) (?:envoyer|préparer|mettre|vérifier|contacter|livrer|rédiger|finaliser|valider|tester|corriger|faire|transmettre|publier)|il faut|action\s*:|(?:i|we|[\w-]+) (?:will|must|need(?:s)? to)|i['’]ll|assigned to)\b", re.I)
DECISION = re.compile(r"\b(?:décid(?:é|ons)|décision\s*:|approuv(?:é|ons)|validons|retenons|we (?:decided|agreed|approved)|decision\s*:|is approved)\b", re.I)
BLOCKER = re.compile(r"\b(?:bloqu\w*|risque|incident|indisponible|empêche|échec|block\w*|risk|unavailable|outage)\b", re.I)
HEDGE = re.compile(r"\b(?:pourrait|devrait-on|peut-être|envisageons|proposons|ne (?:vais|va|dois|devons) pas|could|might|suggest|will not|won't|if we)\b", re.I)
SELF = re.compile(r"\b(?:je (?:vais|m'engage à|dois)|j[’'](?:enverrai|organiserai|examinerai)|i (?:will|must|need to)|i['’]ll)\b", re.I)
OWNER = re.compile(r"(?:confié à|responsable\s*:|assigned to|owner\s*:|mission pour|task for)\s*([^.,:;!?]+)", re.I)
ASSIGNMENT = (
    r"(?:va|doit|devra|enverra|préparera|prendra en charge|s[’']occupera de|a pour mission|"
    r"est chargée? de|will|must|needs to|is (?:responsible for|in charge of|tasked with)|has agreed to deliver)"
)
DATE = r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d{1,2}(?:er)?\s+(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)(?:\s+\d{4})?|(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?: prochain)?|demain|aujourd'hui|fin (?:de semaine|du mois)|(?:next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|tomorrow|today|end of (?:the )?(?:week|month)|(?:january|february|march|april|may|june|july|august|september|october|november|december) \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?)"
DEADLINE = re.compile(r"\b(?:d['’]ici|au plus tard(?: le)?|avant(?: le)?|échéance\s*:|by|due(?: on| by)?)\s+(" + DATE + r")\b|\b(today|tomorrow|aujourd'hui|demain)\b", re.I)
STOP = set("""avec pour dans mais une des les que qui est sont notre nous vos vous leur cette ses sur par aux pas plus tout sera très côté avoir merci bonjour donc lors après avant revu faire vais allons lundi mardi mercredi jeudi vendredi samedi dimanche the and our your has have are was were will with from this that into some about they then when who can could what would should its not but for been more meeting today tomorrow""".split())
LABELS = ("other", "action", "decision")


@dataclass(frozen=True)
class Sentence:
    text: str
    speaker: str | None
    source: str


def sentences(transcript):
    for block in re.sub(r"<([A-Za-z0-9_-]{1,24})>\s*", r"\n\1: ", transcript).splitlines():
        line = block.strip()
        if not line:
            continue
        match = SPEAKER.match(line)
        speaker = match[1] if match else None
        content = line[match.end():] if match else line
        for index, part in enumerate(re.split(r"(?<=[.!?])\s+", content)):
            if part:
                source = f"{line[:match.end()]}{part}" if match and index == 0 else part
                yield Sentence(part, speaker, source)


def terms(text):
    return [word for word in re.findall(r"[^\W\d_]{3,}", text.casefold()) if word not in STOP]


def rule_label(text):
    if text.rstrip().endswith("?") or HEDGE.search(text):
        return "other"
    if DECISION.search(text):
        return "decision"
    if ACTION.search(text):
        return "action"
    return "other"


def task_details(sentence, participants):
    text, speaker = sentence.text, sentence.speaker
    owner = None
    match = OWNER.search(text)
    for person in sorted(participants, key=len, reverse=True):
        name = re.escape(person)
        if (match and re.match(name + r"\b", match[1], re.I)) or re.search(
            r"\b" + name + r"\s+" + ASSIGNMENT + r"\b", text, re.I
        ):
            owner = person
            break
    if owner is None and match:
        candidate = re.match(r"[A-ZÀ-ÖØ-Þ][\w’'-]+(?: [A-ZÀ-ÖØ-Þ][\w’'-]+){0,2}\b", match[1])
        if candidate:
            owner = candidate[0]
    if owner is None and speaker and SELF.search(text):
        owner = speaker
    deadline = DEADLINE.search(text)
    if re.search(r"\b(urgent\w*|asap|critique|critical|high priority|priorité haute)\b", text, re.I):
        priority = "High"
    elif re.search(r"\b(non prioritaire|low priority|priorité basse|sans urgence)\b", text, re.I):
        priority = "Low"
    else:
        priority = "Medium"
    if re.search(r"\b(?:non urgent|not urgent|sans urgence)\b", text, re.I):
        priority = "Low"
    return dict(description=text[:4000], owner=owner,
                deadline=next((value for value in deadline.groups() if value), None) if deadline else None,
                priority=priority, status="Pending")


def rank_sentences(items):
    frequencies = Counter(word for item in items for word in terms(item.text))
    def score(item):
        words = set(terms(item.text))
        return sum(min(frequencies[w], 8) for w in words) / max(6, len(words)) + (
            1 if rule_label(item.text) != "other" or BLOCKER.search(item.text) else 0
        )
    indexes = sorted(range(len(items)), key=lambda i: (-score(items[i]), i))
    return indexes, frequencies


def extractive(text, limit=5):
    items = list(sentences(text))
    ordering, _ = rank_sentences(items)
    return " ".join(items[i].text[:4000] for i in sorted(ordering[:limit]))


class Pipeline:
    def __init__(self, summary_checkpoint=None, actions_checkpoint=None):
        from .linear_model import LinearModel

        self.summary_model = LinearModel.load(summary_checkpoint, {"include", "omit"}) if summary_checkpoint else None
        self.action_model = LinearModel.load(actions_checkpoint, LABELS) if actions_checkpoint else None
        self.methods = {"summary": "extractif-fréquentiel", "actions": "règles-fr-en"}
        if self.summary_model:
            self.methods["summary"] = self.summary_model.name
        if self.action_model:
            self.methods["actions"] = self.action_model.name

    def summarize(self, text, language):
        if self.summary_model:
            items = list(sentences(text))
            selected = self.summary_model.summary_selection(items, language)
            result = " ".join(items[index].text[:4000] for index in selected)
            return {"summary": result, "model": self.methods["summary"]}
        return {"summary": extractive(text), "model": "extractif-fréquentiel"}

    def extract(self, items, participants, language="fr"):
        labels = (
            self.action_model.categories(items, language) if self.action_model
            else ((rule_label(item.text), None) for item in items)
        )
        actions, decisions = [], []
        seen = set()
        for i, (label, confidence) in enumerate(labels):
            sentence = items[i]
            key = re.sub(r"\W+", "", sentence.text.casefold())
            if label == "other" or key in seen:
                continue
            seen.add(key)
            proof = dict(source=sentence.source, confidence=confidence)
            if label == "action" and len(actions) < 300:
                actions.append({**task_details(sentence, participants), **proof})
            elif label == "decision" and len(decisions) < 300:
                mentioned = [p for p in participants if re.search(r"\b" + re.escape(p) + r"\b", sentence.text, re.I)]
                if sentence.speaker and sentence.speaker not in mentioned:
                    mentioned.append(sentence.speaker)
                decisions.append(dict(text=sentence.text[:4000], context=items[i-1].text[:4000] if i else None,
                                      participants=mentioned[:100], **proof))
        return {"actions": actions, "decisions": decisions, "model": self.methods["actions"]}

    def analyze(self, text, language, include_summary=True):
        items = list(sentences(text))
        participants = list(dict.fromkeys(item.speaker for item in items if item.speaker))[:300]
        extraction = self.extract(items, participants, language)
        if not include_summary:
            return extraction
        result = self.summarize(text, language)
        ordering, frequencies = rank_sentences(items)
        sections = dict(
            topics=[term for term, _ in frequencies.most_common(8)],
            key_points=list(dict.fromkeys(items[i].text[:4000] for i in ordering[:6])),
            blockers=list(dict.fromkeys(s.text[:4000] for s in items if BLOCKER.search(s.text) and not s.text.endswith("?")))[:30],
            questions=list(dict.fromkeys(
                s.text[:4000] for i, s in enumerate(items) if s.text.endswith("?") and
                not any(re.match(r"(?:oui|non|yes|no|la réponse)\b", a.text, re.I) for a in items[i+1:i+3])
            ))[:30],
        )
        return {**extraction, "summary": result["summary"], "sections": sections, "participants": participants,
                "models": {"summary": result["model"], "actions": extraction["model"]}}
