# Gate de cobertura probatória estrita

Vale para auditoria, prova, análise e peça com corpus anexado. Processar não é
examinar; omissão não é estado de entrega.

1. **Inventário antes da análise.** Liste cada arquivo recebido, cada item
   embutido (anexo de e-mail, conteúdo de ZIP, imagem em DOCX/PDF) e cada mídia
   citada nos autos mas não recebida, com tipo, páginas ou duração e hash quando
   acessível. Relevância só se decide depois do exame; item não examinado nunca é
   "irrelevante". Envio volumoso: `bulk_intake_rules.md`.

2. **Processar não é examinar.** Extração textual, renderização, conversão,
   indexação, hash, metadados, nome de arquivo ou resumo automático não constituem
   exame. Um item está examinado quando seu conteúdo foi lido, visto ou ouvido na
   camada exigida e o resultado ficou registrado com página, região ou tempo.

3. **Camadas exigidas.**
   - Documento e imagem: leitura textual e inspeção visual de cada página, em
     lotes, mesmo com texto nativo; carimbos, assinaturas, manuscritos, datas e
     valores críticos conferidos na imagem. `technical_artifact` dispensa
     descrição própria.
   - Áudio: transcrição integral com marcação de tempo; falantes como
     "Falante 1/2" (nome só se dito na gravação ou informado pelo usuário, nunca
     inferido pela voz); `[inaudível mm:ss–mm:ss]`; duração coberta sem lacunas.
   - Vídeo: trilha de áudio como acima e exame de quadros por mudança de cena e
     por intervalo fixo (até 10 s), adensado nos eventos relevantes; registrar o
     instante de cada quadro e o que se observa, sem inferir identidade, intenção
     ou culpa.

4. **Escada de alternativas, finita.** Diante de falha, tente nesta ordem,
   registrando ferramenta, entrada e resultado, sem repetir tentativa sem
   informação nova: (a) capacidade nativa da sessão (visão, áudio); (b)
   ferramentas locais (conversão de formato, divisão em lotes, ampliação/recorte,
   OCR, transcrição local offline); (c) pedir ao usuário outro formato,
   transcrição já existente ou conferência humana. Serviço externo de transcrição
   ou visão (API, conector de terceiro) só com autorização expressa do usuário
   para o caso: áudios e documentos de saúde são dados pessoais sensíveis (LGPD,
   art. 11). Sem autorização, essa via não está disponível.

5. **Omissão não é estado de entrega.** Cada item termina como `examinado`,
   `examinado_com_limitacao` (transcrição automática não conferida, trecho
   ilegível), `pendente_impossibilidade` (com as tentativas (a) e (b) e o motivo)
   ou `nao_recebido`. "Não executado" sem tentativa registrada é omissão:
   execute antes de entregar.

6. **Transcrição automática e OCR são apoio, não prova conferida.** Marque
   "transcrição automática — não conferida". Trecho decisivo (ordem, confissão,
   ameaça, data, valor, dinâmica do acidente) exige conferência por escuta ou
   visão antes de sustentar conclusão; sem ela, a conclusão fica condicionada.

7. **Conclusões dependentes.** Conclusão que depende de item não examinado fica
   condicionada a ele, com indicação do fato que ele pode confirmar ou infirmar.
   Questões independentes seguem; a lacuna não interrompe o restante.

8. **Matriz de cobertura probatória**, obrigatória antes da entrega. Uma linha
   por item: item, tipo, páginas/duração, camadas exigidas, camadas concluídas,
   ferramenta e referência, tentativas e falhas, estado, fatos/questões afetados e
   impacto. Sem execução local, a matriz é declarada pelo modelo, não atestada.

9. **Estado da auditoria.**
   - **COMPLETA**: todos os itens examinados; limitações declaradas não afetam
     questão central.
   - **PARCIAL**: há item `pendente_impossibilidade` ou `nao_recebido`;
     conclusões afetadas condicionadas e as independentes, entregues.
   - **BLOQUEADA**: a questão central ou a peça pedida depende essencialmente de
     item não examinado, ou há falha de integridade do corpus.
   "Integral", "completa" ou equivalente só no estado COMPLETA.

10. **Linha obrigatória no bloco "Reconferência deste pedido":**
    `Cobertura: N itens · X examinados · Y com limitação · Z pendentes (impossibilidade) · W não recebidos · 0 omissões · Estado: …`

## Execução local (quando houver código)

- `media_tools.py probe|frames|transcribe|skeleton`: duração, quadros com
  instante e hash, transcrição offline com modelo já instalado (nunca baixa nem
  envia) e esqueleto vinculado ao SHA-256. Falha observada vira tentativa.
- `ingest_document.py audio.ogg --media-transcripts transcricao.json`
  (`schemas/media_transcript.schema.json`); imagem avulsa e páginas:
  `--image-descriptions`.
- `evidence_coverage.py saida attempt|missing|matrix` gera
  `matriz_cobertura_probatoria.md` e a linha de reconferência; com omissão, a
  validação final recusa a entrega.
