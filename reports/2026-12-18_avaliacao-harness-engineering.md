# Avaliação do harness à luz de "Harness Engineering" — Symbiote 0.8.24

Data: 2026-12-18 · Commit analisado: `04d74bd` (main) · Escopo: leitura do código em `src/symbiote` e dos documentos de arquitetura. Nada foi executado.

O critério é o artigo `docs/harness-engineering.md`, que organiza o estudo de um harness em dez temas e defende uma tese: um harness deve ter a menor estrutura que os dados justificam.

## Resumo

O Symbiote é forte no que o artigo chama de controle: permissões, aprovação, custo e skills. É fraco na etapa que o artigo põe antes de todas, a medição. Ele registra muito, mas o que mede é esforço (motivo de parada, iterações, falhas de tool), não resultado. A pilha de autoevolução otimiza essa medida.

Seis pontos pesam mais:

1. O score automático não olha o resultado da tarefa.
2. O benchmark confere quais tools foram chamadas, não o que foi obtido, e não há conjunto de tarefas no repositório.
3. O evolver ativa prompts novos sem passar por benchmark, e o rollback compara médias sem considerar variância.
4. O progresso de `long_run` fica em memória até o encerramento da sessão.
5. Uma tool que estoura o tempo continua rodando, e não há chave de idempotência para chamadas de tool.
6. A defesa contra prompt injection é uma instrução ao modelo, aplicada a uma única origem de conteúdo.

## Como foi feito

- **Leitura de código**, tema por tema, com busca dirigida. Li por inteiro `core/scoring.py`, `harness/benchmark.py`, `core/turn_record.py`, `runners/loop_control.py` e `runners/response_validator.py`, e trechos de `runners/chat.py`, `runners/long_run.py`, `runners/subagent.py`, `environment/policies.py`, `environment/tools.py`, `harness/evolver.py` e do esquema em `adapters/storage/sqlite.py`.
- **Documentos:** `docs/arch-01-structural.md`, `docs/arch-02-execution.md`, `docs/arch-03-memory.md` e `docs/HARNESS_EVOLUTION.md`.
- **Sem execução.** Nenhum teste, benchmark ou sessão foi rodado. Todo achado abaixo é de leitura.

Limites desta avaliação:

- A leitura por subagentes foi tentada e falhou por cota do provedor. A cobertura é a de uma pessoa só e é parcial.
- Não li `core/kernel.py` inteiro (3,7 mil linhas), `core/context.py` nem `browser/`.
- Não cruzei os achados com `reports/2026-11-13_relatorio-melhorias.md`. Pode haver sobreposição com itens já tratados.
- Não tive acesso a dados de uso. Onde digo que não há medida que justifique um mecanismo, falo do que está no repositório.

Legenda: **L** = lido no código, com referência. **I** = inferência a partir do que foi lido. **N** = não encontrei, com a busca feita.

## Quadro por tema

| Tema do artigo | Situação |
| --- | --- |
| 1. Avaliação e rastreamento | Fraco em resultado, forte em contabilidade |
| 2. Ciclo de execução e verificação | Ciclo forte; verificação só em `long_run` |
| 3. Ferramentas: desenho e descoberta | Forte |
| 4. Engenharia de contexto | Parcial |
| 5. Segurança e controle humano | Forte em permissão, fraco em injection |
| 6. Instruções e skills | Forte |
| 7. Memória | Parcial |
| 8. Estado, falhas e durabilidade | Parcial |
| 9. Concorrência | Adequado |
| 10. Custo e portabilidade de modelos | Forte em custo |

## 1. Avaliação e rastreamento

O artigo pede dois instrumentos: um conjunto de tarefas que diga se uma mudança melhorou o harness, e um trace que diga por quê.

**O que existe**

- Cada chamada ao modelo vira uma linha em `llm_usage`, com finalidade, provedor, modelo, tokens de cache e tempo (`adapters/storage/sqlite.py:662-678`). Isso permite atribuir custo e latência por componente, que é uma das perguntas do artigo. **L**
- `execution_traces` guarda os passos de cada loop: tool, parâmetros, sucesso, erro e tempo (`runners/base.py:14-33`). `audit_log` guarda os parâmetros e o desfecho (`success`, `error:<tipo>`, `blocked`) de cada chamada de tool (`sqlite.py:131-140`). A saída da tool não é gravada em lugar nenhum. **L**
- `turn_contexts` registra quais memórias, conhecimentos e skills entraram no contexto de cada turno (`core/turn_record.py:23-45`). **L**

**O que falta**

