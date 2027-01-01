"""Opt-in acceptance against a local, synthetic meeting-media checkout only."""

import argparse
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from packages.transcripts import Client
from packages.transcripts.models import CONTRACT_VERSION, Turn, decode
from packages.transcripts.transport import Transport
from scripts.package_transcripts import package

ASSET = "00000000-1111-4444-8888-000000000001"
DAY = "2027-01-05"
KEY = "mtleg:standing:session-3:101"


@contextmanager
def demo(service, tmp):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp),
        "TMPDIR": str(tmp),
        "TRANSCRIPT_API_TOKEN": secrets.token_hex(32),
        "TRANSCRIPT_API_BASE_URL": f"http://127.0.0.1:{port}/v1",
    }
    server = subprocess.Popen(
        [service / ".venv/bin/meeting-media", "serve", "--demo", "--port", str(port)],
        cwd=service,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(200):
            if server.poll() is not None:
                raise RuntimeError("demo exited")
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    break
            sleep(0.05)
        else:
            raise RuntimeError("demo startup timeout")
        yield env
    finally:
        if server.poll() is None:
            server.send_signal(signal.SIGINT)
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


def check(env, cli):
    client = Client(Transport(env["TRANSCRIPT_API_BASE_URL"], env["TRANSCRIPT_API_TOKEN"]), limit=2)
    start = monotonic()
    meetings = client.discover(DAY, revalidate=True)
    assert len(meetings) == 1 and meetings[0].meeting_key == KEY
    links = client.read_meeting(KEY).recordings
    assert links[0].recording.asset_uuid == ASSET
    recording = links[0].result
    t = recording.transcript
    assert t.complete and [turn.id for turn in t.turns] == [1, 2, 3, 4]
    assert any(turn.speaker is None for turn in t.turns)
    assert any(turn.display_text and turn.display_text != turn.text for turn in t.turns)
    assert all(s.name is None for s in t.speakers.values())
    raw = client.transport.get(
        ("recordings", ASSET, "transcript"), {"revision": t.metadata.revision, "format": "display"}
    )
    assert raw["next_after"] is None and t.turns == decode(tuple[Turn, ...], raw["turns"])
    assert client.read_bill(3, 208) == ()
    entries = client.read_bill(3, 12345)
    assert len(entries) == len({item.occurrence.id for item in entries}) == 2
    assert any(not s.bills for s in recording.navigation.sections)
    for item in entries:
        scope = item.occurrence
        assert scope.asset_uuid == ASSET and scope.context_revision == recording.navigation.context_revision
        assert item.transcript.metadata.section == scope.id
        assert any(turn.boundary for turn in item.transcript.turns)
        assert all(not t.turns[turn.id - 1].boundary for turn in item.transcript.turns)
    print(
        json.dumps(
            {
                "contract": CONTRACT_VERSION,
                "requests": client.transport.requests,
                "turns": len(t.turns),
                "occurrences": len(entries),
                "elapsed_ms": round((monotonic() - start) * 1000, 1),
            }
        )
    )
    for args, invalid in [
        (["day", DAY], True),
        (["day", DAY, "--revalidate"], False),
        (["meeting", KEY], False),
        (["recording", ASSET], False),
        (["bill", "3", "12345"], False),
    ]:
        runtime = dict(env)
        if invalid:
            runtime["TRANSCRIPT_API_TOKEN"] = secrets.token_hex(32)
        run = subprocess.run(
            [sys.executable, "-I", cli, "--smoke", "--limit", "2", *args],
            env=runtime,
            check=False,
            capture_output=True,
            timeout=20,
        )
        assert not run.stderr and runtime["TRANSCRIPT_API_TOKEN"].encode() not in run.stdout
        assert all(turn.text.encode() not in run.stdout for turn in t.turns)
        report = json.loads(run.stdout)
        if invalid:
            assert report["http_status"] == 401 and run.returncode == 1
        else:
            assert run.returncode == 0
        print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("service", type=Path)
    service = parser.parse_args().service.resolve()
    assert json.loads((service / "docs/openapi.json").read_bytes())["info"]["version"] == CONTRACT_VERSION
    with tempfile.TemporaryDirectory() as tmp:
        cli = Path(tmp) / "transcripts.pyz"
        package(cli)
        for _ in range(2):
            with demo(service, Path(tmp)) as env:
                check(env, cli)
