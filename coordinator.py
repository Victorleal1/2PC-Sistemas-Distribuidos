#!/usr/bin/env python3
"""Coordenador didatico do protocolo Two-Phase Commit (2PC)."""
import argparse
import json
import os
import socket
import time


def write_log(path, txid, event, **details):
    """Salva um evento em JSON Lines e tambem o mostra no terminal."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    entry = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "txid": txid, "event": event, **details}
    # O with fecha o arquivo mesmo se ocorrer algum erro durante a escrita.
    with open(path, "a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(json.dumps(entry, ensure_ascii=False), flush=True)


def request(address, txid, message_type, timeout):
    """Envia uma mensagem TCP e devolve a resposta JSON ou None se falhar."""
    host, port = address
    try:
        # O timeout evita que o coordenador espere para sempre por um participante.
        with socket.create_connection((host, port), timeout=timeout) as conn:
            conn.settimeout(timeout)
            message = {"txid": txid, "type": message_type}
            conn.sendall((json.dumps(message) + "\n").encode("utf-8"))
            # Mensagens terminam com quebra de linha; makefile permite ler uma linha.
            with conn.makefile("r", encoding="utf-8") as stream:
                line = stream.readline()
                return json.loads(line) if line else None
    except (OSError, json.JSONDecodeError, socket.timeout):
        # Sem resposta, a fase de votacao nao pode aprovar a transacao.
        return None


def parse_participant(value):
    """Converte, por exemplo, P1=127.0.0.1:5001 em nome e endereco."""
    try:
        name, endpoint = value.split("=", 1)
        host, port = endpoint.rsplit(":", 1)
        return name, (host, int(port))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use ID=HOST:PORTA, por exemplo P1=127.0.0.1:5001") from exc


def run(args):
    # Guarda os participantes informados na linha de comando.
    participants = dict(args.participant)
    write_log(args.log, args.txid, "START", participants=list(participants))

    # Fase 1: PREPARE. O coordenador pede um voto a cada participante.
    votes = {}
    for name, address in participants.items():
        response = request(address, args.txid, "PREPARE", args.timeout)
        vote = response.get("reply") if response else None
        votes[name] = vote
        write_log(args.log, args.txid, "VOTE_RECEIVED", participant=name, vote=vote or "NO_RESPONSE")

    # Falha didatica: encerra antes da decisao para mostrar o bloqueio do 2PC.
    if args.crash_after_votes and all(vote == "YES" for vote in votes.values()):
        write_log(args.log, args.txid, "SIMULATED_CRASH", note="Coordenador encerrou antes de enviar a decisao")
        print("SIMULACAO: coordenador encerrou antes da decisao; participantes YES permanecem PREPARED.", flush=True)
        return 2

    # Fase 2: so confirma se TODOS votaram YES. Caso contrario, cancela.
    decision = "COMMIT" if votes and all(vote == "YES" for vote in votes.values()) else "ABORT"
    write_log(args.log, args.txid, "DECISION", decision=decision)

    # A decisao e enviada a quem respondeu ao PREPARE; quem nao respondeu e registrado.
    for name, address in participants.items():
        if votes[name] is None:
            write_log(args.log, args.txid, "DECISION_NOT_DELIVERED", participant=name,
                      reason="No response during PREPARE")
            continue
        response = request(address, args.txid, decision, args.timeout)
        acknowledgement = response.get("reply") if response else "NO_RESPONSE"
        write_log(args.log, args.txid, "DECISION_DELIVERY", participant=name,
                  decision=decision, acknowledgement=acknowledgement)
    return 0


def main():
    # Define as opcoes que podem ser passadas ao iniciar o coordenador.
    parser = argparse.ArgumentParser(description="Executa uma transacao distribuida 2PC.")
    parser.add_argument("--txid", required=True, help="Identificador unico da transacao")
    parser.add_argument("--participant", action="append", required=True, type=parse_participant,
                        help="Participante ID=HOST:PORTA; pode ser repetido")
    parser.add_argument("--log", default="logs/coordinator.jsonl", help="Arquivo de log JSON Lines")
    parser.add_argument("--timeout", type=float, default=1.5, help="Tempo maximo de espera em segundos")
    parser.add_argument("--crash-after-votes", action="store_true",
                        help="Simula queda apos YES de todos e antes da decisao")
    args = parser.parse_args()
    raise SystemExit(run(args))


if __name__ == "__main__":
    main()
