# Matriz de cobertura probatória

<!-- Modelo para entrega em chat, sem código. Um item por linha: cada arquivo, cada
mídia, cada anexo e cada prova citada e não recebida. Coluna "Estado" só com os cinco
estados do gate, por extenso ou pelo código:
  examinado · examinado_com_limitacao · pendente_impossibilidade · nao_recebido · pendente_omissao
Siglas próprias (T/F/V/P), "triagem", "inventariado", "leitura focal" ou "verificação
pontual" não são estados: o exame que não foi feito por inteiro é pendente_omissao, salvo
tentativas registradas (pendente_impossibilidade). "Camadas" diz o que foi feito em cada
item, com a mesma palavra das exigidas: texto, visual (faixas de páginas até o total), áudio (transcrição), vídeo (quadros com instante).
"Tentativas" é obrigatória em pendente_impossibilidade: capacidade da sessão, ferramenta
local, pedido ao usuário, via externa autorizada. Áudios e vídeos podem ser agrupados
por lote só quando todos tiverem o mesmo estado; a lista de arquivos do lote vai no item.
Conferir antes de entregar: python scripts/report_check.py PACOTE (pasta ou ZIP). -->

| Item | Tipo | Unidades | Camadas exigidas | Camadas concluídas | Tentativas | Estado | Pendências e limitações | Questões afetadas | Próximo passo |
|---|---|---|---|---|---|---|---|---|---|
| D01 processo.pdf | pdf | 120 páginas | texto, visual | texto 1–120; visual 1–120 | — | examinado | — | — | — |
| D02 audio_001.opus | áudio | 0:42 | transcrição | transcrição integral 0:00–0:42 | — | examinado | — | Jornada | — |
| D03 video_001.mp4 | vídeo | 0:15 | quadros, áudio | quadros 0:00–0:15 (1/s); áudio | — | examinado_com_limitacao | trecho 0:09–0:11 inaudível | Ambiente | — |
| D04 audio_002.opus | áudio | 1:10 | transcrição | — | sessão sem áudio; transcrição local indisponível; pedida ao usuário em 10/12 | pendente_impossibilidade | aguarda transcrição ou arquivo convertido | Ruptura | reenviar transcrição |
| M01 gravação da audiência citada no ID 123 | vídeo | — | quadros, áudio | — | — | nao_recebido | citada, não juntada | Depoimento | pedir ao cliente |

Cobertura: 5 itens · 2 examinados · 1 com limitação · 1 pendentes (impossibilidade) · 1 não recebidos · 0 omissões · Estado: AUDITORIA PARCIAL
