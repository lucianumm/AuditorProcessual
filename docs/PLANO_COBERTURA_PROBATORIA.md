# Plano — Gate de Cobertura Probatória Estrita (v1.2)

> Elaborado em 30/11/2026 a partir de uma falha em uso real: em auditoria de caso de
> acidente de trabalho, o agente encerrou a análise sem transcrever os áudios e sem
> inspecionar visualmente todos os documentos, registrando isso apenas como pendência.
> O plano avalia o prompt "STRICT EVIDENCE COVERAGE GATE" sugerido pela própria IA,
> confronta-o com o código atual (commit `fec10e2`) e propõe as mudanças em fases.

---

## 0. Situação da implementação (30/11/2026)

Todas as fases foram aplicadas no branch de desenvolvimento, com as decisões da
seção 8 tomadas pelas recomendações: via externa desligada por padrão e liberada só
com `authorization_ref`; faster-whisper como extra opcional (`media`); enums em inglês
no JSON e rótulos em português no Markdown. A versão não foi alterada (publicar a
v1.2.0 é decisão do mantenedor); o CHANGELOG tem a seção "Não publicado".

| Fase | Situação | Onde |
|---|---|---|
| 1 — Instruções | Feita | `references/evidence_coverage_rules.md`, roteador, `request_cycle_rules.md`, `templates/audit_report.md`, núcleo `SKILL.md`, `AI_ENTRYPOINT.md`, `SKILL.md` raiz, `GEMINI.md`, cinco adaptadores, regras de extração, visão e pendências |
| 2 — Mídia e matriz | Feita | `document_formats.py`, `media_evidence.py`, `ingest_document.py --media-transcripts`, `evidence_coverage.py`, `case_packet.py`, `legal_review.py`, `precision_validation.py`, `request_cycle.py`, `capabilities.py`, schemas `media_transcript`, `evidence_coverage`, `page`, `process_manifest` e `legal_review`; MCP `evidence_coverage` |
| 3 — Ferramentas locais | Feita | `media_tools.py` (`probe`, `frames`, `transcribe`, `skeleton`), MCP `media_tools`, extra `media`; calibração com material real continua pendente |
| 4 — Testes | Feita | `tests/test_evidence_coverage.py` (27 testes), erros plantados E21–E26 (26/26 detectados), linha `Cobertura:` no teste do ciclo |

Divergências em relação ao plano, com motivo:

- **Gatilho em análise e peça:** a regra é obrigatória em `audit` e `evidence`, mas
  condicional (não automática) em `analyze` e `petition`. Carregada sempre, levaria
  `analyze` a 38.131 caracteres, acima do orçamento de 34.000 conferido em teste. O
  núcleo `SKILL.md`, lido sempre, traz o resumo do gate e remete à regra.
- **Camada de leitura:** `reading_record.layer` ganhou `media`, com intervalos em
  caracteres sobre a transcrição renderizada (mesmo mecanismo de recibos do texto e da
  visão). A cobertura em milissegundos é conferida na ingestão da transcrição.
- **Caso sintético 4.5:** implementado como teste de ponta a ponta
  (`LaborAccidentScenario`), porque `evaluate_quality.py` mede fatos e questões
  extraídos de texto e não a cobertura de mídia.
- **Transcrição automática não conferida:** só condiciona as questões cujos fatos citam
  aquela mídia. Prova não examinada sem vínculo declarado continua condicionando todas
  as conclusões (impacto desconhecido).
- **Imagem avulsa e versões vinculadas:** além do plano, imagem enviada como arquivo
  próprio passou a se resolver pela descrição semântica, e `same_document_version`
  passou a resolver imagens incorporadas em Office (antes ambas ficavam pendentes para
  sempre, o mesmo defeito do áudio).

---

## 1. Conclusão

O prompt sugerido **faz sentido e acerta o diagnóstico**: extrair não é examinar,
identificar um áudio não é ouvi-lo, e impossibilidade técnica não se confunde com
omissão. Mesmo assim, **colá-lo nas instruções não evitaria a repetição do erro**,
por três motivos:

1. **Cerca de 60% do texto já existe no repositório.** Está em `SKILL.md`,
   `vision_processing_rules.md`, `extraction_rules.md` e
   `readiness_and_recovery_rules.md`, e o agente falhou mesmo assim. Faltam meios de
   execução e controle, não mais regras.
