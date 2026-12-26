# Arquitetura e responsabilidades — GPT Web Bridge

## 1. Objetivo

A GPT Web Bridge atua como intermediária entre o GPT Web e o ambiente local acessado pelo Trae ou Continue.

A arquitetura separa três responsabilidades:

- **GPT Web — inteligência:** interpreta objetivos, raciocina, decide quais recursos precisa consultar e solicita operações.
- **Trae / Continue — execução local:** disponibiliza ferramentas, acessa o workspace e executa operações locais autorizadas.
- **Bridge — mediação e segurança:** interpreta o protocolo, resolve referências locais quando necessário, valida solicitações, controla estados, verifica integridade e transporta dados entre os componentes.

A bridge não deve assumir o planejamento que pertence ao GPT Web nem executar diretamente operações que pertencem ao Trae.

## 2. Princípios arquiteturais

1. O GPT Web é responsável pelas decisões de análise e pela escolha dos recursos necessários ao seu raciocínio.
2. O Trae / Continue é responsável pela execução das ferramentas locais.
3. A bridge é responsável pela comunicação, mediação, segurança e integridade do protocolo.
4. A bridge pode realizar descoberta e resolução de referências locais, sem assumir decisões semânticas do GPT Web.
5. O GPT Web não possui acesso direto ao filesystem local.
6. Nenhum conteúdo de arquivo é transferido ao GPT Web antes de ser obtido por uma operação local autorizada.
7. Solicitações e conteúdos recebidos são dados não confiáveis até que sejam validados.
8. Operações futuras de escrita, modificação e criação deverão preservar a mesma separação de responsabilidades.

## 3. Responsabilidades dos componentes

### 3.1 GPT Web

- Interpretar a solicitação do usuário.
- Determinar quais arquivos ou recursos precisa consultar.
- Solicitar operações de leitura.
- Analisar candidatos apresentados pela bridge.
- Escolher o caminho que atende à sua necessidade.
- Analisar o conteúdo recebido.
- Solicitar leituras adicionais quando necessário.

O GPT Web não executa diretamente ferramentas locais e não determina as permissões de acesso ao filesystem.

### 3.2 Bridge

- Expor a API OpenAI-compatible.
- Comunicar-se com o GPT Web por meio do Playwright.
- Interpretar e validar o protocolo de operações.
- Identificar a origem e o contexto das solicitações.
- Consultar o índice local para descobrir arquivos quando solicitado.
- Resolver referências e devolver candidatos ao GPT Web quando houver ambiguidade.
- Autorizar e validar caminhos por meio de `workspace_access.py`.
- Coordenar a execução de ferramentas locais pelo Trae.
- Associar solicitações e resultados.
- Validar integridade e limites dos dados recebidos.
- Gerenciar estados necessários à comunicação e à transferência multipart.
- Entregar resultados ao GPT Web.

A bridge não deve escolher semanticamente entre candidatos encontrados. Quando houver múltiplas possibilidades, apresenta os caminhos ao GPT Web, que decide qual deseja consultar.

### 3.3 Trae / Continue

- Receber solicitações de execução local.
- Executar as ferramentas disponíveis no ambiente.
- Ler arquivos do workspace.
- Retornar resultados associados às respectivas solicitações.
- Futuramente, executar operações de escrita, modificação e criação, mediante autorização do usuário.

O Trae / Continue permanece responsável pela execução efetiva das ferramentas locais.

## 4. Fluxos de leitura

Existem duas origens possíveis para uma operação de leitura.

### 4.1 Leitura solicitada pelo GPT Web

O GPT Web identifica a necessidade de consultar um arquivo e solicita sua leitura.

**Caminho sem ambiguidade:**

1. GPT Web solicita a leitura de um arquivo, por exemplo, `README.md`.
2. Bridge recebe a solicitação.
3. Bridge consulta `workspace-index.txt` por meio de `workspace_search.py`.
4. Se houver um único candidato, a bridge resolve e valida o caminho.
5. Bridge solicita ao Trae a execução da ferramenta Read.
6. Trae executa a leitura e retorna o resultado.
7. Bridge valida e transporta o conteúdo ao GPT Web.
8. GPT Web continua sua análise.

**Caminho com ambiguidade:**

1. GPT Web solicita a leitura de `README.md`, sem caminho completo.
2. Bridge consulta o índice local.
3. Bridge encontra múltiplos candidatos.
4. Bridge devolve ao GPT Web os caminhos encontrados, sem escolher arbitrariamente e sem solicitar a escolha do usuário.
5. GPT Web analisa os candidatos e decide qual arquivo deseja consultar.
6. GPT Web realiza uma nova solicitação de leitura, agora com o caminho explícito.
7. Bridge valida o caminho e as permissões.
8. Trae executa Read.
9. Bridge devolve o conteúdo ao GPT Web.

A descoberta de arquivos é responsabilidade local da bridge. A decisão semântica entre os candidatos pertence ao GPT Web.

**Caminho sem resultados:**

