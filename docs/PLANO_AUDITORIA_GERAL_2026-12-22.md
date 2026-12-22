# Plano de melhoria — auditoria geral do projeto (22/12/2026)

Base auditada: `main` em `baa06b7`. Cada falha marcada como **reproduzida** foi provocada
nesta análise com entrada sintética; cada regra jurídica marcada como **conferida** foi
lida no Planalto. O que veio só de notícia ou resumo está marcado como **a confirmar**.
Este plano não altera código.

## 1. Resumo

A base está íntegra no que os testes cobrem: 662 testes OK (2 pulados), 37 de 37 erros
plantados, metadados, rotas e schemas válidos. As falhas estão onde os testes não olham:

1. **O gate central tem um furo.** Documento só de texto conta como "examinado" assim que
   é extraído. Um caso com nenhuma página lida sai como `AUDITORIA COMPLETA`.
2. **Motores desatualizados ou com regra errada** em prazo, prescrição, jornada, execução
   penal e atualização monetária. Em vários casos o erro é para o lado perigoso: prazo
   maior que o real.
3. **Erro de entrada passa em silêncio.** Campo com nome errado é ignorado, inclusive
   quando o nome errado é o que o próprio servidor MCP declara.
4. **A release v1.1 foi publicada sem nenhum pacote.** Quem baixa pega a v0.23.0.

| Prioridade | Itens | Critério |
|---|---|---|
| P0 | AG-01 a AG-11 | Pode causar perda de prazo ou direito, conta errada, declaração falsa de exame, perda de documento ou entrega de versão antiga |
| P1 | AG-12 a AG-22 | Reprova entrega correta, deixa passar entrega ruim ou limita o uso real |
| P2 | AG-23 a AG-30 | Robustez, manutenção, documentação e CI |
| P3 | seção 6 | Itens já conhecidos e abertos |

Tamanho: **P** (um arquivo e testes), **M** (alguns arquivos), **G** (vários módulos).

## 2. P0 — corrigir primeiro

### AG-01 — A matriz declara exame completo sem leitura · G
- **Evidência (reproduzida).** Três arquivos (`.docx`, `.docx`, `.html`) ingeridos e nada
  lido: `reading_progress` informa 3 de 3 páginas sem leitura; `evidence_coverage` informa
  `3 examinados · 0 omissões · Estado: AUDITORIA COMPLETA`; `conferir-relatorio` aprova.
  O mesmo ocorre com um `_chat.txt` de 3.000 mensagens.
- **Causa.** Em `_document_row` (`evidence_coverage.py`), a camada `texto` é concluída pela
  extração. Isso contraria a regra impressa na própria matriz: "processar não é examinar".
  O gate de leitura só existe em `case_packet.py`, usado na finalização da peça.
- **Alcance.** `.txt`, `.docx`, `.html`, `.eml`, `.csv`, planilhas e WhatsApp. PDF e imagem
  já exigem a camada visual.
- **Correção.** Criar a camada `leitura`, concluída só com recibo de leitura válido (mesmo
  hash, sem lacuna). Sem recibo, o item é `pendente_omissao`. A extração passa a aparecer
  como `extraído`. `report_check --case-dir` compara também o progresso de leitura. Em
  sessão sem execução local, a matriz continua declarada pelo modelo, com esse aviso.
- **Arquivos.** `evidence_coverage.py`, `case_packet.py`, `report_check.py`,
  `corpus_reports.py`, `auditor.py`, `evidence_coverage_rules.md`, `bulk_intake_rules.md`.
- **Aceite.** Caso novo sem leitura = `INCOMPLETA POR OMISSÃO`; após ler todos os lotes =
  `COMPLETA`; documento alterado depois da leitura volta a omissão. Dois erros plantados.
- **Risco.** Casos já abertos mudam de estado. Tratar como migração anunciada no CHANGELOG.

### AG-02 — Prazos processuais maiores que os reais · M
Todos em `deadline_calculator.py`, todos reproduzidos e **sem nenhum aviso** na saída:

