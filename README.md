# Two-Phase Commit (2PC) em Python — versão comentada

Projeto academico que demonstra uma transacao distribuida com um coordenador e dois participantes. Os processos conversam por TCP usando mensagens JSON terminadas por quebra de linha. O projeto usa somente a biblioteca padrao do Python 3.10 ou superior.

Os arquivos Python incluem comentarios simples explicando o papel das principais funcoes e o que acontece em cada fase.

## Requisitos

- Python 3.10 ou superior instalado.
- Nenhum pacote externo.

No Windows, os comandos funcionam no terminal do VS Code, no CMD ou no PowerShell. Se `python` nao for reconhecido, tente trocar `python` por `py`.

## Rodar os quatro cenarios automaticamente

Abra um terminal na pasta do projeto e rode:

```bash
python demo.py
```

A demonstracao inicia e encerra os processos participantes automaticamente, e mostra:

1. Todos votam `YES` e a transacao termina em `COMMIT`.
2. Um participante vota `NO` e a transacao termina em `ABORT`.
3. Um participante esta indisponivel e a transacao termina em `ABORT`.
4. O coordenador encerra depois dos votos `YES` e antes de decidir; os participantes ficam em `PREPARED`, mostrando o bloqueio do 2PC.

Os logs da demonstracao sao temporarios e removidos quando cada cenario termina.

## Rodar os testes

Na pasta do projeto:

```bash
python -m unittest -v
```

O resultado esperado ao final e `Ran 4 tests` e `OK`. Os testes verificam confirmacao, rejeicao, bloqueio quando o coordenador encerra e indisponibilidade de participante.

## Rodar manualmente em tres terminais

Abra tres terminais na pasta do projeto. Mantenha os dois primeiros abertos enquanto testa.

**Terminal 1 — participante P1:**

```bash
python participant.py --id P1 --port 5001 --log logs/P1.jsonl
```

**Terminal 2 — participante P2:**

```bash
python participant.py --id P2 --port 5002 --log logs/P2.jsonl
```

**Terminal 3 — coordenador:** o comando abaixo esta em uma unica linha para funcionar no CMD e no PowerShell:

```bash
python coordinator.py --txid tx-001 --participant P1=127.0.0.1:5001 --participant P2=127.0.0.1:5002
```

Se os dois participantes votarem `YES`, os estados finais serao `COMMITTED`. Use um identificador (`--txid`) diferente nas transacoes seguintes. Para parar um participante, selecione seu terminal e aperte `Ctrl+C`.

### Testar voto negativo

Pare P2 com `Ctrl+C` e reinicie-o com voto negativo:

```bash
python participant.py --id P2 --port 5002 --vote no --log logs/P2.jsonl
```

Rode o comando do coordenador novamente, trocando `tx-001` por `tx-002`. O resultado esperado e `ABORT`.

### Simular a queda do coordenador antes da decisao

Com os dois participantes ativos e configurados para votar `YES`, rode no Terminal 3:

```bash
python coordinator.py --txid tx-003 --participant P1=127.0.0.1:5001 --participant P2=127.0.0.1:5002 --crash-after-votes
```

O coordenador encerra intencionalmente antes de mandar `COMMIT` ou `ABORT`; os participantes ficam em `PREPARED`. E uma simulacao didatica da falha, nao uma queda aleatoria do computador.

## Como funciona o 2PC

1. **Prepare:** o coordenador envia `PREPARE` a todos.
2. **Votacao:** cada participante responde `YES` (ficou preparado) ou `NO` (rejeitou).
3. **Decisao:** o coordenador escolhe `COMMIT` somente se todos votaram `YES`; caso contrario, escolhe `ABORT`.
4. **Conclusao:** o coordenador envia a decisao final aos participantes que responderam na primeira fase. Eles registram `COMMITTED` ou `ABORTED` e respondem `ACK`.

## Falhas e limitacoes

- Um voto `NO` ou a falta de resposta impede o coordenador de confirmar todos; ele escolhe `ABORT`.
- Um participante que estava indisponivel nao recebe a decisao enquanto estiver desligado.
- Se o coordenador encerrar depois de receber votos `YES` e antes de divulgar sua decisao, os participantes preparados nao sabem se devem confirmar ou cancelar. Permanecem em `PREPARED`, bloqueados aguardando o coordenador. Esse e o bloqueio classico do 2PC.
- Para manter o exemplo simples, os estados ficam em memoria. Ha logs JSON Lines, mas nao ha recuperacao automatica, replicacao do coordenador nem armazenamento duravel completo.

## Arquivos

- `coordinator.py`: recebe votos e decide `COMMIT` ou `ABORT`.
- `participant.py`: recebe mensagens, vota e guarda seu estado.
- `demo.py`: executa os quatro cenarios automaticamente.
- `test_2pc.py`: contem os quatro testes de integracao.