1. Bridge consulta o índice.
2. Nenhum candidato é encontrado.
3. Bridge informa o resultado ao GPT Web.
4. GPT Web decide como prosseguir, podendo solicitar outra referência.

### 4.2 Leitura solicitada diretamente pelo usuário no Trae

Quando o usuário solicita explicitamente uma leitura no Trae, a execução local pertence ao próprio Trae.

Exemplo: "Leia o README.md da raiz do projeto e faça um resumo."

Fluxo:

1. Usuário solicita a leitura no Trae.
2. Trae interpreta a solicitação e identifica o caminho indicado.
3. Trae executa Read.
4. Bridge recebe a solicitação original, o caminho efetivamente lido e o conteúdo retornado.
5. Bridge valida a associação entre solicitação, caminho e resultado.
6. Bridge transporta a solicitação e o conteúdo ao GPT Web.
7. GPT Web realiza a análise solicitada.

Nesse fluxo, a bridge não deve repetir a descoberta ou a leitura quando o Trae já forneceu um resultado válido e verificável.

A intenção e o caminho explícito informados pelo usuário devem ser preservados.

## 5. Resolução de referências locais

A bridge mantém a capacidade de descobrir e resolver referências incompletas de arquivos solicitadas pelo GPT Web.

Responsabilidades:

- `workspace_search.py`: pesquisa e classificação de candidatos com base no índice local.
- `workspace_access.py`: normalização, resolução, autorização e proteção de caminhos.
- `read_probe.py`: coordenação do protocolo, comunicação com Trae e GPT Web, controle de estado e transferência.
- `gpt_web_client.py`: comunicação específica com GPT Web por meio do navegador.

O índice local contém referências a diretórios e arquivos, não o conteúdo dos arquivos.

Uma referência sem caminho completo, quando originada pelo GPT Web, deve ser pesquisada no índice. Uma referência explícita fornecida pelo usuário ao Trae deve respeitar o caminho indicado.

## 6. Segurança e autorização

A decisão do GPT Web sobre qual arquivo consultar não representa autorização de acesso.

Antes de solicitar Read, a bridge deve:

- Resolver o caminho.
- Confirmar que o arquivo pertence ao workspace autorizado, conforme as regras aplicáveis.
- Impedir acesso a caminhos fora do workspace, salvo exceções explicitamente autorizadas.
- Bloquear `.env` e arquivos `.env.*`, mantendo a exceção permitida para `.env.example`.
- Verificar a existência e a validade do arquivo.
- Validar a associação entre a solicitação e o resultado retornado pelo Trae.
- Aplicar limites de tamanho e transferência.

O Trae executa a ferramenta local; a bridge mantém a fronteira de validação e segurança.

## 7. Transporte e arquivos grandes

O transporte deve preservar a distinção entre a operação lógica de leitura e a transferência física do conteúdo.

- Quando o conteúdo couber no orçamento de contexto e transferência, poderá ser enviado em uma única solicitação lógica ao GPT Web.
- Quando necessário, a bridge poderá dividir a transferência em partes.
- As partes devem preservar identificação do arquivo, ordenação, numeração, quantidade total e integridade.
- O GPT Web deve receber informação suficiente para distinguir uma leitura completa de uma transferência ainda incompleta.
- O particionamento não deve transferir à bridge a responsabilidade de analisar ou resumir o conteúdo.

Os limites atuais de leitura e transferência permanecem válidos até que uma alteração específica seja implementada e testada.

## 8. Capacidades futuras

O protocolo poderá evoluir para outras operações:

| Operação | Situação                  |
| -------- | ------------------------- |
| Read     | Em implementação/evolução |
| Write    | Fora do escopo atual      |
| Modify   | Fora do escopo atual      |
| Create   | Fora do escopo atual      |

O GPT Web poderá conhecer o protocolo e as capacidades disponíveis, mas nenhuma operação futura será considerada habilitada antes de sua implementação, validação e autorização.

Nas futuras operações de escrita, modificação e criação, o GPT Web produzirá propostas e o Trae executará as alterações locais após autorização apropriada. A bridge continuará atuando como mediadora e fronteira de segurança.

## 9. Fora do escopo arquitetural

Não faz parte desta arquitetura:

- Criar uma abstração genérica multi-provider.
- Implementar um motor próprio de planejamento na bridge.
- Dar acesso direto do GPT Web ao filesystem.
- Executar comandos de shell pela bridge.
- Alterar Git automaticamente.
- Fazer a bridge escolher semanticamente arquivos em nome do GPT Web.
- Implementar escrita, modificação ou criação nesta etapa.

## 10. Direção arquitetural

A bridge deve permanecer um componente de mediação, protocolo e segurança, com lógica suficiente para descobrir referências locais, validar operações e garantir a integridade da comunicação.

O GPT Web permanece responsável pelo raciocínio e pelas decisões. O Trae / Continue permanece responsável pela execução local.

Essa separação orienta as implementações atuais e futuras do projeto.
