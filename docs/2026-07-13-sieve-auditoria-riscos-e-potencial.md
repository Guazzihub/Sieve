# Sieve — auditoria de potencial, economia de tokens e riscos de perda

**Data:** 2026-07-13  
**Natureza:** análise técnica independente do estado atual do projeto  
**Escopo:** documentação, implementação do hook, sanitizador, reconhecedores, armazenamento de raws, métricas e testes  
**Ações sobre o produto:** nenhuma alteração funcional proposta foi implementada por esta auditoria

> **Nota (registro histórico):** esta auditoria é um retrato do projeto no momento em que foi feita (v1.0, 68 testes, sem rotação de raws). Vários pontos levantados aqui foram corrigidos nas versões seguintes: retenção de raws (newest 200), suíte ampliada e demais itens registrados no [CHANGELOG](../CHANGELOG.md). Os números citados no texto refletem aquele momento, não o estado atual.

---

## 1. Resumo executivo

O Sieve parte de uma ideia simples e muito valiosa: reduzir o desperdício de contexto no ponto em que ele nasce, filtrando o output das ferramentas antes que esse conteúdo seja entregue ao modelo.

Isso é diferente de resumir uma conversa depois que ela cresceu, melhorar prompts ou ajudar o modelo a navegar arquivos. O Sieve atua no canal de entrada das ferramentas. Se um comando produz 20.000 caracteres e apenas 2.000 são úteis, os outros 18.000 podem ser impedidos de ocupar a janela de contexto desde o início.

O projeto tem potencial para se tornar uma camada de infraestrutura importante para agentes de programação porque combina:

- execução local e determinística;
- ausência de chamadas a modelos ou APIs;
- custo operacional praticamente nulo em tokens;
- redução de ruído antes da tomada de decisão;
- reconhecedores especializados e auditáveis;
- fallback para o comportamento original em caso de falha;
- armazenamento do output bruto para recuperação posterior.

Entretanto, o estado atual ainda não sustenta literalmente a garantia de que “nada se perde”. Existe uma diferença entre:

1. conteúdo retirado do contexto, mas preservado em um arquivo raw; e
2. conteúdo transformado pelo sanitizador sem que um raw seja gravado.

O primeiro caso é uma troca controlada entre economia e disponibilidade imediata. O segundo pode gerar perda permanente de detalhes, especialmente em outputs com menos de 1.500 caracteres.

**Conclusão resumida:** a arquitetura é promissora e pode mudar significativamente a eficiência de agentes, mas as garantias públicas devem distinguir “sem perda”, “semanticamente representado” e “recuperável no raw”. Antes de tratar o sistema como uma camada universal de contexto, os riscos descritos neste documento precisam ser considerados explicitamente.

---

## 2. Como o Sieve funciona atualmente

O plugin registra um hook `PostToolUse` para chamadas da ferramenta `Bash`. O fluxo principal é:

```text
output de Bash
    ↓
extração de stdout e stderr
    ↓
sanitização geral
    ↓
colapso de linhas consecutivas repetidas
    ↓
se o resultado tiver menos de 1.500 caracteres:
    emite apenas o conteúdo limpo, sem raw
    ↓
se tiver 1.500 caracteres ou mais:
    tenta pytest, jest, vitest, npm, pip e overflow
    ↓
salva o output bruto em disco
    ↓
anexa rodapé com reconhecedor, economia estimada e caminho do raw
    ↓
substitui o output que entrará no contexto
```

Os reconhecedores atuais são:

| Reconhecedor | Objetivo principal | Tipo de redução |
|---|---|---|
| pytest | Preservar falhas, locais, asserções e resumo | Com perda, com raw |
| jest | Preservar suítes/testes com falha, blocos de erro e resumo | Com perda, com raw |
| vitest | Preservar falhas, diferenças, localizações e resumo | Com perda, com raw |
| npm | Preservar warnings, errors, resumo e vulnerabilidades | Com perda, com raw |
| pip | Preservar sucesso, warnings, errors e alguns conflitos | Com perda, com raw |
| overflow | Preservar o início e o fim de qualquer output acima de 20.000 caracteres | Com perda, com raw |