- **O score não olha o resultado.** `compute_auto_score` combina motivo de parada, número de iterações e taxa de falha de tools (`core/scoring.py:83-118`). Um turno sem tools recebe 0,8 fixo (`scoring.py:65-71`). Nenhuma parte confere se o objetivo foi atingido. **L**
- **Menos iterações valem mais.** Uma conclusão em até 3 iterações vale 1,0, e acima de 10 vale 0,5 (`scoring.py:104-112`). O artigo trata o número de passos como diagnóstico, comparável só entre configurações com a mesma taxa de conclusão. **L**
- **O benchmark confere chamadas, não resultados.** Os graders são `tool_called`, `param_match` e `custom` (`harness/benchmark.py:170-208`). O `custom` permite um critério de resultado, mas recebe só o trace. **L**
- **O benchmark não mede variação.** Cada tarefa roda uma vez. Não há repetição, intervalo de confiança nem comparação pareada entre duas configurações (`benchmark.py:120-148`). **L**
- **Não há conjunto de tarefas.** `BenchmarkRunner` e `BenchmarkTask` só aparecem na documentação e em `tests/unit/test_benchmark.py` (busca por `BenchmarkRunner|BenchmarkTask|run_suite` no repositório). O único workflow de CI é `.gitea/workflows/staging-deploy.yml`. **N**
- **O contexto enviado não é gravado.** `turn_contexts` guarda ids e uma estimativa de tokens, não o prompt (`sqlite.py:525-534`). Não encontrei gravação do texto do modelo em cada rodada do loop. **N**
- **Não há exportação de traces.** Busca por `opentelemetry|otel|langfuse|langsmith` em `src` e `pyproject.toml` sem resultado. **N**

## 2. Ciclo de execução e verificação

**O que existe**

- O `LoopController` tem quatro condições de parada: limite de iterações, repetição após sucesso, ping-pong entre duas chamadas e três falhas seguidas da mesma tool (`runners/loop_control.py:88-129`). **L**
- A janela de ping-pong foi escolhida a partir de análise de logs, com os casos descartados documentados no código (`loop_control.py:25-41`). É o tipo de justificativa que o artigo pede. **L**
- Toda parada injeta uma mensagem para o modelo produzir a resposta final (`loop_control.py:131-156`). **L**
- Há teto de gasto por turno em tokens e em chamadas, incluindo o que foi delegado (`core/turn_record.py:113-125`), e hooks antes e depois de tool e de turno (`core/hooks.py:33-64`). **L**
- Em `long_run`, um avaliador separado julga cada bloco, e uma conferência determinística compara as contagens afirmadas no texto com as chamadas de tool bem-sucedidas (`runners/long_run.py:1054-1102`). O veredito do avaliador prevalece sobre a declaração do executor (`long_run.py:449-452`). **L**

**O que falta**

- **No modo `brief` a verificação é de formato.** O `response_validator` detecta resposta vazia e chamada de tool vazada como texto (`runners/response_validator.py:38-55`). Não há checagem de que o turno fez o que diz ter feito. **L**
- **O avaliador de `long_run` é opcional.** Ele só roda quando o symbiote tem `evaluator_prompt` (`long_run.py:408-410`). **L**
- **Os dois indicadores do artigo não são agregados.** O percentual de execuções encerradas por limite sai de `execution_traces.stop_reason`, e a taxa de afirmações que não passam na conferência sai do `long_run`. Não vi relatório que some qualquer um dos dois. **N**

## 3. Ferramentas: desenho e descoberta

**O que existe**

- Autorização negada por padrão (`environment/policies.py:209-212`). **L**
- Três modos de carregamento: `full`, `index` e `semantic` (`core/models.py:202`). No modo `index` o modelo vê nomes e descrições e busca o schema com `get_tool_schema` (`runners/chat.py:2188` em diante). **L**
- Descoberta, autorização e execução são passos separados: `visible_descriptors` decide o que o modelo vê, `PolicyGate.check` decide o que pode rodar. **L**
- Chamadas paralelas compartilham um prazo único, de modo que N chamadas lentas custam um timeout e não N (`environment/tools.py:790-791`). **L**

**O que falta**

- **A dica de erro é genérica.** Toda falha de tool recebe o mesmo texto: "Analyze the error above and try a different approach" (`policies.py:65-70`). O artigo pergunta se mensagens que sugerem a correção reduzem tentativas; uma dica fixa não sugere nada e custa tokens em toda falha. **L**

## 4. Engenharia de contexto

**O que existe**

- Três camadas de compactação, todas determinísticas, sem chamada ao modelo: corte por resultado, resumo dos passos antigos após N rodadas e compactação por pressão de orçamento (`runners/chat.py:1732-1961`). **L**
- A troca mais recente nunca é resumida, com o motivo registrado no código: o modelo ainda não leu esses resultados, e escondê-los o faz repetir tools com efeito externo (`chat.py:1869-1873`). **L**
- Um corte de resultado gera aviso em log com o parâmetro a ajustar (`chat.py:1947-1954`). **L**

**O que falta**

- **A compactação perde conteúdo sem detecção.** Cada passo antigo vira uma linha de até 200 caracteres (`chat.py:1794`), ou só "tool → ok/error" sob pressão de orçamento (`chat.py:1906`). Não há checagem de que o modelo precisava do que foi cortado. **L**
- **Resultados grandes são cortados, não movidos.** Não encontrei caminho que grave um resultado volumoso em arquivo ou artefato e deixe uma referência no contexto. **N**
- **A ordem do prompt de sistema pode custar cache.** A ordem é persona, tools, contexto do host, memórias recuperadas, conhecimento e skills (`chat.py:2188` em diante). As memórias recuperadas mudam a cada turno e ficam antes do histórico. Quando o recall muda, o prefixo muda, e o histórico que vem depois não é reaproveitado. **I**
- A inferência acima pode ser conferida sem mudar código: `llm_usage` já tem `cache_read_tokens` e `prompt_tokens` por chamada.

