# Plano — Envio volumoso sem itens ignorados (v1.2)

> Elaborado em 04/12/2026 a partir do relato de uso real: ao enviar muitos documentos,
> alguns itens são ignorados. A investigação foi feita no commit `6599e32` (`main`, com o
> gate de cobertura probatória) por leitura do código e por um teste de carga
> reproduzível, `evaluation/stress_many_documents.py`.

---

## 0. Situação da implementação (05/12/2026)

Todas as fases foram aplicadas no branch de desenvolvimento, sem alterar a versão.
Resultado do mesmo teste de carga com 150 textos (167 envios):

| Medida | Antes | Agora, um por um | Agora, em lote |
|---|---|---|---|
| Envios sem registro no caso | 9 | 0 | 0 |
| Relatório de auditoria cobre o caso | 1 documento | todos | todos |
| Disco da saída | 905 MB | 13 MB | 21 MB |
| Tempo total | 159 s | 72 s | 11 s |

| Achado | Situação | Onde |
|---|---|---|
| M1 relatórios por documento | Corrigido | `corpus_reports.py` (Markdown do caso inteiro; cronologia ordenada pelo calendário) |
| M2 recusa sem rastro | Corrigido | `intake_ledger.py`, `recebimento.md`, linhas pendentes na matriz, `evidence_coverage.py resolve` |
| M3 PDF com senha | Corrigido | `resumable_pdf.open_pdf_reader`: senha de dono abre; senha de usuário vira recusa registrada |
| M4 crescimento quadrático | Corrigido | `helpers.archive_current_run` (só arquivos da execução, hard link), pacote linear, `defer_corpus` + `finalize_corpus` |
| M5 conteúdo de ZIP/e-mail | Corrigido | `ingest_batch.py` (ZIP aninhado, anexos, RAR/7z com bsdtar/7z), inventário de ZIP grande por streaming |
| M6 contêiner preso | Corrigido | alerta de entrada com hash não marca o contêiner; resíduo de sistema e recusas não duplicam linhas |
| M7 lote e reconciliação | Corrigido | `ingest_batch.py`, MCP `ingest_batch`, `intake_ledger.unaccounted` |
| M8 progresso de leitura | Corrigido | `case_packet.py --progress`, MCP `reading_progress` |
| M9 identidade | Corrigido | `label` (caminho relativo), primeiro nome mantido, `aliases`, desambiguação na matriz |
| M10 ZIPs fora do pacote | Corrigido | `helpers.write_process_bundle` |
| M11 chat por busca | Mitigado | `references/bulk_intake_rules.md`, núcleo e adaptadores: recibo numerado, conferência da contagem, modo de acesso por arquivo, ondas |

Divergências em relação ao plano, com motivo:

- **JSON por execução mantidos:** `andamento_processual.json`, `legal_narrative.json` e
  `matriz_fato_prova_norma_pedido.json` continuam descrevendo o arquivo atual, porque os
  validadores os conferem contra as páginas da execução. Os Markdown, que a IA e o usuário
  leem, cobrem o caso inteiro; o manifesto registra isso em `corpus_reports`.
- **Relatórios do caso só com dois ou mais documentos:** com um documento, os relatórios
  por execução já descrevem o caso e ficam como antes.
- **`.msg`:** preservado como pendência de conversão (pedir PDF ou EML); o LibreOffice
  não converte mensagens do Outlook e nenhuma biblioteca nova foi adicionada.
- **RAR/7z:** extraídos só quando há bsdtar ou 7z na máquina; sem eles, ficam pendentes.
- **Arquivos de sistema** (`.DS_Store`, `__MACOSX`, `Thumbs.db`) ficam no recibo como
  `sistema` e não entram na matriz.
- **M11 continua dependendo da plataforma:** a regra é instrução; no chat sem código,
  nada impede um modelo de ignorá-la.

---

## 1. Conclusão

Os itens somem por sete caminhos diferentes, e não por um só. Três deles sozinhos
explicam o relato:

1. **Os relatórios analíticos só enxergam o último documento ingerido.** A memória do
   caso guarda todos os arquivos, mas cronologia, relatório de auditoria, análise
   jurídica inicial, mapa de provas, matriz documental e pendências são montados com as
   páginas da última execução. Com 50 documentos, esses relatórios mostram 1 e omitem
   49, e o relatório de auditoria ainda informa "páginas 1/1".
