# Radar de teses tributárias

A cada meia hora um robô procura decisões e notícias tributárias e publica num **site seu**, que você abre no celular (Android ou iPhone) e pode deixar na tela inicial como se fosse um aplicativo. O robô olha:

- STF, STJ e CARF;
- Receita e PGFN;
- reforma tributária: CBS, IBS, Imposto Seletivo e a transição do PIS/COFINS;
- portais jurídicos: JOTA, Conjur, Migalhas e Valor.

Cada notícia ganha uma nota:

- **Nota alta** (tema novo de repercussão geral ou repetitivo, mudança de entendimento no CARF, tese nova): aparece no site com o carimbo **"Tese forte"**.
- **Nota média**: aparece no site, sem o carimbo.
- **Nota baixa**: o robô descarta.

**Custo zero.** O robô e o site rodam no GitHub, de graça. Se quiser, dá pra receber os avisos também no **WhatsApp**, de graça (passo 7, opcional).

---

## Como colocar no ar (uns 15 minutos, uma vez só)

### 1. Criar a conta nova no GitHub

1. Entre em **github.com/signup** e crie a conta. A gratuita basta.
2. Confirme o e-mail.
3. Pense bem no **nome de usuário**: ele vai fazer parte do endereço do site.
   Exemplo: o usuário `radar-henrique` dá o site `radar-henrique.github.io/monitor-teses`.

### 2. Criar o repositório (a "pasta" do robô no GitHub)

1. No GitHub, clique no **+** (lá em cima, à direita) e depois em **New repository**.
2. Em **Repository name**, escreva `monitor-teses`.
3. Marque **Public**. O site grátis do GitHub só funciona com repositório público (veja "Bom saber", no fim).
4. Clique em **Create repository**.

### 3. Subir os arquivos

1. Descompacte o `monitor-teses.zip` no computador.
2. Na página do repositório, clique no link **uploading an existing file**.
3. Abra a pasta descompactada, selecione **tudo o que está dentro dela** e arraste para a página. Isso inclui a pasta `.github`, que começa com ponto.
   - **No Mac**, pastas que começam com ponto ficam escondidas. Aperte **Cmd + Shift + .** (ponto) no Finder para ver.
4. Clique em **Commit changes**.
5. Confira se a pasta `.github` aparece na lista do repositório. Se não subiu:
   1. Clique em **Add file** e depois em **Create new file**.
   2. No nome, digite exatamente `.github/workflows/monitor.yml`.
   3. Abra o `monitor.yml` no Bloco de Notas, copie todo o conteúdo e cole lá.
   4. Clique em **Commit changes**.

### 4. Ligar o site

1. No repositório, clique em **Settings** e depois em **Pages** (no menu da esquerda).
2. Em **Build and deployment**, no campo **Source**, escolha **GitHub Actions**.
3. Pronto, não precisa salvar nada.

### 5. Ligar o robô

1. Clique na aba **Actions**. Se aparecer um botão verde pedindo permissão, clique nele.
2. À esquerda, clique em **Radar de teses tributárias**.
3. À direita, clique em **Run workflow** e depois no botão verde **Run workflow**.
4. Espere uns 2 minutos, até aparecer o ✓ verde.

Daqui pra frente o robô roda sozinho a cada meia hora, mesmo com o computador desligado.

> Se aparecer um **X vermelho**, clique na rodada para ver em qual parte deu erro. O mais comum é a parte **Publicar o site** falhar porque o passo 4 não foi feito. Faça o passo 4 e rode de novo.

### 6. Abrir o site e pôr no celular

O endereço é **`https://SEU-USUARIO.github.io/monitor-teses/`**. Ele também aparece em **Settings → Pages**.

Abra no celular e coloque na tela inicial:

- **Android:** no Chrome, toque no menu ⋮ e em **Adicionar à tela inicial**.
- **iPhone:** no Safari, toque em **Compartilhar** e em **Adicionar à Tela de Início**.

Vai aparecer um ícone roxo com um carimbo **§**.

**No site:**

- **Fortes / Todas:** escolhe se aparecem só as teses fortes ou tudo.
- **STF, STJ, CARF, Receita e PGFN, Reforma tributária:** filtra por assunto.
- **Campo de busca:** filtra pelo que você digitar. Se não achar nada, oferece procurar no Google Notícias.
- **Bolinha roxa e a palavra "nova":** marcam o que chegou desde a sua última visita.
- **Aviso em laranja no topo:** aparece se o robô parar de rodar.

