"""Build reproducible bilingual transcripts with sentence-level annotations."""

import random


# Each tuple has a category, a summary annotation, and the utterance.
TRAIN = {
    "fr": [
        [
            ("other", False, "Bonjour, tout le monde m’entend ?"),
            ("other", True, "Le retard sur {topic} vient de {issue}."),
            ("decision", True, "Nous avons décidé de commencer {topic} avec un groupe pilote."),
            ("action", True, "{owner} doit préparer {deliverable} avant vendredi."),
            ("action", False, "Je vais contacter le support pour obtenir les accès."),
            ("other", False, "Nous pourrions revoir l’ordre du jour lors de la prochaine réunion."),
            ("other", False, "Merci pour vos retours et bonne journée."),
        ],
        [
            ("other", False, "J’ouvre le document partagé."),
            ("action", True, "{owner} prendra en charge {deliverable}."),
            ("other", False, "On a parlé de {topic} pendant la dernière réunion."),
            ("decision", True, "La proposition de décaler {topic} est adoptée."),
            ("other", True, "Le principal blocage reste {issue}."),
            ("other", False, "Est-ce que {owner} doit préparer {deliverable} ?"),
            ("other", False, "C’était le dernier point du jour."),
        ],
        [
            ("other", True, "Le budget de {topic} est inférieur aux prévisions."),
            ("decision", True, "La décision est prise : {topic} passera par une phase de test."),
            ("other", False, "Pourrait-on demander une nouvelle estimation ?"),
            ("action", True, "{owner} s’occupera de {deliverable} avant jeudi."),
            ("other", False, "Je ne vais pas contacter le fournisseur aujourd’hui."),
            ("other", False, "Pardon, j’avais coupé mon micro."),
            ("action", True, "Il faut vérifier que {issue} ne bloque plus le projet."),
        ],
        [
            ("other", False, "Merci de patienter pendant que j’affiche l’ordre du jour."),
            ("other", False, "{owner} avait préparé {deliverable} le mois dernier."),
            ("other", True, "Les essais de {topic} ont montré un problème : {issue}."),
            ("action", True, "Mission pour {owner} : transmettre {deliverable} à l’équipe qualité."),
            ("decision", True, "L’option retenue consiste à ouvrir {topic} progressivement."),
            ("other", False, "La proposition a été présentée sans vote."),
            ("other", False, "Peut-être que {owner} pourra faire une démonstration."),
        ],
    ],
    "en": [
        [
            ("other", False, "Hello everyone, can you hear me?"),
            ("other", True, "The delay to {topic} is due to {issue}."),
            ("decision", True, "We decided to start {topic} with a pilot group."),
            ("action", True, "{owner} must prepare {deliverable} by Friday."),
            ("action", False, "I will contact support to get the right permissions."),
            ("other", False, "We could change the agenda at the next meeting."),
            ("other", False, "Thanks for your time and have a good day."),
        ],
        [
            ("other", False, "I am opening the shared document."),
            ("action", True, "{owner} is responsible for preparing {deliverable}."),
            ("other", False, "We discussed {topic} at the last meeting."),
            ("decision", True, "The proposal to postpone {topic} has passed."),
            ("other", True, "The remaining blocker is {issue}."),
            ("other", False, "Must {owner} prepare {deliverable}?"),
            ("other", False, "That was the last agenda item."),
        ],
        [
            ("other", True, "The budget for {topic} is lower than forecast."),
            ("decision", True, "The committee voted to put {topic} through a trial phase."),
            ("other", False, "Could we ask for a new estimate?"),
            ("action", True, "{owner} has agreed to deliver {deliverable} by Thursday."),
            ("other", False, "I will not contact the supplier today."),
            ("other", False, "Sorry, I forgot to unmute myself."),
            ("action", True, "Assigned to {owner}: verify whether {issue} still blocks the project."),
        ],
        [
            ("other", False, "Give me a minute to bring up the agenda."),
            ("other", False, "{owner} prepared {deliverable} last month."),
            ("other", True, "Testing {topic} exposed an issue: {issue}."),
            ("action", True, "Task for {owner}: send {deliverable} to the quality team."),
            ("decision", True, "The option selected is a phased release for {topic}."),
            ("other", False, "The proposal was circulated and no vote took place."),
            ("other", False, "Maybe {owner} could run a demo."),
        ],
    ],
}

