# Índice do catálogo de peças

135 peças candidatas. Escolha pelo ramo e pela fase; abra só a entrada escolhida em `procedural_catalog.json` (checks, alternativas e fundamentos). Com código: `procedural_catalog.py --domain RAMO --phase FASE` ou MCP `list_procedural_pieces`. Candidato não confirma cabimento.

Formato: id: fases; ramos (* = todos, salvo exclusões; N ramos = lista na entrada).

## Iniciais e requerimentos

- acao_alimentos: preprocessual; familia
- acao_anulatoria_debito_fiscal: preprocessual, administrativo; 5 ramos
- acao_anulatoria_sentenca_arbitral: preprocessual, sentenca; 3 ramos
- acao_civil_publica: preprocessual; 15 ramos
- acao_cobranca_aluguel: preprocessual; civil, imobiliario
- acao_controle_concentrado: preprocessual; constitucional
- acao_cumprimento_trabalhista: preprocessual; trabalhista
- acao_despejo: preprocessual; 3 ramos
- acao_destituicao_poder_familiar: preprocessual, conhecimento; crianca_adolescente_educacional, familia
- acao_dissolucao_parcial: preprocessual; empresarial, civil
- acao_divorcio: preprocessual; familia
- acao_exigir_contas: preprocessual; 11 ramos
- acao_guarda_convivencia: preprocessual, conhecimento; familia, crianca_adolescente_educacional
- acao_monitoria: preprocessual; 11 ramos
- acao_ordinaria_militar: preprocessual; militar, administrativo
- acao_popular: preprocessual; 5 ramos
- acao_possessoria: preprocessual; 3 ramos
- acao_renovatoria_locacao: preprocessual; 3 ramos
- acao_rescisoria: transito_julgado; 24 ramos
- acao_rescisoria_trabalhista: transito_julgado; trabalhista
- acao_revisional_aluguel: preprocessual; 3 ramos
- acao_revisional_exoneracao_alimentos: preprocessual; familia
- acao_revocatoria_falimentar: conhecimento, execucao; insolvencia, empresarial
- aije: preprocessual, conhecimento; eleitoral
- aime: preprocessual, conhecimento; eleitoral
- busca_apreensao_alienacao_fiduciaria: preprocessual; 3 ramos
- consignacao_pagamento: preprocessual; 10 ramos
- consignacao_pagamento_trabalhista: preprocessual; trabalhista
- dissidio_coletivo: preprocessual; trabalhista
- embargos_terceiro: execucao, conhecimento; 13 ramos
- embargos_terceiro_trabalhista: execucao; trabalhista
- execucao_titulo_extrajudicial: preprocessual; 14 ramos
- habeas_corpus: *; 9 ramos
- habeas_data: preprocessual; 3 ramos
- homologacao_acordo_extrajudicial_trabalhista: preprocessual; trabalhista
- homologacao_decisao_estrangeira: preprocessual, execucao; 6 ramos
- homologacao_recuperacao_extrajudicial: preprocessual; insolvencia, empresarial
- impugnacao_registro_candidatura: preprocessual; eleitoral
- inicial_juizado: preprocessual; 15 ramos
- inicial_procedimento_comum: preprocessual; 24 ramos
- inquerito_falta_grave: preprocessual; trabalhista
- inventario_arrolamento: preprocessual; familia, notarial_registral
- investigacao_paternidade: preprocessual; familia
- mandado_injuncao: preprocessual; 3 ramos
- mandado_seguranca: preprocessual, conhecimento; 24 ramos
- pedido_adocao: preprocessual; crianca_adolescente_educacional, familia
- pedido_falencia: preprocessual; empresarial, insolvencia
- pedido_recuperacao_judicial: preprocessual; empresarial, insolvencia
- producao_antecipada_provas: preprocessual, conhecimento; 17 ramos
- queixa_crime: preprocessual; penal
- reclamacao_constitucional: sentenca, acordao, decisao_monocratica; 21 ramos
- reclamacao_constitucional_trabalhista: sentenca, acordao, acordao_tst; trabalhista
- reclamacao_trabalhista: preprocessual; trabalhista
- repactuacao_superendividamento: preprocessual; consumidor, bancario
- repeticao_indebito_tributario: preprocessual; 4 ramos
- representacao_eleitoral: preprocessual, conhecimento; eleitoral
- requerimento_instauracao_arbitragem: preprocessual; 8 ramos
- revisao_criminal: transito_julgado; penal, militar
- sustacao_protesto: preprocessual, conhecimento; 13 ramos
- usucapiao: preprocessual; 4 ramos

## Defesas

- contestacao: conhecimento; * (exceto penal, militar)
- contestacao_improbidade: conhecimento; administrativo
- defesa_ato_infracional: conhecimento, execucao; crianca_adolescente_educacional
- defesa_tribunal_maritimo: administrativo, conhecimento; aduaneiro_maritimo
- embargos_monitorios: conhecimento; 11 ramos
- resposta_acusacao: conhecimento; 3 ramos

