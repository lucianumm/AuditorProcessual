# Guia do advogado — como pedir, revisar e ler a reconferência

O AuditorProcessual prepara análises e minutas rastreáveis. Ele não protocola, não
certifica mérito e não substitui a revisão profissional: toda minuta sai como
**RASCUNHO — NÃO PROTOCOLAR**.

## 1. Como pedir

- **Análise integral:** envie os autos (ou o relato do cliente) e diga o objetivo:
  "analise os autos para contestação", "veja se cabe recurso".
- **Peça por capítulos:** depois da análise, peça um tema por vez:
  "desenvolva o capítulo de horas extras". Revise, aprove e só então peça a
  consolidação: "consolide os capítulos aprovados".
- **Documento novo ou retificação:** envie o arquivo ou diga o que mudou
  ("o cliente corrigiu a data de admissão para 02/06/2026"). A IA reabre o que
  depende disso.
- **Mudança de estratégia:** "retire o pedido de dano moral", "torne o pedido de
  equiparação subsidiário".

## 2. Os modos do ciclo de reanálise

A cada pedido substantivo a IA executa o ciclo de reanálise (P0–P7): relê as
páginas dos fatos atingidos, procura prova contrária, reconfere fatos e
citações na fonte oficial, examina a minuta como a parte contrária e compara
com todos os capítulos já escritos.

| Modo | Quando usar | O que muda |
|---|---|---|
| `integral` (padrão) | análise, capítulo, revisão com fato/norma/pedido novo, consolidação | todos os passes |
| `focado` | ajuste só de redação ou pedido expresso ("modo focado") | sem passe adversarial; perímetro direto |
| `rápido` | pergunta de esclarecimento, sem peça | só ancoragem e pesquisa |

Para escolher: "responda em modo focado" ou "faça a reanálise integral".

## 3. Como ler o bloco "Reconferência deste pedido"

A linha `Cobertura:` resume a matriz de cobertura probatória: quantos itens foram
examinados, com limitação, pendentes por impossibilidade e não recebidos, e quantas
omissões houve (deve ser sempre 0). O estado diz se a auditoria é COMPLETA, PARCIAL
ou BLOQUEADA.

A linha precisa estar no próprio relatório, com os números; "consulte o anexo" não
basta. Desconfie de "revisão visual seletiva" ou "por amostragem" num relatório
PARCIAL: se a IA podia ver as páginas e escolheu não ver, é omissão, e a entrega
deveria ter continuado. PARCIAL só vale quando algum item ficou pendente por
impossibilidade (com as tentativas registradas) ou não foi recebido. Para conferir um
relatório recebido, inclusive de chat:
`auditor-processual conferir-relatorio relatorio.md` (com `--caso PASTA`, compara com
a matriz do caso), ou a pasta ou o ZIP inteiro da entrega, que confere também a matriz
(só os cinco estados: siglas como T/F/V/P ou rótulos como "triagem visual" e
"inventariado" reprovam) e o progresso por faixas. Isso confere a declaração, não prova
que as páginas foram vistas. Entrega com "Estado: ANDAMENTO (X de Y)" é trabalho em
curso: não é auditoria e não serve de base para petição. Antes da peça, a ficha
`templates/pre_peticao.md` (via, pedidos e períodos, processos anteriores, prescrição,
divergências, provas faltantes) é conferida com `conferir-relatorio FICHA.md --pre-peticao`.

Toda resposta substantiva termina com um bloco curto:

- **Perímetro:** questões, fatos, capítulos e pedidos que a resposta tocou.
- **Releitura:** quantas páginas foram relidas por inteiro. No chat, a releitura
  é *declarada pelo modelo, não atestada*; com execução local há recibo.
- **Fatos:** quantos ficaram iguais à análise-base, divergentes ou novos. Fato
  divergente sempre traz o motivo e a página.
- **Citações reconferidas:** quantas foram abertas na fonte oficial nesta
  resposta e por qual via (captura com recibo ou navegador, não atestada).
- **Passe adversarial:** objeções da parte contrária e como foram resolvidas.
- **Coerência global:** se salário, datas, períodos e partes batem entre capítulos.
- **Reabertos / Não executado:** o que precisa de nova revisão e o que não foi
  verificado. Leia esta linha com atenção: é aqui que aparecem os limites.
