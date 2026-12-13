#!/usr/bin/env python3
"""Participante TCP didatico para demonstrar o protocolo 2PC."""
import argparse
import json
import os
import socket
import time


def write_log(path, participant_id, event, **details):
    """Registra um evento em JSON Lines e mostra a mesma informacao no terminal."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    entry = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "participant": participant_id,
             "event": event, **details}
    # O bloco with fecha o log depois de cada evento.
    with open(path, "a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(json.dumps(entry, ensure_ascii=False), flush=True)


def reply(conn, payload):
    """Devolve uma resposta JSON terminada por quebra de linha."""
    conn.sendall((json.dumps(payload) + "\n").encode("utf-8"))


def serve(args):
    # Os estados ficam em memoria enquanto este participante estiver ligado.
    states = {}
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", args.port))
    server.listen()
    server.settimeout(1.0)
    write_log(args.log, args.id, "LISTENING", host="127.0.0.1", port=args.port,
              vote=args.vote.upper())
    try:
        while True:
            try:
                # Aguarda uma conexao; timeout permite que o loop seja interrompido com Ctrl+C.
                conn, _ = server.accept()
            except socket.timeout:
                continue
            with conn:
                conn.settimeout(3.0)
                # O canal de leitura tambem e fechado automaticamente ao sair do with.
                with conn.makefile("r", encoding="utf-8") as stream:
                    try:
                        line = stream.readline()
                        if not line:
                            continue
                        message = json.loads(line)
                        txid = message.get("txid", "unknown")
                        kind = message.get("type")
                        write_log(args.log, args.id, "RECEIVED", txid=txid, message_type=kind)

                        if kind == "PREPARE":
                            # YES significa que esta pronto; NO rejeita a transacao.
                            if args.vote == "no":
                                states[txid] = "VOTE_NO"
                                vote = "NO"
                            else:
                                states[txid] = "PREPARED"
                                vote = "YES"
                            write_log(args.log, args.id, "VOTE", txid=txid,
                                      vote=vote, state=states[txid])
                            reply(conn, {"reply": vote, "state": states[txid]})

                        elif kind in ("COMMIT", "ABORT"):
                            # Aplica a decisao final que veio do coordenador.
                            states[txid] = "COMMITTED" if kind == "COMMIT" else "ABORTED"
                            write_log(args.log, args.id, "DECISION", txid=txid,
                                      decision=kind, state=states[txid])
                            reply(conn, {"reply": "ACK", "state": states[txid]})

                        elif kind == "GET_STATE":
                            # Comando auxiliar usado pela demonstracao e pelos testes.
                            reply(conn, {"reply": "STATE", "state": states.get(txid, "UNKNOWN")})
                        else:
                            reply(conn, {"reply": "ERROR", "error": "Unknown message type"})
                    except (json.JSONDecodeError, OSError, socket.timeout) as exc:
                        write_log(args.log, args.id, "REQUEST_ERROR", error=str(exc))
    finally:
        # Libera a porta TCP quando o processo termina.
        server.close()


def main():
    # Configuracao do participante pela linha de comando.
    parser = argparse.ArgumentParser(description="Inicia um participante do protocolo 2PC.")
    parser.add_argument("--id", required=True, help="Identificador, por exemplo P1")
    parser.add_argument("--port", type=int, required=True, help="Porta TCP local")
    parser.add_argument("--log", required=True, help="Arquivo de log JSON Lines")
    parser.add_argument("--vote", choices=("yes", "no"), default="yes",
                        help="Voto que sera dado na fase PREPARE")
    args = parser.parse_args()
    try:
        serve(args)
    except OSError as exc:
        print(f"Erro ao iniciar participante: {exc}", flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