### 7. (Opcional) Receber os avisos no WhatsApp, de graça

Isso usa o **CallMeBot**, um serviço gratuito que manda mensagens só para o seu próprio número. Com ele ligado, você recebe no WhatsApp:

- cada **tese forte**, assim que aparecer (até 3 por rodada);
- um **resumo curto às 8h**.

**Para ligar:**

1. Entre em **callmebot.com**, abra a parte de **WhatsApp** e siga as instruções de lá:
   - salvar o número deles nos seus contatos;
   - mandar a frase de autorização que o site indica.

   Eles respondem no WhatsApp com a sua **apikey**, que é um número.
2. No GitHub, vá em **Settings → Secrets and variables → Actions → New repository secret** e crie dois segredos:
   - **Name:** `WHATSAPP_NUMERO`. **Secret:** seu número com 55 e o DDD, só números (exemplo: `5562999998888`).
   - **Name:** `WHATSAPP_APIKEY`. **Secret:** a apikey que o CallMeBot mandou.
3. Na próxima rodada (em até meia hora) chega no seu WhatsApp: **"✅ Radar de teses tributárias ligado no seu WhatsApp!"**.

Os segredos ficam escondidos, mesmo com o repositório público.

---

## Ajustar o que o robô procura

Tudo fica na pasta `config`. Para mudar:

1. Abra o arquivo no GitHub.
2. Clique no **lápis**.
3. Altere o que quiser.
4. Clique em **Commit changes**.

A mudança vale a partir da próxima rodada.

**`termos.txt`:** as palavras e o **peso** de cada uma. A nota é a soma dos pesos das palavras que aparecem na notícia.
- Para dar mais destaque a um assunto, aumente o peso.
- Se uma palavra só traz bobagem, diminua o peso ou ponha a palavra em `[ignorar]`.

**`buscas.txt`:** as buscas no Google Notícias. Para cobrir um assunto novo, acrescente uma linha. Exemplo: `ITCMD – teses | ITCMD tese STF`.

**`ajustes.txt`:**
- `nota_alerta`: nota para ganhar o carimbo "Tese forte" (hoje **8**).
  - Muito carimbo? Suba para 9 ou 10.
  - Pouco carimbo? Desça para 7.
- `nota_resumo`: nota mínima para aparecer no site (hoje **4**).
- Também ficam aqui: por quantos dias as notícias ficam no site e a hora do resumo no WhatsApp.

**`feeds.txt`:** feeds diretos dos sites, como reforço. O rodapé do site mostra se algum não respondeu. Se não respondeu, é só apagar a linha.

---

## Bom saber

**O site é público.** O site grátis do GitHub exige repositório público. Isso quer dizer que:
- qualquer pessoa com o endereço consegue ver a lista de notícias (que já são notícias públicas);
- qualquer pessoa consegue ver a sua configuração de palavras.

O site pede ao Google para não aparecer nas buscas, e o endereço não é divulgado em lugar nenhum. Os segredos do WhatsApp continuam escondidos.

**"A cada meia hora" é aproximado.** Em horários de pico o GitHub às vezes atrasa alguns minutos.

**O filtro é por palavras-chave.** Pode passar coisa que não interessa e escapar alguma que interessa. Nas primeiras semanas, vale ajustar os pesos conforme o que aparecer. Todo carimbo é uma pista para analisar, não uma tese pronta.

**CallMeBot.** É um serviço gratuito de terceiros. Pode demorar ou mudar as regras. Se parar, o site continua funcionando normalmente.

**Regra do GitHub.** Pelos termos de uso, essas automações do GitHub ("Actions") são para projetos de software. Muita gente roda robôs leves assim sem problema. Se um dia o GitHub reclamar, o `robo.py` roda em qualquer computador ou servidor sem mudar nada: é só agendar o comando `python3 robo.py` para rodar a cada 30 minutos.

**Memória do robô.** Ela fica em `dados/estado.json`, e as notícias do site em `site/dados.json`. Por isso aparece um commit "Memória do robô" a cada rodada. É normal.
