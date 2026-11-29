---
name: gitx-workflow
description: Fluxo de trabalho obrigatório com git neste repositório — múltiplos agentes em paralelo via gitx (worktrees isoladas + trem de integração). Use SEMPRE que for criar branch, commitar, integrar ou fazer push de qualquer mudança.
---

# Fluxo gitx — como este repositório integra trabalho

Este repositório usa o **gitx**, um orquestrador que coordena vários agentes
trabalhando em paralelo. A filosofia em uma linha:

> **1 agente = 1 worktree = 1 branch. Ninguém dá push; todos dão `land`.
> Um trem integra tudo de uma vez.**

## Regras invioláveis

1. **NUNCA rode `git push`.** O trem integra o trabalho das worktrees
   em um único push.
2. **NUNCA trabalhe direto na branch principal** nem na worktree central do
   repositório. Todo trabalho começa com `gitx new`. Antes de montar cada
   trem, o gitx sincroniza a branch de destino na raiz; o que estiver solto
   lá atrapalhando é **recusado** — movido para uma worktree
   `.worktrees/resgate-<data>`, com um `RESGATADO.md` explicando como
   reentregar. Nada se perde, mas aquele trabalho não entra em trem nenhum
   até passar por `gitx land`.
3. **NUNCA faça checkout da branch de outro agente** nem mexa em worktree
   que não é sua (`.worktrees/<outro-nome>/`).

## Fluxo normal de uma tarefa

```bash
gitx new minha-tarefa        # cria worktree .worktrees/minha-tarefa/ + branch agent/minha-tarefa
cd .worktrees/minha-tarefa   # trabalhe SEMPRE dentro da sua worktree
# ... edite, teste, commite normalmente (git add/commit à vontade) ...
gitx land --wait             # entrega e espera até saber se entrou
```

`gitx land` **não é push**. Ele declara "meu trabalho está pronto" e coloca
sua branch na fila. Um trem de integração junta os lands de todos os agentes,
rebaseia em ordem e faz **um único push** (= um único CI). Você não controla
o momento do push — e não precisa: é responsabilidade do gitx.

## Termine com `--wait` e leia o código de saída

Sem `--wait`, o land só enfileira: o comando volta na hora e você não fica
sabendo se sua entrega foi integrada ou rejeitada. Com `--wait`, o gitx
bloqueia até haver desfecho e responde pelo código de saída:

| saída | significado | o que fazer |
|---|---|---|
| `0` | integrada — está no destino | tarefa concluída |
| `3` | **ejetada** — conflito ou check do trem | corrigir e entregar de novo |
| `4` | tempo esgotado, ainda na fila | avisar o humano; não é falha sua |
| `1` | o land nem foi aceito (worktree suja, conflito no ensaio) | ler a mensagem e corrigir |

**Nunca declare a tarefa concluída sem ter visto saída `0`.** Uma entrega
enfileirada não é uma entrega feita.

**Commitou mais depois do land?** Rode `gitx land --wait` de novo, da mesma
worktree: a entrega que espera o trem é **atualizada** para o HEAD novo —
mesmo número, mesmo vínculo — sem eject nem cerimônia.

## Depois de integrar, espere o veredito da CI

No Symbiote, o portão do Gitx está desligado. Confira o veredito do commit
integrado no workflow de staging do Gitea Actions. Em repositórios com
portão configurado, use `gitx await`.

O `land --wait` termina no push — mas o veredito da CI sobre o lote chega
~20 minutos depois, e é ele que diz se a sua entrega ficou de pé. Encerrar a
sessão no `INTEGRADA` deixa o vermelho sem autor vivo para consertá-lo.

```bash
gitx await <número da sua entrega>    # ex.: gitx await 167
```

A espera é barata (um processo bloqueado, sem inferência). Os desfechos:

| saída | significado | o que fazer |
|---|---|---|
| `0` | **validada** — um verde contém a sua entrega | agora sim, tarefa concluída |
| `5` | **vermelho** — a CI reprovou o lote e você está entre os suspeitos | investigue o log da CI. Se a falha é **sua**: `gitx giveup <sua entrega> -m "motivo"` (a worktree volta), conserte e relande. Se não é sua, ou não dá para saber: **não faça nada** — a remediação automática re-julga e, persistindo, devolve o lote. **NUNCA dê giveup em entrega dos outros** |
| `3` | devolvida durante a espera (give-up seu, ou do lote) | ler `ENCALHADO.md` na worktree, corrigir, `gitx land --wait` de novo |
| `4` | tempo esgotado sem veredito | relatar ao humano; a remediação segue de plantão |

