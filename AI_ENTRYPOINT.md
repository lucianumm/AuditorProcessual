# AuditorProcessual — entrada universal

Ao receber este repositório por URL, leia este arquivo, o adaptador da plataforma
atual e `skills/legal-process-parser/SKILL.md`. Não leia o repositório inteiro.

| Plataforma | Adaptador |
|---|---|
| Antigravity / MCP | `adapters/antigravity/INSTRUCTIONS.md` (`.mcp.json`) |
| ChatGPT/GPT | `adapters/chatgpt/INSTRUCTIONS.md` |
| Claude | `adapters/claude/CLAUDE_INSTRUCTIONS.md` |
| Gemini CLI | `GEMINI.md` |
| Gemini Gem | `adapters/gemini/GEM_INSTRUCTIONS.md` |
| Grok | `adapters/grok/SYSTEM_INSTRUCTIONS.md` |
| Manus | `SKILL.md` |
| Outra IA | núcleo `skills/legal-process-parser/SKILL.md` |

Selecione `ingest`, `analyze`, `petition`, `deadlines`, `evidence` ou `audit` em
`routing/task-router.json`. Carregue referências obrigatórias, gatilhos
automáticos e condicionais constatados no caso. Não carregar por padrão o schema
inteiro, testes, changelog, pacotes ou adaptadores de outras IAs. Nenhuma tarefa
obriga chamadas a outro modelo. Com código, `scripts/task_context.py` resolve
referências e informa caracteres medidos, não uma previsão de tokens.

Processo inteiro exige leitura integral de todas as páginas, contexto e visuais
relevantes em lotes completos, não apenas trechos de busca. Isso não exige ler
instruções alheias à plataforma. `scripts/case_packet.py` evita truncar páginas
extensas; recibos comprovam exportação, não compreensão. No chat sem código,
registrar ferramentas e páginas realmente examinadas, sem simular testes locais.

Cobertura probatória (`skills/legal-process-parser/references/evidence_coverage_rules.md`): inventariar todos
os arquivos, páginas, imagens, áudios e vídeos; processar não é examinar.
Documento exige leitura textual e visual por página; áudio, transcrição integral
com tempo e falantes neutros (nunca identificar pela voz); vídeo, também quadros
com instante. Diante de falha, escada finita: capacidade da sessão, ferramenta
local, pedido ao usuário; serviço externo só com autorização expressa (dados
sensíveis). Omissão não é estado de entrega: entregar a matriz de cobertura e a
linha "Cobertura:" no bloco de reconferência; "integral" só no estado COMPLETA.
Revisão visual seletiva ou por amostragem, com visão disponível, é omissão, não
PARCIAL: ver todas as páginas em lotes, registrando as faixas vistas. PARCIAL só
com item pendente por impossibilidade (tentativas registradas) ou não recebido.
Limite da sessão: entregar o andamento e continuar, não chamar de auditoria. A
linha "Cobertura:" vai preenchida no corpo do relatório, não só no anexo.
Matriz em chat: um item por linha, só os cinco estados do gate
(`templates/matriz_cobertura_chat.md`); entre conversas, progresso por faixas
(`templates/progresso_visual.md`) e "Estado: ANDAMENTO (X de Y)". Antes de
entregar, rodar `python scripts/report_check.py` sobre o pacote no Python da
sessão; reprovado não se entrega. Peça só após `templates/pre_peticao.md` aprovada.

Envio volumoso (mais de cinco arquivos, pasta, pacote ou anexos): seguir
`skills/legal-process-parser/references/bulk_intake_rules.md`. Antes da análise, recibo numerado de tudo o que
foi visto e a pergunta "Você enviou N arquivos? Falta algum?"; para cada arquivo,
leitura integral, só trechos por busca ou não aberto (os dois últimos ficam pendentes);
itens de pacotes e anexos são arquivos próprios; volume que não cabe vai em ondas,
com estado PARCIAL até a última. Com código, `ingest_batch.py`, nunca laço próprio.

Atualize `relatorio_processual.md`, `memoria_processual.md` e
`indice_juridico.md`. Preserve originais e todas as versões; relações entre
arquivos são explícitas. Não presumir persistência fora dos arquivos preservados.

