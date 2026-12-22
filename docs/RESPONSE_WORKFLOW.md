# Pesquisa oficial por resposta — v1.2.0

Desde a **v1.1.0**, cada resposta substantiva também passa pelo ciclo de reanálise por pedido (`request_cycle.py`): as citações do perímetro, inclusive as de capítulos antigos, são reconferidas na consulta oficial desta resposta, e autoridades do catálogo com conferência vencida ou nunca conferida (`catalog_status.py`) exigem consulta nova. Desde a v1.0.0, os 28 catálogos fora do trabalhista somam 483 pretensões (com as 123 trabalhistas, 606 pretensões em 29 ramos) e os cálculos de prazos (`deadline_calculator.py`), atualização monetária e taxas do BCB (`civil_monetary_engine.py` e `official_indices.py` com 21 séries), tempo previdenciário (`social_security_calc.py`), dosimetria/prescrição penal (`penal_dosimetry.py`) e prescrição/intercorrente (`limitation_checker.py`) passam a ter motores determinísticos próprios, também expostos via MCP (`mcp_server.py`). Autoridades recém-curadas marcadas como `pendente_conferencia_oficial` funcionam exclusivamente como pauta de pesquisa e devem ser abertas no portal oficial durante a própria resposta.

Na v0.23.0, o catálogo registra a situação de súmulas e OJs do TST lida na lista oficial
do portal de jurisprudência em 10/11/2026 e indica, na página do tema do STF, que a tese
precisa ser lida à parte. A consulta da resposta continua obrigatória: o catálogo diz
onde pesquisar e o que já foi visto, não substitui a leitura atual.

Na v0.22.0, se o Planalto recusar a captura, `legislation_lookup.py saida --act
TIPO:NUMERO:ANO --article N` usa o normas.leg.br (compilação da Câmara) com recibo
e informa a vigência registrada pelo portal; súmulas do STJ são capturadas no SCON.
A sessão da resposta continua exigindo consulta nova e vínculo ao conteúdo.

Na v0.21.0, cada citação é conferida na fonte consultada: o dispositivo precisa
existir, o trecho precisa estar dentro dele e fora de redação riscada, e as marcas
"(Revogado…)", "(Redação dada…)", "(Incluído…)" e "(Vide ADI…)" são comparadas com
as datas dos fatos. Portais que recusam clientes automatizados (TST, STF, LexML,
Mediador, OIT) são registrados como bloqueio, nunca como consulta. Comandos
`response_research.py verify` e `unavailable`; regras em
[conferência de citações](../skills/legal-process-parser/references/citation_verification_rules.md).

Desde a v0.20.0, `labor_research.py --question QUESTAO --period-start YYYY-MM-DD
--period-end YYYY-MM-DD` direciona a agenda. `--discover saida --url URL_OFICIAL
--question QUESTAO` captura um índice e localiza candidatos; abrir o inteiro teor
e realizar a consulta da resposta continuam necessários. Parâmetros conferem
unidade, valores por extenso, limites e condições; `source_unit`,
`source_relation` e `conditions_analysis` delimitam o critério. A revisão de
parágrafos também aponta quantidades sem suporte e afirmações de certeza
incompatíveis com os registros, sem certificar toda a semântica da prosa.

O [guia operacional completo](../skills/legal-process-parser/references/local_response_workflow.md)
mostra `begin`, captura HTTP ou registro de navegador, interpretação, parâmetros,
vinculação, capítulo v2 e consolidação com consulta própria. O guia também está
nos pacotes de cada plataforma, sem depender de outro adaptador.

Por link ou chat sem execução local, seguir
[pesquisa por resposta](../skills/legal-process-parser/references/response_research_rules.md):
usar a ferramenta real, citar as passagens oficiais e preservar o Markdown.
Não declarar execução do validador, hashes ou persistência que não existam.

Fatos e relatos vêm do usuário, não da internet. A consulta verifica o direito
pertinente a esses fatos. Organização de arquivos e reprodução factual não
exigem buscas artificiais. Sem navegação ou fonte acessível, a conclusão
dependente fica delimitada; a leitura e questões independentes continuam.

Os contratos verificam registros e vínculos declarados, não a interpretação
jurídica nem toda frase que um modelo deixou de registrar. Toda minuta requer
revisão profissional antes de uso.
