import unittest

from ml.linear_model import ACTIONS_FILE, SUMMARY_FILE
from ml.pipeline import Pipeline, rule_label


class TrainedModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline = Pipeline(SUMMARY_FILE, ACTIONS_FILE)

    def test_trained_classifier_adds_an_action_not_recognized_by_rules(self):
        action = "Jamie is in charge of updating the filing plan by Tuesday."
        self.assertEqual(rule_label(action), "other")
        text = (
            "Jamie: Hello everyone, can you hear me?\n"
            f"Iris: {action}\n"
            "Jamie: We agreed to launch the workspace in two stages.\n"
            "Iris: No decision has been made about communications.\n"
            "Jamie: Could we ask for a new estimate?"
        )
        result = self.pipeline.analyze(text, "en")
        self.assertEqual(result["models"], {"summary": "Résumé extractif", "actions": "Actions et décisions"})
        self.assertEqual([task["description"] for task in result["actions"]], [action])
        task = result["actions"][0]
        self.assertEqual(task["owner"], "Jamie")
        self.assertEqual(task["deadline"], "Tuesday")
        self.assertEqual(task["source"], f"Iris: {action}")
        self.assertGreater(task["confidence"], 0)
        self.assertEqual(len(result["decisions"]), 1)
        self.assertIn(action, result["summary"])
        self.assertNotIn("Hello everyone", result["summary"])

    def test_french_analysis_preserves_context_and_excludes_tentative_actions(self):
        result = self.pipeline.analyze(
            "Inès: Nous avons décidé d’ouvrir le portail aux pilotes.\n"
            "Raphaël: Inès doit vérifier la documentation avant jeudi.\n"
            "Inès: Pourrait-on inviter des partenaires ?", "fr"
        )
        self.assertEqual(len(result["actions"]), 1)
        self.assertEqual(result["actions"][0]["owner"], "Inès")
        self.assertEqual(result["actions"][0]["deadline"], "jeudi")
        self.assertEqual(len(result["decisions"]), 1)
        self.assertIn("Pourrait-on inviter des partenaires ?", result["sections"]["questions"])

    def test_empty_input_returns_an_empty_summary(self):
        self.assertEqual(self.pipeline.summarize("   ", "fr")["summary"], "")


if __name__ == "__main__":
    unittest.main()