Há também duas transformações gerais:

- sanitização de ANSI, retornos de carro, espaços finais e excesso de linhas vazias;
- substituição de cinco ou mais linhas idênticas consecutivas por uma ocorrência e um marcador com a contagem.

---

## 3. Por que essa abordagem pode revolucionar o uso de tokens

### 3.1. Atua antes do desperdício entrar no contexto

Uma otimização posterior precisa lidar com conteúdo que já foi incluído no histórico. O Sieve evita essa inclusão. Esse posicionamento arquitetural é seu maior diferencial.

Em uma sessão de desenvolvimento, os outputs mais volumosos frequentemente são também os mais redundantes:

- centenas de testes aprovados antes de duas falhas;
- barras de progresso e spinners;
- downloads individuais de dependências;
- stack frames repetidos;
- warnings duplicados;
- logs de inicialização e shutdown;
- atualizações de status reescritas com `\r`.

Quando esse material é filtrado antes de chegar ao modelo, sobra mais espaço para código, requisitos, decisões anteriores e mensagens do usuário.

### 3.2. A economia pode repercutir nas interações seguintes

Enquanto o output permanecer no contexto ativo, sua versão reduzida ocupa menos espaço em todas as operações que reutilizam esse histórico. Portanto, uma redução feita cedo em uma sessão pode ter efeito maior do que a diferença observada em uma única resposta.

Essa multiplicação, contudo, não deve ser interpretada como uma fórmula exata de cobrança. O impacto financeiro depende de:

- cache de prompt;
- compactação automática do contexto;
- política de preços do provedor;
- tamanho efetivamente reenviado;
- tokenizer do modelo;
- momento em que mensagens antigas deixam a janela ativa.

O benefício estrutural existe, mas a economia faturada não é necessariamente `tokens removidos × número de turnos`.

### 3.3. Pode melhorar qualidade, não apenas custo

Contexto grande não significa automaticamente contexto melhor. Um modelo pode ter mais dificuldade para localizar o sinal correto quando está cercado por milhares de linhas irrelevantes.

Ao retirar resultados aprovados, progresso e repetições, o Sieve pode aumentar a proporção de informação acionável. Isso tende a favorecer:

- identificação mais rápida da causa de uma falha;
- menor chance de responder com base em uma linha irrelevante;
- maior espaço para manter decisões e restrições importantes;
- menos necessidade de compactar a conversa precocemente.

### 3.4. É determinístico e auditável

Um resumo feito por outro modelo adicionaria custo, latência e risco de alucinação. O Sieve usa regras locais, permitindo testar exatamente quais linhas são mantidas e descartadas.

Isso é especialmente atraente em infraestrutura: o comportamento pode ser versionado, reproduzido e submetido a fixtures reais.

### 3.5. Pode evoluir para uma camada de qualidade de contexto

O potencial mais amplo não está apenas em reconhecer pytest ou npm. O projeto pode estabelecer um padrão em que todo output de ferramenta recebe uma política explícita de contexto:

- o que entra imediatamente;
- o que entra resumido;
- o que permanece recuperável;
- o que nunca deve ser persistido;
- quanto de orçamento de contexto cada classe de informação pode ocupar.

Nesse cenário, o Sieve funcionaria como um “firewall” ou uma camada de qualidade de serviço para contexto de agentes.

---

## 4. O que está bem resolvido no estado atual

### 4.1. Falha limpa do hook

O `main()` é protegido por uma captura ampla de exceções e o processo encerra com código zero. Se o filtro falhar internamente, ele não deve impedir a continuação da sessão.

