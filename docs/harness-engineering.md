# Harness Engineering: dez temas de pesquisa para infraestrutura agêntica

Dec 18, 2026 · @Someone

*Um mapa de pesquisa para equipes que desenvolvem sistemas baseados em agentes de inteligência artificial.*

## Introdução

À medida que os modelos evoluem, boa parte da diferenciação tecnológica passa a residir na infraestrutura que os envolve. A inteligência do modelo, isoladamente, não garante a capacidade de realizar trabalhos complexos, operar com segurança ou produzir resultados confiáveis.

Denominamos **Agent Harness** o conjunto de mecanismos computacionais que transforma capacidade cognitiva em capacidade operacional. Ele estabelece as condições pelas quais um modelo acessa conhecimento, adquire competências, utiliza instrumentos, executa ações e verifica suas consequências.

O harness coordena cinco elementos:

- **Intelligence:** capacidade de raciocinar, fornecida pelo modelo.
- **Instructions:** orientações sobre como se comportar.
- **Memory:** conhecimento e experiência acumulados.
- **Skills:** competências e métodos de trabalho.
- **Tools:** instrumentos disponíveis para agir.

E acrescenta dois que são dele:

- **Context:** a seleção temporária do que o modelo vê em cada passo.
- **Runtime:** o ciclo de execução, o estado do trabalho e as permissões.

Esta lista de sete elementos é a mesma usada no restante do texto.

### A tese

Um harness deve ter a menor estrutura que os dados justificam.

Vários dos harnesses mais eficazes são, no núcleo, um loop simples com poucas ferramentas genéricas. Boa parte da estrutura criada para compensar limitações de uma geração de modelos torna-se desnecessária, ou prejudicial, na geração seguinte. Mecanismos de planejamento rígido, cadeias de prompts e roteadores elaborados são exemplos recorrentes. O argumento tem antecedentes conhecidos (Sutton, 2019; Anthropic, 2024).

Três critérios decidem quando acrescentar um mecanismo:

- **Uma falha medida o justifica.** O mecanismo responde a um problema observado nos traces e no conjunto de avaliação.
- **O ganho sobrevive à ablação.** Com o mecanismo desligado, o resultado piora de forma mensurável.
- **Ele pode ser removido.** Quando um modelo melhor o tornar dispensável, retirá-lo não exige reescrever o restante.

Os dez temas abaixo descrevem o que existe e o que pode falhar. Eles não são uma lista de componentes a construir, nem correspondem a serviços ou processos separados. Uma implementação pode ser um monólito modular e continuar assim enquanto nenhuma medida pedir outra coisa.

### Escopo e leitor

Este texto é um mapa de pesquisa, não um guia de implementação. Ele não esgota nenhum dos assuntos: indica o que investigar, em que ordem, onde olhar e como reconhecer uma boa resposta.

O leitor pretendido é o desenvolvedor ou pesquisador que já construiu ao menos um agente simples e quer estudar harnesses de forma sistemática. Projetos como Codex, Claude Code, OpenCode, Deep Agents, OpenHands, OpenClaw e Hermes Agent servem de objeto de estudo.

Quase todos esses projetos são agentes de código. Nesse domínio o sucesso é verificável por testes, o usuário é um desenvolvedor e o agente age em nome de uma única pessoa. A seção "Fora do domínio de código" lista o que muda quando essas três condições não valem.

Os projetos mudam rapidamente. Os mecanismos apontados em cada tema são pontos de partida e devem ser conferidos na documentação e no código atuais de cada um.

Cada tema traz o conceito, onde olhar, perguntas de pesquisa, um indicador e o que procurar. Os temas do núcleo recebem mais espaço que os de escala, porque pesam mais.

## Ordem de estudo

| Etapa | Temas | Por que nesta posição |
| --- | --- | --- |
| 0. Medição | 1. Avaliação e rastreamento | Sem um conjunto de tarefas e sem traces, nenhuma outra investigação pode ser validada. |
| 1. Núcleo | 2. Ciclo de execução e verificação; 3. Ferramentas; 4. Contexto; 5. Segurança e controle humano | Determinam a maior parte da qualidade de um agente. Segurança entra aqui porque o risco começa na primeira ferramenta com efeito externo e é caro de corrigir depois. |
| 2. Conhecimento | 6. Instruções e skills; 7. Memória | Especializam o agente. São casos particulares de seleção de contexto. |
| 3. Operação prolongada e escala | 8. Estado, falhas e durabilidade; 9. Concorrência; 10. Custo e portabilidade de modelos | Só importam quando há trabalhos longos, volume ou mais de um provedor. |