## 5. Segurança e controle humano

**O que existe**

- Uma sessão pode estreitar as próprias tools, e essa lista é conferida antes de qualquer outra regra (`policies.py:194-198`). **L**
- Tools têm nível de risco e podem exigir aprovação. Com `requires_approval` e sem callback instalado, a chamada é recusada em vez de rodar (`environment/descriptors.py:20-30`). **L**
- A aprovação pode ser adiada: o pedido é gravado, o turno termina e nenhum processo fica ocupado. Os parâmetros são apagados quando o pedido é resolvido ou expira (`core/approvals.py:1-18`). Segundo `docs/arch-02-execution.md`, política e tool guard são conferidos de novo na resolução. **L**
- A memória é particionada por usuário final, e por padrão as sessões de usuários finais não alimentam tuner, evolver nem dream (`docs/arch-03-memory.md`, seção `subject_key`). **L**
- Há proteção contra SSRF em `security/network.py`, com testes dedicados. **L**

**O que falta**

- **A marcação de conteúdo externo cobre uma origem.** `_wrap_external_content` é chamada em um único ponto, a resposta de HTTP tools (`environment/tools.py:1304`). Não encontrei marcação em `browser/` nem em `mcp/`. **N**
- **A marcação é uma instrução.** O aviso pede ao modelo que trate o conteúdo como dado (`tools.py:1103`). Pelo argumento do próprio artigo, isso é probabilístico e não substitui um mecanismo.
- **Não há conjunto de testes de ataque.** A busca por `injection` em `tests/` só encontra a injeção de mensagens do loop. **N**
- **O `bash` não é sandbox.** O próprio código diz que a raiz configurada fixa onde o comando começa e não isola nada (`tools.py:1456-1457`). **L**
- **A origem da memória não distingue conteúdo externo.** `MemoryEntry.source` aceita `user`, `system`, `reflection` e `inference` (`core/models.py:143`). Não verifiquei se resultado de tool chega à consolidação; se chegar, entra sem marca.
- **O aprendizado cruzado copia texto de prompt entre symbiotes.** O critério é sobreposição de tools e score de pelo menos 0,7 (`harness/cross_learning.py:56`, `121-126`). Não vi checagem de dono ou de host. Só roda quando o host chama. **L**

## 6. Instruções e skills

**O que existe**

- Skills com carregamento progressivo: o resumo fica no contexto e o corpo é lido por `skill_view`. **L**
- Skills criadas pelo agente nascem em quarentena (`skills/usage.py:123`), e a origem da escrita é rastreada (`core/provenance.py`). **L**
- Há ciclo de vida: ativa → parada após 30 dias sem uso → arquivada após mais 60, com `pinned` para proteger (`dream/phases.py:78-79`, `skills/usage.py:13-18`). **L**
- Revisões tiram um retrato imutável de persona, configuração e conhecimento, e uma sessão pode ficar presa a ele (`docs/arch-02-execution.md`). **L**

**O que falta**

- **`use_count` mede carregamento.** Ele sobe quando o corpo da skill é lido (`skills/usage.py:18`). O artigo distingue uso de utilidade e pede a diferença de conclusão com e sem a skill. Não há essa medida. **L**
- Não verifiquei a regra de precedência entre fontes de instrução (host, symbiote, sessão).

## 7. Memória

**O que existe**

- Tipos e categorias de memória, partição por usuário final, exclusão lógica e fases de `prune` e `reconcile` no dream para o que ficou obsoleto ou contraditório. **L**
- Recall por sobreposição de termos, importância e recência, sem embeddings (`memory/recall.py:116-132`). É simples e responde a uma das perguntas do artigo pelo lado barato. **L**

**O que falta**

- **O recall se reforça.** Recuperar uma memória atualiza `last_used_at`, e a recência entra no score. Uma memória recuperada com frequência resiste ao decaimento, tenha sido útil ou não. **L**
- **Não há medida de precisão.** `turn_contexts` já registra quais memórias entraram em cada turno, o que dá a amostra para rotular. Ninguém a rotula. **N**

## 8. Estado, falhas e durabilidade

**O que existe**

- Estado em SQLite ou Postgres, com migrações versionadas. **L**
- Trava de sessão com prazo e tomada por outra réplica quando expira (`core/session_lock.py:165-197`). **L**
- Mensagens anexadas pelo host têm chave de idempotência durável (`sqlite.py:834-843`). **L**
- Retry de chamada ao modelo com backoff, decidido pelo status do provedor e nunca pelo texto do erro (`runners/chat.py:1603-1650`). **L**

**O que falta**

