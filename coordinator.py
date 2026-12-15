#!/usr/bin/env python3
"""Coordenador do protocolo Two-Phase Commit usando mensagens JSON sobre TCP."""
import argparse
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path

TIMEOUT_SECONDS = 2.0


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_participant(value):
    try:
        participant_id, endpoint = value.split("=", 1)
        host, port = endpoint.rsplit(":", 1)
        return participant_id, host, int(port)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use ID=HOST:PORT") from exc


def send(host, port, message):
    with socket.create_connection((host, port), timeout=TIMEOUT_SECONDS) as sock:
        sock.settimeout(TIMEOUT_SECONDS)
        with sock.makefile("rwb") as stream:
            stream.write((json.dumps(message) + "\n").encode("utf-8"))
            stream.flush()
            response = stream.readline(65537)
        if not response:
            raise ConnectionError("participante fechou a conexao sem resposta")
        return json.loads(response.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="Executa uma transacao 2PC")
    parser.add_argument("--txid", required=True, help="Identificador unico da transacao")
    parser.add_argument("--participant", action="append", required=True, type=parse_participant,
                        help="Participante no formato ID=HOST:PORT; repetir para cada servidor")
    parser.add_argument("--log-dir", default="logs")
    parser.add_argument("--crash-after-votes", action="store_true",
                        help="Simula queda do coordenador apos votos YES e antes da decisao")
    args = parser.parse_args()
    if len(args.participant) < 2:
        parser.error("informe pelo menos dois participantes")

    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"coordinator_{args.txid}.jsonl"
    events = []

    def record(event, **details):
        row = {"time": now(), "coordinator": "C1", "transaction": args.txid,
               "event": event, **details}
        events.append(row)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False), flush=True)

    record("BEGIN", participants=[p[0] for p in args.participant])
    votes = {}
    reachable = []
    # Fase 1: PREPARE e coleta de votos.
    for participant_id, host, port in args.participant:
        try:
            answer = send(host, port, {"command": "PREPARE", "txid": args.txid})
            if not answer.get("ok"):
                raise RuntimeError(answer.get("error", "resposta negativa invalida"))
            votes[participant_id] = answer.get("vote", "NO")
            reachable.append((participant_id, host, port))
            record("VOTE", participant=participant_id, vote=votes[participant_id])
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            votes[participant_id] = "UNAVAILABLE"
            record("PARTICIPANT_UNAVAILABLE", participant=participant_id, error=str(exc))

    # Demonstracao controlada: todos estao preparados, mas a decisao nao foi enviada.
    if args.crash_after_votes and all(v == "YES" for v in votes.values()):
        record("COORDINATOR_CRASH_BEFORE_DECISION", votes=votes)
        os._exit(2)

    decision = "COMMIT" if all(v == "YES" for v in votes.values()) else "ABORT"
    record("DECISION", decision=decision, votes=votes)
    # Fase 2: propaga a decisao a todos os participantes que responderam.
    for participant_id, host, port in reachable:
        try:
            answer = send(host, port, {"command": decision, "txid": args.txid})
            record("DECISION_DELIVERED", participant=participant_id,
                   acknowledged=bool(answer.get("ok")), state=answer.get("state"))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            record("DECISION_DELIVERY_FAILED", participant=participant_id, error=str(exc))
    print(f"RESULTADO {args.txid}: {decision}", flush=True)
    return 0 if decision == "COMMIT" else 1


if __name__ == "__main__":
    raise SystemExit(main())