Dependências que convém respeitar:

- **Medição antes de tudo.** Qualquer mudança no harness precisa de um conjunto de tarefas para dizer se melhorou ou piorou, e de traces para dizer por quê.
- **Contexto antes de instruções, skills e memória.** Carregamento progressivo e recuperação são formas de seleção de contexto.
- **Estado antes de retomada e de aprovação assíncrona.** As duas pressupõem um estado que existe fora da conversa.

O tema 10 contém uma decisão que não espera a etapa 3: quanto acoplar o harness a um provedor. Ela molda o formato das ferramentas e o uso de cache desde o primeiro dia. Convém tomá-la de forma consciente, mesmo antes de estudar o tema.

Um pesquisador com pouco tempo deve concentrar-se nas etapas 0 e 1. O restante pode ser estudado quando uma necessidade concreta aparecer.

## Método de investigação

Estudar um harness lendo sua documentação produz vocabulário, não conclusões. Três práticas transformam leitura em evidência.

1. **Monte um conjunto pequeno de tarefas.** De 20 a 50 tarefas representativas do seu domínio, tiradas de casos reais (Anthropic, 2026). Onde o domínio permite, cada tarefa tem um critério de sucesso verificável por código. Onde não permite, como em texto, atendimento ou análise, escreva uma rubrica, peça a pessoas que rotulem uma amostra e meça a concordância de um avaliador baseado em modelo com elas antes de confiar nele.
2. **Faça ablações.** Ligue e desligue um componente por vez (uma skill, a compactação, um subagente) e compare taxa de conclusão, custo e tempo nas mesmas tarefas.
3. **Leia os traces antes de concluir.** Métricas agregadas dizem que algo mudou. Só a leitura das execuções, passo a passo, diz por quê.

Ao estudar um projeto de referência, vale a mesma disciplina: execute-o em uma tarefa real, capture o trace e localize no código o mecanismo responsável pelo comportamento observado.

### O que esse método consegue distinguir

Um conjunto pequeno mede efeitos grandes. Com 50 tarefas e taxa de conclusão de 70%, o erro padrão da taxa é de cerca de 6,5 pontos percentuais. Comparando duas rodadas únicas e independentes, diferenças abaixo de uns 18 pontos não se distinguem de ruído. O efeito de uma skill ou de uma instrução isolada costuma ser de poucos pontos.

Três medidas aumentam a resolução (Miller, 2024):

- **Compare por tarefa.** Rode as duas condições nas mesmas tarefas e analise a diferença tarefa a tarefa, em vez de comparar duas médias.
- **Repita cada condição.** Os resultados variam entre rodadas. Relate o intervalo de confiança junto com a taxa.
- **Meça mais perto do componente.** Para efeitos pequenos, a taxa de acionamento de uma skill ou a aderência a uma instrução responde antes que a taxa de conclusão.

O custo cresce depressa: 50 tarefas, duas condições e cinco repetições são 500 execuções. Estime esse orçamento antes de escolher quais perguntas investigar.

Os indicadores de cada tema ilustram o tipo de medida a buscar e trazem a direção desejada. Devem ser adaptados ao domínio de cada equipe.

## Etapa 0 — Medição

### 1. Avaliação e rastreamento

Dois instrumentos sustentam todas as outras investigações. O conjunto de tarefas diz se uma mudança melhorou o harness. O trace diz por quê.

A avaliação tratada aqui é offline: julga o harness em muitas tarefas. A verificação de uma tarefa individual antes da entrega é outro mecanismo e pertence ao tema 2.

A avaliação alcança os componentes do harness. Uma skill precisa demonstrar efetividade, uma instrução precisa demonstrar utilidade e uma estratégia de contexto precisa demonstrar eficiência. Toda alteração de prompt, skill, ferramenta ou modelo é uma mudança de harness, e o conjunto de tarefas funciona como sua suíte de regressão.