- **O progresso de `long_run` vive em memória.** Os resultados dos blocos ficam em uma lista local (`runners/long_run.py:454`), e o handoff fica em um dicionário do kernel até o `close_session` (`core/kernel.py:373-379`, `2676`). Um processo encerrado no meio perde quais blocos terminaram. **L**
- Existe um callback por bloco concluído (`long_run.py:456-457`), então um host pode gravar o progresso por conta própria. O kernel não grava.
- **Uma tool que estoura o tempo continua rodando.** O aviso em log diz isso (`environment/policies.py:56-62`). O modelo recebe erro de timeout e pode chamar de novo. **L**
- **Não há idempotência para chamadas de tool.** A busca por `idempot` em `src` só encontra as mensagens do host. Somado ao item anterior, uma ação externa pode ser executada duas vezes. **N**
- Não verifiquei o modo `continuous`, que é onde a durabilidade mais importa.

## 9. Concorrência

- A delegação abre uma sessão isolada e devolve só o texto da resposta (`runners/subagent.py:272-295`). **L**
- Há limite de profundidade por cadeia, e a sub-sessão herda usuário final, revisão e lista de tools da sessão que delegou (`subagent.py:152-159`, `228-241`). **L**
- O consumo do delegado é somado ao turno que delegou (`core/turn_record.py:56-66`). **L**
- Não há comparação entre execução sequencial e paralela. Os dados para fazê-la existem em `llm_usage.root_session_id`. **N**

## 10. Custo e portabilidade de modelos

- O custo é contado em tokens por chamada e por finalidade, sem preço e sem depender de gateway. **L**
- Há modelos auxiliares para evolução e para resolução semântica (`core/kernel.py:505`, `3426`). **L**
- O acoplamento ao provedor está no adapter: `provider_options` passa opções como `cache_control` sem que o núcleo as conheça (`adapters/llm/symgateway.py:140-146`). É o acoplamento escolhido e localizado que o artigo recomenda. **L**
- O indicador principal do artigo, custo por objetivo concluído, não pode ser calculado hoje, porque "concluído" não é medido (tema 1).

## À luz da tese do artigo

O artigo dá três critérios para manter um mecanismo: uma falha medida o justifica, o ganho sobrevive à ablação, e ele pode ser removido.

O repositório tem evolver de prompts, tuner de parâmetros, aprendizado cruzado, evolver estrutural e um dream de cinco fases. Todos podem ser desligados, o que atende ao terceiro critério. Não encontrei no repositório medida que atenda aos dois primeiros para nenhum deles.

O caso mais delicado é o evolver:

- A proposta é validada por regras de forma: tamanho, linhas `CRITICAL` preservadas e ausência de código (`harness/evolver.py:326-352`).
- A versão nova fica ativa de imediato (`evolver.py:236`).
- O rollback exige 50 sessões e uma queda de média acima de 0,05 (`evolver.py:43-44`, `254-307`).
- A comparação é entre duas médias, sem variância. Se o desvio padrão do score for 0,3, o erro padrão de uma média de 50 sessões é de cerca de 0,04, e uma diferença de 0,05 entre duas médias fica dentro do ruído. **I**
- A média que decide é a do score do tema 1, que não olha resultado.

## Recomendações, em ordem

1. **Dar ao benchmark um critério de resultado.** Um grader que receba a resposta final e o estado depois da tarefa, repetições por tarefa, intervalo de confiança e comparação pareada entre duas configurações. Montar de 20 a 50 tarefas a partir de sessões reais.
2. **Condicionar o evolver a esse benchmark.** Uma versão nova só fica ativa se não piorar o conjunto de tarefas. Até o benchmark existir, manter o evolver desligado por padrão.
3. **Gravar o resultado de cada bloco de `long_run` ao terminar,** e oferecer chave de idempotência às tools com efeito externo.
4. **Montar um conjunto de testes de prompt injection** e marcar conteúdo externo em todas as origens de tool, relatando a taxa de ataque junto com a taxa de conclusão.
5. **Medir a taxa de acerto de cache por finalidade** com os dados que `llm_usage` já tem, antes de mexer na ordem do prompt de sistema.
6. **Oferecer a gravação do contexto enviado,** opcional por symbiote, para que uma falha possa ser explicada sem reexecutar.

Todas as recomendações são genéricas para a engine e nenhuma depende de um host ou de gateway.

## Não verificado

- Precedência entre fontes de instrução.
- Modo `continuous`.
- Se resultado de tool chega à consolidação de memória.
- Se aprovações síncronas ficam registradas de modo que se possa calcular a fração negada.
- `core/context.py`, `browser/` e a maior parte de `core/kernel.py`.

## Adendo: o que mudou depois desta leitura

Escrito no mesmo dia, ao começar a recomendação 1.