- **Pedidos:** sustentado, condicionado (depende de prova) ou lacuna decisiva.

## 4. O que a consolidação faz sozinha

- numera os capítulos e gera "Dos pedidos" com principal, subsidiário e
  alternativo (com a condição de apreciação);
- calcula o valor da causa a partir das memórias de cálculo e das estimativas
  registradas, sempre como `[CONFIRMAR]`, e avisa se o valor informado diverge;
- lista as provas a produzir e os documentos citados (documento, página, folha);
- gera a matriz de rastreabilidade (pedido × parágrafo × fato × prova × norma)
  como anexo técnico, fora do texto dirigido ao juízo;
- **bloqueia** a consolidação quando há salário, jornada, divisor ou adicional com
  valores diferentes entre capítulos, data de admissão/dispensa divergente,
  CPF/CNPJ/número de processo sem fonte, pedido sem causa de pedir, causa de
  pedir sem pedido, a mesma rubrica e competência em dois pedidos principais, ou,
  na contestação e no recurso, alegação ou fundamento sem resposta;
- na reclamação trabalhista, bloqueia pedido sem indicação de valor.

Termos alternados ("Reclamada", "Ré", "Empresa") e remissões internas
inexistentes geram alerta, não bloqueio.

## 5. Glossário de estados

| Estado | Significado |
|---|---|
| `draft` | capítulo salvo, ainda não revisado |
| `reviewed` / `approved` | revisão ou aprovação registrada com referência real do usuário |
| `needs_review` | algo de que o capítulo depende mudou; revisar antes de consolidar |
| `legacy_no_cycle` | capítulo salvo antes da v1.1, sem ciclo de reanálise |
| `pendente_conferencia_oficial` | autoridade do catálogo ainda não lida no portal oficial |
| `localizado_no_texto_oficial` | dispositivo localizado no texto oficial capturado (não certifica vigência na data dos fatos) |
| `fresh` / `expired` / `never_verified` | validade da conferência do catálogo; vencida ou nunca conferida exige nova consulta |
| `sustentado` / `condicionado` / `lacuna decisiva` | estado do pedido na Ficha de Pedido |
| `examinado` / `examinado_com_limitacao` | item da matriz de cobertura lido, visto ou ouvido na camada exigida (com limitação: transcrição automática não conferida, trecho ilegível) |
| `pendente_impossibilidade` | exame tentado e impossível nesta execução, com as tentativas registradas; conclusões dependentes ficam condicionadas |
| `pendente_omissao` | exame exigido e não feito, sem tentativa registrada; a entrega é recusada até executar |
| `nao_recebido` | prova citada nos autos que não foi enviada |
| COMPLETA / PARCIAL / BLOQUEADA | estado da auditoria; "integral" só em COMPLETA |
| `aceito` / `duplicado` / `recusado` / `sistema` | situação de cada arquivo em `recebimento.md`; recusado continua pendente na matriz, com o motivo |

## 6. Como enviar muitos documentos

- Diga quantos arquivos está enviando, ou mande uma lista. A IA deve responder primeiro
  com um recibo numerado do que conseguiu ver e perguntar se a contagem confere; se
  faltar algo, reenvie só o que faltou.
- Prefira PDF. Fotos de iPhone (`.heic`), `.doc`, `.xls`, `.msg` e `.rar` são aceitos e
  preservados, mas podem precisar de conversão para serem lidos; o recibo diz quais.
- Um ZIP com a pasta do processo é aceito: cada arquivo de dentro vira documento próprio,
  com o caminho original. PDF com senha precisa da senha ou de uma cópia sem senha.
- Se a plataforma não comportar tudo de uma vez, a IA vai propor ondas (por exemplo, por
  peça ou período). O resultado fica PARCIAL até a última onda.
- Para cada arquivo, a IA deve dizer se leu inteiro, se viu só trechos por busca ou se não
  abriu. Os dois últimos ficam pendentes, nunca contam como lidos.
- Com execução local, `ingest_batch.py` faz tudo isso e gera `recebimento.md`.

## 7. Compartilhar sem dados pessoais