O rastreamento mínimo registra, para cada passo, o contexto efetivamente enviado, a resposta, as chamadas de ferramenta com seus resultados, os tokens e o tempo. O objetivo é tornar observáveis as interações e ações do modelo. Acessar seu raciocínio interno não é necessário para isso.

**Onde olhar:** benchmarks públicos como SWE-bench e Terminal-Bench, para entender como se constrói uma tarefa verificável; os registros de sessão que agentes de código gravam em disco; as convenções do OpenTelemetry para aplicações de IA generativa; ferramentas de tracing como LangSmith e Langfuse; avaliadores baseados em modelo, e seus limites.

**Perguntas de pesquisa:**

- Em que tipos de tarefa um avaliador baseado em modelo concorda com um verificador determinístico ou com avaliadores humanos, e onde diverge?
- Qual é o conjunto mínimo de eventos que permite explicar uma falha sem reexecutar a tarefa?
- Como registrar o contexto efetivamente enviado ao modelo sem custo proibitivo de armazenamento?
- Como avaliar a contribuição de um único componente em um resultado que depende de muitos?
- Como atribuir custo e latência a cada componente do harness?

**Indicador:** taxa de conclusão verificada, com intervalo de confiança (maior é melhor); fração das falhas de uma amostra cuja causa se identifica só pelo trace, sem reexecutar (maior é melhor).

**O que procurar:** capacidade de dizer se uma mudança melhorou o agente, por que um objetivo falhou, quanto custou e em que etapa ocorreu o problema.

## Etapa 1 — Núcleo

### 2. Ciclo de execução e verificação

O ciclo de execução é o núcleo operacional do harness. Nele, o modelo interpreta uma situação, decide uma ação, utiliza uma ferramenta, observa os efeitos e determina o próximo passo. O ciclo precisa lidar com interrupções, erros, mudanças de estratégia e condições de encerramento.

O planejamento pertence a este tema: como o agente decompõe um objetivo, registra o plano e o revisa quando a realidade o contradiz.

A verificação também pertence. Uma das maiores fragilidades dos sistemas agênticos é confundir a declaração de sucesso do modelo com o sucesso efetivo da operação. O encerramento do ciclo precisa de uma checagem que, sempre que possível, não dependa do processo que executou o trabalho: testes, um comando, um validador ou um revisor com contexto separado.

**Onde olhar:** o loop principal de Claude Code e Codex, notável pela simplicidade; os hooks de Claude Code, que inserem lógica determinística em pontos fixos do ciclo; a ferramenta de lista de tarefas de Deep Agents como mecanismo de planejamento explícito; os testes automatizados usados como critério de aceitação em agentes de código.

**Perguntas de pesquisa:**

- Um plano explícito e persistente melhora a taxa de conclusão, ou o modelo planeja igualmente bem de forma implícita?
- Como detectar um ciclo improdutivo sem interromper uma exploração legítima?
- Quais decisões do ciclo devem ser tiradas do modelo e entregues a código determinístico?
- Quando um verificador com contexto separado compensa seu custo, em comparação com a autochecagem pelo próprio agente?

**Indicador:** percentual de execuções encerradas por limite, e não por conclusão (menor é melhor); percentual de sucessos declarados pelo modelo que não passam na verificação (menor é melhor). O número de passos por tarefa serve de diagnóstico e só se compara entre configurações com a mesma taxa de conclusão.

**O que procurar:** um ciclo extensível, interrompível e verificável, capaz de conduzir objetivos complexos sem supervisão constante e de não entregar como concluído o que não foi verificado.

### 3. Ferramentas: desenho e descoberta

A descrição de uma ferramenta, os nomes dos parâmetros, o formato das mensagens de erro e o tamanho das saídas são a interface entre o modelo e o mundo. Eles afetam o desempenho tanto quanto o prompt (Anthropic, 2025b). Para a maioria dos agentes, que tem algumas dezenas de ferramentas, o desenho é o problema inteiro.

A descoberta passa a importar quando o catálogo cresce. Apresentar milhares de definições ao modelo é caro e contraproducente. A descoberta dinâmica localiza capacidades conforme a intenção do trabalho e carrega os schemas só quando são necessários.

Descoberta, autorização e execução são coisas distintas. Conhecer a existência de uma ferramenta não implica ter permissão para utilizá-la.