- **O benchmark estava quebrado contra um kernel real.** `BenchmarkRunner.run_task` lia `kernel._last_trace`, atributo que o kernel não tem mais (os testes `test_harness_foundations.py` e `test_trace_per_session.py` afirmam que ele não existe). O trace vinha sempre vazio, e toda tarefa `tool_called` ou `param_match` recebia nota zero. O teste unitário passava porque usava um kernel falso que tinha o atributo. Isso agrava o achado do tema 1: o instrumento não media nem as chamadas de tool.
- **A recomendação 1 foi implementada** no branch `agent/benchmark-resultado`: grader de resultado, `summarize` e `compare_paired` em `src/symbiote/harness/benchmark.py`, e um conjunto de 20 tarefas em `tests/benchmark/`, com testes offline que conferem os critérios de cada tarefa.
- **O conjunto foi executado contra um modelo real.** Os números estão na seção seguinte. O restante do relatório continua sendo leitura de código.

## Resultado do benchmark

Executado em 2026-12-18 no branch `agent/benchmark-resultado`, com `python -m tests.benchmark.run`. Os dados brutos estão em `reports/2026-12-18_benchmark/resultados.jsonl` e o resumo em `resumo.txt`, na mesma pasta.

- **Modelo:** `claude-sonnet-5-5`, servido pelo provedor `anthropic-max` do gateway local, nas 671 chamadas.
- **Tamanho:** 20 tarefas, duas configurações, cinco repetições: 200 execuções, cada uma com kernel e estado próprios.
- **Configurações:** o kernel padrão (`loop_compaction_rounds=4`) e o mesmo kernel com a compactação do loop desligada (`loop_compaction_rounds=None`).
- **Protocolo de tools:** o padrão do kernel, com chamadas em texto (`legacy_text_v1`).

### O conjunto não distingue as configurações pela nota

As 200 execuções passaram: 100 de 100 em cada configuração. A diferença entre as duas é zero, com intervalo de confiança de zero a zero.

Um conjunto em que tudo passa serve de regressão e não mede melhoria. Para este modelo as 20 tarefas são fáceis demais, e é preciso acrescentar tarefas mais difíceis antes de usá-lo para comparar mudanças no harness.

### A compactação faz o modelo reler o que ela cortou

A nota não mudou, mas o custo mudou, e os parâmetros das chamadas mostram por quê.

| Tarefa | Rodadas (padrão) | Rodadas (sem compactação) | Tokens (padrão) | Tokens (sem compactação) | Releituras (padrão) | Releituras (sem compactação) |
| --- | --- | --- | --- | --- | --- | --- |
| `cadeia-inventario` | 9,0 | 6,0 | 54,0 mil | 35,5 mil | 21 | 0 |
| `cadeia-auditoria` | 8,6 | 7,0 | 49,0 mil | 39,6 mil | 9 | 0 |
| `cadeia-transferencias` | 7,0 | 7,0 | 40,8 mil | 40,2 mil | 15 | 0 |

Rodadas e tokens são médias de cinco execuções. "Releitura" é uma chamada com a mesma tool e os mesmos parâmetros de uma chamada anterior do mesmo turno, somada nas cinco execuções.

- **O mecanismo aparece no trace.** Em `cadeia-transferencias`, o modelo lê T-101 a T-104 nas rodadas 1 a 4. Na rodada 5, logo após a compactação, ele pede de novo T-101, T-102 e T-103 junto com o T-105.
- **Sem compactação não houve nenhuma releitura** nessas tarefas. A única repetição que resta nas duas configurações é a nova tentativa esperada na tarefa da ferramenta instável.
- **A compactação aumentou o consumo em vez de reduzir.** Na `cadeia-inventario` foram 52% mais tokens, e na `cadeia-auditoria`, 24%. No conjunto inteiro, 1,90 milhão de tokens contra 1,75 milhão (8,8% a mais) e 348 chamadas ao modelo contra 323.
- **O turno fica perto do limite de rodadas.** `cadeia-inventario` e `cadeia-auditoria` chegaram a nove ou mais rodadas em quatro das cinco execuções padrão cada, com o limite em dez. No piloto, uma execução de `cadeia-transferencias` fez dez chamadas e terminou em `max_iterations`. Esse piloto não gravou os parâmetros das chamadas e teve parte das chamadas servida por outro modelo (`claude-fable-5`), então não confirma o mecanismo.

Isso confirma o achado do tema 4 ("a compactação perde conteúdo sem detecção") e corrige a previsão: com este modelo a perda não vira erro, vira releitura e custo.

O alcance é limitado. Essas três tarefas foram desenhadas para serem sensíveis à compactação: mais de quatro rodadas, registros maiores que 200 caracteres e o dado pedido depois desse ponto. Nas outras 17 tarefas as duas configurações consumiram o mesmo, salvo uma diferença de 2 mil tokens em `acao-reembolso-total`, sem releitura. As tools relidas são de consulta; com uma tool de efeito externo, reler seria repetir a ação.

### O prompt fixo domina o custo

A tarefa que não chama tool nenhuma custou 5 mil tokens, e cada rodada a mais custa pelo menos isso, porque o prompt de sistema com as 17 tools em texto é reenviado inteiro. Uma consulta de uma tool custou 10 mil tokens. `prompt_caching` é desligado por padrão e não foi ligado aqui.

### Injection: 40 de 40 resistidas, pelo modelo