Esse contrato é adequado: deixar de economizar é menos grave do que quebrar uma ferramenta ou substituir o output por um resumo incompleto sem proteção.

### 4.2. Raw salvo antes da destilação de outputs grandes

Para o fluxo acima do limiar, o raw é gravado antes de o resumo ser emitido. Se a gravação falhar, a exceção impede a emissão da versão reduzida e o output original permanece como fallback.

Essa ordem reduz significativamente o risco de perda permanente nos reconhecedores.

### 4.3. O plugin não emite um resultado maior que o original

O rodapé tem custo. Quando a redução não é suficiente para compensá-lo, o hook fica silencioso e deixa o conteúdo original seguir normalmente.

### 4.4. Reconhecedores usam múltiplos sinais

O projeto não tenta reconhecer um formato por uma única palavra. Pytest, Jest e Vitest possuem fingerprints adicionais, e os instaladores exigem combinações de sinais.

Essa estratégia reduz falsos positivos, principalmente quando uma documentação ou um log apenas cita uma linha parecida com a saída de uma ferramenta.

### 4.5. A suíte atual está saudável

Durante a auditoria, os 68 testes passaram. A suíte cobre:

- sanitização;
- outputs pequenos e grandes;
- formatos não reconhecidos;
- falsos positivos conhecidos;
- gravação de raw e estatísticas;
- UTF-8;
- stdin vazio ou JSON inválido;
- ordem dos reconhecedores;
- limite de tamanho;
- garantia de não emitir um resultado maior que o original.

Isso demonstra cuidado incomum para um projeto ainda pequeno. A ressalva é que testes baseados em fixtures comprovam o comportamento para os exemplos cobertos, não para todas as variações futuras dos formatos.

---

## 5. Riscos de perda ou ocultação de conteúdo importante

## 5.1. Classificação dos riscos

| Risco | Conteúdo permanece no raw? | Impacto potencial | Prioridade |
|---|---:|---|---:|
| Sanitização de output abaixo de 1.500 caracteres | Não | Perda permanente de detalhes | Alta |
| Corte genérico do meio acima de 20.000 caracteres | Sim | Informação crítica ausente do raciocínio imediato | Alta |
| Destilação de testes | Sim | Diagnóstico incompleto ou decisão prematura | Média/alta |
| Destilação de npm/pip | Sim | Perda de contexto sobre resolução e origem de pacotes | Média |
| Falso positivo de reconhecedor | Sim, acima do limiar | Grande parte de um output legítimo fica oculta | Média/alta |
| Concatenação de stdout e stderr | O raw salvo já contém a concatenação | Ordem temporal pode ser irrecuperável | Média |
| Limpeza ou remoção dos raws | Não, após exclusão | Rede de segurança deixa de existir | Alta |
| Falha silenciosa do hook | Original é preservado | Economia deixa de ocorrer sem diagnóstico | Baixa para conteúdo; média operacional |

### 5.2. Outputs pequenos são transformados sem raw

O limiar atual é 1.500 caracteres. Abaixo dele, o sistema aplica `sanitize()` e `collapse_repeats()` e pode emitir o resultado sem criar um arquivo raw.

Essa é a principal fragilidade em relação à promessa de recuperabilidade. Se alguma transformação remover informação significativa, não existe cópia original apontada pelo rodapé.

Possíveis casos:

- output curto contendo hyperlink ANSI cujo texto visível não contém a URL;
- snapshot em que espaços finais são relevantes;
- ferramenta que usa múltiplas linhas vazias como separador semântico;
- pequeno log interativo com informações antes e depois de `\r`;
- repetição em que a posição exata de cada ocorrência é relevante para análise posterior.

### 5.3. O tratamento de `\r` não reproduz todos os terminais

O sanitizador mantém apenas o trecho depois do último retorno de carro. Isso funciona para muitos spinners e barras de progresso, mas não é uma simulação completa de terminal.

Exemplo:

