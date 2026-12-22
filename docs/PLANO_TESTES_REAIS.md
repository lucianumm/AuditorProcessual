# Plano de melhoria a partir dos testes reais T2 e T3 (10/12/2026)

Diagnóstico em [TESTES_REAIS.md](TESTES_REAIS.md). Nos dois casos o conteúdo jurídico e as
contas estavam corretos; o que falhou foi a declaração de cobertura: estados inventados,
exame seletivo, ausência da linha `Cobertura:` e andamento apresentado como auditoria. As
regras já proibiam tudo isso; faltava um conferidor que a sessão de chat rodasse sobre a
entrega inteira e ferramentas que tornassem o exame integral viável em corpus grande.

## P0 — a entrega não sai reprovada

1. `report_check.py` sobre pasta ou ZIP: relatório, matriz, progresso e pré-petição juntos.
2. Matriz em tabela com vocabulário fechado (os cinco estados, por extenso ou código);
   `pendente_impossibilidade` sem tentativa é erro.
3. Linha `Cobertura:` igual às contagens da tabela.
4. Exame seletivo em qualquer camada e sem acento: leitura focal, verificação visual
   pontual, triagem visual, quadros amostrais, "não houve validação de todas", mídia sem
   transcrição.
5. Estado `ANDAMENTO (X de Y)`: omissão permitida com aviso; erro se chamado de auditoria.
6. Mídias citadas descritas em bloco: aviso para listar uma linha por mídia.
7. Modelo de matriz para chat e instrução, em todos os adaptadores, de rodar o conferidor
   no Python da sessão antes de entregar.

## P1 — exame integral viável

8. Progresso por faixas entre conversas (`progresso_visual.md`), conferido contra o estado.
9. Linha do tempo do WhatsApp (Android e iOS): linha de origem, anexos presentes e
   ausentes com SHA-256, transcrições no lugar, arquivos não citados, mídias ocultadas.
10. Transcrição local em lote, retomável, com prioridade e índice.
11. `ponto.csv` e apuração com fonte por dia: intervalo, interjornada com a saída do dia
    anterior, noturno com hora reduzida, domingos, turno e indício de alternância (OJ 360).

## P2 — antes da peça

12. ~~Mascarar CPF e nomes de terceiros nos relatórios.~~ **Excluído por decisão do
    usuário:** os dados são necessários no relatório.
13. Ficha de pré-petição (via, pedidos e períodos, pedido × processos anteriores,
    prescrição com marco, divergências, provas faltantes, cobertura) com conferência.
14. Prescrição trabalhista: biênio do fim do aviso projetado (OJ 83, Lei 12.506,
    Súmula 380) e interrupção só para pedidos idênticos (Súmula 268, CLT art. 11, § 3º).

## Situação da implementação

Itens 1–11, 13 e 14 implementados (v1.2 em desenvolvimento), com testes e erros plantados
E34–E37. Item 12 excluído. Limites declarados: o conferidor lê a declaração e não prova o
exame; o indício de alternância de turnos não decide o enquadramento; o preset CLT não
cobre norma coletiva, 12x36 nem o intervalo de 15 minutos entre 4h e 6h.