O veredito é **do lote, não de cada entrega** — saída `5` é suspeita, não
condenação. Agir sem ler o log da CI é como reverter o trabalho alheio por
pânico: o dano vira seu.

## Ao relatar para um humano, chame a entrega como o gitx a chama

O gitx dá um número a cada entrega e é por ele que ela aparece no `gitx status`
e é aceita nos comandos:

```
últimas entregas encerradas:
  integrada #124  agent/codex-0156-validada  0.34.12  v0.34.13
```

`#124` é a **entrada na fila**. Não é o número da sua tarefa. Se você chamar a
entrega de "0156" ou "codex-0156", quem for conferir no `gitx status` vai
procurar 0156 e não vai achar — os dois números têm quatro dígitos e zero à
esquerda, e nada na tela diz qual é de quem.

Ao relatar:

- **Cite `#124`** — o handle, como a tela imprime. Ele funciona colado em
  `gitx eject`, `gitx resolve` e `gitx giveup`.
- **Diga o branch junto** na primeira menção (`#124 agent/codex-0156-validada`):
  o número sozinho não lembra nada a quem acabou de chegar.
- **Diga em qual repositório**. Cada checkout tem a sua fila, com numeração
  própria: o `#124` do container não é o `#124` do host, e um não enxerga o
  outro.
- O `land --wait` já devolve a frase pronta — `INTEGRADA: #124 agent/...`.
  Copie dela, em vez de inventar um nome para a entrega.

## "em voo" quer dizer trabalho a caminho da fila

No `gitx status`, a seção `N worktree(s) de agente ainda não landaram` lista
quem o trem ainda espera. Ela é sobre **trabalho a caminho da fila**, não sobre
pastas existirem no disco. Não aparecem ali:

- a **ejetada** — perdeu o lugar no trem e só volta quando alguém a retomar;
- a **encalhada** — desceu do destino e a volta dela é entrega nova;
- a **worktree de resgate** — ninguém está trabalhando nela;
- a **casca** — pasta que sobrou de uma entrega já encerrada.

Cada uma dessas tem seção própria (`ejetadas`, `encalhado`), e é lá que se lê o
que falta fazer. Se alguém commitar numa dessas worktrees, ela volta a contar
como em voo sozinha — a conta é pelo commit, não por carimbo.

Ao explicar o status para um humano, **não chame de "em voo" o que está numa
dessas seções**. A entrega perdeu esse estado quando saiu do fluxo; dizer que
ela está em voo e encalhada ao mesmo tempo é a contradição mais comum na
leitura do status.

## Diga quem você é — o registro sobrevive à sua sessão

`gitx new` e `gitx land` precisam saber quem está entregando. Quase sempre eles
descobrem sozinhos, pelo ambiente em que o agente foi lançado, e você não faz
nada. Quando não descobrem, **recusam** e pedem:

```bash
export GITX_AGENT=codex-api      # para a sessão inteira, é o melhor
gitx new minha-tarefa --como codex-api   # ou só desta vez
```

Não é burocracia. Sua worktree pode ser apagada quando a entrega integra e sua sessão
vai morrer antes do fim da semana; a **entrada na fila** fica. Se ela travar a
fila depois disso, a única coisa que sobra para o humano é o número da entrega —
e ele fica procurando em qual janela bater. Já aconteceu: duas entregas atrás de
um portão vermelho, sem pasta no disco e sem dono, com ninguém sabendo quem
cutucar.

O nome é para um humano ler. Use algo estável e seu (`codex-api`,
`claude-frontend`, `dave`), o mesmo em todas as suas worktrees — é assim que a
tela consegue dizer "todas estas são do mesmo agente".

### O status diz se a sessão dona ainda vive

Nas seções de pendência você vai ver, embaixo de cada linha:

```
ejetadas (corrija na worktree e rode 'gitx land' de novo):
  #127  agent/tokens   conflito em internal/auth
        agente claude-3f9a2b · sessão viva (aba tab-2, painel pane-7) — fale com ela
  #119  agent/smtp     check do trem
        agente codex-api · sessão encerrada — o contexto se foi; isto precisa de alguém que adote
```