**Onde olhar:** as ferramentas de edição de arquivo de Codex e Claude Code, como exemplos de interface desenhada para o modelo; o protocolo MCP e sua listagem de ferramentas; mecanismos de busca de ferramentas com carregamento tardio de schemas, como o de Claude Code.

**Perguntas de pesquisa:**

- Mensagens de erro que sugerem a correção reduzem o número de tentativas?
- Poucas ferramentas genéricas (shell, sistema de arquivos) superam muitas ferramentas especializadas?
- A partir de quantas ferramentas a seleção do modelo começa a degradar, e a busca resolve ou apenas desloca o problema?

**Indicador:** taxa de chamadas inválidas ou repetidas por tarefa (menor é melhor); tokens gastos com definições de ferramentas por chamada ao modelo (menor é melhor, com a mesma taxa de conclusão).

**O que procurar:** interfaces que o modelo acerta na primeira tentativa e, em catálogos extensos, operação sem introduzir todas as definições na janela de contexto.

### 4. Engenharia de contexto

A engenharia de contexto determina quais informações são disponibilizadas ao modelo em cada momento. Ela não administra instruções, memórias, skills e ferramentas: seleciona e compõe o que vem desses subsistemas.

O contexto é uma projeção temporária das informações necessárias ao raciocínio. O repositório definitivo do conhecimento do agente fica fora dele.

Contexto maior não é contexto melhor. O desempenho dos modelos cai à medida que a janela se enche, mesmo abaixo do limite (Hong et al., 2025), e isso torna a seleção uma questão de qualidade além de custo (Anthropic, 2025a).

**Onde olhar:** a compactação automática de Claude Code e Codex quando a janela se aproxima do limite; o uso do sistema de arquivos em Deep Agents para tirar resultados volumosos do contexto; o isolamento de contexto em subagentes, que devolvem apenas um resumo ao agente principal.

**Perguntas de pesquisa:**

- O que se perde em uma compactação, e como detectar a perda antes que ela cause um erro?
- Quando vale mais isolar um trabalho em um subagente do que compactar o contexto principal?
- Como ordenar o contexto para que o conteúdo estável fique no início e o cache de prompt seja aproveitado, sem congelar informação desatualizada?

**Indicador:** tokens de entrada por tarefa concluída (menor é melhor); taxa de acerto de cache (maior é melhor); taxa de conclusão em tarefas longas com e sem compactação.

**O que procurar:** trabalhos prolongados sem crescimento descontrolado do contexto, desperdício de tokens ou perda de informações essenciais.

### 5. Segurança e controle humano

A autonomia amplia a superfície de risco. Agentes que acessam arquivos, executam comandos e interagem com sistemas externos precisam operar dentro de fronteiras explícitas de confiança.

Instruções são probabilísticas. Uma orientação em linguagem natural não substitui um mecanismo de autorização, e por isso a segurança não pode depender apenas do que se diz ao modelo. Instruções, memórias, skills e ferramentas devem ter critérios de confiança e autorização compatíveis com sua origem e seu impacto.

Um critério prático é a "trifeta letal" (Willison, 2025): um agente que reúne acesso a dados privados, exposição a conteúdo não confiável e capacidade de comunicação externa pode ser levado a exfiltrar esses dados. Remover uma das três condições elimina essa classe de ataque.

A participação humana é a outra metade do controle. Em vez de supervisionar cada etapa, a pessoa intervém em decisões relevantes, situações ambíguas ou operações que excedem a autoridade concedida ao agente. Onde colocar essa fronteira é uma decisão de projeto: pedidos demais produzem fadiga, e a fadiga leva a aprovações sem leitura. A mecânica de suspender e retomar um trabalho à espera de uma decisão pertence ao tema 8.

**Onde olhar:** os modos de sandbox e os níveis de aprovação de Codex; o sistema de permissões por ferramenta e o modo de planejamento de Claude Code; o isolamento em contêiner de OpenHands; as interrupções de LangGraph; a literatura sobre prompt injection em agentes com ferramentas (Greshake et al., 2023; Debenedetti et al., 2024).

**Perguntas de pesquisa:**

