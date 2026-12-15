# Implementacao de Two-Phase Commit (2PC) em Python

Projeto academico demonstrativo de transacoes distribuidas com um coordenador e dois ou mais participantes, usando TCP e mensagens JSON delimitadas por linha. Utiliza apenas a biblioteca padrao do Python 3.10+.

## Requisitos atendidos

- **Coordenador e participantes:** processos independentes comunicam-se pela rede local via TCP.
- **Fase PREPARE:** o coordenador solicita votos; cada participante responde `YES` ou `NO`.
- **Fase de decisao:** apenas votos `YES` de todos levam a `COMMIT`; rejeicao ou participante inacessivel leva a `ABORT`.
- **Logs:** eventos JSON Lines com votos, decisao, entrega e estado dos participantes.
- **Falhas:** demonstracao de indisponibilidade de participante e queda do coordenador entre a preparacao e a decisao.
- **Testes:** quatro testes de integracao automatizados, sem dependencias externas.

## Como executar

Instale Python 3.10 ou superior. Nao ha pacotes externos nem instalacao adicional. No Windows, os comandos abaixo funcionam no terminal integrado do VS Code usando CMD ou PowerShell; se `python` nao for reconhecido, substitua `python` por `py -3`.

### Rodar as quatro demonstracoes

Abra o terminal na pasta do projeto e execute:

```text
python demo.py
```

A demonstracao inicia processos participantes temporarios, executa os cenarios e exibe seus resultados e estados registrados. Os logs de demonstracao ficam em pastas temporarias e sao removidos ao fim.

### Rodar os testes

```text
python -m unittest -v
```

Os testes verificam: commit com votos positivos, abort por voto negativo, bloqueio apos queda do coordenador e abort por participante inacessivel. O resultado esperado e `Ran 4 tests` seguido de `OK`.

### Executar manualmente no VS Code (Windows)

Abra tres terminais integrados na pasta do projeto. Deixe cada participante rodando em seu proprio terminal; para encerrar um, use `Ctrl+C`.

**Terminal 1 — participante P1 (voto YES):**

```text
python participant.py --id P1 --port 5001 --log logs/P1.jsonl
```

**Terminal 2 — participante P2 (voto YES):**

```text
python participant.py --id P2 --port 5002 --log logs/P2.jsonl
```

**Terminal 3 — coordenador:** execute tudo em uma unica linha no CMD ou PowerShell:

```text
python coordinator.py --txid tx-001 --participant P1=127.0.0.1:5001 --participant P2=127.0.0.1:5002
```

O coordenador deve mostrar `RESULTADO tx-001: COMMIT`. Para testar voto negativo, encerre P2 com `Ctrl+C`, reinicie-o usando o comando abaixo e execute o coordenador com um `txid` novo:

```text
python participant.py --id P2 --port 5002 --vote no --log logs/P2.jsonl
```

Com um voto `NO`, o resultado esperado e `ABORT`. Para simular a queda do coordenador depois dos votos `YES`, use os dois participantes com voto positivo e acrescente `--crash-after-votes` ao comando do coordenador, por exemplo:

```text
python coordinator.py --txid tx-crash --participant P1=127.0.0.1:5001 --participant P2=127.0.0.1:5002 --crash-after-votes
```

Nesse teste, os participantes ficam em `PREPARED`, sem decisao final, ilustrando o bloqueio do 2PC. Use um `txid` novo em cada transacao; reinicie os participantes para limpar o estado em memoria.

## Protocolo e estados

1. O coordenador envia `PREPARE` a cada participante.
2. O participante que pode prosseguir registra `PREPARED` e vota `YES`; aquele configurado para rejeitar registra `VOTE_NO` e vota `NO`.
3. O coordenador decide `COMMIT` somente se recebeu `YES` de todos; caso contrario decide `ABORT`.
4. O coordenador envia a decisao aos participantes que responderam e registra o reconhecimento.

## Analise das falhas e limitacoes

- **Rejeicao:** um voto `NO` obriga o coordenador a decidir `ABORT`. Participantes que votaram `YES` recebem a decisao de cancelamento.
- **Participante indisponivel na preparacao:** como o coordenador nao obteve `YES` de todos, decide `ABORT`. O participante que nunca respondeu nao recebe essa mensagem, portanto esta demonstracao nao afirma que ele confirmou o cancelamento.
- **Coordenador cai apos votos `YES`:** os participantes ja preparados nao podem decidir sozinhos entre `COMMIT` e `ABORT`. Eles permanecem em `PREPARED`, mantendo recursos reservados: e o bloqueio classico do 2PC. A simulacao encerra o processo do coordenador intencionalmente nesse ponto.
- **Escopo didatico:** o estado da transacao dos participantes fica em memoria durante a execucao; logs sao persistidos em JSONL, mas o projeto nao implementa recuperacao automatica, replicacao do coordenador, timeout com consenso ou armazenamento duravel completo. O 2PC preserva a decisao atomica em execucoes normais, mas nao e tolerante a bloqueio em toda falha.

## Arquivos

- `coordinator.py`: coordenador, coleta votos e distribui a decisao.
- `participant.py`: servidor de participante TCP e registro de estados.
- `demo.py`: quatro cenarios executaveis.
- `test_2pc.py`: testes de integracao.