| Situação | Resultado atual | Correto | Fonte |
|---|---|---|---|
| JEF, INSS/União, 10 dias, disponibilizado em 03/08/2026 | dobra: 01/09/2026 | 18/08/2026 | Lei 10.259/2001, art. 9º (conferida) |
| Juizado da Fazenda, mesma hipótese (rito `jec`) | dobra: 01/09/2026 | 18/08/2026 | Lei 12.153/2009, art. 7º (conferida) |
| DJEN disponibilizado em 07/01/2027, 15 dias | início 22/01, fim 11/02/2027 | início 21/01, fim 10/02/2027 | CPC, art. 220; STJ: conta do primeiro dia útil após 20/01 (a confirmar no acórdão) |
| Corpus Christi (04/06/2026), 15 dias desde 20/05/2026 | tratado como feriado: 12/06/2026 | 11/06/2026, salvo prova do feriado local | STJ trata como feriado local (a confirmar no acórdão) |
| Eleitoral, intimação na sexta 04/09/2026, 3 dias, feito da LC 64/90 | 10/09/2026 | 07/09/2026 | LC 64/1990, art. 16: não se suspende em sábado, domingo e feriado após o registro (conferida) |
| Penal, Ministério Público, 5 dias | dobra para 10 | 5 dias; divergência só no agravo regimental (Súmula 116/STJ) | Turmas criminais do STJ e STF (a confirmar) |
| Trabalhista, autos físicos, litisconsortes | dobra | sem dobra | OJ 310 da SBDI-1 (a confirmar; não está no catálogo) |

- **Correção.**
  1. Tabela rito × prerrogativa: dobra só onde a lei prevê, com o dispositivo na saída.
  2. Corpus Christi sai do padrão e passa a feriado informado, como o Carnaval, com aviso
     quando o prazo cruza Carnaval, Quinta-feira Santa ou Corpus Christi.
  3. Recesso: separar *publicação* (pode ocorrer entre 7 e 20/01) de *contagem* (só após 20/01).
  4. Rito eleitoral com `periodo_eleitoral`: contagem contínua.
  5. Saída com **duas datas** quando houver divergência: `data_segura` (a menor) em
     destaque e `data_defensavel`, com o fundamento de cada uma.
  6. Aviso em `portal_eletronico`: sem exigência de intimação pessoal, o prazo conta do
     DJEN (Res. CNJ 455/2022, art. 11, § 3º, com a Res. 569/2024; a confirmar no ato).
  7. Conferir se, na citação confirmada (CPC, art. 231, IX), o quinto dia útil entra na
     contagem. Hoje entra, o que antecipa o fim em um dia.
- **Aceite.** Um teste por linha da tabela; nenhum cenário divergente sai sem aviso.

### AG-03 — Prescrição ignora a Lei 14.010/2020 e o dia sem expediente · M
- **Evidência (reproduzida).** Ação trabalhista de 10/05/2025: quinquênio desde 10/05/2020,
  sem menção à suspensão. Dano civil de 10/01/2019, prazo de 3 anos, ação em 01/03/2022:
  "extinta"; com os 141 dias, o prazo vai até 31/05/2022.
- **Regra.** Lei 14.010/2020, art. 3º: suspensão até 30/10/2020 (conferida). Tema 46 do TST:
  alcança a bienal e a quinquenal trabalhistas (a confirmar no acórdão). O Tema 46 não está
  no catálogo.
- **Também.** Biênio que termina em dia sem expediente (ex.: 20/12/2026, domingo e recesso)
  sai como vencido, sem aviso de prorrogação para o primeiro dia útil.
- **Correção.** Suspensão legal aplicada por padrão nos prazos que cruzam 12/06 a 30/10/2020,
  com opção de desligar e o motivo na saída; aviso de termo em dia sem expediente; contrato
  em curso aceito (`termination_date` ausente = só quinquênio); avisos para ciência
  inequívoca (acidente e doença), menor (CLT, art. 440) e FGTS; validação de
  `notice_days` (0 a 90, salvo norma coletiva informada).