- Quais das três condições da trifeta o seu agente possui, e qual delas pode ser removida?
- Como uma memória ou skill envenenada se propaga entre sessões e entre usuários?
- Onde a fronteira de permissão deve ficar para não gerar fadiga de aprovação?
- Quais decisões merecem interrupção, e quais podem ser tomadas pelo agente e relatadas depois?
- Revisar um plano antes da execução evita mais erros do que revisar o resultado depois?
- Como apresentar uma decisão pendente a alguém que não acompanhou o trabalho?

**Indicador:** taxa de sucesso de ataques em um conjunto de testes de prompt injection (menor é melhor), relatada junto com a taxa de conclusão sob as mesmas defesas, porque uma defesa que bloqueia tudo zera as duas. Número de pedidos de aprovação por tarefa, lido junto com a fração negada ou alterada: se quase nenhum pedido é negado, a fronteira pergunta o que não precisava perguntar.

**O que procurar:** mecanismos determinísticos que impedem ações não autorizadas, mesmo quando o modelo decide executá-las, e pedidos de aprovação raros o bastante para serem lidos.

## Etapa 2 — Conhecimento

### 6. Instruções e skills

Instruções e skills são texto que o harness coloca no contexto para orientar o modelo. A diferença entre elas é de carregamento e de forma.

Uma instrução fica presente durante toda a sessão. Ela estabelece como o agente deve se comportar em determinado ambiente: diretrizes organizacionais, convenções de desenvolvimento, responsabilidades e preferências. Arquivos como AGENTS.md e CLAUDE.md externalizam essas instruções sem alterar o modelo.

Uma skill mantém no contexto apenas sua descrição, e o corpo é lido quando ela é acionada. Ela ensina como empregar capacidades para alcançar um resultado e pode trazer instruções especializadas, referências, scripts, templates e critérios de validação. Uma ferramenta oferece uma capacidade operacional; a skill descreve o método de trabalho.

**Onde olhar:** a hierarquia de arquivos CLAUDE.md em Claude Code (usuário, projeto, subdiretório) e a regra de precedência entre eles; a convenção AGENTS.md adotada por Codex e outros projetos; o formato SKILL.md em Claude Code e Codex, com carregamento progressivo; a criação de skills a partir da experiência em Hermes Agent; como cada harness trata instruções encontradas em conteúdo não confiável.

**Perguntas de pesquisa:**

- A partir de que tamanho um arquivo de instruções passa a ser ignorado em parte pelo modelo?
- Como resolver conflitos entre instruções de fontes diferentes de modo previsível para quem as escreve?
- Quais instruções rendem mais quando convertidas em verificação determinística?
- O que faz uma descrição de skill ser acionada no momento certo, sem falsos positivos?
- Skills adquiridas por experiência superam as escritas à mão, e em que condições pioram o agente?
- Como versionar e retirar uma skill que deixou de ser útil?

**Indicador:** para cada instrução, a diferença de aderência com e sem ela presente (o efeito é a diferença, não a aderência absoluta). Para cada skill, a fração das tarefas aplicáveis em que foi acionada e a fração dos acionamentos que eram aplicáveis (maiores são melhores), além da diferença na taxa de conclusão com e sem a skill.

**O que procurar:** adaptação do comportamento a diferentes ambientes, preservando a autoridade e a proveniência das instruções, e competências que se adquirem, compartilham e retiram sem alterar o modelo.

### 7. Memória

A memória permite que um agente acumule conhecimento e experiência ao longo do tempo. Ela não se reduz a um banco vetorial nem a um histórico de conversa.

Uma arquitetura madura distingue memória semântica (fatos e conceitos), episódica (experiências) e operacional (o que importa para continuar o trabalho). O conhecimento procedural é tratado no tema 6.

Tudo o que o agente memoriza a partir de conteúdo não confiável pode reaparecer em sessões futuras. A memória herda as questões de confiança do tema 5.

**Onde olhar:** os blocos de memória de Letta, que o próprio agente edita (Packer et al., 2023); a memória em arquivos de texto legíveis por humanos em OpenClaw; a memória persistente entre sessões de Hermes Agent.

**Perguntas de pesquisa:**

- Quem decide o que é memorizado: o agente durante o trabalho, ou um processo separado depois dele?
- Como tratar um fato memorizado que deixou de ser verdadeiro?
- Memória em arquivos simples, com busca textual, é suficiente em que escala?

