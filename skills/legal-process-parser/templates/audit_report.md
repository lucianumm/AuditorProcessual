# ANÁLISE JURÍDICA ESTRUTURADA

**Processo:** {{process_id}}
**Área:** {{area}}
**Fase:** {{phase}}
**Páginas representadas no corpus:** {{pages_processed}}/{{pages_total}}
**Estado da auditoria:** {{evidence_coverage_status}} <!-- COMPLETA, PARCIAL ou BLOQUEADA; "integral" só em COMPLETA -->

# MATRIZ DE COBERTURA PROBATÓRIA

{{evidence_coverage_matrix}}
<!-- Uma linha por arquivo, item embutido e prova citada não recebida: tipo, páginas/duração,
camadas exigidas (texto, visual, transcrição, quadros), camadas concluídas, ferramenta,
tentativas e falhas, estado, questões afetadas e impacto. Omissão não é estado de entrega. -->

# FATOS E REGISTROS POR PÁGINA

{{facts_allegations_evidence_decisions_with_sources}}

# QUESTÕES, TESE E PONTOS A CONFERIR

{{legal_questions_subsumption_counterarguments_and_human_review}}

# COBERTURA DA FONTE

{{coverage_block}}

{{reconference_coverage_line}}
<!-- Obrigatória aqui, preenchida (não basta remeter ao anexo): Cobertura: N itens · X examinados · Y com limitação · Z pendentes (impossibilidade) · W não recebidos · 0 omissões · Estado: …
Revisão visual seletiva por escolha é omissão, não PARCIAL. Conferir com scripts/report_check.py. -->