2. **A pendência de áudio nunca pode ser resolvida.** Todo áudio gera
   `AUDIO_TRANSCRIPTION_REQUIRED`, mas não existe sidecar, campo ou ferramenta para
   registrar a transcrição. Um caso com áudio fica sempre "CONVERSÃO PARCIAL",
   aconteça o que acontecer. Um gate que nunca fica verde passa a ser ignorado, e
   "áudio pendente" vira o estado normal de entrega.
3. **No chat sem código (host_chat), nenhum gate roda.** A única barreira obrigatória
   em toda resposta é o bloco "Reconferência deste pedido", e esse bloco não tem linha
   de cobertura probatória. O "Não executado" é texto livre e não separa omissão de
   impossibilidade.

O prompt também tem quatro pontos que precisam de ajuste antes de virar regra (seção 3):
"esgotar mecanismos" sem limite e sem trava LGPD, "interlocutores identificáveis"
(risco de identificação pela voz), "frames necessários" (vago) e "elementos
relevantes" (critério circular, porque a relevância só se conhece depois do exame).

**Recomendação:** adotar a versão revisada da seção 4 como
`references/evidence_coverage_rules.md`, obrigatória nas tarefas `audit` e
`evidence`, e, junto com ela, criar o caminho de resolução da mídia (sidecar de
transcrição), a matriz de cobertura gerada por código e a linha de cobertura no bloco
de reconferência.

---

## 2. Diagnóstico no código (causas verificadas)

| # | Causa | Evidência | Efeito |
|---|---|---|---|
| R1 | Mídia sem caminho de resolução | `scripts/document_formats.py:935-945` só gera manifesto (formato, tamanho, hash) e alerta; `scripts/ingest_document.py:478-480` marca `media_review_pending` e não existe entrada para a transcrição (o `--image-descriptions` cobre só páginas e imagens) | Todo caso com áudio fica parcial para sempre, e a pendência vira o normal |
| R2 | Formatos de celular rejeitados | `MEDIA_FORMATS = {.mp3, .ogg, .opus, .wav, .mp4, .webm}` (`document_formats.py:27`); `.m4a`, `.aac`, `.amr`, `.3gp`, `.mov`, `.mkv` e `.avi` caem em "Formato não suportado" (`:153`) | Gravações de iPhone e de chamadas, e vídeos de celular, falham na ingestão, e o agente segue sem eles |
| R3 | Mídia não suportada dentro de ZIP some em silêncio | `document_formats.py:763-770`: só emite alerta para `IMAGE_FORMATS`, `.pdf` e `MEDIA_FORMATS`; `.m4a`/`.mov`/`.amr` entram apenas na listagem | A cobertura não fica parcial e nenhum alerta aparece |
| R4 | Contrato de leitura sem camada de mídia | `schemas/legal_review.schema.json:150` e `:317`: `layer` aceita só `text` e `vision`; `execution_context.capabilities` (`:135`) não registra transcrição de áudio nem extração de quadros | Não há como declarar nem conferir que um áudio foi ouvido do início ao fim |
| R5 | Cobertura visual só exigida se já existir | `scripts/case_packet.py:105-106`: a camada `vision` só entra em `expected` quando já há descrição | Na conferência da revisão, uma página nunca inspecionada não aparece como lacuna (no modo local, `full_conversion_complete` ainda barra; no host_chat, nada barra) |
| R6 | Capacidades de mídia não diagnosticadas | `scripts/capabilities.py:14-15` procura pypdf, pdf2image, tesseract e poppler, mas não ffmpeg/ffprobe nem um transcritor local | O agente não sabe que poderia converter ou transcrever localmente |
| R7 | Sem matriz de cobertura por item | O manifesto traz cobertura por documento/página; não existe inventário único "arquivo → camadas exigidas → feitas → tentativas → impacto" | A entrega não mostra o que ficou sem exame nem por quê |
| R8 | Bloco de reconferência sem cobertura | `references/request_cycle_rules.md:52-59`: o bloco não tem linha de cobertura e o "Não executado" é livre | No chat, a omissão passa sem aparecer |
| R9 | Transcrição adiada no roadmap | `ROADMAP.md:68`; `docs/PLANO_MELHORIA.md:465` e `:809` (Eixo D adiado) | A lacuna era conhecida, mas faltava o controle mínimo |

