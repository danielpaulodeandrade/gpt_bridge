# GPT Web Bridge

Bridge local OpenAI-compatible para usar GPT Web como backend de chat
em Continue e Trae.

## MVP

- GPT Web como backend de conversação
- Playwright com perfil persistente isolado
- API local em loopback
- OpenAI Chat Completions não-streaming
- Sem tools, shell, Git, escrita de arquivos ou execução automática

## Segurança

- Perfil do navegador não é versionado
- Bridge escuta somente em 127.0.0.1
- Respostas do chat são texto não confiável
- Git e execução permanecem sob controle humano

## Scripts

Atualizar índice do workspace:

```bash
./.venv/Scripts/python.exe scripts/generate_workspace_index.py
```