- **Aceite.** Os dois casos acima, contrato em curso e biênio em 20/12/2026.

### AG-04 — `auditor.py ponto` desconhece a EC 141/2026 · M
- **Evidência (reproduzida).** Seis dias de 8h entre 21 e 26/12/2026: 240 min de excesso
  semanal, com limite de 44h. Desde 16/12/2026 o limite é 42h (EC 141, art. 6º, I,
  conferida): 360 min. Em dezembro de 2027, com 40h, o motor segue em 240; o certo é 480.
- **Correção.** Regra por período (até 15/12/2026: 44h; depois 42h; a partir de
  16/12/2027: 40h), dois repousos semanais, semana que cruza a data dividida, aviso para
  regimes diferenciados (arts. 6º a 8º) e confirmação da contagem dos "2 meses".
- **Aceite.** Três semanas de teste, uma por período, e uma semana de transição.

### AG-05 — Execução penal com percentuais revogados · M
- **Evidência (reproduzida).** `calculate_lep_progression` para fato de 15/04/2026:

| Hipótese | Motor | LEP, art. 112, vigente (conferida) |
|---|---|---|
| Hediondo, primário | 40% | 70% (V) |
| Hediondo com morte ou feminicídio, primário | 50% / 55% | 75% (VI) |
| Hediondo, reincidente específico | 60% | 80% (VII) |
| Hediondo com morte, reincidente | 70% | 85% (VIII) |
| Regra geral, fato após 08/05/2026 | 16% | 1/6 |

- **Regras.** Lei 15.358/2026 (DOU de 25/03/2026) e Lei 15.402/2026 (08/05/2026). Os
  marcadores das duas leis **já estão no catálogo**; o motor não os consulta.
- **Também.** A redução pela metade do art. 115 do CP não vale para violência sexual contra
  a mulher (Lei 15.160/2025, conferida); o motor não tem esse campo.
- **Correção.** Tabela por data do fato, com retroatividade só da regra mais benéfica e as
  duas contas exibidas quando houver sucessão de leis.
- **Aceite.** Matriz data × hipótese × reincidência com os valores da lei.

### AG-06 — Atualização monetária contra precedente e EC novos · M
- **Evidência (reproduzida).** `civil_lei_14905` antes de 30/08/2024 usa 1% ao mês por
  padrão; o STJ fixou a SELIC no Tema 1368 (a confirmar no acórdão). Há aviso, mas o número
  entregue é o contrário da tese. `fazenda_ec113` aplica SELIC única em período posterior à
  EC 136/2025 sem aviso. A EC 136, art. 3º (conferida), manda usar IPCA + 2% ao ano,
  limitado à SELIC, nos requisitórios federais desde a expedição.
- **Correção.** Sem taxa informada, o padrão pré-2024 passa a SELIC; 1% só com título ou
  coisa julgada declarados. Novo regime `fazenda_ec136` com a data de expedição; aviso para
  o período anterior ao requisitório (matéria pendente no STF, a confirmar) e para entes
  estaduais e municipais (ADCT, a conferir).
- **Aceite.** Cálculo manual independente de três casos, com séries sintéticas.

### AG-07 — Campo desconhecido é ignorado em silêncio · M
- **Evidência (reproduzida).** `hediondo_or_equiparado: true` (nome que o próprio motor usa
  na saída) resulta em 16%, regra de crime comum. `ritto: "trabalhista"` vira cível.
  `notice_day: 60` vira 30.
- **Correção.** Função única `reject_unknown(spec, allowed)` em todos os motores, com
  sugestão do nome mais próximo. Mensagem em português para campo ausente (hoje sai `'der'`).
- **Aceite.** Teste genérico que injeta um campo inválido em cada motor e exige recusa.