**Indicador:** diferença na taxa de conclusão com e sem memória, em tarefas que dependem de sessões anteriores (maior é melhor); em uma amostra rotulada de memórias recuperadas, a fração que era relevante e ainda verdadeira (maior é melhor). A frequência de uso de uma memória mede uso, não utilidade.

**O que procurar:** agentes que aproveitam experiências anteriores sem acumular informações irrelevantes, desatualizadas ou incorretas.

## Etapa 3 — Operação prolongada e escala

### 8. Estado, falhas e durabilidade

Os três assuntos respondem à mesma pergunta: o que existe do trabalho fora da conversa.

O contexto do modelo não é o estado operacional do agente. O primeiro é aquilo que o modelo consegue considerar em um momento. O segundo é a realidade do trabalho em andamento: objetivos, etapas concluídas, artefatos, dependências, aprovações e operações pendentes.

Com o estado fora da conversa, três capacidades se tornam possíveis:

- **Recuperar-se de falhas.** Modelos, ferramentas, redes e máquinas falham, e o harness trata isso como condição normal, com retry, backoff, timeout e checkpoints. Convém distinguir falhas transitórias, permanentes e cognitivas, estas últimas quando o modelo insiste em uma estratégia errada.
- **Suspender à espera de uma pessoa.** Um pedido de aprovação pode aguardar horas sem manter um processo ocupado.
- **Sobreviver à infraestrutura.** Um objetivo pode levar dias. Nesse período, processos são encerrados, máquinas reiniciadas e usuários desconectados. A sessão de conversa não deve determinar o tempo de vida de um objetivo.

Ações com efeitos externos exigem idempotência e operações compensatórias, porque um checkpoint não as desfaz.

Motores de execução durável reconstroem um trabalho reexecutando seu histórico. Eles exigem que o código de orquestração seja determinístico. As chamadas ao modelo e às ferramentas são passos registrados: na reexecução, o resultado é lido do histórico, e a chamada não se repete. A imprevisibilidade do modelo, portanto, não impede o uso desses motores. Os custos reais são outros: o loop precisa ser reestruturado em torno do motor, os trabalhos em andamento precisam sobreviver a mudanças no código e nos prompts do harness, e o histórico cresce em trabalhos longos.

**Onde olhar:** o fluxo de eventos de OpenHands, em que ações e observações formam um registro do qual o estado é derivado; os checkpoints, o estado tipado e as interrupções de LangGraph; as atividades, as políticas de retry e a reexecução de Temporal; o journal de Restate; como agentes de código tratam um comando que falha ou excede o tempo; arquivos de progresso mantidos pelo próprio agente.

**Perguntas de pesquisa:**

- Que parte do estado deve ser estruturada, e que parte pode ficar em texto livre sem prejuízo?
- O estado reconstruído a partir de eventos coincide com o que o modelo acredita ser o estado?
- Como distinguir automaticamente uma falha cognitiva de uma transitória, e repetir um passo com o mesmo contexto ajuda?
- Quais ações do seu domínio são irreversíveis, e qual é a compensação de cada uma?
- O que acontece com um trabalho em andamento quando o código, os prompts ou o esquema de estado do harness mudam?
- Quando um arquivo de progresso lido pelo próprio agente basta, e quando é preciso um motor de execução durável?

**Indicador:** percentual de trabalhos retomados com sucesso após o encerramento forçado do processo em um ponto aleatório (maior é melhor); número de ações externas duplicadas nessas retomadas (a meta é zero).

**O que procurar:** trabalhos que podem ser retomados após a interrupção completa do ambiente, sem repetir ações irreversíveis, perder resultados válidos ou depender de um modelo para reinterpretar o histórico.

### 9. Concorrência

Trabalhos complexos frequentemente se decompõem em atividades independentes. A concorrência reduz o tempo de execução e isola contextos. Ela também multiplica o consumo de tokens e introduz perda de informação entre agentes. Há posições públicas divergentes sobre quando compensa (Yan, 2025; Anthropic, 2025c).

**Onde olhar:** os subagentes de Claude Code e Deep Agents, com contexto isolado e retorno resumido; o uso de worktrees do git para isolar agentes de código que trabalham em paralelo no mesmo repositório.

