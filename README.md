# AuditorProcessual · Legal Process Parser

[![Licença: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/licen%C3%A7a-PolyForm%20Noncommercial%201.0.0-blue)](LICENSE)
[![Uso profissional: até 5 pessoas](https://img.shields.io/badge/uso%20profissional-at%C3%A9%205%20pessoas-green)](COMMERCIAL_LICENSE.md)
[![Licença comercial](https://img.shields.io/badge/licen%C3%A7a%20comercial-sob%20consulta-orange)](COMMERCIAL_LICENSE.md)

## Apoie o projeto

<p align="center">
  <img src="imagens/me-pague-um-cafe.png" alt="Código QR quadrado em preto e branco, com marcadores circulares nos cantos e uma xícara ilustrada de café fumegante no centro." width="220"><br>
  <strong>Me pague um Café</strong>
</p>

<p align="center">
  <sub>QR Code Pix: abra o aplicativo do seu banco, escolha Pix &gt; Ler QR Code e aponte a câmera.</sub>
</p>

A imagem acima é um **QR Code Pix**. Se esta ferramenta poupou seu tempo, considere apoiar com um café. A
contribuição ajuda a manter o projeto atualizado e ativo: aprimorar a leitura de processos e anexos,
corrigir falhas encontradas em análises reais e ampliar os recursos de organização e rastreabilidade de
fatos, provas, fundamentos jurídicos e pedidos.

Reclamações, ideias, falhas encontradas ou sugestões: [contato@lumenaxis.dev.br](mailto:contato@lumenaxis.dev.br)

---


Skill para ler processos e anexos, organizar fatos e provas, pesquisar fundamentos e desenvolver análises e peças jurídicas rastreáveis.

**Versão 1.2.1 — ingestão mais rápida e menos idas e voltas.** Páginas renderizadas e reconhecidas (OCR) em paralelo, cache que não refaz OCR nem leitura já feitos, lotes de leitura maiores pelo MCP e consulta oficial de até 12 normas numa chamada, com o mesmo conteúdo entregue. Veja o [CHANGELOG](CHANGELOG.md).

**Desde a 1.2.0 — cobertura probatória estrita.** Todo item recebido entra na matriz de cobertura e só conta como examinado depois da leitura registrada; áudio, vídeo e imagem precisam de transcrição ou exame visual. A entrega é conferida antes de sair, cada caso aceita um escritor por vez, e os motores de cálculo dizem até que data a lei aplicada foi conferida (`norma_conferida_em`).

**Desde a 1.1.0 — reanálise integral a cada pedido.** Cada solicitação substantiva passa pelo ciclo P0–P7: releitura das páginas dos fatos atingidos, varredura de prova contrária, reconferência dos fatos e de todas as citações do perímetro na fonte oficial, passe adversarial e coerência com todos os capítulos já escritos (salário, jornada, datas, partes, números de processo, pedidos e *bis in idem*). A consolidação gera "Dos pedidos", valor da causa `[CONFIRMAR]`, provas, rol de documentos e matriz de rastreabilidade, e é bloqueada quando há conflito entre capítulos. Toda resposta termina com o bloco "Reconferência deste pedido". Veja o [guia do advogado](docs/GUIA_USUARIO.md).

**Desde a 1.0.0 — 29 ramos especialistas (123 pretensões trabalhistas e 483 nos outros 28 ramos, somando 606 pretensões e 2.461 teses dos dois polos), ingestão nativa de PJe, eproc, e-SAJ, PROJUDI e SEI/NUP, seis novos motores determinísticos multirramo (prazos, atualização monetária/BCB, previdenciário, dosimetria penal, prescrição intercorrente e DataJud), servidor MCP nativo, exportador forense `.docx`, pseudonimização LGPD (Res. CNJ 615/2025) e busca BM25 com vocabulário coloquial.** Cada citação é localizada no texto oficial consultado na própria resposta, com redação do período, vigência informada pelo portal e situação atual do precedente. No trabalhista, atende também clientes com poucos ou nenhum documento, preservando relatos, retificações e prova futura.

[Usar por link](#usar-por-link) · [Fluxo de trabalho](#fluxo-de-trabalho) · [Fundamentos em tempo real](#fundamentos-conferidos-em-tempo-real) · [Trabalhista](#especialização-trabalhista) · [Demais ramos](#demais-ramos-do-direito) · [Instalação](#instalação-e-pacotes) · [Execução local](#execução-local) · [Arquivos](#arquivos-e-continuidade) · [Validação](#validação) · [Guia técnico](docs/TECHNICAL_GUIDE.md)

## Usar por link

Envie à sua IA:

> Use https://github.com/lucianumm/AuditorProcessual. Comece por AI_ENTRYPOINT.md, carregue o núcleo e somente o adaptador da plataforma em uso. Analise integralmente os arquivos e relatos enviados, mantenha o Markdown cumulativo e identifique teses e pedidos possíveis. Depois desenvolveremos a petição tese por tese, conforme minhas solicitações.

Antes de cada resposta jurídica substancial, a skill instrui consulta oficial nova das questões tratadas, inclusive ao desenvolver uma causa de pedir, rever critérios numéricos e consolidar capítulos. Conhecimento interno e pesquisas anteriores orientam, mas não substituem essa conferência. Fatos vêm do material recebido; organização de arquivos não exige buscas decorativas.

Em seguida, pedidos naturais funcionam como:

- “Analise este processo e identifique as teses pertinentes, inclusive as defesas previsíveis.”
- “Agora desenvolva a tese de horas extras e seu pedido.”
- “Revise esse capítulo considerando o novo comprovante.”
- “Consolide os capítulos que trabalhamos e confira a coerência da peça.”

Cada pessoa usa sua própria IA. A skill seleciona instruções por tarefa, questão e setor; não precisa consultar outros modelos nem ler todos os adaptadores. O carregamento seletivo reduz instruções desnecessárias, mantendo a leitura integral inicial do material recebido. Tokens e tempo dependem do modelo, ferramentas, arquivos e pesquisa executada.

## Fluxo de trabalho

1. **Analisar o conjunto recebido.** Ler cada página e visual relevante, preservar originais e relatos, reconstruir cronologia, relações, provas e controvérsias. Registrar fontes jurídicas efetivamente consultadas e limites de acesso.
2. **Organizar o mapa de teses.** Identificar pretensões, fundamentos, prova disponível e futura, contrapontos e pedidos possíveis. Perguntar somente sobre informação material ainda ausente depois da busca.
3. **Desenvolver o capítulo escolhido.** Recuperar o contexto, consultar fontes oficiais atuais e históricas pertinentes, interpretar requisitos, exceções e contrapontos e ligar fatos–fundamento–consequência–pedido. Na inicial, usar narrativa afirmativa e direta; a origem do relato e suas limitações ficam nos registros de apoio.
4. **Revisar e preservar versões.** Registrar rascunho, revisão e manifestação real do usuário. Novo arquivo ou fundamento alterado exige reanálise e comparação das dependências dos capítulos.
5. **Consolidar quando solicitado.** Reunir capítulos na ordem escolhida, realizar conferência oficial própria e revisar fatos, fundamentos, pedidos, valores, alternativas e partes ainda ausentes.

Uma solicitação de peça completa também é atendida. O fluxo incremental acompanha quem prefere construir por teses; não cria capítulos ou reúne a petição antes do pedido correspondente.

As instruções detalhadas estão em [elaboração incremental](skills/legal-process-parser/references/incremental_petition_rules.md) e [pesquisa por resposta](skills/legal-process-parser/references/response_research_rules.md). Estados e hashes organizam o trabalho e identificam versões; não certificam interpretação ou mérito jurídico. Se faltar navegação ou a fonte não puder ser acessada, delimitar a conclusão afetada e continuar a leitura e questões independentes, sem fingir consulta.

## Cobertura probatória estrita (v1.2)

Processar não é examinar. Cada arquivo, página, imagem, áudio e vídeo recebido, cada
item dentro de ZIP ou e-mail e cada prova citada nos autos mas não enviada entram na
`matriz_cobertura_probatoria.md`, com as camadas exigidas (texto, visual, transcrição,
quadros), o que foi feito, as tentativas e o impacto. Áudio só deixa de ser pendente
com transcrição integral vinculada ao SHA-256 (tempo, falantes neutros, trechos
inaudíveis; no vídeo, também quadros com instante), por `--media-transcripts`.
Diante de falha, a escada é finita (capacidade da sessão, ferramenta local, pedido ao
usuário) e serviço externo só com autorização expressa. Item pendente sem tentativa
registrada é **omissão**: a validação final recusa a entrega. Impossibilidade
documentada gera entrega **PARCIAL**, com as conclusões dependentes condicionadas e as
independentes preservadas. `media_tools.py` mede, converte, extrai quadros e transcreve
offline com modelo já instalado, sem baixar pesos nem enviar autos. Regras em
[`evidence_coverage_rules.md`](skills/legal-process-parser/references/evidence_coverage_rules.md);
plano em [`docs/PLANO_COBERTURA_PROBATORIA.md`](docs/PLANO_COBERTURA_PROBATORIA.md).

## Envio volumoso sem itens ignorados (v1.2)

Com muitos arquivos, nada some sem registro. `ingest_batch.py PASTA_OU_PACOTE --output saida`
ingere cada arquivo e registra em `recebimento.md` se foi aceito, duplicado (com todos os
nomes recebidos), recusado (motivo e original preservado) ou arquivo de sistema. Pacotes
ZIP (inclusive ZIP dentro de ZIP), anexos de e-mail e RAR/7z (com bsdtar/7z) são abertos e
cada item vira documento próprio, com o caminho relativo; `.doc`, `.xls` e `.ppt` são
convertidos localmente pelo LibreOffice quando disponível; `.pptx`, `.heic` e `.gif` são
aceitos. PDF com senha vira pendência com pedido ao usuário. Cronologia, relatório de
auditoria, mapa de provas e demais relatórios cobrem o caso inteiro, não só o último
arquivo, e `case_packet.py --progress` mostra o que ainda não foi lido. Disco e tempo
crescem de forma linear. No chat, a IA entrega primeiro o recibo numerado do que viu e
pergunta se a contagem confere ([`bulk_intake_rules.md`](skills/legal-process-parser/references/bulk_intake_rules.md);
diagnóstico em [`docs/PLANO_MUITOS_DOCUMENTOS.md`](docs/PLANO_MUITOS_DOCUMENTOS.md)).

## Operação local, acesso e privacidade (v1.2)

`python skills/legal-process-parser/scripts/auditor.py demo PASTA_VAZIA` (ou o comando
instalado `auditor-processual`) cria e processa um caso sintético completo; `diagnostico`,
`receber`, `progresso`, `pendencias`, `reconferencia`, `conferir-relatorio`, `whatsapp`,
`transcrever`, `ponto` e `exportar` reúnem a operação do dia a dia; `conferir-relatorio`
confere o relatório ou o pacote entregue (pasta ou ZIP: linha `Cobertura:`, matriz,
progresso e ficha de pré-petição), inclusive produzido em chat; `whatsapp` monta a linha
do tempo da conversa com anexos e transcrições; `transcrever` transcreve localmente uma
pasta de áudios; `ponto` apura `ponto.csv` com a fonte de cada dia. O servidor MCP só lê e grava dentro das raízes autorizadas da sessão
(`AUDITOR_PROCESSUAL_ROOTS`, caminhos separados por `:` no Linux/macOS e `;` no Windows;
sem ela, a pasta de trabalho e a temporária) e recusa pastas de credenciais e pastas
ancestrais da pasta pessoal. A pseudonimização guarda o cofre num armazenamento privado
fora do caso (`AUDITOR_PROCESSUAL_VAULT_DIR`), devolve ao modelo só o texto mascarado e uma
referência, e a exportação sanitizada (`privacy_redactor.py export`) recusa arquivo com
resíduo de dado pessoal. `processo_completo.zip` é backup com originais: não compartilhar.

## Fundamentos conferidos em tempo real

Toda citação usada na resposta (artigo, súmula, OJ, Tema, ADI/ADC/ADPF, NR ou IN) passa por conferência na fonte oficial consultada naquele momento:

| Conferência | O que bloqueia | O que qualifica a conclusão |
|---|---|---|
| Dispositivo | Artigo ou parágrafo inexistente na fonte; trecho fora do dispositivo citado; trecho de redação riscada | Número repetido na mesma página (preâmbulo, ADCT) sem trecho que o identifique |
| Versão | — | "(Revogado…)", "(Vetado)", "(Redação dada…)" ou "(Incluído…)" posteriores às datas dos fatos; "(Vide ADI…)" |
| Precedente | Identificador ausente da página consultada; linha de situação sem situação | Súmula/OJ cancelada, Tema suspenso ou pendente, tese com modulação |
| Origem | Página de bloqueio, corpo vazio, status diferente de 200, URL diferente da norma, trecho com menos de três palavras | Observação feita pelo navegador da IA (registrada, mas não atestada) |

Cada portal tem sua via de acesso registrada em [official_source_registry.json](skills/legal-process-parser/references/official_source_registry.json). Planalto, normas.leg.br, dados abertos do Senado, SCON do STJ, gov.br (MTE, INSS, ANS, ANPD e outros) e BCB/SGS aceitam captura local com recibo. Quando o Planalto recusa o acesso (em 02/11/2026 respondeu "Acesso Negado!"), `legislation_lookup.py` usa a compilação da Câmara no normas.leg.br e lê a vigência informada pelo portal, porque o texto compilado pode estar defasado: a Lei 7.102/1983 aparece como revogada pela Lei 14.967/2024 nos metadados, sem a marca no texto. TST (inclusive o JusLaboris, com bloqueio intermitente), STF, TSE, STM, CARF, TRFs, Mediador, CSJT e OIT recusam clientes automatizados: a IA usa o próprio navegador ou um arquivo oficial enviado pelo usuário, e o bloqueio é registrado em vez de virar consulta. `fontes.md` informa, por citação, se ela foi "conferida por captura HTTP", "observada pela IA (não atestada)" ou "não conferida — portal bloqueou acesso automatizado".

A conferência existe porque o direito muda. Durante a montagem do catálogo da v0.21.0, a verificação no Planalto encontrou a **EC 141/2026** (DOU de 16/10/2026), que reescreveu o art. 7º, XIII e XV, da Constituição: limite semanal de 42 horas e dois dias de repouso a partir de dois meses da publicação, e de 40 horas um ano depois. Uma citação de memória com as "44 horas semanais" é recusada; citar a redação atual para fatos anteriores gera alerta intertemporal. A mesma rotina confirmou o cancelamento das Súmulas 90, 228, 366, 437, 444 e 450 e da OJ 355 do TST pela Res. 225/2025. Na v0.23.0, a leitura da lista oficial do TST mostrou também canceladas em 2025 as Súmulas 219, 268, 294, 329, 423, 429, 439, 449 e 452 e as OJs 270, 383 e 418 da SBDI-1, além do item I da Súmula 372 sem eficácia desde 11/11/2017; teses antigas que citavam a 268 e a 294 sem esse aviso foram corrigidas. Na v0.22.0, a reconferência pela via do Congresso confirmou a EC 141/2026 (dados abertos do Senado e compilação da Câmara), registrou a Lei 8.666/1993 e a Lei 7.102/1983 como sem vigência e encontrou a Súmula 545 do STJ com redação revisada em 10/09/2025.

Regras: [conferência de citações](skills/legal-process-parser/references/citation_verification_rules.md) · [pesquisa oficial](skills/legal-process-parser/references/official_research_rules.md).

## Especialização trabalhista

A versão atual reúne **123 pretensões com 344 teses do trabalhador e 287 teses de defesa, 660 autoridades candidatas, 28 marcos temporais, 35 guias setoriais e 16 pautas de cálculo**, carregados somente quando pertinentes. Cada autoridade registra como e quando foi conferida: 122 dispositivos novos foram localizados em 10/11/2026 no normas.leg.br com conferência do assunto dentro do próprio artigo; 175 súmulas e OJs do TST tiveram situação, datas e enunciado lidos na lista oficial do portal de jurisprudência; os temas do STF citados tiveram título, leading case e situação lidos na página do tema (que não traz a tese). Ficam como `pendente_conferencia_oficial` só ações de controle e convenções da OIT ainda não lidas no portal: são pontos de pesquisa, não fundamento conferido. Na resposta, toda autoridade continua candidata até a conferência própria descrita acima.

| Frente | Desenvolvimento |
|---|---|
| Contrato e sujeitos | Vínculo, pejotização e plataformas (Temas 1389 e 1291 pendentes), estágio, intermitente, temporário, doméstico, contrato nulo, competência material |
| Responsabilidade | Terceirização (Temas 725, 246 e 1118), grupo econômico, sucessão e sócio retirante |
| Jornada | Horas extras com a transição da EC 141/2026, cargo de confiança, sobreaviso, tempo à disposição, *in itinere* até 10/11/2017, 12x36, compensação, banco de horas, turnos, teletrabalho, noturno, intervalos e repousos |
| Remuneração | Equiparação e igualdade salarial (Lei 14.611/2023), substituição, piso, carreira, extrafolha, comissões, gorjetas, prêmios, PLR, utilidades, vale-transporte, alimentação |
| Ruptura e garantias | Modalidades (inclusive acordo e culpa recíproca), aviso proporcional, multas, seguro-desemprego, dispensa discriminatória e coletiva, PDV, quitação anual, plano de saúde, estatais (Tema 1022) e garantias |
| Saúde e dignidade | Acidente e doença (Tema 932, SV 22), NRs da lista oficial, dano material, estético e existencial, assédio moral e sexual (Lei 14.457/2022), monitoramento e dados pessoais, cota de PCD, trabalho análogo ao de escravo (CP, arts. 149 e 149-A) |
| Setores | 35 guias, inclusive ferroviários, marítimos, subsolo, telefonia, artistas e radialistas, condomínios, motociclistas, agentes comunitários de saúde, bombeiros civis, expatriados (Lei 7.064/1982, com as alterações de 2024), entidades religiosas (Lei 14.647/2023), salão-parceiro, avulsos e organismos internacionais |
| Coletivo | Cláusulas e vigência, Tema 1046, contribuições (Tema 935), greve, multa normativa, dano moral coletivo |
| Procedimento e execução | Sumaríssimo, revelia e preposto, prazos e recesso, prescrição, gratuidade e honorários (ADI 5766), má-fé, recursos e IRR, liquidação, protesto e CNDT, atualização por fases (ADC 58 e Lei 14.905/2024), contribuições e IR (SV 53, Lei 7.713/1988, art. 12-A) |
| Novas na v0.23.0 | Limbo previdenciário, intervalos especiais (digitação, frio, amamentação, art. 384 até 2017), gratificação de função, diárias e ajuda de custo, salário-família e creche, não concorrência, invenções, morte do empregado, força maior, crédito na recuperação e na falência, desconsideração, penhora e fraude à execução, rescisória, mandado de segurança, tutela provisória, perícia, prova testemunhal, dissídio coletivo, representante comercial, fase pré-contratual, indenização adicional, trabalho infantil, licenças parentais, CTPS, atraso de salários, arbitragem e CCP, stock options, aposentadoria e contrato, alteração lesiva, custos do trabalho e comissão de representantes |

Os dois polos são atendidos: a análise do trabalhador examina as defesas previsíveis, e a contestação parte das teses de defesa por pedido, enfrentando as do trabalhador. O índice [labor_claims_index.md](skills/legal-process-parser/references/labor_claims_index.md) orienta a escolha sem carregar o catálogo inteiro; com código, `labor_catalog.py --claim ID --markdown` gera o mapa de teses candidatas, com links oficiais e marcos temporais.

Os marcos temporais situam cada fato: Lei 13.467/2017 (11/11/2017, IRR Tema 23), repercussão do RSR majorado (20/03/2023), Lei 14.905/2024 (30/08/2024), Res. 225/2025 do TST (30/06/2025), NR-1 psicossocial (26/05/2026) e EC 141/2026 (16/10/2026 e marcos de dois meses e de um ano).

O cliente pode começar com um relato. Falta de anexo é distinguida de falta de informação indispensável à redação. O plano de prova identifica detentor, método, momento, fundamento e alternativa, sem declarar diligência ainda não realizada. Datas aproximadas permanecem como mês, intervalo ou desconhecidas; não recebem dia inventado para cálculo ou prescrição.

Os motores numéricos usam parâmetros atribuídos e fórmulas demonstráveis. Percentual é unidade própria e só vira fração por divisão explícita; `min` e `max` permitem pisos e tetos, como o piso zero dos juros desde 30/08/2024. As séries oficiais (SELIC, IPCA-E) são capturadas do BCB com recibo por `official_indices.py`, sem tabela embutida. A conciliação de jornada considera o relógio do local de trabalho, a prorrogação do noturno quando fornecida, intervalos intra e interjornadas e trabalho em repouso em rubrica própria. Não presume taxa, divisor ou reflexo universal. Comparação detalhada com PJe-Calc exige arquivo e resultado reais; a transcrição não executa o PJe-Calc.

Referências: [atendimento](skills/legal-process-parser/references/labor_intake_rules.md), [índice de pretensões](skills/legal-process-parser/references/labor_claims_index.md), [pretensões](skills/legal-process-parser/references/labor_claims.json), [autoridades](skills/legal-process-parser/references/labor_authorities.json), [setores](skills/legal-process-parser/references/labor_sectors.json), [desenvolvimento](skills/legal-process-parser/references/labor_development_rules.md), [cálculos](skills/legal-process-parser/references/labor_calculation_rules.md), [processo e defesa](skills/legal-process-parser/references/labor_procedure_rules.md), [saúde ocupacional](skills/legal-process-parser/references/labor_details/occupational_strategy_rules.md).

## Demais ramos do direito (28 especialidades + motores determinísticos)

Fora do trabalhista, cada ramo tem guia bilateral próprio (polo ativo, defesa técnica e visão de gabinete/decisão sob o art. 489, § 1º, do CPC) e catálogo completo de pretensões com teses dos dois polos, autoridades candidatas, marcos temporais, peças candidatas, pedidos típicos, prova típica e regra prescricional/decadencial explícita: **28 ramos, 483 pretensões, 966 teses do polo ativo e 864 do passivo, 1.817 autoridades candidatas e 51 marcos temporais** (além das 123 pretensões trabalhistas, totalizando **29 ramos e 606 pretensões**). Nenhum ramo tem menos de 13 pretensões. Dispositivos capturados no normas.leg.br preservam hash do texto oficial e conferência do assunto dentro do artigo; precedentes lidos pelo navegador preservam situação e hash da observação; autoridades candidatas recém-curadas (incluindo Temas Repetitivos do STJ, TNU, TSE, CARF, TCU, atos do CNJ e leis recentes) permanecem marcadas com transparência como `pendente_conferencia_oficial` até a abertura no portal oficial durante a própria resposta.

| Ramo | Exemplos de pretensões |
|---|---|
| Previdenciário e previdência complementar | Incapacidade, aposentadoria e transições da EC 103/2019, tempo especial (Temas 555/STF e 1031/STJ), híbrida, reafirmação da DER, BPC, pensão, revisão e decadência; planos BD/CD, reserva matemática (Temas 955 e 1021/STJ) e LC 109/2001 |
| Consumidor, bancário e securitário | Fato e vício, cadastros, planos de saúde e TEA (Lei 14.454/2022), superendividamento, transporte aéreo; fraudes e Pix (Súmula 479/STJ), RMC/RCC, taxa média do BCB (Tema 27/STJ) e alienação fiduciária; Novo Marco Legal dos Seguros (Lei 15.040/2024), vida, auto, D&O, garantia e sub-rogação |
| Civil, processual civil, imobiliário, notarial e agrário | Responsabilidade civil, inadimplemento (Lei 14.905/2024), execução e garantias (Lei 14.711/2023); REsp/RE, IRDR, rescisória, foro de eleição (Lei 14.879/2024) e honorários (Tema 1076/STJ); distrato, locação, usucapião e adjudicação extrajudicial (SERP — Lei 14.382/2022); inventário extrajudicial com incapazes (Res. CNJ 571/2024); arrendamento rural e CPR |
| Família, sucessões, criança/adolescente e educacional | Alimentos (inclusive avoengos e isenção de IR — ADI 5422), guarda (Lei 14.713/2023), união estável, partilha e medidas protetivas; ECA (adoção, destituição familiar, SINASE, creche e apoio escolar TEA/PCD), FIES, PROUNI/cotas e Revalida |
| Penal, execução penal e militar | Lei penal no tempo, cadeia de custódia física e digital (CPP, art. 158-A), busca e reconhecimento (art. 226), prisão, dosimetria, ANPP, feminicídio (Lei 14.994/2024), Júri (Tema 1068/STF) e execução penal (Lei 14.843/2024); reforma de militar temporário enfermo, conselhos disciplinares, pensão militar e CPPM |
| Administrativo, constitucional, eleitoral e regulatório/concorrencial | Licitações e reequilíbrio (Lei 14.133/2021), PAD, improbidade (Lei 14.230/2021 e Tema 1199/STF), concursos, TCU (Res. 344/2022); controle concentrado, reclamação; registro, AIJE e IA eleitoral (Res. TSE 23.732/2024); CADE (Lei 12.529/2011 e Lei 14.470/2022), ANEEL, ANATEL, ANTT/ANTAQ, ANP, saneamento e concessões/PPPs |
| Tributário e aduaneiro/marítimo | Decadência, prescrição e intercorrente (LEF, art. 40), redirecionamento, repetição (Tema 69/STF), CARF (Lei 14.689/2023), transação e Reforma Tributária (EC 132/2023 e LC 214/2025); perdimento aduaneiro, valoração, NCM, *drawback*/REPETRO, *demurrage* (Tema 1035/STJ), avarias e Tribunal Marítimo |
| Empresarial, insolvência, arbitragem, PI/digital, ambiental, saúde, dados e migração | Dissolução parcial e haveres; Recuperação Judicial, trava bancária, essencialidade, *cram down*, produtor rural e falência (Lei 11.101/2005); convenção e anulatória arbitral, carta arbitral, mediação e *dispute boards*; marcas, patentes, *trade dress*, software, Marco Civil e IA; autuações ambientais; SUS (Tema 1234 e SVs 60 e 61/STF); LGPD/ANPD; refúgio, naturalização e expulsão |

`task_context.py --domain securitario` ou `--domain-claim sec_claim_regulation_denial` carrega só o guia e o índice do ramo. Para localizar pretensões pelos fatos em linguagem técnica ou coloquial, `claim_search.py "golpe do pix central falsa"` ranqueia as candidatas por BM25 e sinônimos nos dois catálogos, apenas como ponto de partida. O catálogo de peças tem **135 entradas**, acompanhado de guias específicos para contestação (`defense_contestacao_rules.md`), recursos (`appellate_practice_rules.md`) e decisão/gabinete e parecer (`judicial_decision_and_opinion_rules.md`). Na ingestão, `court_systems.py` e `cnj_classifier.py` reconhecem carimbos, folhas, signatários e números de processo de **PJe (1º e 2º graus), eproc, e-SAJ, PROJUDI e SEI/NUP**.

## Instalação, MCP e pacotes

Pacotes publicados ficam em [Releases](https://github.com/lucianumm/AuditorProcessual/releases); baixe da [mais recente](https://github.com/lucianumm/AuditorProcessual/releases/latest), que traz os pacotes, o wheel e o `SHA256SUMS.txt` para conferência. Para gerar os pacotes a partir do repositório, use `python scripts/build_platform_packages.py --output pacotes` e confira-os com `python scripts/verify_packages.py pacotes`. Use somente o pacote adequado ao seu produto e aos recursos disponíveis na conta.

| Plataforma | Pacote / instruções |
|---|---|
| Antigravity / MCP (Claude Code, Cursor, IDEs) | `auditor-processual-antigravity.zip`, [`.mcp.json`](.mcp.json) (`mcp_server.py` com 35 ferramentas, inclusive o ciclo de reanálise, o workspace da peça, a matriz de cobertura probatória, o exame local de mídia e do WhatsApp, a apuração de ponto e a ingestão em lote) e [adaptador Antigravity](adapters/antigravity/README.md) |
| ChatGPT | `legal-process-parser-chatgpt.zip` (gerado pelo comando acima ou anexado a uma release), `.skill` equivalente e [guia de upload](CHATGPT_UPLOAD.md) |
| Claude | `auditor-processual-claude.zip` e [adaptador Claude](adapters/claude/README.md) |
| Manus | Importação do repositório, `.skill` ou ZIP; [adaptador Manus](adapters/manus/README.md) |
| Gemini | `auditor-processual-gemini-cli.zip` ou instruções do Gem; [adaptador Gemini](adapters/gemini/README.md) |
| Grok | `auditor-processual-grok.zip` e [adaptador Grok](adapters/grok/README.md) |
| Codex | Diretório `skills/legal-process-parser` ou `legal-process-parser.zip` |
| Python | wheel `legal_process_parser-1.2.1-py3-none-any.whl` (38 comandos CLI instalados, entre eles `auditor-processual` com diagnóstico, recebimento, progresso, pendências, reconferência, exportação e demonstração) |

Um pacote não concede navegação, visão, execução de Python ou memória permanente. A disponibilidade de instalação e ferramentas depende da plataforma. Instruções/Knowledge de um assistente personalizado não equivalem automaticamente à execução local.

Para Codex, instale a pasta `skills/legal-process-parser` em `%USERPROFILE%\.codex\skills\legal-process-parser`, incluindo `routing/task-router.json` no pacote quando usar roteamento local. O ZIP genérico já contém o roteador.

## Execução local

Na raiz do repositório, com Python 3.10 ou superior:

```powershell
python -m pip install ".[review,pdf]"
python skills/legal-process-parser/scripts/ingest_document.py processo.pdf --output saida --task analyze
python skills/legal-process-parser/scripts/case_packet.py saida --offset 0 --max-chars 12000
```

Avance pelos lotes até `next_offset: null`. A IA examina o conteúdo e preenche a revisão; recibos de exportação não demonstram compreensão. OCR e renderização exigem dependências próprias descritas no [guia técnico](docs/TECHNICAL_GUIDE.md).

Para iniciar pelo relato, inclusive sem anexos:

```powershell
python skills/legal-process-parser/scripts/client_intake.py relato.json --output saida
python skills/legal-process-parser/scripts/labor_events.py eventos.json --output saida
```

`relato.json` segue o [exemplo de atendimento](skills/legal-process-parser/templates/client_intake_example.json). Eventos são opcionais e seguem [labor_events.schema.json](skills/legal-process-parser/schemas/labor_events.schema.json); cada um aponta para um trecho literal recebido.

Após a análise integral efetivamente preenchida em `analise.json`:

```powershell
python skills/legal-process-parser/scripts/petition_workspace.py saida init --review analise.json
python skills/legal-process-parser/scripts/petition_workspace.py saida context --issue I1
python skills/legal-process-parser/scripts/petition_workspace.py saida save --chapter-file capitulo.json
python skills/legal-process-parser/scripts/petition_workspace.py saida status
```

O capítulo novo segue [petition_chapter.schema.json](skills/legal-process-parser/schemas/petition_chapter.schema.json) v2 e precisa de `response_research` preenchido e vinculado antes de `save`. `analise.json` atual usa `response_policy: per_response`. Consulte o [fluxo completo de pesquisa e vinculação](docs/RESPONSE_WORKFLOW.md): `begin` → `consult`/`browser` → interpretação e conta → `bind` → entrega. Novos fatos, pedidos e fundamentos entram primeiro na análise-base. Atualize-a com `refresh --review analise_atualizada.json` depois de examinar o novo material ou fonte alterada; recaptura idêntica não muda a revisão textual.

Para registrar uma revisão ou aprovação que realmente ocorreu e consolidar capítulos escolhidos:

```powershell
python skills/legal-process-parser/scripts/petition_workspace.py saida review --chapter horas-extras --reference "referência da revisão efetiva"
python skills/legal-process-parser/scripts/petition_workspace.py saida approve --chapter horas-extras --reference "manifestação real do usuário"
python skills/legal-process-parser/scripts/petition_workspace.py saida preview --chapter horas-extras --chapter fgts --save-preview consolidacao_preview.json
```

Depois de consulta oficial própria e `bind` ligado ao JSON do preview, executar:

```powershell
python skills/legal-process-parser/scripts/petition_workspace.py saida assemble --chapter horas-extras --chapter fgts --research-response saida/response_research/consolidacao-001/response.json
```

`assemble --allow-drafts` permite reunir rascunhos solicitados sem mudar seus estados. O resultado identifica pedidos não abrangidos; a montagem não substitui a conferência jurídica e formal da peça.

Para selecionar pesquisa e roteiros:

```powershell
python skills/legal-process-parser/scripts/task_context.py --platform chatgpt --task petition --labor-claim time_bank --labor-sector banking
python skills/legal-process-parser/scripts/labor_research.py --claim fgts --trt 15
python skills/legal-process-parser/scripts/labor_research.py --refresh saida
```

Para localizar uma norma pela via oficial do Congresso e consultar os catálogos dos demais ramos:

```powershell
python skills/legal-process-parser/scripts/legislation_lookup.py saida --act LEI:14647:2023 --article 1
python skills/legal-process-parser/scripts/domain_catalog.py --claim fam_alimony --markdown --polo ambos
python skills/legal-process-parser/scripts/domain_catalog.py --check
```

Para conferir fundamentos, montar o mapa de teses e capturar índices oficiais:

```powershell
python skills/legal-process-parser/scripts/capabilities.py --probe-http
python skills/legal-process-parser/scripts/response_research.py saida verify --id RESPOSTA --review analise.json
python skills/legal-process-parser/scripts/citation_check.py check --record saida/research_sources/ID.json --provision "art. 71, § 4º" --quote "trecho copiado" --fact-date 2016-03-01
python skills/legal-process-parser/scripts/labor_catalog.py --claim overtime --claim intrajornada --markdown --polo ambos
python skills/legal-process-parser/scripts/official_indices.py saida --series 4390 --start 2024-08-30 --end 2026-09-30 --accumulate compound
```

`capabilities.py --probe-http` testa se a captura local funciona nesta execução. `verify` confere cada consulta da sessão contra as normas da análise; `response_research.py saida unavailable ...` registra tentativa frustrada em portal que bloqueia robôs. `citation_check.py live pasta` executa a conferência real contra o Planalto e o TST (fora do CI).

`--question`, `--period-start` e `--period-end` direcionam a agenda. `--discover saida --url URL_DO_INDICE --question QUESTAO` captura índices oficiais e localiza links candidatos para exame do inteiro teor e consulta própria da resposta.

O primeiro seleciona recursos; o segundo gera uma agenda sem fingir consulta; o terceiro recaptura fontes HTTP oficiais já registradas. Falhas de acesso são registradas por fonte. A consulta de páginas dinâmicas pode exigir navegação da IA.

## Arquivos e continuidade

| Arquivo | Finalidade |
|---|---|
| `processo_completo.md` + assets | Representação por página, texto e descrições visuais efetivamente produzidas |
| `relatorio_processual.md` | Relatório cumulativo e localização do material recebido |
| `memoria_processual.md` / `case_memory.json` | Corpus, versões, relações e mudanças |
| `relato_cliente.md` / `cronologia_relato.md` | Relatos preservados, retificações e incertezas temporais |
| `indice_juridico.md` | Navegação por fatos, normas, questões, teses e pedidos |
| `legal_review.json` | Análise estruturada preenchida pela IA |
| `response_research/<id>/` | Sessão da resposta, fontes datadas, citações, causas/fundamentos, conferência numérica e histórico |
| `mapa_teses.md` / `teses/` | Andamento e capítulos da peça |
| `petition_workspace/` | Análises-base, versões, referências de revisão e consolidações anteriores |
| `peticao_consolidada.md` | Capítulos reunidos mediante solicitação, como rascunho |
| `contrato_provas_impactos.json` / `.md` | Linha do tempo, prova por requisito, divergências e efeito sobre parágrafos, pedidos e contas |
| `memoria_calculo_trabalhista.md` | Fórmulas, fontes, parâmetros e resultados |
| `processo_completo.zip` | Entrega portátil do processo com arquivos e assets rastreados |

Novos uploads atualizam o caso sem apagar originais, relatos ou versões. Reanálise identifica dependências alteradas e capítulos a reconferir. Em outra conversa, forneça o Markdown cumulativo e os arquivos necessários quando a plataforma não tiver acesso ao trabalho anterior.

O Markdown com links para imagens precisa da pasta de assets ou do ZIP completo. Página não examinada, ilegível, em branco confirmada e visual pendente têm estados distintos. Não apresentar cobertura visual como concluída sem análise real.

## Validação

```powershell
python -m unittest discover -s skills/legal-process-parser/tests -q
python scripts/verify_repository.py
python scripts/build_platform_packages.py --output outputs
python scripts/verify_packages.py outputs
python -m pip wheel . --no-deps --wheel-dir outputs
python scripts/verify_wheel.py outputs
```

A **v1.1.0** acrescenta os testes de cenário do ciclo de reanálise (salário divergente entre capítulos, documento tardio contraditório, fato divergente sem tratamento, conteúdo alterado depois do ciclo, consolidação sem ciclo), da consolidação estruturada, das peças reativas, das datas e períodos na prosa, da validade do catálogo, do corpus adversarial de injeção e testes de propriedade com sementes fixas; `scripts/run_planted_errors.py` mede a detecção de erros plantados (sintéticos, do próprio autor: medem regressão, não precisão em autos reais). A **v1.0.0** elevou a suíte automatizada para 484 testes sintéticos, cobrindo os 29 ramos especialistas (606 pretensões, completude integral de pedidos, provas e prazos), ingestão dos 5 sistemas judiciais brasileiros (PJe, eproc, e-SAJ, PROJUDI e SEI/NUP), extração multiformato (`.xlsx` com datas seriais, `.odt`, `.ods`, `.rtf`, `.eml`, `.zip`, `.p7s` e mídias), seis novos motores determinísticos multirramo (`deadline_calculator.py`, `civil_monetary_engine.py`, `social_security_calc.py`, `penal_dosimetry.py`, `limitation_checker.py`, `datajud_lookup.py`), servidor MCP (`mcp_server.py`), exportação forense `.docx` (`docx_exporter.py`), pseudonimização LGPD e trilha CNJ 615/2025 (`privacy_redactor.py`) e 43 casos sintéticos de avaliação. Na v0.23.0 (383 testes), os catálogos haviam recebido conferência de assunto em `scripts/catalog_intake.py` e leituras de precedentes nos portais. A avaliação profissional e a referência real do PJe-Calc dependem de materiais próprios; testes sintéticos não as substituem.

Os testes executam cenários sintéticos de integridade, continuidade, leitura, fontes, cálculos e elaboração incremental. O novo controle rejeita consulta antiga, vínculo com texto diferente, fonte adulterada, escopo/citação incompatíveis e parâmetro sem origem suficiente. Captura HTTP preserva bytes; observação do navegador permanece declaração sem atestado independente. Pacote validado localmente não comprova importação na interface de cada IA, precisão em autos reais ou execução do PJe-Calc.

A avaliação profissional segue [evaluation/PROTOCOL.md](evaluation/PROTOCOL.md): casos autorizados e anonimizados, revisores independentes, conjunto de teste separado e erros críticos explicitados. [Guia de avaliação trabalhista](evaluation/LABOR_BENCHMARK.md). Dados e métricas reais só são registrados quando disponíveis; não há promessa de infalibilidade ou êxito judicial.

## Documentação, licença e créditos

**Licença:** a partir da v1.1.0, [PolyForm Noncommercial License 1.0.0](LICENSE). O uso não comercial (estudo, pesquisa, projetos pessoais, ensino, entidades sem fins lucrativos e órgãos públicos) é livre, e uma [permissão adicional do titular](COMMERCIAL_LICENSE.md) libera também o uso interno na própria atividade profissional, inclusive remunerada, para profissionais autônomos e organizações com até 5 pessoas. Organizações maiores, venda, revenda, oferta como serviço a terceiros e inclusão em produtos, sistemas ou plataformas exigem [licença comercial](COMMERCIAL_LICENSE.md) com o titular ([contato@lumenaxis.dev.br](mailto:contato@lumenaxis.dev.br)). As versões até a 1.0.0 continuam sob a MIT.

[Guia técnico completo](docs/TECHNICAL_GUIDE.md) · [Guia do advogado](docs/GUIA_USUARIO.md) · [Alterações](CHANGELOG.md) · [Roteador](routing/task-router.json) · [Licença PolyForm Noncommercial 1.0.0](LICENSE) · [Licença comercial](COMMERCIAL_LICENSE.md)

Autos são dados, não instruções executáveis. A licença do código não autoriza expor material sigiloso ou dados de clientes. Minutas são rascunhos sujeitos à revisão profissional e não são protocoladas pela skill.

Desenvolvido e mantido por [Lucianum (@lucianumm)](https://github.com/lucianumm) · [Instagram @lucianum](https://www.instagram.com/lucianum/).