2. **Arquivo recusado não deixa rastro.** No teste, 9 de 56 arquivos foram recusados
   (formatos comuns como `.heic`, `.doc`, `.msg` e `.rar`, PDF com senha e ZIP grande).
   Nenhum deles aparece na memória, no relatório cumulativo nem na matriz de cobertura.
   O gate da v1.2 não os vê, porque só conhece o que entrou.
3. **O custo cresce de forma quadrática.** 40 documentos geraram 59 MB de saída, e 150
   geraram 905 MB, para 0,1 MB de uploads. O tempo por arquivo subiu de 0,05 s para
   2,7 s. Com PDFs reais de vários MB, o disco ou o tempo limite acaba no meio do lote, e
   os documentos seguintes deixam de entrar.

Nas plataformas de chat sem código há um quarto caminho, provável mas que não dá para
reproduzir aqui. Quando os anexos passam do que cabe no contexto, a plataforma passa a
consultar os arquivos por busca: a IA recebe trechos e não sabe que deixou documentos
de fora. As instruções atuais mandam ler em lotes, mas não têm protocolo de
recebimento: inventário numerado, conferência da contagem com o usuário e envio em
ondas.

**Recomendação:** corrigir primeiro os relatórios e o registro de recusados (Fase 1),
que não dependem de nada novo. Em seguida, a escala (Fase 2) e a ingestão em lote com
reconciliação (Fase 3). Em paralelo, o protocolo de recebimento para o chat (Fase 5).

---

## 2. Método

`evaluation/stress_many_documents.py` cria um lote sintético e o ingere arquivo por
arquivo, como faria um agente que segue em frente quando um arquivo dá erro. O lote tem
N textos distintos, dois `declaracao.txt` diferentes em pastas diferentes, uma cópia
idêntica com outro nome, um PDF de 30 páginas, um ZIP com 3 PDFs e um texto, um ZIP com
70 MB expandidos, um e-mail com a CAT anexada, um PDF com senha, um áudio, uma imagem
PNG e sete formatos comuns ainda não aceitos. Depois, mede o que chega à memória, à
leitura em lotes e à matriz, além do tempo e do disco.

| Medida | N = 40 | N = 150 |
|---|---|---|
| Arquivos enviados (SHA-256 distintos) | 56 | 166 |
| Recusados, sem rastro no caso | 9 | 9 |
| Documentos na memória | 47 | 157 |
| Páginas lidas em lotes / páginas na memória | 77 / 77 | 187 / 187 |
| Linhas na matriz de cobertura | 51 | 161 |
| Disco da saída (uploads de ~0,1 MB) | 59 MB | 905 MB |
| Tempo do último arquivo aceito | 0,63 s | 2,67 s |
| Tempo total | 11 s | 159 s |

A leitura em lotes (`case_packet.py`) cobriu todas as páginas que entraram: o problema
não está nela, e sim no que não entra e no que os relatórios não mostram.

---

## 3. Achados, por gravidade

