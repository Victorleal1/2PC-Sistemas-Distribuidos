#!/usr/bin/env python3
"""Executa quatro cenarios de demonstracao usando processos TCP locais."""
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_ready(port, process, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("processo participante encerrou antes de iniciar")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.15):
                return
        except OSError:
            time.sleep(0.05)
    raise TimeoutError(f"participante nao iniciou na porta {port}")


def start_participant(folder, name, vote="yes"):
    port = free_port()
    log = folder / f"{name}.jsonl"
    process = subprocess.Popen(
        [PYTHON, str(ROOT / "participant.py"), "--id", name, "--port", str(port),
         "--vote", vote, "--log", str(log)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_ready(port, process)
    return process, port, log


def stop(processes):
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run_scenario(title, votes, crash=False, unreachable=False):
    print(f"\n=== {title} ===")
    with tempfile.TemporaryDirectory(prefix="demo_2pc_") as tmp:
        folder = Path(tmp)
        processes = []
        try:
            p1, port1, log1 = start_participant(folder, "P1", votes[0])
            processes.append(p1)
            if unreachable:
                port2 = free_port()  # porta reservada anteriormente, sem servidor ativo
                participant_args = [("P1", port1), ("P2", port2)]
            else:
                p2, port2, log2 = start_participant(folder, "P2", votes[1])
                processes.append(p2)
                participant_args = [("P1", port1), ("P2", port2)]

            command = [PYTHON, str(ROOT / "coordinator.py"), "--txid", title.lower().replace(" ", "_"),
                       "--log-dir", str(folder)]
            for name, port in participant_args:
                command += ["--participant", f"{name}=127.0.0.1:{port}"]
            if crash:
                command.append("--crash-after-votes")
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
            print(result.stdout.strip())
            if result.stderr:
                print("ERRO:", result.stderr.strip())
            print(f"Codigo de saida do coordenador: {result.returncode}")
            for name, log in [("P1", log1)] + ([] if unreachable else [("P2", log2)]):
                states = [json.loads(line)["event"] for line in log.read_text(encoding="utf-8").splitlines()]
                print(f"Estados registrados em {name}: {', '.join(states) or '(nenhum)'}")
            if crash:
                print("Analise: os participantes ficam em PREPARED sem saber se devem confirmar ou cancelar.\n"
                      "Esse bloqueio e caracteristico do 2PC quando o coordenador cai antes de divulgar a decisao.")
            elif unreachable:
                print("Analise: o coordenador aborta porque nao recebeu todos os votos YES; P2 nao recebeu mensagens.\n"
                      "Uma falha apos PREPARED e mais delicada: o participante inacessivel pode ficar incerto sobre a decisao.")
        finally:
            stop(processes)


def main():
    run_scenario("Commit bem-sucedido", ("yes", "yes"))
    run_scenario("Rejeicao por participante", ("yes", "no"))
    run_scenario("Participante indisponivel", ("yes", "yes"), unreachable=True)
    run_scenario("Queda do coordenador", ("yes", "yes"), crash=True)


if __name__ == "__main__":
    main()
