#!/usr/bin/env python3
"""Participante TCP simples do protocolo Two-Phase Commit."""
import argparse
import json
import socketserver
import threading
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ParticipantState:
    def __init__(self, participant_id, vote, log_path):
        self.participant_id = participant_id
        self.vote = vote
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.transactions = {}

    def record(self, txid, event, **details):
        row = {"time": now(), "participant": self.participant_id,
               "transaction": txid, "event": event, **details}
        with self.lock:
            with self.log_path.open("a", encoding="utf-8") as log:
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False), flush=True)

    def handle(self, message):
        txid = str(message.get("txid", "")).strip()
        command = str(message.get("command", "")).upper()
        if not txid:
            return {"ok": False, "error": "txid ausente"}
        with self.lock:
            current = self.transactions.get(txid)
            if command == "PREPARE":
                if current in ("COMMIT", "ABORT"):
                    return {"ok": False, "error": "transacao ja finalizada", "state": current}
                vote = "YES" if self.vote == "yes" else "NO"
                self.transactions[txid] = "PREPARED" if vote == "YES" else "ABORTED"
                event = "PREPARED" if vote == "YES" else "VOTE_NO"
            elif command in ("COMMIT", "ABORT"):
                if current == "COMMIT" and command == "ABORT":
                    return {"ok": False, "error": "conflito com decisao COMMIT"}
                if current == "ABORTED" and command == "COMMIT":
                    return {"ok": False, "error": "participante votou NO"}
                self.transactions[txid] = command
                vote = command
                event = command
            else:
                return {"ok": False, "error": "comando desconhecido"}
        self.record(txid, event, command=command, state=self.transactions[txid])
        return {"ok": True, "participant": self.participant_id,
                "txid": txid, "vote": vote, "state": self.transactions[txid]}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        raw = self.rfile.readline(65537)
        try:
            if not raw:
                return
            message = json.loads(raw.decode("utf-8"))
            response = self.server.state.handle(message)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            response = {"ok": False, "error": f"JSON invalido: {exc}"}
        self.wfile.write((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))


class ThreadingServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description="Inicia um participante 2PC via TCP")
    parser.add_argument("--id", required=True, help="Identificador, por exemplo, P1")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--vote", choices=("yes", "no"), default="yes",
                        help="Resposta fixa a PREPARE (utilize no para simular rejeicao)")
    parser.add_argument("--log", default=None, help="Arquivo JSONL de eventos")
    args = parser.parse_args()
    log_path = args.log or f"logs/{args.id}.jsonl"
    state = ParticipantState(args.id, args.vote, log_path)
    with ThreadingServer((args.host, args.port), Handler) as server:
        server.state = state
        print(f"READY {args.id} {args.host}:{args.port} vote={args.vote}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print(f"Encerrando participante {args.id}.", flush=True)


if __name__ == "__main__":
    main()
