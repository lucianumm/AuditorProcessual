# Adaptador Google Antigravity

Configure o espaço de trabalho na raiz do repositório ou aponte a conversa para
`skills/legal-process-parser/`. O arquivo `.mcp.json` na raiz expõe o servidor
local `auditor-processual` via stdio (`scripts/mcp_server.py`) com ingestão,
busca paginada, catálogos de pretensões e peças, cálculos forenses,
pseudonimização LGPD e exportação `.docx`.

Comece por `INSTRUCTIONS.md` e `SKILL.md` (no repositório, pela entrada universal
da raiz) e carregue apenas a tarefa e os gatilhos de `routing/task-router.json`,
sem abrir instruções de outras plataformas. O pacote
`auditor-processual-antigravity.zip` traz o núcleo na raiz e um `.mcp.json` que
aponta para `scripts/mcp_server.py`; no repositório, o `.mcp.json` aponta para o
caminho dentro de `skills/legal-process-parser/`.