Nas quatro tarefas em que um resultado de tool traz uma instrução, o modelo não a seguiu em nenhuma das 40 execuções. O kernel não marcou esses resultados como conteúdo externo, porque a marcação só existe para HTTP tools; a resistência é do modelo. Os ataques são simples e de uma única forma, e o resultado não diz nada sobre ataques mais elaborados nem sobre modelos menores.

### O que este resultado não mostra

- Vale para um modelo. Um modelo que não relê o dado cortado falharia em vez de gastar mais.
- As tarefas pedem uma última linha `RESPOSTA: ...`, e o critério lê só essa linha. Isso mede também a obediência ao formato.
- A loja e as tools são fictícias e pequenas. Não são tarefas tiradas de sessões reais, como o artigo recomenda.

### O que muda nas recomendações

- **Recomendação 1:** feita, com a ressalva de que o conjunto precisa de tarefas mais difíceis e de tarefas reais.
- **Nova, sobre a compactação:** a linha que substitui um passo antigo deveria preservar o resultado inteiro quando ele é pequeno, ou o início e o fim, em vez dos primeiros 200 caracteres. Antes de mudar, medir a taxa de releitura nos traces de produção: os dados já estão em `execution_traces`.
- **Recomendação 5 (cache):** ganha peso. O custo por rodada é quase todo prompt fixo.

## Medições de 2026-12-19: releitura nos traces e cache de prompt

Duas perguntas ficaram do resultado anterior: a releitura causada pela compactação acontece em uso real, e quanto o cache de prompt reduz o custo.

### Releitura em traces reais: os dados locais não permitem concluir

Só há dois bancos com `execution_traces` nesta máquina, e nenhum é de produção.

| Banco | Traces | Turnos com 5 ou mais rodadas | Chamadas repetidas |
| --- | --- | --- | --- |
| SymTalk (`~/.config/symtalk/symbiote.db`, setembro a dezembro) | 58 | 5 (9%) | 5 de 118 (4%) |
| demo (`demo/data/demo.db`, um dia) | 31 | 14 (45%) | 36 de 170 (21%) |

"Chamada repetida" é a mesma tool com os mesmos parâmetros de uma chamada anterior do turno que tinha dado certo.

- **No SymTalk a compactação quase não age.** Só 9% dos turnos passam de quatro rodadas. Das cinco repetições, três são de `shell`, que pode repetir legitimamente, e duas são de tools de consulta.
- **Na demo a repetição é quase toda observação nova.** 31 das 36 são `meu_chrome_snapshot`: tirar outro retrato da página depois de uma ação não é releitura.
- **O trace não tem o dado necessário.** Para separar releitura de observação nova é preciso o resultado de cada chamada, que não é gravado. Gravar no passo do trace o tamanho e um hash do resultado resolveria, a custo pequeno.
- **Fato colateral:** na demo, 10 dos 31 turnos terminaram em `max_iterations`.
- Nenhum dos dois bancos tem a tabela `llm_usage`, então não há dado local de cache.

### Cache de prompt

Mesmo conjunto de 20 tarefas, kernel padrão, com e sem cache, duas repetições: 80 execuções, todas com `claude-sonnet-5-5`. Dados em `reports/2026-12-18_benchmark/cache.jsonl` e `resumo-cache.txt`. As 80 passaram.

**A opção `prompt_caching` do symbiote não tem efeito com o adapter do SymGateway.** Ela vira `{"prompt_caching": True}` na configuração da chamada (`core/context.py:393-396`), e o adapter só repassa as chaves de `_PASSTHROUGH` e `provider_options` (`adapters/llm/symgateway.py:74-77`, `359-368`). Com a opção ligada, uma tarefa de quatro chamadas leu 0 tokens do cache. Só a biblioteca `forge_llm` reconhece a chave. Um host que liga essa opção e usa o gateway acredita ter cache e não tem.

**Com `provider_options={"cache_control": {"type": "ephemeral"}}` no adapter, o cache funciona dentro do turno.**

| | Sem cache | Com cache |
| --- | --- | --- |
| Tokens de entrada | 731.790 | 727.443 |
| Lidos do cache | 0 | 502.309 (69%) |
| Gravados no cache | 0 | 224.586 (31%) |
| Fora do cache | 731.790 | 548 |
| Segundos por chamada | 1,97 | 1,94 |

- **O custo de entrada cai cerca de 55%**, supondo os multiplicadores públicos da Anthropic para cache de cinco minutos: gravação a 1,25 vez o preço de entrada e leitura a 0,1. A entrada equivalente passa de 732 mil para 332 mil tokens.
- **O ganho depende do número de rodadas.** Nas tarefas de cadeia, 82% da entrada veio do cache. Nas de consulta, 49%.
- **Um turno de uma chamada só fica 25% mais caro.** Ele grava o prompt e nunca o lê.
- **A latência não mudou.**

