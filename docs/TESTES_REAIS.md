# Testes com casos reais — registro anonimizado

Registro do que os usos reais mostraram e do que mudou por causa deles. Sem nomes,
números de processo, CPF ou conteúdo dos autos: só o formato da entrega, os defeitos de
gate e o que foi conferido. Os casos reais não entram no repositório; os testes usam
reproduções sintéticas do mesmo formato.

## T1 — 06/12/2026 — auditoria de Juizado Especial Cível (PDF de 152 páginas, chat sem código)

- **Conteúdo:** contas, datas e dispositivos conferidos; precedentes adversos expostos.
- **Falhas de gate:** revisão visual "seletiva" declarada como PARCIAL; linha
  `Cobertura:` só no anexo. O achado mais útil (AR rotulado "citação efetivada" com
  imagem de devolução) só apareceu porque aquela página foi vista.
- **Mudou:** revisão seletiva por escolha é omissão; `report_check.py`; erros plantados
  E30–E33 (ver `PLANO_COBERTURA_PROBATORIA.md`, seção 9).

## T2 — dezembro de 2026 — reclamação trabalhista, registro cumulativo para petição (3 PDFs, 2.081 páginas)

- **Conteúdo conferido:** todas as contas recalculadas sem divergência (salário-hora e
  divisor, horas, reflexos, prazos em dias). Pontos jurídicos: o biênio corre do fim do
  aviso prévio projetado (OJ 83 SDI-1), não da data de saída; a data de cessação do
  benefício diverge em um dia entre duas fontes; números de temas de repercussão geral
  citados sem conferência na fonte oficial.
- **Falhas de gate:** matriz com siglas próprias (T = texto, F = focal, V = visual
  pontual, P = pendente) em vez dos estados do gate; leitura "focal" e "verificação visual
  pontual" sobre 2.081 páginas; sem linha `Cobertura:`; trabalho em andamento chamado de
  auditoria; atos audiovisuais descritos em bloco ("não reproduzidos"), sem uma linha
  por mídia.

## T3 — dezembro de 2026 — reclamação trabalhista com conversa de WhatsApp (743 arquivos)

- **Composição:** 599 áudios (≈112 minutos, o mais longo com 77 s), 104 imagens, 14
  vídeos, 12 imagens documentais, 9 PDFs, 4 contatos e o `.txt` da conversa (2.667 linhas).
- **Conteúdo conferido:** interjornada de 7h38 (supressão de 3h22) recalculada; a hora
  noturna reduzida e o adicional dependem só do turno vespertino que passa das 22h, não do
  turno que começa às 5h50; emenda constitucional citada sem conferência na fonte.
- **Falhas de gate:** matriz de 743 linhas sem nenhum estado do gate ("Inventariado; sem
  transcrição", "Triagem visual", "Triagem visual de 7 quadros; áudio não analisado");
  leitura "seletiva" da conversa; vídeos sem transcrição do som; sem linha `Cobertura:`.

## O que mudou depois de T2 e T3 (plano em `PLANO_TESTES_REAIS.md`)

- **Conferidor do pacote inteiro** (`report_check.py PASTA|ZIP`): lê a tabela da matriz
  e recusa estado fora do gate, exige tentativas em `pendente_impossibilidade`, iguala a
  linha às contagens da tabela e ao progresso por faixas; reconhece exame seletivo em
  qualquer camada, com ou sem acento; aceita `Estado: ANDAMENTO (X de Y)` com omissões,
  mas recusa chamá-lo de auditoria. Reproduções sintéticas de T2 e T3 nos testes e nos
  erros plantados E34–E37.
- **Modelos:** matriz de chat (`matriz_cobertura_chat.md`), progresso por faixas
  (`progresso_visual.md`), ficha de pré-petição (`pre_peticao.md`) e `ponto.csv`.
- **Ferramentas:** linha do tempo do WhatsApp com anexos, SHA-256 e transcrições no lugar
  (`whatsapp_timeline.py`); transcrição local em lote, retomável (`media_tools.py
  transcribe-batch`); apuração de jornada com fonte por dia (`timesheet.py`, MCP
  `labor_timesheet`); prescrição trabalhista com aviso projetado e interrupção só para
  pedidos idênticos (`limitation_checker.py`, perfil `trabalhista`).
- **Não feito por decisão do usuário:** mascarar CPF e nomes de terceiros nos relatórios
  (os dados são necessários no relatório de trabalho).