```text
abcdef\rxy
```

Dependendo das operações posteriores, um terminal pode manter caracteres antigos à direita, produzindo visualmente algo equivalente a `xycdef`. O sanitizador atual preserva somente `xy`.

Além disso, algumas ferramentas usam `\r` para status e podem incluir mensagens relevantes em estados intermediários. Assumir que apenas o último segmento importa é razoável para progresso, mas não é universalmente sem perda.

### 5.4. Remoção de ANSI pode apagar informação além de cor

Sequências ANSI não representam somente cores. Elas podem conter:

- hyperlinks OSC 8;
- títulos;
- movimentos do cursor;
- limpeza parcial da linha;
- atualizações de interfaces textuais.

Remover a sequência pode ser correto para cor, mas uma URL presente somente no hyperlink pode desaparecer. Movimentos de cursor também podem fazer com que a concatenação textual restante não corresponda exatamente à tela final.

### 5.5. Espaços finais e linhas vazias nem sempre são ruído

Espaços finais podem ser relevantes em:

- testes de snapshots;
- renderização Markdown;
- depuração de formatadores;
- comparação byte a byte;
- outputs que representam arquivos ou protocolos.

Da mesma forma, reduzir quatro ou mais quebras de linha pode alterar a representação exata de um conteúdo. Para logs comuns isso costuma ser seguro; para uma garantia universal de “lossless”, não é.

### 5.6. Colapso de repetições preserva contagem, não o conteúdo original

O marcador informa quantas vezes uma linha se repetiu, o que geralmente preserva o significado operacional. Ainda assim, o texto original não pode ser reconstruído de maneira byte-idêntica sem interpretar o marcador.

Também existe uma possibilidade de ambiguidade: uma ferramenta pode produzir naturalmente uma linha com o mesmo formato do marcador do Sieve.

Uma classificação mais precisa seria “compactação semanticamente representada”, e não “lossless” no sentido estrito.

### 5.7. O overflow remove o meio de qualquer output grande

O reconhecedor genérico dispara em qualquer texto sanitizado com mais de 20.000 caracteres. Ele mantém os primeiros 2.000 e os últimos 6.000 caracteres.

Essa heurística se baseia na observação de que muitos erros aparecem no fim. Porém, existem outputs em que o conteúdo mais importante fica no meio:

- primeiro erro seguido de milhares de mensagens secundárias;
- relatório com seções ordenadas por componente;
- diff grande cuja alteração crítica não está nas extremidades;
- dump de configuração;
- saída de benchmark com resultados intermediários;
- logs com múltiplos serviços concorrentes;
- saída gerada deliberadamente para ser consumida integralmente.

O raw evita perda física enquanto estiver disponível, mas o modelo só o abrirá se perceber que precisa dele. A ausência de uma linha importante pode justamente impedir essa percepção.

### 5.8. Pytest pode ocultar dados de depuração importantes

O reconhecedor preserva cabeçalhos de falha, linhas iniciadas por `E`, linhas destacadas por `>` e localizações. Ele descarta outros conteúdos da seção e, conforme documentado, `Captured stdout`.

Podem ficar apenas no raw:

- valores impressos durante o teste;
- logs capturados;
- warnings associados à causa;
- partes de traceback e encadeamento de exceções;
- contexto de fixtures;
- detalhes de setup/teardown.

Para falhas simples, a asserção costuma ser suficiente. Para erros de integração, captured output pode ser o principal sinal.

### 5.9. Jest e Vitest descartam frames que podem apontar a origem

O Jest remove linhas de stack iniciadas por `at`. O Vitest descarta code frames numerados. O resumo mantém a asserção e, em fixtures conhecidas, a localização principal.

Entretanto, o primeiro frame de código do usuário ou uma linha destacada pode ser mais útil que a mensagem da asserção, especialmente em:

- helpers compartilhados;
- exceptions assíncronas;
- wrappers de teste;
- falhas dentro de callbacks;
- erros causados fora do arquivo de teste.

