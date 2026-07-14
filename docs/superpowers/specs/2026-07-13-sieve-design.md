# sieve — design

**Data:** 2026-07-13
**Status:** aprovado para implementação
**Implementador:** Fable

---

## 1. O que é

Um plugin do Claude Code que reduz o consumo de tokens **filtrando o output das
ferramentas antes que ele entre na janela de contexto do modelo**.

Não é um modelo, não é uma IA, não chama API nenhuma. É código determinístico
(regex e parsers) rodando num hook. Custo de operação: zero tokens.

## 2. Por que isso funciona (e por que não é o que já existe)

Tokens são pagos pelo que **entra na janela de contexto**, não pelo que executa.
Um `npm test` que falha despeja 400 linhas quando o modelo precisa de 10. Um
`pip install` cospe 300 barras de progresso reescritas com `\r`. Isso vira token,
e vira token de novo a cada vez que o contexto é re-enviado.

Ferramentas existentes (ponytail, graphify, etc.) atuam sobre *o que o modelo
constrói* ou *como ele navega o código*. Nenhuma toca no **canal de entrada** —
o que as ferramentas despejam no contexto. Esse canal está aberto e sangrando.

**Efeito colateral esperado: a qualidade sobe.** Contexto longo e ruidoso degrada
a atenção do modelo ("context rot"). Menos ruído = mais foco.

## 3. Restrição de design inegociável: reconhece-ou-repassa

O destilador **só corta quando tem certeza do que está lendo.** Se não reconhece
o formato, não adivinha — repassa.

Isso inverte o modo de falha. O pior caso vira "não economizou nada dessa vez"
(falha barata) em vez de "cortou a linha que o modelo precisava" (falha cara:
o modelo decide errado com confiança, re-roda o comando, e gasta **mais** tokens
do que gastaria sem o plugin).

**Qualquer decisão de implementação que conflite com esta regra perde para ela.**

## 4. Arquitetura

Um hook `PostToolUse` registrado no matcher `Bash`. Recebe JSON no stdin, devolve
JSON no stdout. Duas camadas:

### Camada 1 — Sanitizador (sem perda, roda em TODO output)

Remove o que comprovadamente não carrega informação. Seguro até em output não
reconhecido:

- Sequências de escape ANSI (cores, CSI, OSC).
- Reescritas com `\r`: barras de progresso, spinners. Para cada linha física,
  manter apenas o segmento após o último `\r` (é o que o terminal de fato mostra).
- Espaço em branco no fim das linhas.
- 3+ linhas em branco consecutivas → 1.

### Camada 2 — Destilador (com perda, só com reconhecedor)

Cada reconhecedor é uma função independente: recebe o texto sanitizado, devolve
um resumo (`str`) ou `None` se não for o formato dele. Não conhece as outras, não
compartilha estado, é testável sozinha. Adicionar suporte a uma ferramenta nova =
uma função nova; nada mais no sistema muda.

### Fluxo

```
stdin JSON
  → extrai o texto do output
  → SANITIZA (sempre)
  → se len(sanitizado) < THRESHOLD (default 1500 chars):
        devolve o sanitizado e para.        # não vale destilar
  → tenta cada reconhecedor em ordem; o primeiro que casar vence
  → se nenhum casar:  saída = sanitizado    # já é um ganho, e é grátis
  → se algum casar:   saída = resumo
  → grava o RAW ORIGINAL em disco
  → anexa rodapé: caminho do raw + tokens economizados
  → imprime JSON no stdout
```

### Rede de segurança

O raw completo **sempre** vai para o disco antes de qualquer corte, e o caminho
dele viaja junto do resumo. Se o modelo suspeitar que falta algo, ele lê o
arquivo — custa o mesmo que teria custado sem o plugin. Nada se perde de verdade.

## 5. Contrato do hook

Registro em `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "python3 <caminho>/sieve/hook.py" }
        ]
      }
    ]
  }
}
```