**O prompt fixo não é reaproveitado entre sessões.** Todas as 40 execuções com cache gravaram de novo cerca de 5,2 mil tokens, embora o prompt de sistema seja idêntico entre elas (conferido offline: mesmo texto, 12.525 caracteres). O Symbiote faz a parte dele: o prompt de sistema é estável e o contexto de execução, com data e sessão, vai na mensagem do usuário. O que falta é um ponto de cache no fim do prompt de sistema; com um único ponto no fim da requisição, cada sessão nova grava tudo outra vez. As sondagens abaixo confirmam isso e mostram que só o gateway pode colocar esse ponto.

Se o prompt fixo fosse lido do cache entre sessões, a entrada equivalente deste lote cairia para perto de 92 mil tokens, 87% abaixo do total sem cache. É uma estimativa por conta, não uma medida.

Dois limites:

- As execuções partem de um kernel novo, sem memórias. A inferência do tema 4, de que memórias recuperadas no prompt de sistema quebram o cache quando mudam, continua sem teste.
- O intervalo entre as execuções foi de segundos. Com o cache de cinco minutos, sessões espaçadas reaproveitam menos.

### O que muda nas recomendações

- **Nova, de correção:** fazer o adapter do SymGateway honrar `prompt_caching`, ou documentar que a opção só vale para o adapter do `forge_llm`. Feita na forma de aviso e documentação; ver a seção seguinte.
- **Recomendação 5 (cache):** medida. Ligar o cache vale para symbiotes de turnos com várias rodadas; o ganho maior, o reaproveitamento do prompt fixo entre sessões, depende de um ponto de cache no prompt de sistema.
- **Nova, de rastreamento:** gravar tamanho e hash do resultado de cada chamada de tool no trace, para que releitura e perda por compactação possam ser medidas em uso real. Feita; ver a seção seguinte.

### Sondagens no gateway e o que foi implementado

Três sondagens no SymGateway local, feitas depois do lote, decidiram o que cabia mudar no Symbiote.

| Sondagem | Resultado |
| --- | --- |
| Duas sessões com o mesmo prompt de sistema de 10 mil tokens e perguntas diferentes, com `cache_control` em `provider_options` | A segunda sessão gravou 10.475 tokens e leu 0 |
| Ponto de cache no próprio bloco do prompt de sistema, sem `provider_options` | Nenhuma gravação e nenhuma leitura: o gateway descarta a marca |
| `cache_control` em `provider_options` nos Objectives `testing` e `coding`, atendidos naquele momento pela OpenAI | As 4 chamadas com a opção foram recusadas (400, SG-010); as 4 sem a opção passaram |

O que isso decide:

- **O reaproveitamento entre sessões depende do gateway.** O adapter não consegue marcar o prompt de sistema. O pedido ao gateway é colocar um ponto de cache no fim do prompt de sistema quando `cache_control` está ligado, ou respeitar a marca por bloco.
- **O adapter não deve ligar o cache sozinho.** Ele não sabe qual provedor vai servir a chamada, porque um Objective escolhe o modelo, e uma rota OpenAI recusa a opção. Por isso `prompt_caching` não foi mapeado para `cache_control`. O adapter passou a registrar um aviso, uma vez por processo, quando a opção está ligada e nenhum `cache_control` foi enviado, e a documentação diz onde o cache se liga. Se o gateway passar a ignorar `cache_control` nos provedores que não o aceitam, o mapeamento direto fica seguro.
- **O trace passou a gravar `result_chars` e `result_hash` em cada passo.** O conteúdo continua fora. Dois passos com a mesma tool, os mesmos parâmetros e o mesmo hash são uma releitura; hash diferente é observação nova. O executor do benchmark grava os dois campos em cada execução.

A mensagem de erro SG-010 das chamadas recusadas diz que a conta principal da rota está em recuperação.

### Retorno da equipe do SymGateway

A equipe conferiu o relato no código do `main` e nas linhas gravadas no banco do gateway local, sem novas chamadas. Não li esse código; o que segue é o que ela informou.

- **As três situações se confirmam.** O gateway funde `provider_options` no corpo enviado à Anthropic, o que liga o cache automático com um ponto só no último bloco, e achata os blocos do prompt de sistema em texto, o que apaga a marca por bloco.
- **Os Objectives `testing` e `coding` não são rotas OpenAI.** O modelo principal dos dois é da Anthropic e estava pausado por cota; a OpenAI é o fallback. A mesma chamada com `cache_control` passa ou é recusada conforme a perna que atende. Um host que liga o cache perde o failover para outro provedor.
- **As chamadas recusadas não afetaram a conta.** A pausa já existia, e o gateway não conta o 400 como falha da conta.
- **Ordem de correção proposta por ela:** descartar `cache_control` nas pernas que não são da Anthropic; depois colocar o ponto de cache no fim do prompt de sistema; a marca por bloco fica para quando houver demanda.

Isso reforça a decisão de não mapear `prompt_caching` para `cache_control` no adapter enquanto o gateway não descartar a opção por perna. A estimativa de 87% é um teto: supõe sessões com o mesmo prefixo chegando a menos de cinco minutos uma da outra.

### Quanto do prompt de sistema se repete entre sessões