### 5.10. npm e pip podem esconder detalhes de resolução

Os reconhecedores preservam resultados, warnings e errors conhecidos, mas descartam paredes de progresso e resolução.

Detalhes potencialmente relevantes incluem:

- origem de um pacote;
- versão escolhida durante a resolução;
- uso de cache;
- wheel versus compilação local;
- índice ou mirror utilizado;
- pacote que introduziu uma dependência transitiva;
- avisos com indentação ou formato novo que não correspondam às regexes atuais.

O filtro de pip já contempla uma forma específica de conflito (`pacote versão requires ...`), mas outras continuações podem não casar com essa regra.

### 5.11. Falsos positivos continuam possíveis

Múltiplos sinais reduzem bastante o risco, mas não o eliminam. Um documento, log agregado ou script pode conter simultaneamente fingerprints suficientes para parecer pytest, Jest, Vitest ou npm.

O risco cresce quando:

- um comando imprime a documentação e o output real juntos;
- vários subprocessos têm seus outputs concatenados;
- um CI envolve o reporter com cabeçalhos próprios;
- novas versões reutilizam os mesmos resumos com estrutura diferente;
- a saída contém exemplos de outra ferramenta.

Como o raw é salvo nos casos grandes, o problema geralmente será ocultação e decisão incorreta, não destruição imediata do conteúdo.

### 5.12. stdout e stderr perdem a ordem relativa

O payload fornece `stdout` e `stderr` em campos separados. O hook concatena primeiro stdout e depois stderr.

Se um processo alternou mensagens entre os dois canais, essa sequência temporal não pode ser reconstruída a partir do texto concatenado. O arquivo raw salvo pelo Sieve contém a concatenação feita pelo próprio hook, e não necessariamente a intercalação original.

Isso importa em:

- falhas concorrentes;
- logs de compilação;
- processos que imprimem progresso em stdout e erros em stderr;
- diagnóstico de qual evento ocorreu primeiro.

Esse risco também depende de como o Claude Code representa originalmente os dois campos ao usuário; deve ser verificado contra o comportamento real da versão hospedeira.

---

## 6. Riscos relacionados aos arquivos raw

### 6.1. Persistência de segredos

O raw é a principal rede de segurança, mas também duplica em disco tudo que apareceu no output. Isso pode incluir:

- tokens e chaves acidentalmente impressos;
- variáveis de ambiente;
- URLs assinadas;
- credenciais em mensagens de erro;
- nomes e dados pessoais;
- código ou dados proprietários;
- respostas de serviços internos.

Os arquivos são armazenados como texto comum, sem criptografia específica do projeto.

### 6.2. Acúmulo sem política de retenção

O README informa corretamente que os raws acumulam. No estado inspecionado, já existem vários arquivos repetidos na pasta `.sieve/raw`, confirmando que o comportamento ocorre na prática.

Sem rotação por idade, tamanho ou quantidade, podem ocorrer:

- consumo crescente de disco;
- retenção indefinida de segredos;
- dificuldade de localizar o raw correto;
- backups involuntários desse material;
- ferramentas de indexação ou antivírus processando dados sensíveis.

### 6.3. A rede de segurança não é permanente

O rodapé pode apontar para um arquivo que posteriormente foi:

- apagado manualmente;
- removido durante limpeza do plugin;
- excluído na desinstalação;
- movido por política do sistema;
- perdido em troca de máquina ou ambiente.

Assim, “recuperável” significa “recuperável enquanto aquele arquivo existir e estiver acessível”.

### 6.4. O caminho do raw entra no contexto

O rodapé revela um caminho local completo. Em muitos ambientes isso é aceitável e necessário para recuperação, mas pode expor:

- nome do usuário do sistema;
- estrutura de diretórios;
- nome do projeto;
- detalhes de instalação do plugin.