### AG-08 — Ferramentas de cálculo do MCP não conferem com os motores · M
- **Evidência (reproduzida).**
  - `calculate_social_security_time` chamada só com os campos declarados falha com `'der'`.
  - O schema declara `special_grade`; o motor lê `special_years`. O mesmo vínculo dá
    26 anos e 6 dias em vez de 36 anos, 5 meses e 4 dias. **Dez anos somem sem aviso.**
  - A descrição da dosimetria promete progressão de regime; nenhuma ferramenta a expõe.
    A prescrição penal também não é exposta.
  - Prazos declaram 4 campos e omitem prerrogativa, meio, feriados e suspensões; a
    atualização monetária omite as séries que exige.
  - Nenhuma das 33 ferramentas usa `additionalProperties: false`.
- **Correção.** Um schema por motor em `schemas/`, usado pelo motor, pela CLI e pelo MCP.
  Ferramentas novas: progressão e prescrição penal.
- **Aceite.** Teste que, para cada ferramenta, chama com um exemplo só de campos declarados
  e exige sucesso, e com um campo extra e exige recusa.
- **Depende de** AG-07.

### AG-09 — O DOCX altera contas · P
- **Evidência (reproduzida).** `R$ 5*3=15 * 2` sai como `R$ 53=15  2`.
- **Correção.** Só tratar `*` como marcação quando colado ao texto e sem dígito vizinho;
  aceitar `\*` e `\|` (hoje a barra fica no texto).
- **Aceite.** Teste de preservação: todo dígito e operador do Markdown existe no DOCX.
  Aplicar o mesmo teste a uma peça longa.

### AG-10 — Duas ingestões no mesmo caso perdem documentos · M
- **Evidência (reproduzida em 3 execuções).** Dois lotes de 25 arquivos ao mesmo tempo:
  41 e 37 de 50 na memória; na outra execução a memória nem foi criada. Em uma delas o
  recebimento registrou 49 itens e a matriz, 38. Em sequência, 50 de 50. Quando medidos,
  os comandos saíram com código de erro, mas o caso fica incompleto.
- **Correção.** Trava por diretório de caso (`O_EXCL`, com PID e idade), espera com limite e
  mensagem clara; a matriz passa a acusar item do recebimento ausente da memória.
- **Aceite.** Teste com dois processos: 50 de 50 ou recusa explícita do segundo.

### AG-11 — Release v1.1 sem pacotes · P
- **Evidência.** A release `v1.1` (10/12/2026) não tem anexos nem descrição. O README diz
  que a mais recente é a v0.23.0; adaptadores mandam baixar "da release". A tag contém
  recursos da 1.2, mas o código informa `1.1.0`.
- **Correção.** Publicar `v1.2.0` com pacotes, manifesto, hashes e notas do CHANGELOG, por
  workflow de release: versão da tag = versão do código, testes verdes, pacotes conferidos.
  Definir o destino da `v1.1` (completar ou marcar como substituída).
- **Aceite.** `check_public_links.py` passa a exigir anexos na release mais recente.
- **Depende de** decisão do usuário e dos demais P0.

## 3. P1 — qualidade da entrega e uso real

### AG-12 — Vigia de normas dos motores · M
Causa comum de AG-03 a AG-06: o catálogo sabe que a lei mudou e o motor não.
- **Correção.** `references/engine_norms.json`: para cada motor, os dispositivos aplicados,
  o hash do texto lido e a data. O workflow semanal compara com o texto oficial e **falha**
  (ou abre issue) se mudou. Cada saída traz `norma_conferida_em`.
- **Aceite.** Mudar um hash derruba o teste; as leis 15.358 e 15.402 teriam sido acusadas.