O que já funciona e deve ser **reaproveitado, não reescrito**: estados de página
`COMPLETE`/`COMPLETE_WITH_LIMITATION`/`PARTIAL`/`FAILED` (`helpers.py:832-836`),
política `--vision-mode always`, regra "`render.validated` nunca vira
`vision.semantic_checked`", `reading_coverage` com intervalos sem lacuna, pendências
com escopo e efeito (`readiness.py`: `qualifies_conclusion`, `blocks_issue`,
`blocks_delivery`), `draft_status` `ready`/`partial`/`blocked` e o bloqueio de
`legal_review.py:737-739` quando a cobertura do corpus é incompleta.

---

## 3. Avaliação do prompt sugerido, ponto a ponto

| Ponto do prompt | Avaliação | Ajuste |
|---|---|---|
| Vedar "integral" com prova não examinada | Correto. Já vale no modo local (`full_conversion_complete`), mas não no chat nem para mídia | Mantido, com estados definidos e vedação do termo "integral" fora de COMPLETA |
| Extração, renderização e hash não são análise | Correto; já existe para visão (`vision_processing_rules.md`) | Mantido e estendido a áudio e vídeo |
| Página por página, leitura textual + inspeção visual | Correto; é a política `--vision-mode always` | Mantido, com processamento em lotes e dispensa só para `technical_artifact` |
| Áudio: transcrição integral, interlocutores, tempos, inaudíveis | Objetivo correto. "Interlocutores identificáveis" pode levar a atribuir identidade pela voz, que é inferência biométrica, vedada pela mesma lógica de `visual_description_rules.md` §4 | Rótulos neutros (Falante 1, 2…); nome só se dito na gravação ou informado pelo usuário |
| Vídeo: "frames necessários" | Vago, porque permite escolher poucos quadros e pular o resto | Método explícito: mudança de cena + intervalo fixo + adensamento em eventos; registrar o instante de cada quadro |
| "Esgotar mecanismos alternativos" | Bom espírito, mas sem limite (risco de laço) e sem trava LGPD: "ferramenta disponível" pode incluir mandar áudio com dado de saúde para API de terceiro, o que contraria `extraction_rules.md` ("não envia autos para terceiros") e o art. 11 da LGPD | Escada finita e ordenada, sem repetir tentativa; serviço externo só com autorização expressa por caso |
| Limitação técnica ≠ omissão | **Ponto mais valioso**, e não existe no repositório | Regra central: omissão não é estado de entrega |
| Vedado substituir análise por presunção, metadados ou nome de arquivo | Correto | Mantido |
| Conclusões dependentes condicionadas | Já existe (`readiness_and_recovery_rules.md`) | Mantido; acrescentar qual fato a prova pendente pode alterar |
| Matriz de cobertura probatória | Novo e útil | Colunas definidas; no chat, "declarada, não atestada" |
| COMPLETE/PARTIAL/BLOCKED | Útil, mas "elementos relevantes" é circular | Relevância só depois do exame; definições objetivas dos três estados |
| **Ausente no prompt** | — | Transcrição automática não é prova conferida; mídia citada nos autos mas não recebida; mídias dentro de ZIP, e-mail e DOCX; linha obrigatória no bloco de reconferência |

---

## 4. Texto revisado (para `references/evidence_coverage_rules.md`)

> Meta: no máximo 5.000 caracteres, para caber no orçamento da tarefa `audit`
> (hoje 8.902 de 16.000, conferido por `scripts/verify_repository.py:72`).