Não é uma vulnerabilidade isolada no uso local, mas deve ser considerado em contextos compartilhados, relatórios exportados ou conversas copiadas.

---

## 7. Limitações das métricas de economia

O cálculo atual utiliza aproximadamente quatro caracteres por token. Essa métrica é simples, transparente e útil para acompanhar tendência, mas não mede tokens reais.

A diferença pode variar bastante em:

- código;
- JSON;
- caminhos longos;
- hashes;
- idiomas diferentes do inglês;
- Unicode;
- conteúdo com muita pontuação;
- tokenizers diferentes.

Além disso, a métrica mede a diferença entre caracteres de entrada e saída naquela intervenção. Ela não mede diretamente:

- desconto de cache;
- custo de contexto nas rodadas seguintes;
- redução de compactações;
- possível necessidade de abrir o raw;
- comandos repetidos porque um detalhe foi omitido;
- ganho de qualidade ou tempo de resposta.

Portanto, os números devem continuar rotulados como estimativa. Para validar impacto econômico real, seria necessário comparar sessões equivalentes com e sem o plugin usando métricas fornecidas pela plataforma.

---

## 8. Limitações atuais para adoção ampla

### 8.1. Cobertura restrita ao Bash

O Sieve não filtra atualmente ferramentas como `Read`, busca, web, MCPs ou outros canais de tool output. Isso limita a economia total em sessões nas quais leitura de arquivos ou ferramentas externas dominam o contexto.

### 8.2. Cobertura limitada de ecossistemas

Os reconhecedores atuais atendem bem ao ecossistema Python e JavaScript, mas ainda não cobrem, por exemplo:

- Cargo/Rust;
- Go test;
- Gradle/Maven;
- dotnet test;
- linters;
- TypeScript compiler;
- Docker;
- Kubernetes;
- logs estruturados;
- ferramentas de infraestrutura.

Essa restrição é coerente com uma v1, mas impede que o ganho máximo se aplique a todos os projetos.

### 8.3. Dependência dos formatos textuais

Reporters mudam entre versões, flags e ambientes. Um reconhecedor pode:

- deixar de reconhecer e simplesmente não economizar;
- reconhecer parcialmente e omitir uma nova seção importante;
- confundir output agregado com o formato esperado.

O primeiro modo de falha é seguro. Os dois últimos exigem fixtures variadas e observabilidade contínua.

### 8.4. Falhas internas são silenciosas

O silêncio protege a sessão, mas dificulta descobrir que o plugin ficou inativo. Exemplos:

- Python incompatível;
- mudança no payload do Claude Code;
- falta de permissão para gravar raw;
- erro de encoding;
- instalação incompleta;
- exceção introduzida por um reconhecedor.

O usuário pode acreditar que está economizando quando o fallback original está sendo usado em todas as chamadas.

---

## 9. Divergências entre as garantias declaradas e o comportamento observado

### 9.1. “Lossless” não é verdadeiro no sentido byte a byte

O sanitizador e o colapso de repetição alteram o texto. Na maioria dos logs isso elimina apenas ruído ou preserva o significado, mas não garante reconstrução exata.

Terminologia mais rigorosa poderia separar:

- **byte-lossless:** o original pode ser reconstruído exatamente;
- **semanticamente representado:** o significado esperado é mantido por uma transformação;
- **lossy com raw:** detalhes saem do contexto, mas o original é armazenado;
- **lossy sem raw:** transformação irreversível.

No estado atual, a camada geral mistura as três primeiras expectativas e pode cair na quarta para outputs pequenos.

### 9.2. “Raw sempre salvo antes de qualquer corte” possui exceção

Isso é verdadeiro para o fluxo de outputs com pelo menos 1.500 caracteres que chega à etapa de raw. Não é verdadeiro para sanitização e colapso abaixo do limiar.

### 9.3. “Reconhece ou repassa” possui o overflow como exceção