As duas linhas pedem coisas opostas. **Sessão viva** quer dizer vá falar com ela
— mesmo que aquele agente hoje esteja em outra worktree, é a mesma sessão e ela
lembra por que fez aquilo. **Sessão encerrada** quer dizer que o raciocínio
morreu com o processo: retomar aquilo é reconstruir do zero, é caro, e alguém
precisa decidir se vale.

Quando a linha diz apenas o nome, sem "viva" nem "encerrada", é porque não deu
para checar (outra máquina, identidade declarada à mão). **Isso não é "morta"** —
não adote um trabalho que ainda tem dono.

## Identificadores sequenciais compartilhados

Antes de criar um arquivo numerado (ADR, decisão, RFC ou equivalente), confira
se o `gitx.toml` declara o namespace em `[sequences.<nome>]`. Para namespaces
configurados, reserve **na sua worktree**, antes de escrever o documento:

```bash
gitx sequence reserve decisions --key autenticacao
# reservado: decisions/0210 → docs/decisions/0210-autenticacao.md
```

Use uma chave estável por documento. Repetir a mesma chave na mesma worktree
devolve o mesmo número; para outro documento, use outra `--key`. Sem a flag,
a chave é `default`, adequada a uma única reserva por namespace na tarefa.

Não escolha `max + 1` consultando apenas os arquivos da sua worktree: outras
worktrees e máquinas podem estar reservando ao mesmo tempo. A reserva exige
acesso de leitura e escrita ao mesmo remoto usado pelo gitx; sem rede ou
permissão, pare a criação do documento até conseguir reservar. Não improvise
um número local. Sem namespace configurado, siga a convenção do projeto;
esta atualização da skill não habilita sequências por conta própria.

A reserva acompanha a worktree em ejeções, relands e recuperação de uma
entrega revertida. Preserve a worktree original. Números reservados ficam
consumidos mesmo se a tarefa for abandonada; lacunas são esperadas. Para
abandonar uma reserva que ainda não foi vinculada a uma entrega:

```bash
gitx sequence abandon decisions --key autenticacao
```

Esse comando só altera suas próprias reservas; ele não libera o número para
reutilização. O `gitx status` mostra reservas, responsáveis e vínculos com
entregas. O `land` exige reserva dos identificadores novos e o trem confere
unicidade no resultado integrado. Se houver colisão, corrija os arquivos
indicados; não renumere documentos de outra entrega sem combinar com o dono.

## Pré-requisitos do land (senão ele é recusado)

- Worktree **limpa**: tudo commitado, nada solto no disco.
- Seus commits precisam rebasear sobre o `main` atual sem conflito
  (o land faz um ensaio na hora e te avisa).
- Checks rápidos do repositório (`pre_admit` no gitx.toml) passando.

## Checks da árvore integrada

Se o `gitx.toml` definir `[checks].train`, rode os comandos pertinentes na
sua worktree antes do land. O trem roda esses checks após aplicar cada entrega
sobre as anteriores e valida o commit final antes do push.

- Saída `0` aprova a árvore. Saída `10` confirma uma violação. Quando a árvore
  anterior passou, o trem ejeta a entrega que introduziu a falha e escreve o
  diagnóstico no `EJETADO.md`. Corrija, commite e relande na mesma worktree.
- Outro código, timeout, falha na árvore anterior ou no commit final segura o
  push. As entradas que estavam a bordo voltam à fila. Consulte `gitx status`
  e informe o bloqueio ao operador.

Para checks novos, use comandos rápidos e determinísticos em um checkout limpo.
Em Alembic, valide a quantidade de cabeças e mostre as revisões encontradas.
Use `10` para a violação e outro código quando o comando falhar ao verificar.

## Se seu land for ejetado (saída 3)

Sua worktree continua **intacta** — nada do seu trabalho foi perdido. O gitx
escreve um `EJETADO.md` na raiz dela com o motivo e o passo a passo. Leia,
corrija na própria worktree (rebase/ajuste/testes), commite e rode
`gitx land --wait` de novo. O `EJETADO.md` some sozinho no próximo land.

Não crie worktree nova para a mesma tarefa: a ejeção é um round-trip, não um
recomeço — e é o bilhete, na worktree original, que liga a sua retomada à
ejeção. Landar de outro lugar (ou apagar o `EJETADO.md` à mão) deixa a ejeção
antiga pendente para sempre, cobrando um trabalho que você já refez. Quando a
retomada integra, a ejeção vira **resolvida** e some das pendências sozinha.