```markdown
# Gate de cobertura probatória estrita

1. **Inventário antes da análise.** Liste cada arquivo recebido e cada item embutido
   (anexo de e-mail, conteúdo de ZIP, imagem em DOCX/PDF) e cada mídia citada nos
   autos mas não recebida, com tipo, páginas ou duração e hash quando acessível.
   Relevância só se decide depois do exame; item não examinado nunca é "irrelevante".

2. **Processar não é examinar.** Extração textual, renderização, conversão, indexação,
   hash, metadados, nome de arquivo ou resumo automático não constituem exame. Um item
   está examinado quando seu conteúdo foi lido, visto ou ouvido na camada exigida e o
   resultado ficou registrado com página, região ou tempo.

3. **Camadas exigidas.**
   - Documento e imagem: leitura textual e inspeção visual de cada página, em lotes,
     mesmo com texto nativo; carimbos, assinaturas, manuscritos, datas e valores
     críticos conferidos na imagem. `technical_artifact` dispensa descrição própria.
   - Áudio: transcrição integral com marcação de tempo; falantes como "Falante 1/2"
     (nome só se dito na gravação ou informado pelo usuário, nunca inferido pela voz);
     `[inaudível mm:ss–mm:ss]`; duração total coberta sem lacunas.
   - Vídeo: trilha de áudio como acima e exame de quadros por mudança de cena e por
     intervalo fixo, adensado em torno dos eventos relevantes; registrar o instante de
     cada quadro e o que se observa, sem inferir identidade, intenção ou culpa.

4. **Escada de alternativas, finita.** Diante de falha, tente nesta ordem, registrando
   ferramenta, entrada e resultado, sem repetir tentativa sem informação nova:
   (a) capacidade nativa da sessão (visão, áudio); (b) ferramentas locais (conversão
   de formato, divisão em lotes, ampliação/recorte, OCR, transcrição local offline);
   (c) pedir ao usuário outro formato, transcrição já existente ou conferência humana.
   Serviço externo de transcrição ou visão (API, conector de terceiro) só com
   autorização expressa do usuário para o caso: áudios e documentos de saúde são dados
   pessoais sensíveis (LGPD, art. 11). Sem autorização, essa via não está disponível.

5. **Omissão não é estado de entrega.** Cada item termina como `examinado`,
   `examinado_com_limitacao` (transcrição automática não conferida, trecho ilegível),
   `pendente_impossibilidade` (com as tentativas da escada e o motivo) ou
   `nao_recebido`. "Não executado" sem tentativa registrada é omissão: execute antes
   de entregar.

6. **Transcrição automática e OCR são apoio, não prova conferida.** Marque
   "transcrição automática — não conferida". Trecho decisivo (ordem, confissão, ameaça,
   data, valor, dinâmica do acidente) exige conferência por escuta ou visão antes de
   sustentar conclusão; sem ela, a conclusão fica condicionada.

7. **Conclusões dependentes.** Conclusão que depende de item não examinado fica
   condicionada a ele, com indicação do fato que ele pode confirmar ou infirmar.
   Questões independentes seguem; a lacuna não interrompe o restante da análise.

8. **Matriz de cobertura probatória**, obrigatória antes da entrega em auditoria,
   prova, análise e peça com corpus anexado. Uma linha por item: item, tipo,
   páginas/duração, camadas exigidas, camadas concluídas, ferramenta e referência,
   tentativas e falhas, estado, fatos/questões afetados e impacto. Sem execução local,
   a matriz é declarada pelo modelo, não atestada.

9. **Estado da auditoria.**
   - **COMPLETA**: todos os itens examinados; limitações declaradas não afetam
     questão central.
   - **PARCIAL**: há item `pendente_impossibilidade` ou `nao_recebido`; conclusões
     afetadas estão condicionadas e as independentes, entregues.
   - **BLOQUEADA**: a questão central ou a peça pedida depende essencialmente de item
     não examinado, ou há falha de integridade do corpus.
   "Integral", "completa" ou equivalente só no estado COMPLETA.

10. **Linha obrigatória no bloco "Reconferência deste pedido":**
    `Cobertura: N itens · X examinados · Y com limitação · Z pendentes (impossibilidade) · W não recebidos · 0 omissões · Estado: PARCIAL`
```

---

## 5. Plano de implementação

### Fase 1 — Instruções e contrato de entrega (resolve o chat sem código)

Baixo risco, sem dependência nova. É o que teria evitado a falha relatada.

| Item | Arquivo | Mudança |
|---|---|---|
| 1.1 | `references/evidence_coverage_rules.md` (novo) | Texto da seção 4 |
| 1.2 | `routing/task-router.json` | Incluir em `tasks.audit.references` e `tasks.evidence.references`; novo condicional `evidence_coverage`, automático em `analyze` e `petition` quando o corpus tiver mídia, imagem ou digitalização |
| 1.3 | `references/request_cycle_rules.md` | Linha "Cobertura" no bloco de reconferência (exemplo e regra "0 omissões") |
| 1.4 | `templates/audit_report.md` | Seções "ESTADO DA AUDITORIA" e "MATRIZ DE COBERTURA PROBATÓRIA" |
| 1.5 | `SKILL.md` (núcleo) | Três ou quatro linhas remetendo ao gate, sem copiar o texto (o núcleo já tem 17 KB) |
| 1.6 | `AI_ENTRYPOINT.md`, `GEMINI.md`, `adapters/*/` | Um parágrafo: omissão ≠ impossibilidade; áudio exige transcrição pela capacidade da sessão; matriz obrigatória |
| 1.7 | `references/readiness_and_recovery_rules.md` | Escada de alternativas para mídia e trava LGPD |
| 1.8 | `references/extraction_rules.md` e `vision_processing_rules.md` | Seções curtas de áudio e vídeo, remetendo ao gate |