### AG-13 — Conferidor reprova texto correto e aprova omissão · G
- **Evidência (reproduzida).** De 13 frases legítimas, 10 reprovam (ex.: "Não houve revisão
  visual seletiva", "perícia por amostragem", "a sentença fez análise pontual das provas").
  De 13 frases que admitem omissão, **nenhuma** reprova (ex.: "Os áudios não foram
  ouvidos", "Não li todas as páginas", "A inspeção visual não foi realizada").
  A amostra foi criada nesta auditoria para forçar limites; não mede frequência real.
- **Correção.** Analisar por frase: negação, sujeito (perito, juiz, parte × esta auditoria)
  e ação. Ampliar o vocabulário de omissão. Separar erro (certo) de aviso (duvidoso).
  Aceitar a linha `Cobertura:` com negrito, milhar (`1.234`) e singular; hoje são 9
  variações recusadas e `300 de 2.081` é lido como `300 de 2`.
- **Aceite.** Conjunto fixo com as 26 frases e outras 40 escritas por terceiro.

### AG-14 — Matriz, progresso e pacote com brechas · M
- **Evidência (reproduzida).** Passam sem erro: tentativa "n/a" ou "não tentei" em
  impossibilidade; `examinado` com pendência "visual não feito"; camada exigida diferente da
  concluída; item duplicado; ficha de pré-petição com instruções não preenchidas. Quebram
  sem motivo: tabela-resumo somada como itens; linha "Total"; `2.081` páginas lidas como 2;
  "todas" lido como zero; `matriz_teses.md` tratada como matriz de cobertura.
- **Correção.** Identificar a matriz pelo cabeçalho, validar cada coluna e listar o motivo.
- **Aceite.** Um teste por brecha.

### AG-15 — WhatsApp: anexos, datas e conversas · M
- **Evidência (reproduzida).** "Contrato de trabalho 2024.pdf" vira "2024.pdf" e sai como
  ausente; data americana fica sem data; `15.08.24` e `2024-08-15` geram zero mensagens; ZIP
  com duas conversas lê só uma, sem aviso; "a imagem oculta o rosto" conta como mídia oculta.
- **Correção.** Casar o anexo com os nomes reais dos arquivos; detectar formato de data pela
  conversa inteira; processar todas as conversas; exigir o marcador completo de mídia oculta;
  zero mensagens em arquivo não vazio = erro.

### AG-16 — Ponto: regras que faltam · M
Tolerância do art. 58, § 1º (8h05 hoje gera 5 min de extra); intervalo de 15 minutos;
feriados; dia em mais de uma linha e mais de dois turnos; marca ímpar registrada como
inconsistência em vez de parar o arquivo; prorrogação noturna após jornada com intervalo
(22h–2h e 3h–7h dá 360 min; pela Súmula 60, II, seriam 480: a decidir e avisar).

### AG-17 — Leitura de Word revisado e HTML · M
- **Evidência (reproduzida).** Texto excluído e inserido saem colados
  (`TEXTO_EXCLUIDOTEXTO_INSERIDO`), sem marca. HTML entra com etiquetas, script e texto
  oculto misturados.
- **Correção.** Marcar `[excluído: …]` e `[inserido: …]`, com aviso no documento; converter
  HTML em texto, separando o conteúdo oculto como achado.

### AG-18 — Coerência entre capítulos · M
De 10 divergências testadas, 3 são pegas. Escapam: salário por extenso, horário de trabalho,
início do contrato por sinônimo, intervalo, grau de insalubridade, função e valor da causa.
Ampliar os extratores e plantar um erro de cada tipo.

### AG-19 — Busca por fatos em linguagem comum · M
De 25 relatos, 16 trazem a pretensão certa entre as três primeiras. Erram casos comuns:
"fui mandado embora grávida" (52º), "trabalhei sem carteira assinada" (11º), "caí do
andaime" (28º), "não depositou o fundo de garantia" (5º); "meu chefe me xingava" não aparece.
- **Correção.** Sinônimos coloquiais por pretensão e peso para o ramo. Medir com 100 relatos,
  metade reservada para teste. Meta: 85% entre as três primeiras.

### AG-20 — Catálogo vencendo · M
- **Evidência.** Hoje há 68 conferências vencidas (57 de legislação trabalhista, inclusive o
  art. 7º da CF). Sem ação, serão 836 em 28/02/2027. A reconferência automática só trata
  pendências do catálogo de ramos, nunca vencidas nem o trabalhista, e seu resultado fica
  num anexo que ninguém recebe.
- **Correção.** Incluir vencidas e o catálogo trabalhista; abrir PR ou issue com o resultado;
  limite por rodada para distribuir os vencimentos; incluir Tema 46/TST, Tema 1368/STJ,
  OJ 310, EC 136, Leis 15.160, 15.358 e 15.402 e a tese do STF sobre requisitórios.

### AG-21 — Atualização de crédito trabalhista · M
O motor monetário não tem regime trabalhista (ADC 58 e Lei 14.905/2024), embora as regras
citem os dois. Criar o preset por fases (pré-judicial, judicial até 29/08/2024 e posterior),
respeitando coisa julgada, e comparar com um PJe-Calc real quando houver.

### AG-22 — Avaliação independente · G
Os 37 erros plantados foram escritos por quem fez os controles; por isso dão 100%. Criar um
conjunto reservado, escrito por outra pessoa, com meta publicada e resultado real no README.

## 4. P2 — robustez e manutenção

- **AG-23 — MCP.** Versões mais novas do protocolo (hoje até 2025-03-26), anotações de
  leitura e escrita, `outputSchema` e resposta parcial em operações longas. (M)
- **AG-24 — Pisos de cobertura.** Sem piso: `penal_dosimetry` 65%, `labor_analysis` 66%,
  `civil_monetary_engine` 73%, `deadline_calculator` 76%, `limitation_checker` 80%,
  `media_tools` 57%. Piso alto para motor de prazo e prescrição: 90%. (M)
- **AG-25 — Código sem uso.** `build_index`, `build_markdown`, `compute_hash`,
  `extract_pdf_text` e `identify_documents` têm 0% de cobertura e nenhuma menção na
  documentação ou nas rotas. Confirmar e remover. (P)
- **AG-26 — Ferramenta de pseudonimização.** Não troca RG, CTPS, PIS, nascimento, endereço,
  Pix, conta, título, placa e passaporte; a checagem residual acusa só parte. Vale apenas
  para quem usa essa ferramenta. **Os relatórios continuam com os dados, por decisão do
  usuário.** (M)
- **AG-27 — DOCX.** Notas de rodapé, tachado, listas nativas e imagem (hoje vira `!img`). (M)
- **AG-28 — Lote.** `--prioridade` divide nomes com espaço; transcrição não entra em
  subpastas e não avisa; ZIP com uma entrada insegura fica como omissão permanente, mesmo com
  as demais extraídas e a insegura já registrada. (P)
- **AG-29 — Documentação e instalação.** README (versão publicada), ROADMAP (32 → 33
  ferramentas), mensagem do `verify_wheel` ("v1.0.0"), descrição do GitHub ("19 outros
  ramos" → 28), canal privado no `SECURITY.md`, `.mcp.json` com `python3` (falha comum no
  Windows). Gerar os números a partir do `metrics.json`. (P)
- **AG-30 — Repositório.** Proteger a `main` com CI obrigatório, ligar as atualizações de
  segurança do Dependabot, fixar Actions por SHA (AP-13) e avisar quando um workflow agendado
  não roda (o de 07/12 ficou na fila até hoje). (P)

## 5. Ordem de execução

| Lote | Itens | Resultado |
|---|---|---|
| 1 | AG-07, AG-02, AG-03, AG-04 | Prazo, prescrição e jornada corretos; entrada errada recusada |
| 2 | AG-05, AG-06, AG-08 | Penal e monetário atualizados; MCP igual aos motores |
| 3 | AG-01, AG-14, AG-13 | Declaração de cobertura confiável |
| 4 | AG-09, AG-10, AG-17 | Nada se perde nem muda entre entrada e saída |
| 5 | AG-12, AG-20 | Mudança de lei passa a ser detectada |
| 6 | AG-29, AG-30, AG-11 | v1.2.0 publicada com pacotes |
| 7 | AG-15, AG-16, AG-18, AG-19, AG-21 | Uso real ampliado |
| 8 | AG-22 a AG-28 | Medição independente e manutenção |

Cada lote: um PR, CI verde nas três combinações, erro plantado novo por falha corrigida e
CHANGELOG. Lotes 1 a 6 formam a v1.2.0. O texto das regras está no limite de contexto
(16.000, 52.000 e 51.711 caracteres): regra nova exige corte equivalente.

## 6. P3 — já conhecidos, sem novidade nesta auditoria

Piloto com casos reais e revisores (AP-08); namespace do pacote Python (AP-11); envelope
JSON e divisão do `helpers.py`, 2.536 linhas (AP-12); comparação com PJe-Calc e `.PJC`;
assinatura ICP-Brasil; tabelas históricas da ENCOGE; `SKILL.md` ≤ 8 KB (hoje 18,8 KB);
portais que bloqueiam robôs; calibração de OCR × visão.

## 7. Verificado e sem defeito

Limites de caminho do MCP (`/etc`, `..`, pasta pessoal); erros de protocolo JSON-RPC;
extração segura de ZIP; acentuação (cp1252, UTF-16), RTF, e-mail com anexo, tabela, caixa
de texto, nota e comentário do Word; anexos homônimos em pastas do ZIP; ingestão sequencial;
geração dos pacotes; schemas, rotas e métricas.

## 8. Não verificado

- Acórdãos do STJ, TST e STF citados como "a confirmar": foram lidos resumos e notícias.
- OCR e transcrição com motor real, instalação em cada plataforma e Windows fora do CI.
- Conteúdo do anexo do workflow de validade (host bloqueado nesta sessão).
- Regras de mérito dos 29 ramos; a auditoria cobriu motores, gates e estrutura.
- Cálculos previdenciários além de tempo especial, carência e contrato do MCP.

## 9. Decisões do usuário

1. Publicar a v1.2.0 ao fim do lote 6 e o que fazer com a v1.1 vazia.
2. Prazos com duas datas, a mais curta em destaque (recomendado).
3. Proteger a `main` com CI obrigatório (configuração do repositório).

## 10. Situação da implementação (22/12/2026)

| Lote | Itens | Situação |
|---|---|---|
| 1 e 2 | AG-02 a AG-08 | Feito |
| 3 | AG-01, AG-13, AG-14 | Feito, com limite medido: no conjunto final de 20 frases nunca usado para ajustar, o conferidor acertou 11 (nenhum alarme falso em 10 frases legítimas; 1 de 10 admissões detectada). As frases foram escritas pelo próprio autor, não por terceiro, como o plano pedia |
| 4 | AG-09, AG-10, AG-17 | Feito; a trava é do sistema operacional, não um arquivo com PID e idade |
| 5 | AG-12, AG-20 | Feito; o resultado semanal vai para uma issue e um branch pronto para PR |
| 6 | AG-29, AG-30, AG-11 | Código, documentos e workflow de release prontos. Dependem do dono do repositório: publicar a v1.2.0, tratar a v1.1 vazia, proteger a `main`, ligar as atualizações de segurança do Dependabot e corrigir a descrição do GitHub (28 outros ramos) |
| 7 e 8 | AG-15, AG-16, AG-18, AG-19, AG-21 a AG-28 | Não iniciados |

O vigia de normas (AG-12) achou, no primeiro registro, três leis que esta auditoria não tinha
visto: LC 236/2026 (CTN), a vigência da Lei 15.040/2024 (seguros) e a Lei 15.579/2026
(CC, art. 206, § 6º). Foram incorporadas ao motor de prescrição.

Lidos depois na fonte oficial: acórdão do Tema 46 do TST, página do Tema 1368 do STJ e Res. CNJ
185, 455 e 569. A leitura da Res. 455 corrigiu o termo inicial da citação eletrônica da Fazenda.
Seguem pendentes: acórdãos dos Temas 1419 e 1484 do STF, situação atual da OJ 310 no TST e
Enunciado 164 do FONAJE. Constam do catálogo ou dos avisos como pendentes de conferência.
