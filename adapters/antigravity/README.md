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

## Pastas que o servidor pode acessar

O servidor MCP só lê e grava dentro das raízes autorizadas da sessão. Sem configuração,
são a pasta onde o servidor foi iniciado e a pasta temporária do sistema. Para trabalhar
com casos em outra pasta, inclua-a em `AUDITOR_PROCESSUAL_ROOTS` no bloco `env` do
`.mcp.json` (caminhos separados por `:` no Linux/macOS e `;` no Windows). Pastas de
credenciais e a pasta pessoal inteira são sempre recusadas.

No Windows, o Python instalado pelo python.org não cria o comando `python3`. Se o servidor
não iniciar, troque `"command": "python3"` por `"command": "python"` (ou `"py"`) no
`.mcp.json` da sua cópia.
