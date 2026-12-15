
"""Testes de integracao do protocolo; usam somente a biblioteca padrao."""
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TwoPhaseCommitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test_2pc_")
        self.folder = Path(self.temp.name)
        self.processes = []

    def tearDown(self):
        for process in self.processes:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if process.stderr is not None:
                process.stderr.close()
        self.temp.cleanup()

    def start_participant(self, name, vote="yes"):
        port = free_port()
        log = self.folder / f"{name}.jsonl"
        process = subprocess.Popen(
            [PYTHON, str(ROOT / "participant.py"), "--id", name, "--port", str(port),
             "--vote", vote, "--log", str(log)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(process)
        deadline = time.time() + 5
        while time.time() < deadline:
            if process.poll() is not None:
                self.fail("participante encerrou antes de iniciar")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    return port, log
            except OSError:
                time.sleep(0.05)
        self.fail("timeout esperando participante")

    def run_coordinator(self, txid, participants, *flags):
        command = [PYTHON, str(ROOT / "coordinator.py"), "--txid", txid,
                   "--log-dir", str(self.folder)]
        for name, port in participants:
            command += ["--participant", f"{name}=127.0.0.1:{port}"]
        command += list(flags)
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)

    @staticmethod
    def events(log):
        return [json.loads(line)["event"] for line in log.read_text(encoding="utf-8").splitlines()]

    def test_commit_when_all_vote_yes(self):
        p1, log1 = self.start_participant("P1")
        p2, log2 = self.start_participant("P2")
        result = self.run_coordinator("t-commit", [("P1", p1), ("P2", p2)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("COMMIT", self.events(log1))
        self.assertIn("COMMIT", self.events(log2))

    def test_abort_when_one_participant_votes_no(self):
        p1, log1 = self.start_participant("P1")
        p2, log2 = self.start_participant("P2", "no")
        result = self.run_coordinator("t-abort", [("P1", p1), ("P2", p2)])
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("ABORT", self.events(log1))
        self.assertIn("VOTE_NO", self.events(log2))
        self.assertNotIn("COMMIT", self.events(log1) + self.events(log2))

    def test_coordinator_crash_leaves_participants_prepared(self):
        p1, log1 = self.start_participant("P1")
        p2, log2 = self.start_participant("P2")
        result = self.run_coordinator("t-crash", [("P1", p1), ("P2", p2)],
                                      "--crash-after-votes")
        self.assertEqual(result.returncode, 2)
        self.assertIn("PREPARED", self.events(log1))
        self.assertIn("PREPARED", self.events(log2))
        self.assertNotIn("COMMIT", self.events(log1) + self.events(log2))
        self.assertNotIn("ABORT", self.events(log1) + self.events(log2))

    def test_unreachable_participant_causes_abort(self):
        p1, log1 = self.start_participant("P1")
        missing_port = free_port()
        result = self.run_coordinator("t-unavailable", [("P1", p1), ("P2", missing_port)])
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("ABORT", self.events(log1))
        self.assertIn("PARTICIPANT_UNAVAILABLE", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