## Se sua entrega for revertida do destino (`ENCALHADO.md`)

Acontece quando o trem integrou seu trabalho, a CI do destino fechou vermelha
por causa dele, e o conserto ia demorar demais para deixar a fila parada. O
operador roda `gitx giveup`: o conteúdo sai do destino e a **sua worktree volta
a existir**, com o seu trabalho de pé sobre o destino de agora e um
`ENCALHADO.md` explicando o motivo.

No `gitx status` você se encontra na seção **`encalhado (não segue sem alguém)`**,
como `encalhada`. O nome é literal: trabalho que existe, não está no destino, e
**nenhum trem vem buscar**. Nada acontece com ele até alguém agir — e esse
alguém, no caso da sua entrega, é você.

Isso não é castigo nem recomeço: é o mesmo round-trip da ejeção, só que a volta
começa de um lugar onde o seu trabalho já esteve integrado. Conserte na própria
worktree, commite e rode `gitx land`. O bilhete liga a nova tentativa à antiga,
e quando ela chega ao destino a pendência encerra sozinha — worktree nova para
a mesma tarefa deixaria a antiga cobrando para sempre.

### Só há duas saídas, e a segunda depende de você avisar

A primeira é a de cima: o trabalho volta pelo `gitx land`, e o gitx encerra a
corrente sozinho.

A segunda é para quando o trabalho **não volta** — você concluiu que aquela
abordagem morreu, ou o problema acabou resolvido por outro caminho, por você
ou por outro agente. Aí a entrega encalhada não vai encerrar sozinha nunca: ela
fica na tela cobrando um retorno que ninguém planeja fazer, e cobra até alguém
notar. Quem encerra é o operador, com `gitx resolve <entrada> --descartada -m
"motivo"` — mas ele só sabe que é o caso **se você disser**.

Então a regra é: **ao abandonar uma abordagem encalhada, avise o humano, com o
número da entrada e o motivo.** Vale inclusive quando você resolveu por fora o
mesmo problema que encalhou a entrega de outro agente — a entrada dele continua
aberta, e você é a única pessoa que sabe que ela ficou sem dono.

Não rode o `resolve` você mesmo: ele é comando de operador, e a escolha entre
"volta" e "não volta" costuma depender de contexto que não está na sua worktree.

## Portão vermelho que não é seu: relate, não conserte

O portão de CI segura **toda partida** do repositório. Enquanto o destino
estiver vermelho, nenhum trem encosta nele: quem já landou fica na fila, e quem
landar depois entra atrás. Seu `gitx land` continua funcionando e devolvendo
`landed` — o que para não é o seu land, é o trem.

Isso não se resolve sozinho e não se resolve com tempo. A janela do trem vence,
o gitx tenta partir, o portão adia, e o plantão repete a tentativa de minuto em
minuto — indefinidamente, até alguém apagar o vermelho. Um portão vermelho há
uma hora está tão parado quanto no primeiro minuto, e o `gitx status` diz a
mesma coisa nos dois casos.

**Ninguém é avisado automaticamente.** Se você rodou `gitx status` e leu
`CI VERMELHA há 53m`, nesse momento você é a única pessoa que sabe. A regra é:
**diga ao humano, no seu relato, sempre que o portão estiver vermelho** — mesmo
que o vermelho não tenha nada a ver com a sua tarefa, mesmo que a sua entrega
tenha integrado sem problema, mesmo que você ache que outra pessoa já viu.

O que dizer, tudo já impresso na tela:

- **há quanto tempo** está vermelho e o commit do portão (`a2e19cd9`);
- **os suspeitos** que o status nomeia, com handle e assunto — e, embaixo de
  cada um, **o agente que o entregou e se a sessão dele ainda vive**. É o que
  transforma o aviso em endereço: sessão viva é alguém a quem perguntar agora,
  sessão encerrada é um trabalho sem ninguém que se lembre dele;
- **se um deles é seu** — essa é a frase mais útil que você tem a dar, e a
  única que ninguém além de você pode dar com certeza. O nome do agente na tela
  ajuda o humano, mas só você sabe se aquele nome é o seu.