`processo_completo.zip` é o backup do caso, com originais: não envie a terceiros. Para
compartilhar, pseudonimize (`privacy_redactor.py redact arquivo.txt --output mascarado.txt
--name "NOME DA PARTE"`) e gere a exportação sanitizada (`privacy_redactor.py export
mascarado.txt --output exportacao.zip`). Se sobrar CPF, CNPJ, e-mail ou telefone não
mascarado, a exportação é recusada e lista o que revisar. O cofre que permite desfazer a
máscara fica só no seu computador, fora da pasta do caso.

Para conhecer o fluxo sem dados reais: `auditor.py demo PASTA_VAZIA` cria e processa um
caso sintético e indica o que observar em cada relatório.

## 8. Áudios, vídeos e imagens

Envie as gravações como arquivos próprios (WhatsApp `.opus`/`.ogg`, gravações
`.m4a`/`.amr`, vídeos `.mp4`/`.mov`/`.3gp`) ou dentro de um ZIP. A IA não pode
encerrar a auditoria apenas dizendo que o áudio existe: precisa ouvi-lo
(transcrição integral com tempo e falantes "Falante 1/2") ou mostrar, na matriz de
cobertura, o que tentou e por que não conseguiu. Se a sua plataforma não aceita
áudio, você pode enviar a transcrição que já tiver, ou o vídeo em outro formato.
Transcrição automática aparece como "não conferida": trechos decisivos (ordem,
ameaça, confissão, dinâmica do acidente) precisam ser ouvidos antes de sustentar
uma conclusão. Nenhum áudio é enviado a serviço de terceiros sem a sua autorização
expressa.

Num PDF longo, a IA deve ver todas as páginas em lotes (por exemplo, de 20 em 20) e
dizer quais faixas já viu. Se a conversa ficar longa demais, ela entrega o andamento
("vistas 1–80; faltam 81–152") e continua; não deve chamar isso de auditoria. Só se
você decidir parar as páginas restantes ficam como pendência, e o estado passa a
PARCIAL. Foi a revisão visual que encontrou, num teste real, um AR registrado como
"citação efetivada" cuja imagem mostrava devolução.

Conversa de WhatsApp: envie a exportação com mídia (ZIP ou pasta). `auditor-processual
whatsapp EXPORTACAO --saida PASTA` monta a linha do tempo com a linha de origem de cada
mensagem, os anexos presentes e ausentes (com SHA-256) e, com `--transcricoes`, a
transcrição de cada áudio logo abaixo da mensagem. `auditor-processual transcrever
PASTA --modelo MODELO --saida PASTA` transcreve localmente todos os áudios, de onde
parou, começando pelos da lista `--prioridade`. Cada áudio ou vídeo sem transcrição
segue pendente na matriz, um por linha.

Jornada: preencha `templates/ponto.csv` (data, entradas e saídas, situação e a fonte de
cada dia) e rode `auditor-processual ponto ponto.csv --clt` (ou `--regra` com a regra
do caso). Sai a apuração dia a dia, com intervalo, interjornada, noturno, domingos e o
indício de alternância de turnos; a regra é sempre a que você escolheu, nunca presumida.

## 9. Limites (FAQ)

- **Protocola a peça?** Não.
- **Garante que a tese vence?** Não. Os controles conferem dados, fontes e
  coerência; a interpretação jurídica é de quem assina.
- **Executa o PJe-Calc?** Não. Compara com arquivo `.PJC` quando fornecido.
- **A releitura no chat é garantida?** Não. Sem execução local ela é declarada,
  e o bloco diz isso.
- **Usa outra IA?** Só com sua autorização expressa, caso a caso, para o passe
  adversarial.
- **Posso usar no escritório?** Sim, se você atua como autônomo ou se a
  organização inteira (sócios, associados, empregados, estagiários e
  prestadores contínuos) tem até 5 pessoas: a permissão adicional do titular
  libera o uso interno, inclusive nos casos de clientes. Acima de 5 pessoas, ou
  para vender, oferecer como serviço a terceiros ou incluir em produtos e
  sistemas, é preciso licença comercial ([COMMERCIAL_LICENSE.md](../COMMERCIAL_LICENSE.md)).

