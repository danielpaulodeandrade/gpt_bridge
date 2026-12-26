# Plano de implementação e validação — GPT Web Bridge

## 1. Objetivo

Este documento organiza as entregas necessárias para evoluir a GPT Web Bridge conforme a arquitetura definida em [`architecture.md`](architecture.md).

O desenvolvimento será incremental, com entregas pequenas, independentes e verificáveis. Cada entrega deverá ser testada e revisada antes de receber seu próprio commit.

Todo o desenvolvimento ocorrerá inicialmente na branch `dev`. O merge para `main` acontecerá somente após a validação integrada.

## 2. Sequência de entregas

### Entrega 1 — Documentação arquitetural

**Objetivo:** registrar formalmente as decisões arquiteturais em `docs/architecture.md`.

**Validação:**

- Revisar responsabilidades e fluxos.
- Conferir consistência com o README do projeto.
- Executar `git diff --check`.

**Commit:**

`docs: define GPT Web Bridge architecture`

### Entrega 2 — Contrato do protocolo de leitura

**Objetivo:** formalizar os estados e as mensagens trocadas entre GPT Web, bridge e Trae.

**Definir:**

- Solicitação de leitura.
- Resultado da descoberta: único, ambíguo ou não encontrado.
- Retorno dos candidatos ao GPT Web.
- Nova solicitação com caminho explícito.
- Retorno da ferramenta Read.

**Validação:** testes unitários do contrato, sem alterar ainda o fluxo funcional.

**Commit:**

`feat: define local read protocol`

### Entrega 3 — Descoberta e resolução

**Objetivo:** integrar `workspace_search.py` e `workspace_access.py` ao fluxo de solicitação do GPT Web.

**Comportamentos:**

- Um candidato: resolver e prosseguir.
- Vários candidatos: devolver opções ao GPT Web.
- Nenhum candidato: informar ao GPT Web.
- Caminho explícito: validar diretamente.

**Validação:**

- Testes para resultados únicos.
- Testes de ambiguidade.
- Testes de ausência de resultados.
- Testes de caminhos inválidos.
- Proteção de arquivos `.env`.

**Commit:**

`feat: resolve workspace read requests`

### Entrega 4 — Continuação após ambiguidade

**Objetivo:** permitir que o GPT Web receba os candidatos, escolha um caminho e faça uma nova solicitação.

**Validação:**

- GPT Web escolhe o caminho.
- Bridge recebe o caminho explícito.
- Bridge revalida a autorização.
- Trae recebe a solicitação correta.
- Nenhuma escolha humana é exigida.

**Commit:**

`feat: support explicit path after discovery`

### Entrega 5 — Leitura iniciada pelo usuário no Trae

**Objetivo:** tratar o fluxo em que o Trae já executou Read por solicitação direta do usuário.

A bridge deverá receber e associar:

- Solicitação original.
- Caminho efetivamente lido.
- Conteúdo retornado.

**Validação:** comprovar que não ocorre uma segunda descoberta ou leitura desnecessária.

**Commit:**

`feat: support trae initiated file reads`

### Entrega 6 — Transporte e arquivos grandes

**Objetivo:** revisar o transporte integral e multipart.

**Validação:**

- Arquivos pequenos.
- Arquivos médios.
- Arquivos grandes.
- Ordenação e integridade das partes.
- Limites de tamanho.
- Conclusão e recuperação de falhas.

**Commit:**

`feat: improve file content transfer`

### Entrega 7 — Integração e estabilização

**Objetivo:** validar os cenários reais pelo Trae e estabilizar a implementação.

**Validação:**

- Executar cenários integrados.
- Verificar logs, estados e respostas do GPT Web.
- Ausência de regressões no protocolo multipart.
- Nenhuma operação local indevida.
- Nenhum acesso fora do workspace autorizado.
- Nenhuma leitura de `.env`.
- Ausência de estados pendentes inconsistentes.

**Commit:**

`test: validate end-to-end read workflows`

## 3. Critérios para merge em `main`

O merge não será realizado apenas porque todas as entregas receberam commits.

| Critério             | Condição                                         |
| -------------------- | ------------------------------------------------ |
| Testes unitários     | Todos aprovados                                  |
| Testes de integração | Todos os fluxos aprovados                        |
| Segurança            | Proteções preservadas                            |
| Compatibilidade      | Endpoint OpenAI-compatible funcionando           |
| GPT Web              | Solicitações e respostas associadas corretamente |
| Trae                 | Read executado corretamente                      |
| Multipart            | Transferência validada                           |
| Documentação         | Atualizada e consistente                         |
| Git                  | Branch `dev` limpa e sincronizada                |

O baseline conhecido é de **24 testes passando**. Esse número poderá crescer durante a implementação. Não devemos remover testes apenas para manter a contagem.

## 4. Estratégia Git

Cada entrega será validada antes do commit.

Fluxo de trabalho:

1. Implementar a entrega na branch `dev`.
2. Executar os testes pertinentes.
3. Revisar o diff.
4. Conferir `git diff --check`.
5. Criar o commit específico da entrega.
6. Confirmar o estado da branch.
7. Somente então iniciar a próxima entrega.

Após a conclusão de todas as entregas:

1. Executar a suíte completa.
2. Realizar os testes integrados.
3. Revisar o histórico e o estado do repositório.
4. Confirmar que `dev` está limpa e sincronizada.
5. Fazer o merge de `dev` para `main`.

O arquivo `mermaid-diagram.png` permanecerá fora do Git por enquanto.

## 5. Método de trabalho

Manteremos o seguinte processo:

1. Apresentar a alteração e os trechos necessários.
2. Aplicar as alterações localmente.
3. Executar os comandos de teste.
4. Analisar os resultados.
5. Revisar o diff.
6. Autorizar o commit somente após a validação.
7. Avançar para a próxima entrega.

**Não avançaremos para a próxima etapa enquanto a atual não estiver validada.**
