# Planos do projeto — estado atual

Resumo para ler primeiro. Cada plano guarda o diagnóstico da época; a situação de cada
item está na seção "Situação da implementação" do próprio plano.

| Data | Plano | Tema | Situação |
|---|---|---|---|
| 26–27/11/2026 | [PLANO_MELHORIA.md](PLANO_MELHORIA.md) | Reanálise integral a cada pedido (CRIP), precisão da peça, pesquisa, avaliação | Entregue na v1.1.0; adiamentos registrados no [ROADMAP](../ROADMAP.md) |
| 30/11/2026 | [PLANO_COBERTURA_PROBATORIA.md](PLANO_COBERTURA_PROBATORIA.md) | Áudio, vídeo e inspeção visual: processar não é examinar; omissão não é estado de entrega | Implementado na v1.2.0; seção 9 registra o primeiro teste real e a correção da revisão seletiva |
| 04/12/2026 | [PLANO_MUITOS_DOCUMENTOS.md](PLANO_MUITOS_DOCUMENTOS.md) | Envio volumoso: nada some, relatórios do caso inteiro, escala linear, lote | Implementado na v1.2.0 |
| 06/12/2026 | [PLANO_REVISAO_2026-12-06.md](PLANO_REVISAO_2026-12-06.md) | Revisão técnica externa AP-01 a AP-13: contraprova, identidade de ZIP, raízes do MCP, cofre, pacotes, contexto, fila do catálogo, operação | P0 e P1 técnicos implementados; AP-08 e AP-11 pendentes; AP-12 e AP-13 parciais |
| 10/12/2026 | [PLANO_TESTES_REAIS.md](PLANO_TESTES_REAIS.md) | Testes reais T2 e T3: conferidor do pacote, matriz fechada, andamento, WhatsApp, transcrição em lote, ponto, pré-petição, prescrição trabalhista | Implementado na v1.2.0, exceto o item 12 (mascaramento), excluído por decisão do usuário |
| 22/12/2026 | [PLANO_AUDITORIA_GERAL_2026-12-22.md](PLANO_AUDITORIA_GERAL_2026-12-22.md) | Auditoria geral AG-01 a AG-30: leitura na matriz, prazos, prescrição, EC 141, execução penal, monetário, MCP, concorrência, release | Lotes 1 a 6 implementados (v1.2.0); lotes 7 e 8 em aberto (seção 10) |

## Entregue e em aberto

- **Entregue (v1.1.0):** CRIP P0–P7, coerência entre capítulos, prosa conferida, consolidação estruturada, validade do catálogo, MCP.
- **Entregue (v1.2.0):** auditoria geral de 22/12/2026 (AG-01 a AG-14, AG-17, AG-20, AG-29, AG-30), gate de cobertura probatória, mídia, envio volumoso, correções da revisão de 06/12/2026, comando `auditor-processual`, melhorias dos testes reais ([TESTES_REAIS.md](TESTES_REAIS.md)).
- **Entregue (v1.2.1):** ingestão mais rápida com a mesma saída, cache sem retrabalho e menos idas e voltas na análise.
- **Em aberto:** piloto com casos reais e revisores (AP-08); namespace do pacote Python (AP-11); envelope completo dos JSON e divisão do `helpers.py` (AP-12); lotes 7 e 8 da auditoria geral (AG-15, AG-16, AG-18, AG-19, AG-21 a AG-28); comparação com PJe-Calc real.