## Réplica

- replica: conhecimento; 25 ramos

## Manifestações e incidentes

- acordo_nao_persecucao_civil: preprocessual, conhecimento, execucao; administrativo
- acordo_nao_persecucao_penal: preprocessual, conhecimento; penal
- alegacoes_finais_memoriais: instrucao; penal, militar
- ata_notarial: preprocessual, administrativo; 7 ramos
- carta_arbitral: conhecimento, instrucao, execucao; 5 ramos
- contrarrazoes_trabalhistas: sentenca, acordao, juizo_admissibilidade; trabalhista
- defesa_auto_infracao_aduaneiro: administrativo; aduaneiro_maritimo, tributario
- defesa_auto_infracao_ambiental: administrativo; ambiental, agrario
- defesa_conselho_justificacao_disciplina: administrativo; militar, administrativo
- defesa_processo_disciplinar: administrativo; administrativo
- embargos_execucao_civil: execucao; 14 ramos
- embargos_execucao_fiscal: execucao; 8 ramos
- embargos_execucao_trabalhista: execucao; trabalhista
- escritura_inventario_partilha_extrajudicial: preprocessual, administrativo; 3 ramos
- escritura_publica_extrajudicial: preprocessual, administrativo; 3 ramos
- excecao_pre_executividade: execucao; 18 ramos
- habilitacao_impugnacao_credito: execucao, conhecimento; 5 ramos
- impugnacao_calculos_trabalhista: liquidacao, execucao; trabalhista
- impugnacao_cumprimento: execucao; 22 ramos
- impugnacao_edital_licitacao: administrativo; administrativo, regulatorio_concorrencial
- impugnacao_lancamento_administrativa: administrativo; 3 ramos
- incidente_desconsideracao: *; 16 ramos
- incidente_desconsideracao_trabalhista: conhecimento, execucao; trabalhista
- incidente_irdr_iac: acordao; 11 ramos
- manifestacao_especifica: *; *
- medida_protetiva_urgencia: preprocessual, conhecimento; familia, penal
- notificacao_ato_concentracao_cade: administrativo, preprocessual; regulatorio_concorrencial, empresarial
- objecao_plano_recuperacao: conhecimento; empresarial, insolvencia
- oposicao_nulidade_administrativa_inpi: administrativo; propriedade_intelectual_digital, empresarial
- parecer_juridico: *; *
- pedido_liberdade: preprocessual, conhecimento; penal, militar
- pedido_retificacao_registro: administrativo, preprocessual; 4 ramos
- razoes_finais_trabalhistas: instrucao; trabalhista
- representacao_cade: administrativo, preprocessual; regulatorio_concorrencial, empresarial
- requerimento_administrativo: preprocessual, administrativo; 22 ramos
- suscitacao_duvida_registral: administrativo; 3 ramos
- transacao_suspensao_juizado_criminal: preprocessual, conhecimento; penal
- transacao_tributaria: administrativo, execucao; 3 ramos
- tutela_urgencia_antecedente: preprocessual, conhecimento; 22 ramos
- tutela_urgencia_reintegracao_trabalhista: preprocessual, conhecimento; trabalhista

## Recursos

- agravo_execucao_penal: execucao; penal, militar
- agravo_instrumento: interlocutoria, execucao; 24 ramos
- agravo_instrumento_revista: juizo_admissibilidade; trabalhista
- agravo_interno_civel: decisao_monocratica, juizo_admissibilidade, acordao; 25 ramos
- agravo_interno_trabalhista: juizo_admissibilidade, decisao_monocratica; trabalhista
- agravo_peticao: execucao; trabalhista
- apelacao_civel: sentenca; 24 ramos
- apelacao_criminal: sentenca; penal, militar
- embargos_declaracao: interlocutoria, sentenca, acordao; *
- embargos_infringentes_criminais: acordao; penal
- embargos_tst: acordao_tst; trabalhista
- rced: sentenca, acordao, conhecimento; eleitoral
- recurso_adesivo_trabalhista: sentenca, acordao; trabalhista
- recurso_administrativo: administrativo; 15 ramos
- recurso_administrativo_previdenciario: administrativo; previdenciario
- recurso_eleitoral: sentenca, acordao; eleitoral
- recurso_especial: acordao; 25 ramos
- recurso_extraordinario: acordao; *
- recurso_inominado: sentenca; 15 ramos
- recurso_ordinario_trabalhista: sentenca, acordao_originario; trabalhista
- recurso_refugio: administrativo; migratorio
- recurso_revista_trabalhista: acordao; trabalhista
- recurso_voluntario_carf: administrativo; tributario, aduaneiro_maritimo
- rese: interlocutoria, sentenca; penal, militar

## Cumprimento e execução

- cumprimento_sentenca: execucao; 22 ramos
- execucao_alimentos: execucao; familia

## Perícia

- impugnacao_laudo: instrucao; *
- quesitos_periciais_trabalhistas: instrucao; trabalhista
