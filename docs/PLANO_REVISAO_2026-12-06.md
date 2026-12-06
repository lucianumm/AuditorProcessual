# Revisão técnica de 06/12/2026 — situação da implementação

> A revisão externa (base `e488351`) propôs as entregas AP-01 a AP-13. Este documento
> registra o que foi conferido, o que foi implementado e o que ficou fora, com motivo.
> Os cinco achados P0 foram reproduzidos antes da correção. Dois deles (AP-02 e a parte
> de lote do AP-03) tinham sido introduzidos pela ingestão em lote da v1.2.

## Conferência dos achados

Todos os números do relatório conferiram no commit examinado: contraprova limitada a 40
páginas (`request_cycle.py`), ZIP com nomes repetidos ingerindo só a última versão, pasta
`.ssh` aceita pelo MCP, cofre devolvido pelo MCP e gravado com 0644, formatos de CPF/CNPJ
sem máscara, `.mcp.json` do pacote Antigravity apontando para caminho inexistente, link
da release v1.0.0 com 404, 129.279 caracteres na petição (86.193 do catálogo de peças),
fila do catálogo 632/11/17 e 1.679/0/138, `helpers.py` com 2.527 linhas e
`mcp_server.py` com 1.390.

## Situação por entrega

| Entrega | Situação | O que mudou | Regressão |
|---|---|---|---|
| AP-01 Contraprova | Feita | Contagens a partir de avaliações válidas: encontradas, avaliadas, dispensadas com motivo (`waived` + `reason`), pendentes; as 40 primeiras continuam obrigatórias; o restante e as listagens truncadas (20 por termo) vão para "Não executado" com IDs e condicionam as fichas de pedido | `test_review_p0.AP01*` (0, 1, 40, 41, 45; repetidas, inválidas, dispensadas, contrária sem tratamento, truncada) |
| AP-02 Identidade de ZIP | Feita | Nomes repetidos ou que colidem por caixa, Unicode ou `./` vão para destino exclusivo e levam a posição no rótulo; leitura por entrada, não por nome; profundidade também para e-mail; orçamento único do lote; retomada sem reingestão | `AP02*` e `test_batch_tool_paths` (nomes repetidos, caixa, `./`, vazio, aninhado, retomada, orçamento, anexos repetidos, profundidade) |
| AP-03 Raízes do MCP | Feita | `path_policy.py`: raízes por sessão (`AUDITOR_PROCESSUAL_ROOTS`; padrão: pasta de trabalho e temporária), componentes sensíveis comparados após resolver links, pasta ancestral da pasta pessoal recusada; aplicada a todo caminho do MCP e a cada descendente do lote (pastas sensíveis nem são percorridas) | `AP03*` (arquivo, pasta, ancestral, link para fora, outro caso, lote) |
| AP-04 Privacidade | Feita | Cofre no armazenamento privado (`AUDITOR_PROCESSUAL_VAULT_DIR`), criado com 0600 e referido por `vault_ref`; MCP lê o original por caminho e devolve só texto mascarado, contagens e conferência residual; reidratação só grava arquivo local; CPF/CNPJ com rótulo, formatação ou dígito verificador; `privacy_redactor.py export` por lista positiva recusa resíduo e cofre; pacote nunca leva cofre e traz `LEIA-ME_BACKUP.txt` | `AP04*` |
| AP-05 Pacotes e links | Feita | `.mcp.json` e documentos de entrada reescritos para o layout de cada pacote; servidor encontra a raiz pelo roteador; `verify_packages.py` executa o manifesto literalmente e confere referências internas; README sem link para release inexistente; `check_public_links.py` e workflow `public-links` (publicação de release e semanal) | `AP05*` e o próprio verificador no CI |
| AP-06 Contexto | Feita | Índice leve do catálogo de peças (`procedural_catalog_index.md`, gerado e conferido); entrada completa só pelo gatilho `procedural_catalog_entry` ou `procedural_catalog.py`; orçamento `resolved_max_chars` aplicado depois do resolvedor em `verify_repository.py`. Petição: 129.279 → 51.617 caracteres (−60,1%) | `test_review_p1.AP06*` |
| AP-07 Regressões | Feita | Piso de cobertura de ramos por módulo sensível (`scripts/coverage_floor.py`) no CI, medido no ambiente do próprio CI; caminhos que dependem de LibreOffice, bsdtar/7z e Pillow testados com ferramentas simuladas ou instaladas na pipeline; testes P0/P1; cenário de lote → recusa → pendência → entrega parcial → documento novo → validação desatualizada | `AP07*` |
| AP-08 Piloto profissional | Não executado | Depende de 20 a 30 casos reais autorizados e tratados e de dois revisores jurídicos; o protocolo (`evaluation/PROTOCOL.md`) segue válido | — |
| AP-09 Fila do catálogo | Feita | `catalog_status.py --queue`: vencidas, nunca conferidas e a vencer em 14 dias, por rota (captura automática, navegador, revisão jurídica), com prioridade uso × risco × urgência, responsável e prazo (`catalog_queue_owners.json`) e próxima tentativa após falha (`--record-attempt`); workflow semanal; MCP `catalog_freshness` com `queue` | `AP09*` |
| AP-10 Operação e limites | Feita | `auditor.py` (comando `auditor-processual`: diagnóstico, receber, progresso, pendências, reconferência, exportar, demo); orçamento compartilhado do lote (bytes, membros, profundidade, tempo, espaço livre); interrupção registra o restante para retomada; limite de bytes também no modo por linha do MCP | `AP10*`, `verify_wheel.py` |
| AP-11 Namespace | Não executado | Migrar `scripts/` para `legal_process_parser` quebra a importação de quem instalou o wheel; fica para versão maior, com nota de migração (decisão já registrada no ROADMAP) | — |
| AP-12 Contratos | Parcial | Escopo dos JSON por execução declarado no manifesto (`corpus_reports`); envelope completo (`scope`, `case_id`, `run_id`, `corpus_revision`) e extração de módulos do `helpers.py` seguem incrementais | — |
| AP-13 Release | Parcial | Permissões mínimas no workflow de testes, versões fixas de validação (`requirements-ci.txt`), `artifact_manifest.json` com versão, commit e SHA-256 dos pacotes, workflow de links, índice dos planos (`docs/PLANOS.md`). Fixar as Actions por SHA exige consultar os repositórios das Actions, fora do acesso desta sessão | — |

## O que continua dependendo de fora do código

- A conferência por instrução no chat sem código (recibo numerado, matriz declarada) não
  é atestada por nenhum controle local.
- O piloto profissional (AP-08) é o único caminho para medir precisão em autos reais.
- Publicar uma release (pacotes, tag, notas) é decisão do mantenedor; o workflow de links
  roda quando ela for publicada.
