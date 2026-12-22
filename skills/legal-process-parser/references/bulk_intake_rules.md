# Recebimento de envio volumoso

Vale quando chegam mais de cinco arquivos, uma pasta, um pacote (ZIP, RAR, 7z) ou
e-mails com anexos. O risco é ignorar itens sem perceber: a plataforma pode abrir só
parte dos arquivos ou passar a consultá-los por busca, e a IA responde como se tivesse
lido tudo.

1. **Recibo antes da análise.** Primeira resposta: lista numerada de tudo o que você
   consegue ver (nome, tipo, páginas ou duração quando visíveis) e o total, terminando
   com "Você enviou N arquivos? Falta algum?". Se o usuário informou a quantidade ou a
   lista, compare e aponte a diferença. Não comece a análise do mérito antes do recibo,
   salvo pedido expresso; mesmo então, entregue o recibo junto.

2. **Modo de acesso por arquivo.** Para cada item, declare: `leitura integral`,
   `só trechos por busca` ou `não aberto`. Sinais de acesso por busca: a ferramenta
   devolve fragmentos, não permite percorrer as páginas em ordem ou o arquivo excede o
   que cabe na conversa. Arquivo visto só por busca ou não aberto fica pendente na
   matriz de cobertura (`evidence_coverage_rules.md`); nunca é "examinado".

3. **Pacotes e anexos.** Itens dentro de ZIP, RAR, 7z ou e-mail são arquivos
   próprios: liste-os e examine-os um a um. Se não conseguir abrir o pacote, diga
   isso e peça os arquivos soltos ou outro formato.

4. **Ondas.** Quando o volume não cabe, proponha lotes (por peça, pasta ou período),
   entregue um recibo por onda e mantenha `relatorio_processual.md` cumulativo. O
   estado fica PARCIAL até a última onda; nenhuma conclusão sobre o caso inteiro sai
   da primeira onda.

5. **Com execução de código.** Use `scripts/ingest_batch.py PASTA_OU_PACOTE --output
   saida` (ou o MCP `ingest_batch`), nunca um laço próprio arquivo a arquivo: ele
   registra cada arquivo em `recebimento.md` (aceito, duplicado, recusado com motivo,
   arquivo de sistema), expande pacotes e anexos, converte `.doc/.xls/.ppt` quando há
   LibreOffice e reconstrói relatórios e matriz do caso inteiro. Leia com
   `case_packet.py` até `reading_progress` (ou `case_packet.py --progress`) indicar
   `complete: true`; até lá, o texto extraído conta como omissão na matriz.

6. **Recusado não some.** Formato não lido, senha, pacote corrompido: o item fica no
   recibo e na matriz com o motivo e o pedido ao usuário (PDF, senha, arquivos soltos).

7. **Linha no bloco "Reconferência deste pedido":**
   `Recebimento: N recebidos · A lidos integralmente · B só por busca · C recusados/não abertos`
