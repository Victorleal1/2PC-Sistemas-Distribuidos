"""Testes de integracao do coordenador e dos participantes 2PC."""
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
    """Reserva brevemente uma porta livre para os processos de teste."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TwoPhaseCommitIntegrationTests(unittest.TestCase):
    """Cada teste cria participantes reais em subprocessos locais."""

    def setUp(self):
        # Arquivos de log temporarios ficam isolados para cada teste.
        self.tempdir = tempfile.TemporaryDirectory(prefix="2pc-test-")
        self.processes = []
        self.p1 = free_port()
        self.p2 = free_port()

    def tearDown(self):
        # Sempre encerra os participantes, mesmo se uma verificacao falhar.
        for proc in self.processes:
            if proc.poll() is None:
                proc.terminate()
        for proc in self.processes:
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self.tempdir.cleanup()

    def start_participant(self, name, port, vote="yes"):
        """Inicia um participante e espera seu log indicar que esta pronto."""
        log_path = Path(self.tempdir.name) / f"{name}.jsonl"
        proc = subprocess.Popen(
            [PYTHON, str(ROOT / "participant.py"), "--id", name, "--port", str(port),
             "--log", str(log_path), "--vote", vote],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.processes.append(proc)
        deadline = time.time() + 5
        while time.time() < deadline:
            if proc.poll() is not None:
                self.fail(f"Participante {name} encerrou inesperadamente")
            if log_path.exists() and '"event": "LISTENING"' in log_path.read_text(encoding="utf-8"):
                return
            time.sleep(0.05)
        self.fail(f"Tempo esgotado iniciando participante {name}")

    def run_coordinator(self, txid, ports, crash=False):
        """Roda o coordenador e captura a saida para as verificacoes."""
        log_path = Path(self.tempdir.name) / f"{txid}-coordinator.jsonl"
        cmd = [PYTHON, str(ROOT / "coordinator.py"), "--txid", txid,
               "--log", str(log_path), "--timeout", "0.25"]
        for name, port in ports:
            cmd.extend(["--participant", f"{name}=127.0.0.1:{port}"])
        if crash:
            cmd.append("--crash-after-votes")
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=8)

    def get_state(self, port, txid):
        """Consulta o estado do participante usando a mensagem auxiliar GET_STATE."""
        with socket.create_connection(("127.0.0.1", port), timeout=2) as conn:
            conn.sendall((json.dumps({"txid": txid, "type": "GET_STATE"}) + "\n").encode())
            with conn.makefile("r", encoding="utf-8") as stream:
                return json.loads(stream.readline())["state"]

    def test_commit_when_all_vote_yes(self):
        """Todos votam YES, entao ambos devem terminar COMMITTED."""
        self.start_participant("P1", self.p1)
        self.start_participant("P2", self.p2)
        result = self.run_coordinator("commit-test", [("P1", self.p1), ("P2", self.p2)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.get_state(self.p1, "commit-test"), "COMMITTED")
        self.assertEqual(self.get_state(self.p2, "commit-test"), "COMMITTED")

    def test_abort_when_participant_votes_no(self):
        """Um voto NO deve levar ambos os participantes a ABORTED."""
        self.start_participant("P1", self.p1)
        self.start_participant("P2", self.p2, "no")
        result = self.run_coordinator("abort-test", [("P1", self.p1), ("P2", self.p2)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.get_state(self.p1, "abort-test"), "ABORTED")
        self.assertEqual(self.get_state(self.p2, "abort-test"), "ABORTED")

    def test_coordinator_crash_leaves_yes_voters_prepared(self):
        """A queda simulada antes da decisao deixa os participantes em PREPARED."""
        self.start_participant("P1", self.p1)
        self.start_participant("P2", self.p2)
        result = self.run_coordinator("blocking-test", [("P1", self.p1), ("P2", self.p2)],
                                      crash=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.get_state(self.p1, "blocking-test"), "PREPARED")
        self.assertEqual(self.get_state(self.p2, "blocking-test"), "PREPARED")

    def test_unavailable_participant_causes_abort(self):
        """Sem resposta de P2, o coordenador aborta e avisa P1."""
        self.start_participant("P1", self.p1)
        result = self.run_coordinator("unavailable-test", [("P1", self.p1), ("P2", self.p2)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.get_state(self.p1, "unavailable-test"), "ABORTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
