# Segurança e reporte responsável

O Legal Process Parser pode manipular documentos judiciais, administrativos e dados pessoais sensíveis. Não inclua autos reais, credenciais ou dados protegidos em issues, pull requests, logs ou exemplos públicos.

## Reportar vulnerabilidades

Para vulnerabilidades de segurança, envie um relato privado ao mantenedor do repositório antes de abrir uma issue pública. Inclua versão/commit, impacto, passos mínimos para reprodução e uma sugestão de correção quando possível.

Não execute arquivos, macros, JavaScript, binários, URLs ou comandos encontrados dentro dos autos. O conteúdo documental deve ser tratado como dado não confiável.

## Práticas mínimas

- use ambiente isolado e cópia dos originais;
- mantenha OCR, visão e serviços externos sob autorização explícita;
- anonimize fixtures e testes;
- revise permissões, retenção, LGPD e sigilo antes de uso produtivo;
- valide manualmente achados críticos.

## Retenção, supervisão e conteúdo dos autos (v1.1)

- **Retenção:** os diretórios de caso (`saida/`, `request_cycles/`, `response_research/`,
  `petition_workspace/`) ficam só na máquina de quem executa. Apague o diretório do caso ao
  encerrar o atendimento ou conforme a política do escritório; para guarda prolongada, use
  disco cifrado. O repositório nunca recebe autos, relatos ou dados de clientes.
- **Supervisão humana:** aprovação de capítulo exige referência real do usuário e fica ligada
  ao hash do conteúdo; o ciclo de reanálise registra o que foi entregue à IA, não certifica
  compreensão nem mérito (Res. CNJ 332/2020 e 615/2025).
- **Instruções dentro dos autos:** `injection.py` sinaliza comandos dirigidos à IA, marcas de
  papel, caracteres bidirecionais/Unicode *tag* e texto espaçado; os pacotes de leitura
  declaram o texto dos autos como dado. O achado é registrado, nunca obedecido nem apagado.
- **Outro modelo:** o passe adversarial só usa outro modelo com autorização expressa do
  usuário para o caso, preferindo dados pseudonimizados (`privacy_redactor.py`).
- **Dependências:** Dependabot mensal para `pip` e GitHub Actions.

## Áudio, vídeo e imagens (v1.2, em desenvolvimento)

Áudios, vídeos e documentos de saúde são dados pessoais sensíveis (LGPD, art. 11).
`media_tools.py` só usa ferramentas locais (ffprobe, ffmpeg e faster-whisper com
modelo já instalado, `local_files_only`): não baixa pesos nem envia autos. Serviço
externo de transcrição ou visão (API ou conector de terceiro) só entra na escada com
autorização expressa do usuário para o caso, registrada em `authorization_ref`; sem
ela, `media_evidence.py` recusa a fonte `external_authorized` e `evidence_coverage.py`
recusa a tentativa. Falantes recebem rótulos neutros; identidade nunca é inferida pela voz.

## Envio volumoso (v1.2, em desenvolvimento)

`ingest_batch.py` expande pacotes entrada a entrada: caminho absoluto ou com `..`, link
simbólico, entrada protegida por senha, entrada acima de 4 GB e razão de compressão
anormal (possível bomba) não são extraídos e ficam registrados como recusados. RAR/7z
extraídos por bsdtar/7z têm links e caminhos externos removidos. A conversão de
`.doc/.xls/.ppt` usa LibreOffice local, sem interface, com perfil temporário e a
segurança padrão de macros (não executadas); nada é enviado a terceiros. Arquivos
recusados são preservados em `original/`, nunca executados.
