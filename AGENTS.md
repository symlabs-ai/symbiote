# Symbiote

O portão de CI do Gitx está desligado neste repositório. Após integrar,
confira o veredito do commit no workflow de staging do Gitea Actions. Veja os
[ambientes e o fluxo de deploy](INFRA.md).

<!-- BEGIN GITX — gerado por 'gitx init', não edite à mão -->
<!-- gitx:doutrina=ff3b0c48 -->

## Fluxo de git — obrigatório (gitx)

1. **Nunca implemente direto na branch principal** nem na worktree central do
   repositório. Todo trabalho começa com `gitx new`.
2. **Abertura e fechamento de trabalho passam pelo gitx**: `gitx new` abre,
   `gitx land --wait` fecha. Nada de `git push`, nada de worktree criada à mão.

Este repositório coordena vários agentes em paralelo com o **gitx**:

> 1 agente = 1 worktree = 1 branch. Ninguém dá push; todos dão `land`.

```bash
gitx new <tarefa>          # worktree .worktrees/<tarefa>/ + branch agent/<tarefa>
cd .worktrees/<tarefa>     # trabalhe SEMPRE dentro da sua worktree
# ... editar, testar, git add/commit normalmente ...
gitx land --wait           # entrega e espera o desfecho (recomendado)
```

`gitx land` não pusha: ele declara "está pronto" e entra na fila. Um trem de
integração junta os lands de todos, rebaseia em ordem e faz **um único push**
— um CI por lote em vez de um por agente.

Regras invioláveis:

- **Nunca** rode `git push` nem `git push --force`.
- **Nunca** mexa na worktree ou na branch de outro agente.
- `gitx flush`, `hold` e `resume` são do operador humano, não seus.
- Em entrega **alheia**, nenhum verbo é seu: `eject`, `giveup` e `resolve` de
  entrada dos outros, jamais. Na **sua** entrega: commitou depois do land?
  **relande da mesma worktree** — a entrega na fila é atualizada (mesmo
  número), sem eject; desistiu dela? `gitx eject` a retira da fila; e o
  `giveup` da sua segue a doutrina do `await` (só com o log dizendo que a
  falha é sua).
- Não apague sua worktree à mão; o gitx remove após integrar.
  Pasta em uso fica com limpeza pendente: saia dela; `tick` e o próximo `new`
  tentam novamente quando for seguro. `status` mostra o motivo da preservação.

O land é recusado se a worktree tiver alteração não commitada, se o rebase
sobre o destino conflitar ou se os checks de `pre_admit` falharem.

Se houver `[checks].train` no `gitx.toml`, o trem valida a árvore integrada
antes do push. Uma violação introduzida pela entrega pode ejetá-la com o
diagnóstico no `EJETADO.md`. Falha de execução ou timeout segura o push e
preserva as entregas a bordo na fila. Consulte `gitx status` para o motivo.

**Termine a tarefa com `gitx land --wait`**: ele bloqueia até a entrega ser
integrada ou ejetada, e o código de saída diz o que aconteceu.

| saída | significado | o que fazer |
|-------|-------------|-------------|
| 0 | integrada e no destino | tarefa concluída |
| 3 | **ejetada** (conflito ou check do trem) | ler `EJETADO.md` na sua worktree, corrigir, commitar, `gitx land --wait` de novo — **na mesma worktree**: é o bilhete que liga a retomada à ejeção e a fecha quando você integrar |
| 4 | tempo esgotado, ainda na fila | avisar o humano; não é falha sua |

**Integrou? Espere o veredito: `gitx await <número da entrega>`.** O push não
é o fim — a CI julga o lote ~20 minutos depois, e é o veredito que diz se a
entrega ficou de pé. O await sai `0` (validada — só então a tarefa está
concluída), `5` (vermelho e você entre os suspeitos: leia o log da CI; sendo
falha SUA, `gitx giveup` na sua entrega, conserte e relande; não sendo, não
faça nada — a remediação automática cuida; NUNCA dê giveup em entrega dos
outros), `3` (devolvida durante a espera: leia o `ENCALHADO.md`) ou `4`
(sem veredito no prazo: relate ao humano).

Depois de integrar, uma entrega ainda pode ser **revertida do destino** pelo
operador (`gitx giveup`) quando quebra a CI e o conserto ia parar a fila. Você
descobre por um `ENCALHADO.md` na sua worktree, que volta a existir com o seu
trabalho de pé. Conserte ali mesmo e rode `gitx land` de novo — **na mesma
worktree**. Se decidir que aquela abordagem não volta, avise o humano com o
número da entrada: ela não encerra sozinha.

**Portão vermelho segura todo o repositório.** Se o `gitx status` disser que o
portão está vermelho, **avise o humano no seu relato** — mesmo que o vermelho
não seja seu. Nada escala sozinho: enquanto durar, nenhum trem parte, e quem
landou fica na fila. Diga há quanto tempo e quais suspeitos a tela nomeia; se
um deles for seu, diga isso primeiro. A saída é do operador (consertar, ou
`gitx giveup` na entrega culpada), nunca sua.

**Identifique-se.** `gitx new` e `gitx land` recusam entregar sem saber quem é
você. Quase sempre descobrem sozinhos pelo ambiente; se pedirem, responda com
`export GITX_AGENT=<seu-nome>` (ou `--como <seu-nome>`). Sua worktree pode sumir na
integração e sua sessão morre, mas a entrada na fila fica — e uma pendência sem
dono trava a fila sem que ninguém saiba a quem cobrar. Use o mesmo nome em todas
as suas worktrees.

**"em voo" é trabalho a caminho da fila.** A lista de worktrees que ainda não
landaram não inclui ejetada, encalhada, resgate nem casca — cada uma tem seção
própria no `gitx status`. Não chame de "em voo" o que está numa delas.

**Ao relatar, chame a entrega como o gitx a chama**: `#124 agent/<tarefa>`, o
handle que sai no `gitx status` e no `land --wait`. Não é o número da sua
tarefa — se você disser "a 0156" e a fila a chamar de 124, quem for conferir no
status não acha. Numeração é por repositório: diga também qual.

Sem `--wait` o land só enfileira: você não fica sabendo se entrou. Nunca
declare a tarefa concluída sem ter visto saída 0.

**Documentos numerados:** se houver `[sequences.<nome>]` no `gitx.toml`,
reserve antes de criar: `gitx sequence reserve <nome> --key <documento>`.
A mesma chave na mesma worktree devolve o mesmo número; use outra chave
para outro documento. Não escolha `max + 1` localmente. A reserva exige o
remoto, sobrevive a ejeção/reland e nunca recicla números abandonados.
O `land` confere a reserva dos identificadores novos; o trem barra números
duplicados no resultado integrado. Sem namespace configurado, siga a
convenção existente do projeto. Detalhes na skill `gitx-workflow`.

Se o `gitx.toml` deste repositório tem `cut = true` em `[version]`, **o trem
corta a versão sozinho**: não bumpe à mão e escreva a nota do changelog em
`changelog.d/<sua-tarefa>.md`, nunca no topo do `CHANGELOG.md` — dois agentes
editando a mesma linha do mesmo arquivo é ejeção garantida. Publicar release é
`gitx tag`, nunca `git tag && git push`.

`gitx status` mostra fila, trem, janela, inventário de worktrees, ejetadas e a
seção `encalhado`, que é o trabalho que existe fora do destino e não tem trem
indo buscar.
Doutrina completa: `.agents/skills/gitx-workflow/SKILL.md`.

<!-- END GITX -->