**Perguntas de pesquisa:**

- A partir de que tipo de tarefa subagentes compensam o custo adicional em tokens?
- Quanta informação se perde quando um subagente resume seu trabalho para o agente principal?
- Como dois agentes que alteram o mesmo recurso detectam e resolvem o conflito?

**Indicador:** tempo total, custo e taxa de conclusão, lado a lado, na execução sequencial e na paralela. Os três números são relatados separados, porque uma razão entre tempo e custo esconde queda de qualidade.

**O que procurar:** paralelismo com ganho de tempo medido, taxa de conclusão preservada e custo conhecido.

### 10. Custo e portabilidade de modelos

Inteligência computacional tem custo. Um harness eficiente administra tokens, tempo, chamadas externas e orçamento financeiro. Nem toda tarefa exige o modelo mais poderoso, e nem toda decisão exige um modelo.

A portabilidade entre modelos permite escolher conforme custo, capacidade, disponibilidade, privacidade e especialização. Ela tem preço. Cache, raciocínio estendido e ferramentas nativas são específicos de cada fornecedor, e há modelos treinados nos formatos de ferramenta do harness do próprio fornecedor. Usar só o subconjunto comum simplifica a troca e reduz o desempenho.

Para uma equipe com um único provedor e sem motivo contratual, de privacidade ou de disponibilidade para trocar, acoplar-se pode ser a decisão correta. O que vale preservar em qualquer caso é saber onde o acoplamento está e manter o conjunto de tarefas que mede o efeito de uma troca.

**Onde olhar:** o cache de prompt dos provedores e como cada harness organiza o contexto para aproveitá-lo; os níveis de esforço de raciocínio configuráveis; o uso de modelos menores para subtarefas como busca e resumo; a camada de provedores de OpenCode, que normaliza chamadas de ferramentas entre fornecedores; as diferenças entre os formatos de chamada de ferramenta, de raciocínio e de cache de cada provedor.

**Perguntas de pesquisa:**

- Um modelo menor com mais passos custa menos, por tarefa concluída, do que um modelo maior com menos passos?
- É possível prever a complexidade de uma tarefa antes de executá-la, com precisão suficiente para rotear?
- Quais passos do seu fluxo podem ser substituídos por código determinístico?
- Quanto desempenho se perde ao usar apenas o subconjunto de recursos comum a todos os provedores?
- Prompts e descrições de ferramentas ajustados para um modelo funcionam em outro?
- O que acontece com um trabalho em andamento quando o modelo é trocado no meio da execução?

**Indicador:** custo por objetivo concluído, e não por chamada ou por token (menor é melhor); variação da taxa de conclusão ao trocar de modelo mantendo o restante do harness (menor é melhor, para quem precisa de portabilidade).

**O que procurar:** a melhor relação entre qualidade, tempo e custo por objetivo concluído, e um grau de acoplamento ao provedor que foi escolhido, e não herdado.

## Tensões entre temas

Os temas não são todos compatíveis entre si. Melhorar um costuma cobrar um preço em outro, e é nesses conflitos que estão as decisões de projeto mais difíceis.

| Tensão | O conflito |
| --- | --- |
| Portabilidade × aproveitamento do provedor | Cache, raciocínio estendido e ferramentas nativas são específicos de cada fornecedor. Abstraí-los simplifica a troca e reduz o desempenho. |
| Edição do contexto × cache | Uma compactação invalida o cache uma vez, e o novo prefixo volta a ser aproveitado. O conflito duradouro é com a edição frequente: podar resultados antigos ou alterar o início do prompt a cada passo invalida tudo o que vem depois (Ji, 2025). |
| Memória persistente × segurança | Tudo o que o agente memoriza pode ser envenenado por conteúdo não confiável e reaparecer em sessões futuras. |
| Concorrência × custo e consistência | Subagentes multiplicam o consumo de tokens e introduzem perda de informação e conflitos de escrita. |
| Autonomia × controle humano | Mais pontos de aprovação aumentam a segurança e produzem fadiga, que leva a aprovações automáticas. |
| Descoberta dinâmica × previsibilidade | Ferramentas e skills carregadas sob demanda economizam contexto e tornam o comportamento mais difícil de reproduzir e auditar. |
| Durabilidade × simplicidade | Motores de execução durável exigem orquestração determinística e reestruturam o loop em torno de passos registrados. Um arquivo de progresso é mais simples e garante menos. |