| # | Gravidade | Achado | Evidência | Efeito |
|---|---|---|---|---|
| M1 | Crítica | Relatórios analíticos por documento, não por caso | `scripts/ingest_document.py:547-556` (resumo, narrativa e gate com `pages` da execução atual) e `:739-755` (cronologia, matriz documental, mapa de provas, pendências e auditoria). Teste: 3 documentos, cronologia e auditoria só com o último | A IA e o usuário leem relatórios que omitem quase todo o caso; "páginas 1/1" induz a crer que tudo foi visto |
| M2 | Crítica | Arquivo recusado some sem registro | `document_formats.py:173` lança erro antes de qualquer registro; `run_ingest` só atualiza a memória no fim. Recusados no teste: ZIP acima de 64 MB, PDF com senha, `.heic`, `.gif`, `.doc`, `.xls`, `.pptx`, `.msg`, `.rar` | O item não existe para a matriz, o relatório cumulativo e o gate: o "inventário" do agente começa incompleto |
| M3 | Alta | PDF com senha derruba a ingestão com erro não tratado | `resumable_pdf.py:83` (`FileNotDecryptedError`, não `ValueError`), depois de o original já ter sido copiado | O original fica preservado, mas fora do corpus; agentes que só tratam `ValueError` interrompem o lote |
| M4 | Alta | Crescimento quadrático de disco e tempo | `helpers.py:1953-1961`: `processo_completo.zip` compacta toda a saída, inclusive `versions/`; `helpers.py:1682-1717`: cada versão copia o pacote, a memória e a pasta `original/` inteira. 773 MB dos 905 MB são pacotes arquivados | Disco cheio ou tempo limite no meio do lote; os documentos seguintes não entram |
| M5 | Alta | Conteúdo de ZIP e anexos de e-mail não é lido | ZIP só extrai texto e Office (`SAFE_ZIP_INNER_FORMATS`); PDFs e imagens internos ficam listados com hash. Não há ferramenta para expandir e ingerir; o limite de 64 MB é sobre o total (`document_formats.py:35`, `:197`), e um ZIP de autos completo é recusado inteiro | O caminho mais comum para "muitos documentos" é justamente o que menos chega ao corpus |
| M6 | Alta | Defeito do gate da v1.2: o ZIP ou e-mail fica pendente para sempre | `ingest_document.py:542` marca `office_visual_review_pending` para qualquer `VISUAL_REVIEW_REQUIRED`, inclusive os alertas de entradas com hash, que já têm linha própria. Reproduzido: o laudo interno ingerido sozinho não libera o ZIP, que segue como omissão e com a orientação errada "converter a PDF" | A entrega fica bloqueada mesmo com tudo examinado; o agente aprende a ignorar o gate |
| M7 | Alta | Sem ingestão em lote nem reconciliação com o que foi enviado | `run_ingest` e o MCP `ingest_process` recebem um arquivo por vez; nada compara a pasta ou o pacote enviado com a memória | Um arquivo pulado pelo agente, ou com erro, não é notado por ninguém |
| M8 | Média | Sem controle do que ainda não foi lido | Os recibos (`case_packet.py`) provam o que foi exportado; não há relatório de páginas e camadas ainda não exportadas nem MCP para isso | Em corpus grande o agente para no meio dos lotes e nada aponta o que faltou |
| M9 | Média | Identidade do arquivo perdida | `case_memory.py:97` grava só `source.name`: dois `declaracao.txt` de pastas diferentes ficam indistinguíveis por nome, e a cópia idêntica sobrescreve o nome (`doc_000.txt` sumiu no teste) | Citações e relatórios ambíguos; o usuário não acha "o arquivo que enviou" |
| M10 | Média | `processo_completo.zip` omite ZIPs originais | `helpers.py:1958` exclui todo arquivo `.zip` para não aninhar o próprio pacote | O pacote entregue diz ser completo e não traz os ZIPs enviados |
| M11 | Alta (hipótese) | Chat: leitura por busca quando os anexos não cabem no contexto | Comportamento de plataforma, não reproduzível neste ambiente; as instruções não pedem inventário numerado, conferência da contagem nem envio em ondas | A IA vê trechos e responde como se tivesse lido tudo |

Também conferido, sem defeito: a extração de PDF percorre todas as páginas; a leitura em
lotes cobriu 100% das páginas da memória; o ciclo de reanálise declara em "Não
executado" as páginas além do orçamento de releitura.

---

## 4. Plano de implementação

### Fase 1 — Nada some (correções críticas)

| Item | Mudança |
|---|---|
| 1.1 | Relatórios por caso: cronologia, matriz documental, mapa de provas, pendências, auditoria, narrativa e gate passam a ser montados a partir da memória (todas as páginas de todos os documentos), com página/folha e nome de cada documento. "Páginas X/Y" passa a ser do caso inteiro |
| 1.2 | Livro de recebimento (`recebimento.json/.md`): toda tentativa de ingestão registra nome, caminho relativo, tamanho, SHA-256 e resultado (aceito, recusado e motivo, erro). O original recusado é preservado e entra na matriz como item pendente, nunca some |
| 1.3 | PDF com senha: erro tratado, item registrado como "protegido por senha" com o pedido de cópia acessível ou da senha ao usuário |
| 1.4 | Corrigir M6: alerta de entrada com hash não marca o contêiner; o ZIP e o e-mail ficam examinados quando o próprio conteúdo foi lido e as entradas têm linha própria |
| 1.5 | Identidade: caminho relativo e todos os nomes recebidos (apelidos) por SHA-256; cópia idêntica registrada como duplicata, sem apagar o nome anterior |

### Fase 2 — Escala linear