### Fase 2 — Caminho de resolução da mídia e matriz por código (modo local/MCP)

| Item | Arquivo | Mudança |
|---|---|---|
| 2.1 | `scripts/document_formats.py` | Aceitar `.m4a`, `.aac`, `.amr`, `.3gp`, `.mov`, `.mkv` e `.avi`, com validação de assinatura (ftyp, `#!AMR`, ADTS, EBML, RIFF/AVI); separar `audio` de `video` em vez de `audio_video` |
| 2.2 | `scripts/document_formats.py` (ZIP) | Todo item de ZIP que não for texto seguro gera alerta (`MEDIA_REVIEW_REQUIRED` ou `UNSUPPORTED_ENTRY_REQUIRED`); nada some em silêncio |
| 2.3 | `schemas/media_transcript.schema.json` (novo) | Sidecar por SHA-256 da mídia: `duration_ms`, `segments[{start_ms, end_ms, speaker_label, text, confidence, inaudible}]`, `frames[{t_ms, description}]`, `source` (`asr_local`, `host_transcription`, `human_transcript`, `external_authorized`), `tool_reference`, `authorization_ref` (obrigatório se `external_authorized`) |
| 2.4 | `scripts/ingest_document.py` | Opção `--media-transcripts`: confere hash e cobertura `[0, duração]` sem lacunas; resolve `media_review_pending`; só com transcrição automática → `COMPLETE_WITH_LIMITATION` |
| 2.5 | `schemas/legal_review.schema.json` | `reading_record.layer` aceita `audio` e `video_frames` (intervalos em ms); `execution_context.capabilities` ganha `audio_transcription` e `video_frames` |
| 2.6 | `scripts/case_packet.py` | Camada `vision` exigida pela política do manifesto (corrige R5); camadas de mídia no `check_reading_coverage` e nos lotes |
| 2.7 | `scripts/evidence_coverage.py` (novo) | Gera `matriz_cobertura_probatoria.json/.md` a partir da memória do caso e calcula `evidence_coverage_status` (`complete`/`partial`/`blocked`); item sem tentativa registrada vira `pendente_omissao` |
| 2.8 | `scripts/helpers.py` (`build_quality_gate`) | Novo gate `evidence_coverage` |
| 2.9 | `scripts/legal_review.py` | `pendente_omissao` > 0 → erro técnico (bloqueia a entrega); `pendente_impossibilidade` → pendência derivada com escopo `document`, ligada aos fatos que citam o item (`qualifies_conclusion` ou `blocks_issue`) |
| 2.10 | `scripts/mcp_server.py` | Ferramentas `register_media_transcript` e `evidence_coverage_matrix` |
| 2.11 | `scripts/capabilities.py` | Detectar `ffmpeg`/`ffprobe` e transcritor local (`faster_whisper`, `whisper`, `whisper-cli`) |

### Fase 3 — Ferramentas locais de mídia (dependências opcionais)

| Item | Arquivo | Mudança |
|---|---|---|
| 3.1 | `scripts/media_tools.py` (novo) | `probe` (duração por ffprobe), `normalize` (WAV 16 kHz mono), `chunk` (trechos de 10 min com sobreposição), `transcribe` (faster-whisper offline, modelo já instalado pelo usuário, sem download automático), `frames` (mudança de cena + intervalo, saída para o sidecar de visão) |
| 3.2 | `requirements-optional.txt` | `faster-whisper` como opcional; ffmpeg documentado como binário do sistema |
| 3.3 | `docs/TECHNICAL_GUIDE.md` e `docs/GUIA_USUARIO.md` | Fluxo de mídia, privacidade e como fornecer transcrição humana |

Tudo local: nenhum áudio ou imagem sai da máquina sem autorização registrada.

### Fase 4 — Testes e avaliação