Em cada tensão, a pergunta útil é em que condições cada lado vence. A resposta vem de medida no seu conjunto de tarefas.

## Fora do domínio de código

Os projetos de referência deste mapa são quase todos agentes de código. Quem constrói agentes de atendimento, de operação ou de análise encontra questões que o mapa não desenvolve:

- **Verificação sem testes.** O critério de sucesso raramente é executável. O método depende de rubricas, de amostras rotuladas por pessoas e de avaliadores baseados em modelo calibrados contra elas.
- **Múltiplos clientes.** Memória, skills e estado precisam de isolamento por cliente. O envenenamento que se propaga entre usuários é um problema de isolamento antes de ser um problema de memória.
- **Identidade delegada.** O agente age em nome de pessoas com permissões diferentes. A autorização precisa ser avaliada com a identidade de quem pediu, e não com a do agente.
- **Latência percebida.** Há alguém esperando a resposta. Tempo até a primeira resposta e número de passos viram requisitos de produto, e isso altera o equilíbrio com a verificação e com o uso de modelos menores.

Os dez temas continuam válidos nesses domínios. A lista acima serve para o leitor saber onde o mapa está incompleto.

## Conclusão

A engenharia de harnesses reúne inteligência artificial, sistemas distribuídos, engenharia de software, segurança e arquitetura de informação. Seu problema central é converter decisões probabilísticas em operações confiáveis.

O caminho proposto ao pesquisador tem quatro passos:

1. Montar o conjunto de tarefas e o rastreamento antes de qualquer outra coisa.
2. Estudar o núcleo: ciclo de execução, ferramentas, contexto e segurança.
3. Tratar cada tema como um conjunto de perguntas a responder com medidas, sabendo o tamanho de efeito que o seu conjunto consegue distinguir.
4. Investigar as tensões em vez de escolher um lado de antemão.

O critério de qualidade de um harness é a relação entre autonomia, confiabilidade, eficiência e controle, obtida com a menor estrutura que os dados justificam.

## Referências

As publicações estão listadas por autor, título e data. Os endereços foram omitidos, salvo os identificadores do arXiv; todas são localizáveis pelo título.

**Simplicidade e termo**

- Sutton, R. *The Bitter Lesson*. 2019.
- Anthropic (Schluntz, E.; Zhang, B.). *Building effective agents*. Dezembro de 2024.
- OpenAI (Lopopolo, R.). *Harness engineering: leveraging Codex in an agent-first world*. Fevereiro de 2026.

**Avaliação e método**

- Anthropic. *Demystifying evals for AI agents*. Janeiro de 2026.
- Miller, E. *Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations*. 2024. arXiv:2411.00640.
- Jimenez, C. et al. *SWE-bench: Can Language Models Resolve Real-World GitHub Issues?* 2023. arXiv:2310.06770.
- Terminal-Bench, benchmark de tarefas em terminal.
- OpenTelemetry. *Semantic Conventions for Generative AI*.

**Ferramentas e contexto**

- Anthropic (2025a). *Effective context engineering for AI agents*. Setembro de 2025.
- Anthropic (2025b). *Writing effective tools for agents — with agents*. Setembro de 2025.
- Hong, K.; Troynikov, A.; Huber, J. *Context Rot: How Increasing Input Tokens Impacts LLM Performance*. Chroma, 2025.
- Ji, Y. *Context Engineering for AI Agents: Lessons from Building Manus*. Julho de 2025.
- Model Context Protocol, especificação.

**Segurança**

- Willison, S. *The lethal trifecta for AI agents: private data, untrusted content, and external communication*. Junho de 2025.
- Greshake, K. et al. *Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection*. 2023. arXiv:2302.12173.
- Debenedetti, E. et al. *AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents*. 2024. arXiv:2406.13352.

**Memória e concorrência**

- Packer, C. et al. *MemGPT: Towards LLMs as Operating Systems*. 2023. arXiv:2310.08560.
- Yan, W. *Don't Build Multi-Agents*. Cognition, junho de 2025.
- Anthropic (2025c). *How we built our multi-agent research system*. Junho de 2025.
