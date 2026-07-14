# Teste ao vivo do Sieve v1.4.0 (2026-07-14)

Sessao fresh de Claude Code com o plugin ativo. O proprio modelo atuou como instrumento de medicao: tudo abaixo vem do que chegou (ou nao chegou) no contexto dele, sem estimativa propria.

- Versao instalada: 1.4.0, commit `70cbf0b` (confirmado em `installed_plugins.json`)
- Banner SessionStart: apareceu, apontando raws em `.claude/plugins/data/sieve-sieve/raw` e o `find.py` da 1.4.0
- Ambiente: Windows 11, Python 3.14.6, pytest 9.1.1, rustc via toolchain portatil, vitest 4.1.10

## Tabela de resultados

| # | Comando | Recognizer | Economia declarada (footer) | Destilado chegou? | Raw integro? | Observacoes |
|---|---------|------------|-----------------------------|-------------------|--------------|-------------|
| 1 | `cd repo && python -m pytest sieve/tests/ -v` | `pytest` | ~2535 tokens | Sim (2 linhas: collected + 117 passed) | Sim (header com platform/versoes presente, linha 2 do raw) | Comando composto nao impede o filtro |
| 2 | Mesmo comando composto, repetido em <1 min | `pytest` | ~2535 tokens | Sim, mas RE-EXECUTOU | - | Cache nao casou: comando composto e excluido do cache por design (b876994) |
| 3 | `python -m pytest sieve/tests/ -v` (simples) | `pytest` | ~2535 tokens | Sim | Sim | Forma cacheavel |
| 4 | Mesmo comando simples, 17 s depois | `cache` | Re-execucao inteira evitada | Bloqueio `[sieve:cache]` com idade ("ran 5s ago"), estado do repo verificado (HEAD, diff, untracked) e bypass documentado (`SIEVE_NOCACHE=1`) | Aponta o mesmo raw do hit original | Comando NAO re-executado; veio como resultado de PreToolUse deny |
| 5 | `cargo test` com falha real (exit 101) | nenhum | 0 | NAO: output chegou 100% cru (~2,6k chars, acima do limiar), sem footer | Nenhum raw gravado, nenhum errors.log | PostToolUse nao dispara quando a tool retorna erro; ver "Perdas percebidas" |
| 6 | Mesmo cargo test embrulhado em `bash -c '...; exit 0'` | `cargo` | ~374 tokens | Sim: 45 linhas "ok" cortadas | Sim | Bloco de panico SOBREVIVEU integro: `left: 6` / `right: 7`, mensagem, `src\lib.rs:15:29`, nome do teste, sumario FAILED |
| 7 | `npx vitest run` com 2 falhas (exit 1) | nenhum | 0 | NAO: cru (~1,9k chars), sem footer | Nenhum raw | Mesma limitacao do exit != 0 |
| 8 | Mesmo vitest embrulhado em exit 0 | `vitest` | ~259 tokens | Sim | Sim | Os 2 AssertionError sobreviveram com diff Expected/Received e ponteiro arquivo:linha; o snippet de codigo numerado foi cortado |
| 9 | `pip install requests flask` em venv fresco | `pip` | ~572 tokens | Sim: so a linha "Successfully installed" com as 13 libs | Sim (2.551 bytes) | |
| 10 | Log genuino de 33,6 KB (400 linhas, 3 ERRORs) | `overflow` no stats, mas NADA chegou | Footer nunca visto; stats gravou ~5.378 tokens | NAO: o harness interceptou antes ("Output too large (33.6KB)", preview cru de 2 KB + arquivo em tool-results) | Raw gravado com exatos 30.000 chars (truncado pelo harness antes do hook) | A emissao do Sieve foi descartada pelo harness, mas contabilizada no stats; ver "Perdas percebidas" |
| 11 | Log genuino de ~23 KB (270 linhas, 3 ERRORs) | `overflow` | ~3703 tokens | Sim: head + tail mantidos, `[sieve: 176 middle lines elided]` + 2 linhas ERROR do meio resgatadas explicitamente (a 3a estava no tail mantido; as 3 contabilizadas) | Sim (23.425 bytes) | Corte da elisao caiu no meio de uma linha nas duas fronteiras ("request 2023 hand" / "t 2199 handled") |

## Numeros do /sieve:report (agregado, inclui sessoes anteriores de hoje)

```
sieve: 10 outputs filtered
  109,819 chars -> 20,098 chars
  ~22,430 tokens saved (est., chars/4)
    pytest:   ~12,283 tokens
    overflow:  ~9,045 tokens
    pip:         ~537 tokens
    cargo:       ~339 tokens
    vitest:      ~224 tokens
```

Conferencia contra o stats.jsonl: os numeros batem com a soma de (chars_in - chars_out)/4 por recognizer. Nota: o footer de cada output declara um valor levemente maior que o do report, porque o footer nao desconta o proprio custo do footer e o report sim (ex.: cargo footer ~374 vs report ~339).

## Perdas percebidas (honestidade > marketing)

1. **Falhas reais nunca sao filtradas.** Comando com exit != 0 (cargo exit 101, vitest exit 1) chega cru: sem footer, sem raw, sem errors.log. A causa nao e o hook.py, e o harness: PostToolUse so roda quando a tool completa com sucesso. Isolado com o wrapper `bash -c '...; exit 0'`: ai os recognizers cargo e vitest dispararam e preservaram os blocos de falha perfeitamente. Efeito duplo na pratica: economia zero exatamente nos outputs de falha (que costumam ser os maiores), mas fidelidade total da falha (nada a perder). Precisa estar documentado no README: em uso real, test runs QUEBRANDO nao passam pelo Sieve.
2. **Teto do harness em 30k chars.** Output acima de ~30k: o harness trunca em exatos 30.000 chars antes do hook, persiste o original em tool-results e mostra so um preview de 2 KB. O Sieve processou, salvou raw e emitiu, mas a emissao foi descartada, e o stats.jsonl registrou ~5.378 tokens "salvos" que nunca chegaram no contexto. Isso viola a intencao declarada no hook.py ("neither may ever record a filtering that did not actually reach Claude Code"), ainda que o hook nao tenha como saber. A zona util do overflow e ~20k a ~30k chars.
3. **Cache vs habito de comando composto.** O primeiro instinto numa sessao fresh e `cd repo && pytest ...`, que nunca casa cache (por design, correto para seguranca). O hit so veio quando o comando foi digitado na forma simples. Custo de UX real, ainda que intencional.
4. **Elisao do overflow corta no meio da linha** nas fronteiras head/tail. Cosmetico, mas confunde a leitura (a linha parece corrompida ate perceber o marcador).
5. **Detalhes cortados pelos destilados** (todos recuperaveis no raw, nenhum doeu de verdade): header do pytest (platform, versoes de Python/pytest/pluggy), lista por-teste dos 117 PASSED, snippet de codigo numerado do vitest, detalhe completo dos warnings de compilacao do cargo.
6. **Recuperacao funcionou barata.** Read do raw trouxe o header integro; `/sieve:find "platform win32"` achou o padrao na linha 3 de 5 raws com ~10 linhas de output. Nenhuma re-execucao foi necessaria em momento algum.

## Veredito curto

Fluxo feliz (comando sai com exit 0): tudo que a v1.4.0 promete aconteceu, com footers corretos, raws integros, cache honesto e recuperacao barata. As duas lacunas reais estao nas bordas do harness (exit != 0 e >30k chars), nao na logica do plugin, e ambas merecem nota no README.
