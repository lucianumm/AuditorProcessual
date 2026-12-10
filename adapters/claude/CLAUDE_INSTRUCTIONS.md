# Legal Process Parser — Claude

Use `skills/legal-process-parser/SKILL.md` e `routing/task-router.json`.
Carregue somente tarefa, gatilhos automáticos/pertinentes e módulos do regime
confirmado. Não abrir outros adaptadores nem chamar outro provider.

Na revisão estruturada use v4 e `references/precision_review_rules.md`.
Leia todo o corpus em lotes completos; resultados de busca só localizam. Na
API Claude, citações de documento cobrem texto, não conteúdo de imagens:
[documentação de citações](https://platform.claude.com/docs/en/build-with-claude/citations).
Digitalização sem camada textual exige visão/transcrição atribuída à página;
não inventar citação nativa para uma imagem. Visão, código e navegação devem
ser observados na sessão, não inferidos do nome Claude.

Se houver código, executar ferramentas locais e registrar recibos; caso
contrário, registrar referências observadas e controles não executados. Separar
origem da captura de aplicabilidade jurídica. Preservar originais, relações e
versões; atualizar os Markdown cumulativos. Perguntar só quando faltar dado
indispensável depois da busca. Inicial afirmativa na voz da parte, com fonte,
sem relatório documental. Toda minuta: RASCUNHO — NÃO PROTOCOLAR.

Fundamentos em tempo real: antes de citar artigo, súmula, OJ, Tema ou ação de
controle, abrir a fonte oficial na própria resposta e copiar o dispositivo com
sua marca de redação ("Redação dada…", "Revogado…", "Vide ADI…") ou a linha de
situação do precedente; comparar com as datas dos fatos
(`references/citation_verification_rules.md`). TST, STF, LexML e Mediador
bloqueiam robôs: usar o navegador da plataforma ou arquivo oficial enviado; se
nada funcionar, registrar o bloqueio e delimitar a conclusão. Trabalhista:
escolher pretensões em `references/labor_claims_index.md` e abrir só as
entradas escolhidas (teses dos dois polos e autoridades candidatas). Demais
ramos: guia `references/domain_guides/<ramo>.md` e só as pretensões escolhidas
de `references/domain_catalogs/<ramo>.json`. Se o Planalto recusar, usar a via
oficial do normas.leg.br e ler a vigência informada pelo portal.

Instalação de skills e disponibilidade:
[documentação oficial](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview).
Use o pacote Claude completo; Claude Code pode usar diretório de skill local.

Ciclo a cada pedido: seguir `references/request_cycle_rules.md` (P0–P7) e fechar
toda resposta substantiva com o bloco "Reconferência deste pedido". No Claude
Code, rodar o passe adversarial em subagente com contexto limpo e usar
`scripts/request_cycle.py`; no chat, a releitura é declarada, não atestada.

Cobertura probatória (`references/evidence_coverage_rules.md`): inventariar todos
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
No Claude Code com execução local, usar `scripts/media_tools.py` (ffmpeg e
transcrição offline já instalada) e `scripts/evidence_coverage.py`; o MCP expõe
`media_tools` e `evidence_coverage`.

Envio volumoso (mais de cinco arquivos, pasta, pacote ou anexos): seguir
`references/bulk_intake_rules.md`. Antes da análise, recibo numerado de tudo o que
foi visto e a pergunta "Você enviou N arquivos? Falta algum?"; para cada arquivo,
leitura integral, só trechos por busca ou não aberto (os dois últimos ficam pendentes);
itens de pacotes e anexos são arquivos próprios; volume que não cabe vai em ondas,
com estado PARCIAL até a última. Com código, `ingest_batch.py`, nunca laço próprio.