VALIDATION = {
    "fr": [
        [
            ("other", False, "Merci d’avoir accepté cette réunion."),
            ("action", True, "{owner} a pour mission de publier {deliverable} avant lundi."),
            ("other", True, "Nous attendons encore de résoudre {issue}."),
            ("decision", True, "Nous approuvons un déploiement limité de {topic}."),
            ("other", False, "C’est une option à discuter, rien n’est arrêté."),
            ("other", False, "Le fichier partagé est en haut de la fenêtre."),
        ],
        [
            ("other", True, "Les utilisateurs ont signalé {issue} durant les essais."),
            ("other", False, "Je peux répéter la question si besoin."),
            ("decision", True, "Le comité adopte le report de {topic}."),
            ("other", False, "{owner} avait diffusé la première version en septembre."),
            ("action", True, "{owner} doit préparer {deliverable} avant mardi."),
            ("other", False, "Et si nous arrêtions les essais ?"),
        ],
    ],
    "en": [
        [
            ("other", False, "Thank you for joining at such short notice."),
            ("action", True, "{owner} is tasked with publishing {deliverable} by Monday."),
            ("other", True, "We are still waiting to resolve {issue}."),
            ("decision", True, "The committee approved a limited rollout for {topic}."),
            ("other", False, "That is an option to discuss later."),
            ("other", False, "The shared file is at the top of the window."),
        ],
        [
            ("other", True, "Users reported {issue} during the trial."),
            ("other", False, "I can repeat the question if you missed it."),
            ("decision", True, "We approved a delay for {topic}."),
            ("other", False, "{owner} circulated the first version in September."),
            ("action", True, "{owner} needs to update {deliverable} by Tuesday."),
            ("other", False, "What if we stopped testing?"),
        ],
    ],
}

TEST = {
    "fr": [
        [
            ("other", True, "Les retours des usagers sur {topic} sont positifs, sauf pour {issue}."),
            ("other", False, "{owner} a accueilli les nouveaux collègues ce matin."),
            ("decision", True, "Nous retenons le lancement de {topic} en deux étapes."),
            ("other", False, "Rien n’a encore été décidé sur la communication."),
            ("action", True, "{owner} devra publier {deliverable} avant mercredi."),
            ("other", False, "Peut-on déjà informer les partenaires ?"),
            ("other", False, "Le lien de la réunion figure dans le calendrier."),
        ],
        [
            ("other", False, "La réunion précédente a duré vingt minutes."),
            ("action", True, "{owner} est chargé de mettre à jour {deliverable}."),
            ("other", True, "Le déploiement de {topic} est bloqué par {issue}."),
            ("other", False, "On pourrait simplement conserver la version actuelle."),
            ("action", True, "Je vais vérifier les accès avant vendredi."),
            ("decision", True, "Le comité donne son feu vert pour prolonger les essais de {topic}."),
            ("other", False, "Une fois le point traité, je vous laisse partir."),
        ],
    ],
    "en": [
        [
            ("other", True, "Feedback on {topic} was positive except for {issue}."),
            ("other", False, "{owner} welcomed the new colleagues this morning."),
            ("decision", True, "We agreed to launch {topic} in two stages."),
            ("other", False, "No decision has been made about communications."),
            ("action", True, "{owner} needs to publish {deliverable} by Wednesday."),
            ("other", False, "Can we update the partners already?"),
            ("other", False, "The meeting link is in the calendar."),
        ],
        [
            ("other", False, "The previous call lasted twenty minutes."),
            ("action", True, "{owner} is in charge of updating {deliverable}."),
            ("other", True, "The launch of {topic} is blocked by {issue}."),
            ("other", False, "We might simply stick with the current release."),
            ("action", True, "I'll check the permissions by Friday."),
            ("decision", True, "The committee gave the go-ahead to extend trials for {topic}."),
            ("other", False, "You can leave after we cover this item."),
        ],
    ],
}