Saída esperada no stdout:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "updatedToolOutput": "<texto processado>"
  }
}
```

> **CORREÇÃO (v1.3.1):** o exemplo acima está errado. O `updatedToolOutput`
> precisa reproduzir o schema de output da ferramenta: para Bash, um objeto
> `{"stdout": "...", "stderr": "...", "interrupted": false}`. Uma string pura
> falha a validação (`safeParse` contra o `outputSchema` da ferramenta,
> verificado no binário v2.1.206) e o Claude Code descarta a substituição,
> mantendo o output original. Veja `emit()` em `sieve/hook.py`.

> **PRIMEIRA TAREFA, ANTES DE ESCREVER O PARSER:** o formato exato do JSON de
> entrada (onde vive o texto do output do Bash dentro de `tool_response`) **deve
> ser verificado empiricamente, não presumido.** Registre um hook temporário que
> só faz `json.dump(stdin)` para um arquivo, rode um comando qualquer, e leia o
> que chegou. Construa o extrator a partir do que você observou. Não adivinhe a
> forma do payload.

## 6. Escopo da v1

Reconhecedores (só estes — a lista cresce depois, com uso real):

1. **pytest** — manter: linha de resumo, cada falha com arquivo:linha e a asserção.
   Descartar: os `.` dos testes que passaram, cabeçalho de plataforma, warnings.
2. **jest / vitest** — mesma lógica: só as suítes que falharam e o motivo.
3. **truncador genérico** — só dispara acima de um limite alto (~20.000 chars),
   onde repassar já é catastrófico. Mantém o início e o **fim** (erros quase sempre
   moram no fim), elide o meio com marcador explícito. É lossy, portanto **precisa
   ser anunciado no texto**: `[sieve: N linhas do meio elididas — raw em <path>]`.

Fora da v1 (não construa): cache/invalidação (PreToolUse), reconhecedores de
linter/tsc/git/docker, arquivo de config do usuário, suporte à ferramenta `Read`.

## 7. Métricas — o diferencial

Nenhuma ferramenta concorrente prova o próprio ganho. Esta prova.

Cada invocação anexa uma linha em `.sieve/stats.jsonl`:

```json
{"ts": "...", "recognizer": "pytest", "chars_in": 18422, "chars_out": 611}
```

Um comando `sieve report` soma o arquivo e imprime o total economizado.

Estimativa de tokens: `chars / 4`. **É aproximação — rotule como tal na saída**
("~12k tokens economizados (est.)"). Não invente precisão que não existe.

## 8. Tratamento de erro

**O hook nunca pode quebrar a sessão do usuário.** Isso domina qualquer outra
consideração de estilo.

- Envolva o `main()` inteiro em `try/except Exception`.
- Em qualquer exceção: não imprima nada no stdout e saia com **código 0**. Sem
  `updatedToolOutput`, o Claude Code usa o output original — degradação limpa
  para o comportamento sem plugin.
- Nunca saia com código diferente de 0.
- Sem rede, sem dependências externas. Python 3 + stdlib. Se o disco falhar na
  gravação do raw, engula o erro e devolva o output **intacto** (nunca entregue
  um resumo cujo raw não foi salvo — sem rede de segurança, não corte).

## 9. Testes

`pytest`, com outputs reais capturados em `tests/fixtures/*.txt`.

- **Por reconhecedor:** dado o fixture, o resumo contém cada linha de falha
  esperada e é menor que 20% do original.
- **Propriedade de não-perda (o teste mais importante):** para um output que
  nenhum reconhecedor casa, a saída deve ser byte-idêntica ao original a menos do
  lixo removido pelo sanitizador. Nenhuma linha com conteúdo pode sumir.
- **Sanitizador:** um fixture com barra de progresso `\r` real e códigos ANSI
  reais colapsa corretamente, e nenhum caractere informativo se perde.
- **Robustez:** stdin vazio, JSON malformado, output binário/UTF-8 inválido →
  todos saem com código 0 e stdout vazio.

## 10. Estrutura de arquivos

```
sieve/
  hook.py             # entrada: stdin → stdout. Fluxo da seção 4.
  sanitize.py         # camada 1
  recognizers.py      # camada 2: uma função por formato
  report.py           # sieve report
  tests/
    fixtures/
    test_*.py
```

Quatro arquivos de código. Se crescer muito além disso na v1, algo saiu do escopo.

## 11. Critério de pronto

- [ ] Formato do stdin verificado empiricamente (seção 5), não presumido.
- [ ] Sanitizador passa no teste de não-perda.
- [ ] pytest e jest/vitest destilam fixtures reais para <20% do tamanho.
- [ ] Output não reconhecido passa intacto (a menos do lixo).
- [ ] Falha de qualquer tipo → exit 0, sessão não quebra.
- [ ] `sieve report` imprime a economia acumulada, rotulada como estimativa.
