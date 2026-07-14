# Sieve: resumo do projeto para fins documentais

**Data:** 2026-07-13. **Autor:** Matheus Guazzi, com desenvolvimento assistido por Claude (Fable 5 e Opus 4.8).
**Repositório:** https://github.com/Guazzihub/Sieve. **Versão publicada:** 1.3.0. **Testes:** 108, todos verdes.

## A ideia

O projeto nasceu de uma pergunta: "em que linguagem você pensa? Dá pra pensar gastando menos tokens?". A resposta técnica redirecionou o problema: o modelo não pensa em linguagem (pensa em ativações), e comprimir o que o modelo escreve degrada qualidade. O desperdício real está no que o modelo LÊ: o output das ferramentas que entra bruto na janela de contexto. Um pytest que falha despeja 400 linhas quando 10 bastam, e essas linhas são reenviadas a cada turno.

O Sieve ataca esse canal: um plugin de Claude Code que filtra o output do Bash entre a ferramenta e o modelo, com código determinístico (Python puro, sem IA, sem API, custo zero de tokens).

## O princípio que governa tudo: confiança

Definido pelo Matheus como a palavra-chave do projeto: confiança no plugin, nas informações, no modelo, na economia, na segurança dos dados e na qualidade do output. Na engenharia isso virou regras concretas:

1. **Reconhece-ou-repassa.** Só corta quem tem certeza (2+ sinais independentes por formato). Na dúvida, passa intacto. O pior caso é "não economizou", nunca "cortou a linha necessária".
2. **Raw antes do corte.** O output original completo vai para o disco antes de qualquer poda; se a gravação falhar, nada é cortado.
3. **Nunca maior que o original.** Se a filtragem não paga o próprio rodapé, silêncio.
4. **Exit 0 sempre.** Qualquer erro interno significa silêncio e a sessão segue com o output original. Falhas ficam registradas em errors.log.
5. **Todo corte se anuncia** no próprio texto (rodapé, marcadores de elisão, contagens exatas).
6. **Fixtures reais.** Nenhum reconhecedor foi escrito a partir de formato imaginado: cada um nasceu de output capturado de execução de verdade (inclusive baixando um toolchain Go portátil só para isso).

## O que foi construído

- **3 camadas de filtragem:** sanitizador (ANSI, \r, espaços; abaixo de 1.500 chars só cores SGR, tudo o mais byte-idêntico), colapso de linhas repetidas com contagem exata, e 9 reconhecedores: pytest, jest, vitest, mocha, go test, tsc, npm install, pip install e overflow (corte anunciado de outputs acima de 20k chars, com resgate de linhas de erro do meio).
- **Cache de testes (PreToolUse):** comando de teste idêntico + repositório byte-a-byte inalterado = resultado destilado servido sem re-executar. Allowlist, só em repos git, TTL de 10 minutos, e todo hit se declara como cache com bypass documentado.
- **Loop de recuperação:** banner de sessão re-injetado após cada compactação (o ponteiro para os raws sobrevive a qualquer sumarização por construção), busca `/sieve:find` com saída limitada, skill sieve-recovery com a disciplina de recuperação.
- **Métricas honestas:** stats locais, `/sieve:report`, tabela de compressão medida nas fixtures do repo e reproduzível com `scripts/measure.py`. Tudo rotulado como estimativa (chars/4).
- **Empacotamento:** plugin + marketplace no próprio repo, comandos, skill, CHANGELOG semver, MIT.

## O processo (por que a qualidade segurou)

Fluxo completo: brainstorm com design aprovado, spec, plano com TDD passo a passo, execução por subagentes com revisor independente por tarefa, revisão final de branch, auditoria externa independente respondida ponto a ponto, e checkpoints ao vivo com o usuário (o formato do payload do hook foi capturado empiricamente de uma sessão real, nunca presumido).

As revisões pegaram, entre outros: corrupção silenciosa de acentos no Windows (cp1252), texto de spinner ressuscitado pelo sanitizador, gates de 1 sinal que reconheciam output alheio, emissão maior que o original em outputs quase limpos, e a única rota de perda sem raw (fechada na resposta à auditoria). Cada bug virou teste.

## Limites conhecidos (declarados no README)

Formato não reconhecido só recebe limpeza genérica; cargo/gradle/dotnet/PHPUnit/RSpec aguardam fixture real; ESLint foi avaliado e pulado de propósito (output é sinal denso); raws são texto puro e podem conter segredos impressos por comandos (retenção automática dos 200 mais recentes); economia estimada não é economia faturada.

## Fila futura (v1.4+)

Filtro para a ferramenta Read (lockfiles, minificados), reconhecedores com fixture real para os ecossistemas pendentes, fuzzing/property-based tests, medição de tokens faturados em sessões pareadas, e a visão de longo prazo: política declarativa de contexto por classe de output.