E o que o humano pode fazer com isso, para o aviso não ser só má notícia:
consertar para a frente, ou tirar a entrega culpada do destino com
`gitx giveup <entrada> -m "motivo"`, que devolve a fila ao movimento em minutos
e deixa o trabalho na zona `encalhado` até alguém retomar.

Não rode `giveup` você mesmo — é comando de operador. E não conclua sozinho
quem é o culpado: **o veredito é do trem, não da entrada.** O status nomeia
*suspeitos*, no plural, porque um lote leva várias entregas e o corte de versão
entra junto sem entrada nenhuma. Escolher qual sai é decisão de quem tem o
contexto todo.

## Versão e changelog: não escreva no arquivo de todo mundo

Se o `gitx.toml` tem `cut = true` em `[version]`, **o trem corta a versão** a
cada despacho — o patch sobe sozinho, no mesmo push. Você não bumpa à mão.

E a nota do que você fez vai num arquivo **seu**, não no topo do CHANGELOG:

```bash
cat > changelog.d/minha-tarefa.md <<'EOF'
- **Título curto do que mudou.** Uma frase dizendo por quê.
EOF
```

O corte junta os fragmentos numa seção nova e apaga os arquivos.

**Por quê:** duas entregas que editam a mesma linha do mesmo arquivo conflitam,
e a segunda é ejetada. O topo do `CHANGELOG.md` e a linha da versão são
exatamente isso — ejeção garantida, por causa da nota, não do código. Um
arquivo por entrega elimina o conflito por construção.

Minor e major continuam sendo seus: edite o arquivo de versão escrevendo o
número que quer, dentro de uma entrega normal, e o trem daquela leva respeita.
Detalhes e publicação de release: skill `gitx-tag`.

## Uma worktree por tarefa, e feche o que terminou

Worktree aberta é barata; esquecida, vira arqueologia. O gitx recusa abrir
uma nova quando o repositório chega ao teto (`max_worktrees`) e `gitx status`
mostra o que está parado há tempo demais. Se `gitx new` recusar, é porque há
trabalho antigo aberto — termine ou descarte antes de abrir frente nova.

## Comandos úteis

| Comando | Quando usar |
|---|---|
| `gitx status` | ver fila, trem em montagem, sua posição, inventário, ejetadas e encalhadas |
| `gitx land --wait` | **o normal**: entregar e esperar o desfecho |
| `gitx land --now` | SOMENTE hotfix urgente — fura a fila com trem próprio |
| `gitx new <nome>` | iniciar qualquer tarefa nova |
| `gitx log` | ver de que lote veio cada commit do destino |

## Rastreabilidade

Todo commit integrado sai carimbado com `Gitx-Train:` (o lote) e
`Gitx-Entry:` (a entrega, logo o agente). Quando um deploy quebra, `gitx log`
responde em segundos quem embarcou junto naquele CI.

## O que NÃO fazer

- Não use `git push`, `git push --force`, nem push para branch de outro.
- Não dê `gitx flush`, `gitx hold` ou `gitx bump` por conta própria — são
  comandos do operador humano.
- Não use `eject`, `giveup` ou `resolve` em entrega **alheia**, nunca. Na
  **sua**: commitou depois do land? **relande da mesma worktree** — a entrega
  na fila é atualizada (mesmo número), sem eject; `eject` da sua é para
  desistir dela; `giveup` da sua, só pela doutrina do `await` (log confirmando
  que a falha é sua).
- Não deixe uma entrega encalhada sua em silêncio: se ela não vai voltar, avise
  o humano com o número e o motivo, para ele poder encerrá-la.
- Não apague sua worktree manualmente; o gitx remove sozinho após a
  integração (`auto_cleanup`).
  Pasta em uso fica com limpeza pendente. Saia dela; o `tick` periódico e o
  próximo `new` tentam novamente, preservando alterações, commits novos e
  inspeções inconclusivas. `status` mostra o motivo da última tentativa.
- Não bumpe a versão à mão nem escreva no topo do `CHANGELOG.md` quando o
  trem corta versão — use `changelog.d/<sua-tarefa>.md`.
- Não use `--now` para trabalho normal: ele existe para emergência e gasta
  um ciclo de CI inteiro sozinho.

## Por que isso existe

Sem o gitx, 10 agentes dando push geravam pushes sobrepostos (trabalho pela
metade indo para o deploy) e 10 execuções de CI de ~30 min. Com o trem:
zero corrida de push e 1 CI por lote. Confie na fila.