# Topics, deliverables, and speakers do not cross the three partitions.
SCENARIOS = {
    "train": [
        (("la bibliothèque mobile", "le manque de bénévoles", "le planning des tournées"),
         ("the mobile library", "a volunteer shortage", "the route schedule")),
        (("le service de réservation", "un conflit de créneaux", "le formulaire"),
         ("the booking service", "overlapping time slots", "the form")),
        (("le programme de formation", "une salle indisponible", "le guide de cours"),
         ("the training programme", "an unavailable classroom", "the course guide")),
        (("la migration du catalogue", "des références en double", "le tableau de correspondance"),
         ("the catalogue migration", "duplicate records", "the mapping table")),
        (("la newsletter", "des adresses périmées", "le calendrier de publication"),
         ("the newsletter", "expired addresses", "the publication calendar")),
        (("l’inventaire du matériel", "une liste incomplète", "le registre"),
         ("the equipment inventory", "an incomplete list", "the register")),
        (("le portail fournisseurs", "une erreur de connexion", "la documentation technique"),
         ("the supplier portal", "a sign-in error", "the technical documentation")),
        (("le festival", "un calendrier trop serré", "le programme des ateliers"),
         ("the festival", "a tight schedule", "the workshop programme")),
    ],
    "validation": [
        (("la plateforme d’inscription", "un parcours trop long", "la fiche d’accompagnement"),
         ("the registration platform", "a lengthy process", "the help sheet")),
        (("le suivi des colis", "des mises à jour tardives", "la procédure d’alerte"),
         ("parcel tracking", "late updates", "the alert procedure")),
        (("le plan de recyclage", "des bacs manquants", "la carte des sites"),
         ("the recycling plan", "missing bins", "the site map")),
    ],
    "test": [
        (("le nouvel espace de travail", "une signalétique peu claire", "la note de présentation"),
         ("the new workspace", "unclear signage", "the briefing note")),
        (("le système d’archivage", "l’absence d’un index fiable", "le plan de classement"),
         ("the archiving system", "the lack of a reliable index", "the filing plan")),
        (("la médiathèque", "des sous-titres manquants", "la matrice d’accessibilité"),
         ("the media centre", "missing subtitles", "the accessibility matrix")),
        (("le prêt de vélos", "l’état des stations", "le guide de maintenance"),
         ("the bike loan scheme", "the condition of docking stations", "the maintenance guide")),
    ],
}

SPEAKERS = {
    "train": {"fr": ["Alice", "Karim", "Lina", "Hugo", "Nora"], "en": ["Ava", "Oliver", "Maya", "Leo", "Taylor"]},
    "validation": {"fr": ["Samir", "Chloé", "Arthur"], "en": ["Ellie", "Ryan", "Robert"]},
    "test": {"fr": ["Rania", "Basile", "Zoé"], "en": ["Grace", "Jamie", "Iris"]},
}


def synthetic_corpus():
    corpus = {}
    for split, templates in [("train", TRAIN), ("validation", VALIDATION), ("test", TEST)]:
        meetings = []
        for language_index, language in enumerate(("fr", "en")):
            rng = random.Random(f"meeting-assistant-{split}-{language}")
            for topic_index, scenario in enumerate(SCENARIOS[split]):
                topic, issue, deliverable = scenario[language_index]
                for template_index, template in enumerate(templates[language]):
                    names = rng.sample(SPEAKERS[split][language], k=3)
                    lines = [
                        {
                            "speaker": names[index % len(names)],
                            "text": text.format(topic=topic, issue=issue, deliverable=deliverable, owner=names[1]),
                            "category": category,
                            "summary": summary,
                        }
                        for index, (category, summary, text) in enumerate(template)
                    ]
                    meetings.append({
                        "id": f"{split}-{language}-{topic_index}-{template_index}",
                        "language": language,
                        "sentences": lines,
                    })
        corpus[split] = meetings
    return corpus
