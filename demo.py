#!/usr/bin/env python3
"""Roda quatro cenarios 2PC locais sem exigir varios terminais."""
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Caminho dos arquivos do projeto e do mesmo Python que iniciou esta demonstracao.
ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable


def free_port():
    """Pede ao sistema uma porta livre para evitar conflito com outros programas."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_participant(tempdir, name, port, vote="yes"):
    """Inicia um participante separado e espera ate que ele esteja escutando."""
    log_path = Path(tempdir) / f"{name}.jsonl"
    command = [PYTHON, str(ROOT / "participant.py"), "--id", name, "--port", str(port),
               "--log", str(log_path), "--vote", vote]
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    deadline = time.time() + 5
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Participante {name} encerrou durante a inicializacao.")
        # O evento LISTENING no log confirma que o servidor ja esta pronto.
        if log_path.exists() and '"event": "LISTENING"' in log_path.read_text(encoding="utf-8"):
            return process
        time.sleep(0.05)
    process.terminate()
    raise RuntimeError(f"Tempo esgotado ao iniciar participante {name}.")


def stop_all(processes):
    """Encerra os participantes ao final do cenario e espera a saida deles."""
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run_coordinator(tempdir, txid, participants, crash=False):
    """Executa o coordenador como processo e retorna seu codigo de saida."""
    cmd = [PYTHON, str(ROOT / "coordinator.py"), "--txid", txid,
           "--log", str(Path(tempdir) / f"{txid}-coord.jsonl")]
    for name, port in participants:
        cmd.extend(["--participant", f"{name}=127.0.0.1:{port}"])
    if crash:
        cmd.append("--crash-after-votes")
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=12)
    print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip())
    return result.returncode


def get_state(port, txid):
    """Consulta o estado local de uma transacao para exibi-lo na demonstracao."""
    with socket.create_connection(("127.0.0.1", port), timeout=2) as conn:
        message = {"txid": txid, "type": "GET_STATE"}
        conn.sendall((json.dumps(message) + "\n").encode("utf-8"))
        with conn.makefile("r", encoding="utf-8") as stream:
            return json.loads(stream.readline()).get("state", "UNKNOWN")


def run_scenario(title, txid, votes, unavailable=False, crash=False):
    """Inicia os processos necessarios, roda um teste e sempre limpa os processos."""
    print(f"\n=== {title} ===")
    with tempfile.TemporaryDirectory(prefix="2pc-demo-") as tempdir:
        p1, p2 = free_port(), free_port()
        processes = []
        try:
            processes.append(start_participant(tempdir, "P1", p1, votes[0]))
            if not unavailable:
                processes.append(start_participant(tempdir, "P2", p2, votes[1]))
            # O coordenador tenta falar com P1 e P2; no teste de indisponibilidade P2 nao existe.
            rc = run_coordinator(tempdir, txid, [("P1", p1), ("P2", p2)], crash=crash)
            print(f"Resultado do coordenador: codigo de saida {rc}")
            print(f"Estado P1: {get_state(p1, txid)}")
            if not unavailable:
                print(f"Estado P2: {get_state(p2, txid)}")
            else:
                print("Estado P2: indisponivel (nao foi iniciado)")
        finally:
            stop_all(processes)


def main():
    print("Demonstracao local do protocolo Two-Phase Commit (2PC)")
    run_scenario("Todos votam YES: COMMIT", "demo-commit", ("yes", "yes"))
    run_scenario("Um participante vota NO: ABORT", "demo-abort", ("yes", "no"))
    run_scenario("Participante indisponivel: ABORT", "demo-unavailable", ("yes", "yes"),
                 unavailable=True)
    run_scenario("Coordenador encerra apos votos YES: bloqueio PREPARED",
                 "demo-blocking", ("yes", "yes"), crash=True)


if __name__ == "__main__":
    main()