| Item | Mudança |
|---|---|
| 2.1 | Originais guardados uma vez, por conteúdo (`original/<sha>`); as versões referenciam em vez de copiar |
| 2.2 | Versões guardam só o necessário para reconstruir (manifesto, páginas, revisão); o pacote não é copiado para cada versão |
| 2.3 | `processo_completo.zip` sem `versions/`, gerado sob demanda ou só no fim do lote, e com os ZIPs originais incluídos (M10) |
| 2.4 | Memória e índice de busca incrementais (só o documento novo é processado) |
| 2.5 | Meta medida pelo teste de carga: disco e tempo lineares; com N = 150, saída abaixo de 10 vezes o tamanho dos uploads |

### Fase 3 — Lote e reconciliação

| Item | Mudança |
|---|---|
| 3.1 | `ingest_batch.py PASTA_OU_ZIP`: inventário completo, ingestão de cada arquivo com tolerância a erro (um arquivo ruim não para o lote), relatório "recebidos N · aceitos A · recusados R (motivo)" e matriz ao final |
| 3.2 | Expansão segura de ZIP: limites por entrada e razão de compressão (contra ZIP-bomba) em vez de 64 MB no total; ZIP dentro de ZIP até profundidade fixa; caminhos relativos preservados; relação pai → filho registrada; PDFs e imagens internos ingeridos e lidos |
| 3.3 | Anexos de e-mail extraídos e ingeridos da mesma forma |
| 3.4 | `reading_progress`: páginas e camadas ainda não exportadas por documento, para o agente saber onde parou |
| 3.5 | MCP `ingest_batch` e `reading_progress` |

### Fase 4 — Formatos comuns

| Formato | Tratamento proposto |
|---|---|
| `.heic`, `.heif`, `.gif` | Imagem por assinatura; exame visual pela sessão; conversão local quando houver ferramenta |
| `.pptx` | Texto e notas por OOXML seguro, imagens como itens visuais |
| `.doc`, `.xls`, `.ppt`, `.msg` | Manifesto com hash; conversão local opcional (LibreOffice ou leitura OLE) quando disponível; sem ela, pendência explícita pedindo PDF |
| `.rar`, `.7z` | Manifesto e pendência pedindo ZIP ou os arquivos soltos; extração local opcional quando houver ferramenta |

### Fase 5 — Protocolo de recebimento nas plataformas de chat

| Item | Mudança |
|---|---|
| 5.1 | Primeira resposta sobre envio volumoso: inventário numerado de tudo o que a IA consegue ver (nome, tipo, páginas), com a pergunta "Você enviou N arquivos? Algum faltou?" antes de analisar |
| 5.2 | Por arquivo, declarar o modo de acesso: leitura integral ou só trechos por busca. Arquivo visto só por busca fica pendente na matriz |
| 5.3 | Envio em ondas quando o volume não cabe: a IA propõe lotes, entrega um recibo por lote e mantém o relatório cumulativo; o estado fica PARCIAL até a última onda |
| 5.4 | Guia do usuário: como enviar muitos documentos (lotes, um índice com a lista de arquivos, preferir PDF, evitar `.rar` e fotos `.heic`) |

### Fase 6 — Testes

| Item | Mudança |
|---|---|
| 6.1 | Teste de carga no CI com N reduzido: todo upload aparece no caso (aceito ou recusado com motivo), relatórios citam todos os documentos, disco e tempo dentro da meta linear |
| 6.2 | Testes de cada correção: relatórios por caso, livro de recebimento, PDF com senha, ZIP grande expandido por entrada, M6, apelidos e caminho relativo |
| 6.3 | Erros plantados: relatório que omite documentos; arquivo recusado ausente da matriz; ZIP pendente com entradas examinadas |

---

## 5. Critérios de aceite

1. Para todo arquivo enviado, o caso registra aceite ou recusa com motivo: nenhum some.
2. Os relatórios analíticos citam todos os documentos da memória, e "páginas X/Y" é do caso.
3. ZIP de autos completo é expandido e lido por entrada, sem recusa pelo tamanho total.
4. Disco e tempo crescem de forma linear no teste de carga.
5. Um ZIP com todas as entradas examinadas não fica pendente.
6. No chat, a primeira resposta a um envio volumoso traz o inventário numerado e a conferência da contagem.
7. Suíte, erros plantados e verificação do repositório continuam verdes.

---

## 6. Para fechar o diagnóstico do caso real

O teste reproduz M1–M10 no modo local e MCP. Para confirmar M11 e a ordem de
prioridade, ajudaria saber, sem dados de clientes: a plataforma usada (ChatGPT, Claude,
Gemini, outra, ou MCP/local), quantos arquivos e de que tipos foram enviados, se foram
soltos ou em ZIP, e quais itens ficaram de fora.