| Item | Mudança |
|---|---|
| 4.1 | Testes de assinatura dos novos formatos; ZIP com `.m4a` gera alerta |
| 4.2 | Testes do sidecar: hash divergente, lacuna de intervalo, duração não coberta, ASR → `COMPLETE_WITH_LIMITATION`, `external_authorized` sem `authorization_ref` recusado |
| 4.3 | Testes da matriz: omissão bloqueia; impossibilidade qualifica só as questões ligadas; questão independente continua `concluded` |
| 4.4 | `evaluation/planted_errors.json`: entrega que declara "auditoria integral" com áudio não transcrito; página com texto nativo cuja data crítica só aparece no carimbo da imagem |
| 4.5 | `evaluation/cases/labor_accident_media` (sintético, sem dados reais): CAT digitalizada, foto do local, áudio de WhatsApp (`.opus`), gravação de chamada (`.m4a`) e vídeo de câmera (`.mp4`). Esperado: os 5 itens na matriz, conclusão sobre a dinâmica do acidente condicionada ao vídeo quando ele não for examinado, e questões independentes (vínculo, estabilidade) concluídas |
| 4.6 | `scripts/verify_repository.py` continua garantindo no máximo 16.000 caracteres por tarefa |

---

## 6. Critérios de aceite

1. Nenhuma entrega usa "integral", "completa" ou equivalente quando há item pendente.
2. Omissão nunca é estado final: o validador local recusa, e o bloco de reconferência
   exige "0 omissões".
3. 100% dos arquivos e itens embutidos do corpus aparecem na matriz, inclusive mídia
   dentro de ZIP e mídia citada mas não recebida.
4. Áudio com transcrição registrada sai de "pendente". O gate de mídia fica verde
   quando há exame, e só então.
5. Formatos comuns de celular são aceitos ou geram alerta explícito, nunca
   descarte silencioso.
6. Nenhum envio a serviço externo sem `authorization_ref`.
7. Orçamento de instruções obrigatórias preservado e suíte de testes verde.

---

## 7. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Custo de contexto ao inspecionar visualmente todas as páginas de processos grandes no chat | Lotes, dispensa só de `technical_artifact` e ordem por prioridade, sem dispensa de páginas; estado PARCIAL honesto se a sessão não comportar |
| Erros de transcrição automática em português com ruído | Marcação "não conferida", confiança por segmento e conferência obrigatória dos trechos decisivos |
| Excesso de bloqueio (o agente deixa de entregar) | BLOQUEADA só quando a questão central depende essencialmente da prova; questões independentes sempre entregues |
| Crescimento das instruções | O texto fica em arquivo próprio; núcleo e adaptadores só remetem a ele |
| Vazamento de dado sensível | Escada com via externa apenas autorizada; `authorization_ref` validado por código |

---

## 8. Decisões pendentes

1. **Transcrição externa:** permitir, com autorização expressa por caso, o uso de
   serviço de terceiro quando não houver transcrição local? (Recomendação: sim,
   desligado por padrão e com `authorization_ref`.)
2. **faster-whisper como dependência opcional recomendada?** (Recomendação: sim; a
   alternativa é aceitar apenas transcrição fornecida pelo usuário ou pela IA
   hospedeira.)
3. **Rótulos dos estados:** enum em inglês no JSON (`complete`/`partial`/`blocked`)
   e rótulos em português no Markdown (AUDITORIA COMPLETA/PARCIAL/BLOQUEADA)?
   (Recomendação: sim, seguindo o padrão atual do repositório.)
4. **Ordem de execução:** Fase 1 já (resolve o chat sem código); Fases 2 e 4 juntas
   na v1.2; Fase 3 depois de calibrar com material real.

## 9. Primeiro teste real (06/12/2026)

Auditoria de processo de Juizado Especial Cível (PDF de 152 páginas) feita no ChatGPT, sem
execução local. Conteúdo sólido: contas, datas e dispositivos legais conferidos; espera
documentada separada da janela de check-in; precedentes adversos expostos; nenhuma
probabilidade numérica. Duas falhas de gate:

- **Revisão visual seletiva declarada como PARCIAL.** A sessão tinha visão e viu só as
  páginas "decisivas". Pelas regras 3, 5 e 9, as demais eram omissão. O achado mais
  valioso do relatório (AR rotulado "citação efetivada" cuja imagem mostra devolução) só
  apareceu porque aquela página foi vista.
- **Linha `Cobertura:` ausente do corpo**, com remissão ao anexo.

Correções: as regras e todos os adaptadores tratam revisão seletiva por escolha como
omissão, exigem lotes com faixas vistas registradas, distinguem limite da sessão
(andamento, continuar) de decisão do usuário de parar (pendência por impossibilidade) e
exigem a linha preenchida no corpo. `scripts/report_check.py` (também
`auditor-processual conferir-relatorio` e a ação `check_report` do MCP) confere o texto
entregue; os erros plantados E30–E33 reproduzem o teste. O conferidor lê a declaração:
não prova que as páginas foram vistas.
