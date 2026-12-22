"""Run the installed, real Whisper model through the audio API.

Run explicitly after installing requirements-audio.txt, with an optional
short, nonsensitive speech recording: python -m backend.tests.verify_whisper
--audio path/to/sample.wav. Without a file, synthesize a test sentence with
an installed French or English Windows voice.
"""

import argparse
import datetime
import os
import subprocess
import tempfile
import time
from pathlib import Path
from importlib.metadata import version

from fastapi.testclient import TestClient

from backend.app.main import create_app


def synthesize_sample(destination):
    command = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @($speaker.GetInstalledVoices() | Where-Object { $_.Enabled })
    $voice = $voices | Where-Object { $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'fr' } | Select-Object -First 1
    if (-not $voice) {
        $voice = $voices | Where-Object { $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'en' } | Select-Object -First 1
    }
    if (-not $voice) { throw 'No French or English Windows speech voice is installed. Supply --audio.' }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $language = $voice.VoiceInfo.Culture.TwoLetterISOLanguageName
    $speaker.SetOutputToWaveFile($env:MEETING_WHISPER_TEST_WAV)
    if ($language -eq 'fr') {
        $speaker.Speak('Nous avons décidé de lancer le portail. Karim doit finaliser la documentation avant vendredi.')
    } else {
        $speaker.Speak('We decided to launch the portal. Jamie must finalize the documentation by Friday.')
    }
    Write-Output $language
} finally {
    $speaker.Dispose()
}
"""
    environment = dict(os.environ, MEETING_WHISPER_TEST_WAV=str(destination))
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            env=environment, capture_output=True, text=True, errors="replace",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or not destination.is_file():
        raise RuntimeError("Windows speech synthesis unavailable. Run again with --audio <speech file>. " + result.stderr.strip())
    return result.stdout.strip().splitlines()[-1]


def convert_audio(source, destination, codec, rate, sample_format):
    import av

    with av.open(str(source)) as original, av.open(str(destination), "w") as output:
        stream = output.add_stream(codec, rate=rate)
        stream.codec_context.layout = "mono"
        stream.codec_context.format = sample_format
        resampler = av.AudioResampler(format=sample_format, layout="mono", rate=rate)
        for frame in original.decode(audio=0):
            for converted in resampler.resample(frame):
                output.mux(stream.encode(converted))
        for converted in resampler.resample(None):
            output.mux(stream.encode(converted))
        output.mux(stream.encode(None))


def require(response, expected):
    if response.status_code != expected:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text}")
    return response.json()


def transcribe(client, path, language):
    recording = require(client.post("/api/v1/audio/upload", data={"consent": "true"},
                                   files={"file": (path.name, path.read_bytes())}), 201)
    route = "/api/v1/audio/" + recording["id"]
    require(client.post(route + "/transcribe", json={"language": language}), 202)
    deadline = time.monotonic() + 900
    previous_status = None
    while time.monotonic() < deadline:
        result = require(client.get(route), 200)
        if result["status"] != previous_status:
            print(path.suffix, result["status"], flush=True)
            previous_status = result["status"]
        if result["status"] == "failed":
            raise RuntimeError(result["error"])
        if result["status"] == "transcribed":
            if not result["transcript"].strip() or not result["segments"] or result["progress"] != 100:
                raise AssertionError("The recognizer returned an incomplete result.")
            return route, result
        time.sleep(1)
    raise TimeoutError("Whisper did not finish within 15 minutes.")


def main():
    parser = argparse.ArgumentParser(description="Actual local Whisper and audio format verification")
    parser.add_argument("--audio", type=Path, help="Optional short speech file instead of synthetic speech")
    parser.add_argument("--language", choices=["auto", "fr", "en", "ar"], default="auto")
    args = parser.parse_args()
    try:
        import av
        import faster_whisper
    except ImportError as exc:
        parser.exit(1, f"Audio dependencies unavailable: {exc}. Run INSTALLER_TOUT.cmd.\n")
    print("Faster-Whisper:", version("faster-whisper"), "PyAV:", version("av"), flush=True)
    with tempfile.TemporaryDirectory() as directory:
        temporary = Path(directory)
        source = args.audio.resolve() if args.audio else temporary / "sample.wav"
        expected_language = None
        if args.audio is None:
            expected_language = synthesize_sample(source)
        elif not source.is_file():
            raise FileNotFoundError(source)
        if source.suffix.lower() != ".wav":
            wav = temporary / "sample.wav"
            convert_audio(source, wav, "pcm_s16le", 16000, "s16")
            source = wav
        samples = [source]
        for extension, codec, sample_format in (
            ("mp3", "libmp3lame", "fltp"),
            ("m4a", "aac", "fltp"),
            ("webm", "libopus", "s16"),
        ):
            converted = temporary / ("sample." + extension)
            convert_audio(source, converted, codec, 48000, sample_format)
            samples.append(converted)

        app = create_app("sqlite:///" + str(temporary / "verification.db"),
                         audio_directory=temporary / "recordings")
        with TestClient(app) as client:
            require(client.post("/api/v1/auth/register", json={
                "first_name": "Whisper", "last_name": "Verification", "email": "whisper@example.test",
                "password": "whisper-verification-local"
            }), 201)
            recognized_language = args.language
            for index, path in enumerate(samples):
                route, recording = transcribe(client, path, recognized_language)
                detected = recording["language"]
                if expected_language and detected != expected_language:
                    raise AssertionError(f"Expected {expected_language}; detected {detected}")
                if expected_language:
                    words = ("documentation", "portail", "vendredi", "portal", "friday")
                    if not any(word in recording["transcript"].casefold() for word in words):
                        raise AssertionError("None of the expected speech keywords was recognized.")
                print(f"PASS real speech recognition {path.suffix}, language={detected}, "
                      f"characters={len(recording['transcript'])}", flush=True)
                if index == 0:
                    if detected in ("fr", "en"):
                        require(client.put(route + "/transcription", json={
                            "transcript": recording["transcript"], "segments": recording["segments"],
                            "validate_transcript": True
                        }), 200)
                        meeting = require(client.post(route + "/analyze", json={
                            "title": "Whisper verification", "meeting_date": datetime.date.today().isoformat(),
                            "language": detected
                        }), 201)
                        if not meeting["summary"]:
                            raise AssertionError("The original pipeline returned an empty summary.")
                        if expected_language and not meeting["tasks"]:
                            raise AssertionError("The test action was not extracted from actual speech.")
                        print("PASS real transcription, validation and original analysis pipeline", flush=True)
                    else:
                        print("Analysis verification requires French or English speech.", flush=True)
                    if detected in ("fr", "en", "ar"):
                        recognized_language = detected


if __name__ == "__main__":
    main()
