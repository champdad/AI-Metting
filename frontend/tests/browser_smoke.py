"""End-to-end browser smoke test using Chrome's simulated microphone.

Run from the project root after building the frontend. Requires websocket-client.
The database, browser profile and audio files are temporary. The speech recognizer
is a deterministic fixture; the actual meeting-analysis models are loaded.
"""

import json
import os
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
import websocket
from fastapi.staticfiles import StaticFiles

from backend.app.main import create_app
from backend.tests.test_collaboration import fake_transcriber, wav_bytes

ROOT = Path(__file__).resolve().parents[2]
CHROME = os.getenv("CHROME_PATH", r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def wait_for(callback, description, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if callback():
            return
        time.sleep(0.2)
    raise AssertionError("Timed out: " + description)


class Browser:
    def __init__(self, url):
        self.connection = websocket.create_connection(url, timeout=10, http_no_proxy=["127.0.0.1", "localhost"])
        self.identifier = 0

    def call(self, method, params=None):
        self.identifier += 1
        identifier = self.identifier
        self.connection.send(json.dumps({"id": identifier, "method": method, "params": params or {}}))
        while True:
            item = json.loads(self.connection.recv())
            if item.get("id") == identifier:
                if "error" in item:
                    raise RuntimeError(item["error"])
                return item.get("result", {})

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", dict(expression=expression, returnByValue=True, awaitPromise=True))
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def wait(self, expression, description):
        wait_for(lambda: self.evaluate(expression), description)

    def click(self, text):
        text = json.dumps(text)
        self.evaluate(f"""(() => {{
            const button = [...document.querySelectorAll('button')].find(b => b.textContent.trim() === {text});
            if (!button || button.disabled) throw new Error('Button unavailable: ' + {text});
            button.click();
        }})()""")

    def fill(self, label, value, scope=None):
        root = "document" if scope is None else "document.querySelector(" + json.dumps(scope) + ")"
        self.evaluate(f"""(() => {{
            const label = [...{root}.querySelectorAll('label')].find(e => e.childNodes[0]?.textContent.trim() === {json.dumps(label)});
            const input = label?.querySelector('input,textarea,select');
            if (!input) throw new Error('Input unavailable: ' + {json.dumps(label)});
            const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), 'value').set;
            setter.call(input, {json.dumps(value)});
            input.dispatchEvent(new Event(input.tagName === 'SELECT' ? 'change' : 'input', {{bubbles:true}}));
        }})()""")

    def navigate(self, path, title):
        self.evaluate("location.hash = " + json.dumps(path))
        self.wait("document.querySelector('h1')?.textContent === " + json.dumps(title), title)


def smoke(browser, audio_file):
    browser.wait("document.querySelector('h1')?.textContent === 'Connexion'", "login")
    browser.click("Créer un compte")
    browser.fill("Prénom", "Sophie")
    browser.fill("Nom", "Test")
    browser.fill("Adresse e-mail", "sophie@example.test")
    browser.fill("Mot de passe", "browser-test-password")
    browser.click("S’inscrire")
    browser.wait("document.querySelector('h1')?.textContent === 'Tableau de bord'", "dashboard")
    print("PASS registration and dashboard")

    browser.navigate("/profile", "Mon profil")
    browser.fill("Poste professionnel", "Autre")
    browser.fill("Votre intitulé personnalisé", "Architecte de systèmes embarqués")
    browser.fill("Département ou service", "Innovation")
    browser.click("Enregistrer le profil")
    browser.wait("document.body.textContent.includes('Profil enregistré.')", "custom profile saved")
    print("PASS custom professional profile")

    browser.navigate("/teams", "Équipes")
    browser.fill("Nom de l’équipe", "Équipe navigateur")
    browser.fill("Description", "Équipe de validation")
    browser.click("Créer une équipe")
    browser.wait("document.body.textContent.includes('Équipe navigateur')", "team created")
    browser.wait("document.body.textContent.includes('Administrateur')", "team member role")
    print("PASS team creation")

    browser.navigate("/new", "Nouvelle réunion")
    browser.click("Charger un exemple")
    browser.wait("document.querySelector('textarea')?.value.length > 100", "sample loaded")
    browser.click("Analyser la réunion")
    browser.wait("document.body.textContent.includes('Actions à suivre')", "existing analysis")
    browser.click("Valider")
    browser.wait("document.body.textContent.includes('Compte rendu validé.')", "report validation")
    print("PASS existing meeting analysis and validation")

    browser.evaluate("document.querySelector('.shareMeeting summary').click()")
    browser.wait("document.querySelector('.shareMeeting select')?.options.length > 1", "team picker")
    team_id = browser.evaluate("document.querySelector('.shareMeeting select').options[1].value")
    browser.fill("Équipe", team_id, ".shareMeeting")
    browser.click("Partager le compte rendu")
    browser.wait("document.body.textContent.includes('Réunion partagée avec l’équipe.')", "meeting shared")
    browser.navigate("/tasks", "Tâches")
    browser.wait("document.querySelectorAll('.taskList li').length > 0", "task list")
    browser.click("Détails et commentaires")
    browser.wait("document.querySelector('.taskCollab select')?.options.length > 1", "available assignee")
    person = browser.evaluate("document.querySelector('.taskCollab select').options[1].value")
    browser.fill("Responsable", person, ".taskCollab")
    browser.click("Valider l’attribution")
    browser.wait("document.querySelector('.taskList li')?.textContent.includes('Sophie Test')", "assignment accepted")
    browser.click("Détails et commentaires")
    browser.fill("Avancement ou commentaire", "Commentaire de validation", ".taskCollab")
    browser.click("Ajouter un commentaire")
    browser.wait("document.querySelector('.taskCollab')?.textContent.includes('Commentaire de validation')", "comment saved")
    print("PASS meeting sharing, task assignment and comment")
    browser.navigate("/audio", "Enregistrements audio")
    browser.evaluate("document.querySelector('input[type=checkbox]').click()")
    browser.click("Enregistrer une réunion")
    browser.wait("document.body.textContent.includes('● Enregistrement')", "recording started")
    time.sleep(1)
    browser.click("Pause")
    browser.wait("document.body.textContent.includes('En pause')", "recording paused")
    browser.click("Reprendre")
    time.sleep(1)
    browser.click("Arrêter")
    browser.wait("document.querySelector('audio[src^=blob]') !== null", "recorded audio preview")
    print("PASS microphone capture, timer, pause, resume, stop and preview (simulated microphone)")

    root = browser.call("DOM.getDocument")["root"]["nodeId"]
    node = browser.call("DOM.querySelector", {
        "nodeId": root, "selector": "input[aria-label='Importer un fichier audio']"
    })["nodeId"]
    browser.call("DOM.setFileInputFiles", {"nodeId": node, "files": [str(audio_file)]})
    browser.wait("document.body.textContent.includes('test-audio.wav')", "audio imported")
    browser.click("Lancer la transcription")
    browser.wait("document.body.textContent.includes('Segments horodatés')", "transcription available")
    browser.click("Valider la transcription")
    browser.wait("document.body.textContent.includes('Transcription validée')", "validated transcript")
    browser.click("Analyser la réunion")
    browser.wait("document.body.textContent.includes('Actions à suivre')", "audio to meeting report")
    print("PASS WAV import, simulated transcription, validation and existing analysis pipeline")


def main():
    with TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        path = Path(directory)
        audio_file = path / "test-audio.wav"
        audio_file.write_bytes(wav_bytes())
        app = create_app("sqlite:///" + str(path / "test.db"), audio_directory=path / "audio",
                         transcriber=fake_transcriber)
        app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            wait_for(lambda: server.started, "test server")
            profile = path / "chrome"
            flags = [CHROME, "--headless=new", "--disable-gpu", "--disable-background-networking",
                     "--no-first-run", "--remote-debugging-port=0", "--remote-allow-origins=*",
                     "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                     "--user-data-dir=" + str(profile), f"http://127.0.0.1:{port}/"]
            if os.getenv("CHROME_TEST_NO_SANDBOX") == "1":
                flags.insert(1, "--no-sandbox")
            log = (path / "chrome.log").open("w", encoding="utf-8")
            process = subprocess.Popen(flags, stdout=log, stderr=log, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            browser = None
            try:
                address = profile / "DevToolsActivePort"
                wait_for(address.exists, "Chrome debugger")
                chrome_port = address.read_text().splitlines()[0]
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                pages = []

                def debugger_ready():
                    try:
                        with opener.open(f"http://127.0.0.1:{chrome_port}/json", timeout=2) as response:
                            pages[:] = json.load(response)
                        return any(item["type"] == "page" for item in pages)
                    except OSError:
                        return False

                wait_for(debugger_ready, "Chrome debugger HTTP endpoint")
                page = next(item for item in pages if item["type"] == "page")
                browser = Browser(page["webSocketDebuggerUrl"])
                smoke(browser, audio_file)
            except Exception:
                log.flush()
                print((path / "chrome.log").read_text(encoding="utf-8", errors="replace")[-2500:])
                raise
            finally:
                if browser:
                    browser.connection.close()
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
                server.should_exit = True
                thread.join(timeout=10)
                log.close()


if __name__ == "__main__":
    main()
