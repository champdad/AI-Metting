import io
import time
import unittest
import wave
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app import store
from backend.app.collaboration_models import AudioRecording, Invitation
from backend.app.database import create_database
from backend.app.main import create_app
from backend.app.models import Base, Meeting, utcnow
from backend.app.schemas import Analyze
from ml.linear_model import ACTIONS_FILE, SUMMARY_FILE
from ml.pipeline import Pipeline


API = "/api/v1"
TEXT = ("Sophie : Nous avons décidé de lancer le portail auprès des clients pilotes.\n"
        "Sophie : Karim doit finaliser la page d’aide avant vendredi.\n"
        "Karim : Il faut développer une API avant demain.")


def wav_bytes():
    data = io.BytesIO()
    with wave.open(data, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes(b"\0\0" * 16000)
    return data.getvalue()


def fake_transcriber(path, language, progress):
    assert path.is_file()
    progress(50)
    return "fr", [dict(start=0.0, end=0.8, text="Karim doit finaliser la page d’aide avant vendredi.", speaker=None)]


class CollaborationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.database = "sqlite:///" + str(Path(self.temporary.name) / "test.db")
        self.audio = Path(self.temporary.name) / "audio"
        self.client = TestClient(create_app(self.database, audio_directory=self.audio, transcriber=fake_transcriber))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.admin = self.client
        self.app = self.client.app
        self.admin_profile = self.register(self.admin, "Sophie", "Admin")

    def call(self, client, method, route, status=200, **kwargs):
        response = client.request(method, API + route, **kwargs)
        self.assertEqual(response.status_code, status, response.text)
        return response.json() if response.content and response.headers.get("content-type", "").startswith("application/json") else response

    def register(self, client, first, last):
        return self.call(client, "POST", "/auth/register", 201, json=dict(
            first_name=first, last_name=last, email=f"{first.lower()}@example.test", password="test-password-2026"))

    def person(self, first, last):
        client = TestClient(self.app)
        self.addCleanup(client.close)
        return client, self.register(client, first, last)

    def team(self):
        return self.call(self.admin, "POST", "/teams", 201, json=dict(name="Projet", description="Equipe pilote"))

    def invite(self, team, person, role="member", accept=True):
        client, profile = person
        invitation = self.call(self.admin, "POST", f"/teams/{team['id']}/invitations", 201,
                               json=dict(email=profile["email"], role=role))
        inbox = self.call(client, "GET", "/invitations")
        self.assertEqual(inbox[-1]["status"], "pending")
        self.assertNotIn("code", inbox[-1])
        self.call(client, "POST", f"/invitations/{invitation['id']}/respond", 403,
                  json=dict(accept=accept, code="incorrect-code-1234"))
        answer = self.call(client, "POST", f"/invitations/{invitation['id']}/respond",
                           json=dict(accept=accept, code=invitation["code"]))
        self.assertEqual(answer["status"], "accepted" if accept else "declined")
        return invitation

    def analyze(self, client, team=None):
        return self.call(client, "POST", "/meetings/analyze", 201, json=dict(
            title="Lancement portail", meeting_date="2026-12-14", language="fr", transcript=TEXT,
            team_id=team["id"] if team else None))

    def test_authentication_private_meetings_and_existing_exports(self):
        anonymous = TestClient(self.app)
        self.addCleanup(anonymous.close)
        self.call(anonymous, "GET", "/meetings", 401)
        other, _ = self.person("Lucie", "Other")
        meeting = self.analyze(self.admin)
        self.assertTrue(meeting["summary"])
        self.assertTrue(meeting["decisions"])
        self.assertTrue(meeting["tasks"])
        self.assertEqual(self.call(other, "GET", "/meetings"), [])
        self.call(other, "GET", "/meetings/" + meeting["id"], 404)
        self.call(other, "GET", "/meetings/" + meeting["id"] + "/export", 404)
        for extension in ("pdf", "docx", "md", "json"):
            self.call(self.admin, "GET", "/meetings/" + meeting["id"] + "/export", params={"format": extension})
        imported = self.call(self.admin, "POST", "/meetings/upload", files={"file": ("text.txt", TEXT.encode(), "text/plain")})
        self.assertEqual(imported["transcript"], TEXT)
        self.assertTrue(self.call(self.admin, "POST", "/meetings/summarize", json={"transcript": TEXT})["summary"])
        self.assertTrue(self.call(self.admin, "POST", "/meetings/extract-actions", json={"transcript": TEXT})["actions"])
        self.call(self.admin, "POST", "/auth/logout", 204)
        self.call(self.admin, "GET", "/dashboard", 401)
        self.call(self.admin, "POST", "/auth/login", 401, json=dict(email=self.admin_profile["email"], password="incorrect-password"))
        self.call(self.admin, "POST", "/auth/login", json=dict(email=self.admin_profile["email"], password="test-password-2026"))
        self.assertEqual(self.call(self.admin, "GET", "/dashboard")["total"], 1)

    def test_members_roles_invitations_and_profiles(self):
        team = self.team()
        manager = self.person("Manager", "Test")
        member = self.person("Karim", "Test")
        declined = self.person("Lucie", "Test")
        self.invite(team, manager, "manager")
        self.invite(team, member)
        self.invite(team, declined, accept=False)
        profile = member[1]
        custom = {key: profile[key] for key in ("first_name", "last_name", "email", "photo")}
        custom.update(professional_role="Architecte API sur mesure", department="Innovation numérique", skills="API Python")
        updated = self.call(member[0], "PUT", "/users/profile", json=custom)
        self.assertEqual(updated["professional_role"], "Architecte API sur mesure")
        members = self.call(manager[0], "GET", f"/teams/{team['id']}/members")
        self.assertEqual(next(item for item in members if item["id"] == profile["id"])["role"], "member")
        self.call(member[0], "PUT", f"/teams/{team['id']}", 403, json={"name": "No"})
        self.call(manager[0], "DELETE", f"/teams/{team['id']}/members/{profile['id']}", 403)
        self.call(declined[0], "GET", f"/teams/{team['id']}/members", 404)
        self.call(self.admin, "PUT", f"/teams/{team['id']}/members/{self.admin_profile['id']}", 409, json={"role": "member"})
        self.call(self.admin, "PUT", f"/teams/{team['id']}/members/{manager[1]['id']}", json={"role": "admin"})
        self.call(self.admin, "PUT", f"/teams/{team['id']}/members/{self.admin_profile['id']}", json={"role": "manager"})
        invitation = self.call(manager[0], "POST", f"/teams/{team['id']}/invitations", 201,
                               json={"email": "expired@example.test", "role": "member"})
        engine, sessions = create_database(self.database)
        with sessions() as session:
            session.get(Invitation, UUID(invitation["id"])).expires_at = utcnow() - timedelta(days=1)
            session.commit()
        engine.dispose()
        invitations = self.call(manager[0], "GET", f"/teams/{team['id']}/invitations")
        self.assertEqual(next(i for i in invitations if i["id"] == invitation["id"])["status"], "expired")
        self.call(manager[0], "DELETE", f"/teams/{team['id']}/members/{member[1]['id']}", 204)
        self.assertEqual(self.call(member[0], "GET", "/teams"), [])

    def test_task_review_assignment_filters_comments_and_access(self):
        team = self.team()
        manager = self.person("Manager", "Test")
        karim = self.person("Karim", "Backend")
        outsider = self.person("Out", "Sider")
        self.invite(team, manager, "manager")
        self.invite(team, karim)
        profile = karim[1]
        self.call(karim[0], "PUT", "/users/profile", json=dict(first_name="Karim", last_name="Backend",
                  email=profile["email"], professional_role="Développeur Backend", department="Technique", skills="API"))
        meeting = self.analyze(manager[0], team)
        tasks = self.call(manager[0], "GET", "/tasks")
        self.assertTrue(tasks)
        task = next(item for item in tasks if "Karim doit" in item["description"])
        self.assertEqual(task["suggested_id"], profile["id"])
        self.assertEqual(task["review"], "proposed")
        self.assertEqual(self.call(karim[0], "GET", "/tasks"), [])
        self.call(karim[0], "PUT", f"/tasks/{task['id']}/assign", 403,
                  json=dict(version=task["version"], assignee_id=profile["id"]))
        self.call(manager[0], "PUT", f"/tasks/{task['id']}/assign", 422,
                  json=dict(version=task["version"], assignee_id=outsider[1]["id"]))
        self.call(outsider[0], "GET", "/meetings/" + meeting["id"], 404)
        self.call(manager[0], "PUT", f"/tasks/{task['id']}/assign", json=dict(
            version=task["version"], assignee_id=profile["id"], due_date="2026-12-15", priority="High", title="Finaliser la page"))
        assigned = self.call(karim[0], "GET", "/tasks")
        self.assertEqual(len(assigned), 1)
        self.assertEqual(assigned[0]["assignee_id"], profile["id"])
        self.call(karim[0], "PATCH", f"/tasks/{task['id']}/status", json={"status": "Waiting", "version": assigned[0]["version"]})
        waiting = self.call(karim[0], "GET", "/tasks", params={"status": "Waiting", "priority": "High", "assignee_id": profile["id"]})
        self.assertEqual(len(waiting), 1)
        self.call(karim[0], "POST", f"/tasks/{task['id']}/comments", 201, json={"content": "En attente de validation."})
        self.assertEqual(self.call(manager[0], "GET", f"/tasks/{task['id']}/comments")[0]["content"], "En attente de validation.")
        self.call(outsider[0], "GET", f"/tasks/{task['id']}/comments", 404)
        self.call(karim[0], "DELETE", "/meetings/" + meeting["id"], 403)
        latest = self.call(manager[0], "GET", "/meetings/" + meeting["id"])
        self.assertFalse(self.call(karim[0], "GET", "/meetings/" + meeting["id"])["can_manage"])
        self.assertTrue(latest["can_manage"])
        self.assertEqual(self.call(karim[0], "GET", "/tasks/progress")["accepted"], 1)
        self.call(karim[0], "PATCH", f"/tasks/{task['id']}/status", json={"status": "Completed", "version": latest["version"]})
        self.assertEqual(self.call(karim[0], "GET", "/tasks/progress")["completed"], 1)
        other_tasks = self.call(manager[0], "GET", "/tasks")
        api_task = next(item for item in other_tasks if "API" in item["description"])
        self.assertEqual(api_task["suggested_id"], profile["id"])
        self.call(manager[0], "PUT", f"/tasks/{api_task['id']}/assign", json=dict(
            version=api_task["version"], review="rejected"))
        self.assertEqual(self.call(manager[0], "GET", "/tasks/progress")["rejected"], 1)

    def test_share_existing_report_and_archive_team(self):
        personal = self.analyze(self.admin)
        team = self.team()
        member = self.person("Karim", "Test")
        self.invite(team, member)
        shared = self.call(self.admin, "POST", f"/meetings/{personal['id']}/share",
                           json=dict(team_id=team["id"], version=personal["version"]))
        self.assertEqual(shared["team_id"], team["id"])
        self.assertEqual(shared["summary"], personal["summary"])
        self.assertEqual(self.call(member[0], "GET", "/meetings")[0]["id"], personal["id"])
        self.assertTrue(all(task["review"] == "proposed" for task in shared["tasks"]))
        self.call(self.admin, "DELETE", f"/teams/{team['id']}", 204)
        self.assertEqual(self.call(member[0], "GET", "/meetings"), [])
        engine, sessions = create_database(self.database)
        with sessions() as session:
            self.assertIsNotNone(session.get(Meeting, UUID(personal["id"])))
        engine.dispose()

    def test_audio_workflow_with_test_transcriber(self):
        other, _ = self.person("Other", "Test")
        self.call(self.admin, "POST", "/audio/upload", 422, data={"consent": "false"},
                  files={"file": ("audio.wav", wav_bytes(), "audio/wav")})
        self.call(self.admin, "POST", "/audio/upload", 422, data={"consent": "true"},
                  files={"file": ("audio.exe", wav_bytes(), "audio/wav")})
        self.call(self.admin, "POST", "/audio/upload", 422, data={"consent": "true"},
                  files={"file": ("fake.wav", b"not a sound", "audio/wav")})
        with patch("backend.app.audio.MAX_SIZE", 100):
            self.call(self.admin, "POST", "/audio/upload", 413, data={"consent": "true"},
                      files={"file": ("audio.wav", wav_bytes(), "audio/wav")})
        recording = self.call(self.admin, "POST", "/audio/upload", 201, data={"consent": "true"},
                              files={"file": ("audio.wav", wav_bytes(), "audio/wav")})
        self.assertEqual(recording["duration"], 1)
        route = "/audio/" + recording["id"]
        self.call(other, "GET", route + "/file", 404)
        self.assertEqual(self.call(self.admin, "GET", route + "/file").content, wav_bytes())
        self.call(self.admin, "POST", route + "/analyze", 409, json=dict(title="Audio", meeting_date="2026-12-20", language="fr"))
        self.call(self.admin, "POST", route + "/transcribe", 202, json={"language": "auto"})
        for _ in range(100):
            current = self.call(self.admin, "GET", route)
            if current["status"] == "transcribed":
                break
            time.sleep(0.05)
        self.assertEqual(current["status"], "transcribed")
        self.assertEqual(current["progress"], 100)
        self.assertIsNone(current["segments"][0]["speaker"])
        segments = current["segments"]
        segments[0]["speaker"] = "Sophie"
        self.call(self.admin, "PUT", route + "/transcription", json=dict(
            transcript="Sophie: " + segments[0]["text"], segments=segments, validate_transcript=True))
        meeting = self.call(self.admin, "POST", route + "/analyze", 201, json=dict(title="Audio", meeting_date="2026-12-20", language="fr"))
        self.assertTrue(meeting["summary"])
        self.assertTrue(meeting["tasks"])
        self.assertEqual(meeting["audio_id"], recording["id"])
        self.call(self.admin, "POST", route + "/analyze", 409, json=dict(title="Audio", meeting_date="2026-12-20", language="fr"))
        self.call(self.admin, "DELETE", route, 204)
        self.call(self.admin, "GET", route + "/file", 410)
        self.assertTrue(self.call(self.admin, "GET", route)["transcript"])
        self.assertEqual(self.call(self.admin, "GET", "/meetings/" + meeting["id"])["id"], meeting["id"])

    def test_team_audio_permissions(self):
        team = self.team()
        member = self.person("Karim", "Test")
        self.invite(team, member)
        recording = self.call(self.admin, "POST", "/audio/upload", 201,
            data={"consent": "true", "team_id": team["id"]}, files={"file": ("audio.wav", wav_bytes(), "audio/wav")})
        route = "/audio/" + recording["id"]
        self.call(member[0], "GET", route, 404)
        self.call(member[0], "POST", route + "/transcribe", 403, json={"language": "fr"})
        self.call(self.admin, "POST", route + "/transcribe", 202, json={"language": "fr"})
        for _ in range(100):
            recording = self.call(self.admin, "GET", route)
            if recording["status"] == "transcribed":
                break
            time.sleep(0.05)
        self.assertEqual(recording["status"], "transcribed")
        self.call(self.admin, "PUT", route + "/transcription", json=dict(
            transcript=recording["transcript"], segments=recording["segments"], validate_transcript=True))
        meeting = self.call(self.admin, "POST", route + "/analyze", 201,
            json=dict(title="Audio équipe", meeting_date="2026-12-20", language="fr"))
        self.assertEqual(meeting["team_id"], team["id"])
        self.call(member[0], "GET", route + "/file")
        self.call(member[0], "DELETE", route, 403)

    def test_expired_audio_is_removed(self):
        recording = self.call(self.admin, "POST", "/audio/upload", 201, data={"consent": "true"},
                              files={"file": ("audio.wav", wav_bytes(), "audio/wav")})
        engine, sessions = create_database(self.database)
        with sessions() as session:
            row = session.get(AudioRecording, UUID(recording["id"]))
            path = self.audio / row.storage_name
            self.assertTrue(path.is_file())
            row.expires_at = utcnow() - timedelta(days=1)
            session.commit()
        engine.dispose()
        route = "/audio/" + recording["id"]
        self.call(self.admin, "GET", route + "/file", 410)
        self.assertFalse(path.exists())
        self.assertTrue(self.call(self.admin, "GET", route)["deleted"])


class LegacyMigrationTests(unittest.TestCase):
    def test_existing_schema_and_reports_are_preserved(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            database = "sqlite:///" + str(path / "legacy.db")
            engine, sessions = create_database(database)
            original = ["meetings", "transcripts", "summaries", "participants", "decisions", "action_items"]
            Base.metadata.create_all(engine, tables=[Base.metadata.tables[name] for name in original])
            pipeline = Pipeline(SUMMARY_FILE, ACTIONS_FILE)
            payload = Analyze(title="Ancienne réunion", meeting_date="2026-12-01", transcript=TEXT)
            with sessions() as session:
                analysis = pipeline.analyze(TEXT, "fr")
                meeting = store.create(session, payload, analysis)
                session.commit()
                meeting_id = str(meeting.id)
                summary = meeting.summary.content
                task_count = len(meeting.tasks)
            engine.dispose()
            with TestClient(create_app(database, audio_directory=path / "audio", transcriber=fake_transcriber)) as client:
                response = client.post(API + "/auth/register", json=dict(first_name="Owner", last_name="Legacy",
                                       email="owner@example.test", password="legacy-password"))
                self.assertEqual(response.status_code, 201)
                response = client.get(API + "/meetings/" + meeting_id)
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["summary"], summary)
                self.assertEqual(len(result["tasks"]), task_count)
                self.assertIsNone(result["team_id"])
                self.assertTrue(result["can_manage"])


if __name__ == "__main__":
    unittest.main()