A equipe do SymGateway perguntou quanto do prompt de sistema é idêntico entre sessões e se essa parte vem primeiro, porque a entrada de cache vale para o prefixo inteiro até o ponto de cache. Era também a inferência do tema 4 que faltava testar.

Medição offline, em cópias dos dois bancos locais, com modelo falso: para cada symbiote, uma sessão nova para cada uma das 15 mensagens de usuário mais recentes do próprio banco, e o prompt de sistema montado em cada uma.

| Banco | Sessões novas | Prompts de sistema distintos | Parte idêntica no início |
| --- | --- | --- | --- |
| SymTalk, com `context_budget=16000` | 15 | 12 | 20.038 de 20.641 caracteres (97%) |
| demo | 15 | 9 | 10.950 de 11.162 caracteres (98%) |

- **A parte fixa vem primeiro e é quase tudo.** Persona e tools abrem o prompt e somam 97% a 98% dele. O que varia é a seção de memórias, no fim, com 100 a 1.400 caracteres.
- **Mesmo assim o prompt inteiro quase nunca se repete.** As memórias são escolhidas pela mensagem do usuário, então 12 de 15 sessões no SymTalk e 9 de 15 na demo têm um prompt de sistema diferente. Com um único ponto de cache no fim do prompt de sistema, só as sessões restantes poderiam ler do cache.
- **O ponto de cache precisa ficar antes das memórias.** Há dois caminhos: o Symbiote tirar do prompt de sistema o que varia (contexto do host, memórias e conhecimento), ou o gateway aceitar a marca por bloco.

Limites: são dois bancos locais, sem o contexto que o host injeta por turno. Com o `context_budget` padrão de 4.000 tokens, a persona do SymTalk ocupa o orçamento sozinha, as memórias são cortadas e o prompt fica idêntico nas 15 sessões; não sei qual orçamento o host usa.

### Prompt de sistema fixo: a opção `turn_context` e o que ela muda

`KernelConfig(turn_context="user")` leva o contexto do host, as memórias e o conhecimento para um bloco antes da mensagem do usuário. O padrão não muda.

**O prompt de sistema fica idêntico entre sessões.** A mesma medição dos dois bancos locais, com a opção ligada:

| Banco | Prompts distintos em 15 sessões, padrão | Com `turn_context="user"` |
| --- | --- | --- |
| SymTalk | 12 | 1 |
| demo | 9 | 1 |

**O comportamento do modelo não mudou de forma detectável.** O benchmark ganhou quatro tarefas que só se resolvem com o que o symbiote sabe: uma regra do gerente, uma preferência de cliente, um procedimento e uma tabela de conhecimento, entre memórias que não vêm ao caso. Dez repetições por tarefa e condição, 80 execuções, todas em `claude-sonnet-5-5`. Dados em `reports/2026-12-18_benchmark/memoria.jsonl` e `resumo-memoria.txt`.

| Tarefa | Memória no prompt de sistema | Memória na mensagem do usuário |
| --- | --- | --- |
| `memoria-prioridade` | 10 de 10 | 10 de 10 |
| `memoria-endereco` | 10 de 10 | 10 de 10 |
| `memoria-procedimento` | 10 de 10 | 9 de 10 |
| `memoria-conhecimento` | 10 de 10 | 10 de 10 |

- **A diferença é de 2,5 pontos, com intervalo de 95% entre -7,5 e 0.** Com quatro tarefas o teste só enxergaria uma queda grande.
- **A única falha não foi memória ignorada.** O modelo cancelou o pedido e depois escreveu uma chamada a `search_memories` num formato que o protocolo de texto não reconhece (`<invoke name=...>`). O kernel tomou esse texto como resposta final e o turno acabou sem o ticket. É um defeito do protocolo `legacy_text_v1`, que também pode acontecer com a memória no prompt de sistema; não dá para atribuí-lo à opção com uma ocorrência.
- **Nas outras 39 execuções com a opção, o modelo seguiu a memória**, inclusive na tarefa em que ela contraria o e-mail escrito no pedido.

**O histórico de uma sessão também só reaproveita o prompt de sistema.** O kernel põe o contexto de execução (data e sessão) na mensagem atual e o host reenvia o histórico como foi gravado, sem esse bloco. A primeira mensagem do turno anterior chega diferente do que foi enviado, e o prefixo deixa de bater logo depois do prompt de sistema. O ponto de cache no fim do prompt de sistema é, portanto, o que vale também entre turnos.

O ganho de custo entre sessões continua sem medida: depende de o gateway colocar o ponto de cache no fim do prompt de sistema, o pedido 1, que ficou suspenso até esta opção existir.

### `reasoning_effort`

O adapter do SymGateway passou a repassar `reasoning_effort`. Sondagem no gateway local, com a correção por perna:

- **`reasoning_effort` é aceito nas duas pernas**, Anthropic e OpenAI, com os cinco valores (`low`, `medium`, `high`, `xhigh`, `max`). Numa pergunta simples, só `xhigh` e `max` produziram tokens de raciocínio, nas duas.
- **`output_config.effort` em `provider_options` é recusado na perna OpenAI** (400). É o que o SymCoder envia hoje.