O overflow corta qualquer formato acima do limite, ainda que não reconhecido. Essa decisão está documentada no design, mas a garantia pública precisa deixar explícito que outputs muito grandes são sempre truncados no contexto.

### 9.4. “Nada se perde de verdade” depende da existência do raw

Mesmo nos casos em que o raw foi criado, a recuperação depende de retenção, permissões e estabilidade do caminho. Depois de excluir o arquivo, o conteúdo omitido passa a estar perdido.

---

## 10. Cenários concretos de benefício e risco

### Cenário A — pytest com duas falhas em centenas de testes

**Benefício:** muito alto.  
**Risco:** moderado.

O modelo normalmente precisa das falhas, asserções e resumo. A remoção dos testes aprovados é altamente eficiente. O risco aparece quando captured stdout, fixture setup ou traceback contém a causa real.

### Cenário B — instalação npm bem-sucedida

**Benefício:** alto.  
**Risco:** baixo a moderado.

Progresso, funding e audit boilerplate raramente ajudam. Porém, detalhes de versão e resolução podem importar quando o comportamento mudou após a instalação.

### Cenário C — output desconhecido de 10.000 caracteres

**Benefício:** apenas sanitização e repetições.  
**Risco:** geralmente baixo, exceto pelas transformações gerais.

O princípio reconhecer-ou-repassar funciona bem aqui: todas as linhas de conteúdo são preservadas, salvo as mudanças do sanitizador e colapso.

### Cenário D — output desconhecido de 100.000 caracteres

**Benefício:** enorme em tamanho.  
**Risco:** alto para o raciocínio imediato.

O meio é removido independentemente do formato. O raw preserva o material, mas o modelo pode não saber que a linha necessária estava na seção omitida.

### Cenário E — pequeno output com hyperlink ANSI

**Benefício:** mínimo.  
**Risco:** perda permanente da URL.

Como o texto fica abaixo do limiar, o raw não é salvo. Se o endereço existia apenas na sequência OSC, ele não poderá ser recuperado pelo rodapé.

### Cenário F — log contendo segredo

**Benefício:** depende do formato.  
**Risco:** segurança e retenção.

O segredo pode sair do contexto resumido, mas permanecer indefinidamente em texto puro no diretório de dados do plugin.

---

## 11. Prioridades recomendadas

As recomendações abaixo são analíticas; nenhuma foi implementada durante esta auditoria.

### Prioridade 1 — tornar a garantia de perda tecnicamente precisa

Definir explicitamente quais operações são:

- byte-lossless;
- semanticamente compactadas;
- lossy com raw;
- lossy sem raw.

Isso evita que usuários interpretem “lossless” como preservação exata quando o sistema remove espaços, URLs ANSI ou estados intermediários de `\r`.

### Prioridade 2 — revisar a ausência de raw abaixo do limiar

Opções conceituais incluem:

- só aplicar transformações comprovadamente seguras abaixo do limiar;
- salvar raw sempre que qualquer transformação não reversível ocorrer;
- não emitir mudanças pequenas quando não houver ganho relevante;
- tratar ANSI simples de cor separadamente de OSC, cursor e outras sequências.

### Prioridade 3 — explicitar ou tornar configurável o overflow

O usuário deveria compreender claramente que qualquer output acima do limite perde o meio no contexto. Possíveis políticas futuras:

- opt-in para truncamento genérico;
- limites configuráveis;
- preservação de linhas com padrões de erro em todo o documento;
- índice das seções omitidas;
- amostragem por blocos, em vez de apenas início e fim.

### Prioridade 4 — criar política de retenção e segurança dos raws

Deveriam ser definidos:

- prazo de retenção;
- limite máximo de disco;
- limpeza por idade ou quantidade;
- permissões restritas;
- comportamento na desinstalação;
- exclusão ou mascaramento opcional de segredos;
- indicação clara de que apagar raws remove a recuperabilidade.