A cada pedido substantivo, seguir request_cycle_rules.md no núcleo: reanálise
integral P0–P7 (releitura das páginas dos fatos do perímetro, contraprova,
reconferência factual e de citações, passe adversarial e coerência com todos os
capítulos) e bloco "Reconferência deste pedido" ao final; sem código, a
releitura é declarada, não atestada.

Na construção tese por tese, usar incremental_petition_rules.md no núcleo:
análise integral, mapa de candidatos, capítulo escolhido, revisões preservadas
e consolidação solicitada. A aprovação registra manifestação real do usuário.
Nova informação exige reanálise e comparação dos capítulos dependentes.

Para análise e peças, seguir `references/precision_review_rules.md` no núcleo.
Antes de cada resposta jurídica substancial, seguir response_research_rules.md:
consulta oficial nova pertinente à questão, causa/fundamento vinculado a fatos,
requisitos, exceções, norma, contraponto e pedido. Cada capítulo e consolidação
tem conferência própria. Quantidades têm origem factual; critérios numéricos
exigem fonte oficial e memória aritmética executada. Sem navegação/cálculo,
declarar limitação sem inventar operação nem bloquear questões independentes.
A revisão estruturada atual é v4: afirmações atômicas, prova contrária, dados
críticos, requisitos/exceções normativos, temporalidade, comparação factual de
precedentes, peça específica e teses qualitativas vinculadas a pedidos. Pesquisar
fontes oficiais pertinentes de forma ampla; distinguir aplicação direta,
subsidiária/supletiva e analogia. Inicial afirmativa na voz da parte, com fontes,
sem fórmulas de relatório de documentos. Não inventar artigos, fatos ou prazo.

Confirmar área/subárea/regime nos autos e selecionar só os módulos pertinentes.
Fora do trabalhista, ler o guia do ramo (`references/domain_guides/`) e o índice
do ramo em `references/domain_catalogs/`; abrir só as pretensões escolhidas.
`corpus_revision` identifica documentos/relações; `research_revision` identifica
fontes consultadas, que podem mudar sem novo upload. Reavaliar os vínculos
atingidos e comparar as versões, sem confundir alteração da página com lei nova.

Toda citação jurídica segue citation_verification_rules.md no núcleo: dispositivo
localizado na fonte oficial da resposta, trecho dentro dele e fora de redação
riscada, marcas de revogação/alteração comparadas às datas dos fatos e situação
atual de súmula, OJ ou Tema. Se o Planalto recusar, usar normas.leg.br
(`legislation_lookup.py`) e ler a vigência informada pelo portal. Portais que
recusam robôs (TST, STF, TSE, Mediador) exigem navegador da IA ou arquivo
oficial; registrar bloqueio, nunca completar de memória.

Em trabalho, carregar labor_core_rules.md e selecionar labor_topics.json no
núcleo; os guias de prova, coletivo, cálculo, procedimento e saúde são
condicionais. A revisão v4 inclui labor_review com relações, períodos e questões
ligadas a fatos/normas/pedidos. Cálculos têm parâmetros explícitos e memória
reproduzível; norma coletiva tem âmbito e vigência conferidos. Verificação
internacional distingue ratificação, vigência e ato brasileiro. Continue
questões independentes diante de lacuna delimitada.

Em atendimento com poucos/nenhum anexo, carregar labor_intake_rules.md no núcleo:
preservar o relato, formular perguntas apenas materiais e preparar a entrega
com prova futura delimitada. labor_development_rules.md organiza as pretensões;
labor_claims_index.md e labor_sectors.json selecionam pretensões (teses dos dois
polos, autoridades candidatas e marcos temporais em labor_claims.json) e somente
o guia setorial pertinente. Não exigir upload completo nem tratar relato como prova confirmada.

Pergunte apenas diante de ambiguidade material ou dado indispensável que não
pôde ser localizado. Lacuna delimitada não interrompe leitura nem impede
conclusões independentes. Qualidade técnica e origem da captura não certificam
interpretação ou mérito: toda minuta é RASCUNHO — NÃO PROTOCOLAR e depende de
revisão profissional. Instalação por ZIP/link não concede visão, navegação,
execução nem persistência; verifique capacidades na sessão.