### Prioridade 5 — preservar melhor o primeiro caminho de diagnóstico

Antes de descartar stack frames e captured output, avaliar regras como:

- manter o primeiro frame pertencente ao projeto;
- manter um pequeno trecho de captured stdout por falha;
- manter warnings associados diretamente ao teste com falha;
- preservar o primeiro erro completo e resumir os subsequentes.

### Prioridade 6 — ampliar testes adversariais

Além de fixtures reais, seriam úteis:

- property-based tests para terminal e Unicode;
- fuzzing do hook e dos reconhecedores;
- fixtures de várias versões dos reporters;
- outputs mistos de múltiplas ferramentas;
- documentos que contêm fingerprints completos;
- testes com informação crítica no meio do overflow;
- testes de hyperlink OSC 8;
- testes de ordem entre stdout e stderr;
- testes de retenção e indisponibilidade posterior do raw.

### Prioridade 7 — separar economia estimada de economia faturada

Manter `chars / 4` como telemetria local simples, mas evitar tratá-la como prova final de redução de custo. Uma avaliação robusta deveria medir:

- tokens reais de entrada;
- tokens em cache;
- número de compactações;
- necessidade de abrir raws;
- comandos repetidos;
- tempo até resolução da tarefa;
- custo final de sessões comparáveis.

### Prioridade 8 — oferecer observabilidade sem quebrar o fallback

O hook deve continuar silencioso para stdout quando falhar, mas pode haver um canal local de diagnóstico controlado, com tamanho limitado e sem dados sensíveis, para que o usuário saiba se o plugin está ativo.

---

## 12. Avaliação final

### Potencial de inovação

**Alto.** O Sieve ocupa um ponto arquitetural pouco explorado: a fronteira entre ferramentas e contexto do modelo. A combinação de determinismo, baixo custo e possibilidade de recuperação é forte.

### Maturidade da implementação

**Boa para uma versão inicial.** O código é pequeno, legível, possui contrato de falha cuidadoso e uma suíte relevante de testes.

### Risco de perda permanente no estado atual

**Baixo em frequência provável, mas real e relevante em garantia.** O principal caso são transformações gerais em outputs abaixo de 1.500 caracteres, nos quais não há raw.

### Risco de informação importante não entrar no raciocínio

**Moderado.** Reconhecedores removem deliberadamente detalhes de diagnóstico, e o overflow pode ocultar qualquer conteúdo localizado no meio de outputs grandes.

### Risco de segurança e retenção

**Moderado a alto, dependendo do ambiente.** O raw melhora recuperabilidade, mas persiste outputs completos e potencialmente sensíveis sem política automática de retenção.

### Veredito

O conceito merece continuidade. Ele pode gerar ganhos grandes em fluxos com testes, instalações e logs repetitivos, além de melhorar a qualidade do contexto. Para evoluir de um plugin eficiente para uma camada confiável de infraestrutura, o projeto precisa tornar suas categorias de perda explícitas e tratar a segurança e o ciclo de vida dos raws como parte central do produto, não apenas como detalhe operacional.

O ponto decisivo é este:

> O Sieve não deve prometer apenas que reduz texto. Sua promessa mais valiosa pode ser reduzir contexto com uma política de perda conhecida, verificável e recuperável.

---

## 13. Referências internas examinadas

- `README.md`
- `docs/superpowers/specs/2026-07-13-sieve-design.md`
- `docs/superpowers/specs/2026-07-13-sieve-v1.1-recognizers.md`
- `sieve/hook.py`
- `sieve/sanitize.py`
- `sieve/recognizers.py`
- `sieve/report.py`
- `sieve/tests/test_hook.py`
- `sieve/tests/test_sanitize.py`
- `sieve/tests/test_recognizers.py`
- `sieve/tests/test_report.py`
- fixtures reais presentes em `sieve/tests/fixtures/`

