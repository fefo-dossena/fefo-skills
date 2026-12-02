# Ficha: Empire Vision (EV)

Contexto do cliente para a skill `vsl-batch-editor` (17/11/2026: a skill ficou genérica; o que é só da EV mora aqui).
Dados de máquina (pastas, loudness, checagens ligadas): `empire-vision.json` ao lado. Conector, Slack, Frame.io e
banners de BF: `@EMPIRE VISION/CLAUDE.md`. Origem e data de cada regra: `_FLUXO_VSL/historico_regras.md`.

## O que é
- Batches de anúncio (VSL/UGC) de **Neurobella** e **VisioVance**, pedidas por card no Notion (pega: `_FLUXO_VSL/scripts/monitor/PEGA.md`).
- Raiz: `@EMPIRE VISION/2026` (no PC, `G:/Meu Drive/@CLIENTES/@EMPIRE VISION/2026`). Batch nova = cópia de `_BATCH_MODELO/`.
- Aprova: o Fefo (ou o `aprovador` do perfil). Cliente revisa: Louise, Daniel, Umut.
- Sessões no grupo **EMPIRE VISION** da barra lateral.

## Perfil e começo
```
cat ~/.vsl-batch-editor/raiz                                   # a raiz desta máquina
cd "<raiz>/_FLUXO_VSL/scripts" && py fluxo.py perfil            # quem usa, contas, quem aprova
py fluxo.py status "<pasta da batch>"                           # o que falta, por módulo
```
- Sem raiz ou sem perfil: módulo `configurar`. Perfil sem `fonte_da_skill` (outra pessoa): antes,
  `py "<pasta da skill>/scripts/fluxo.py" instalar "<raiz>"`.
- Onde a skill diz "o Fefo" como quem aprova: o `aprovador` do perfil. Geração → `geracao`; Frame.io → `frameio.pasta`;
  Drive → `drive.conta`; Notion → `notion` (`usar: false` = não mexer); entrega → `entrega.horario`; Clock → `clock`.
  Item em `pendente`: o módulo que precisa dele para e diz o que falta.

## Motor: `08_auto/plano.json`
- A batch inteira está no `plano.json` (falas, cenas, personagens, frascos). O `status` sabe o que falta ou está velho;
  o `fazer` roda só as etapas locais pendentes, pelo `montador`. Depois de qualquer mudança: `status` → `fazer`.
- Passo 0: baixar, **assistir** e decupar o ref quadro a quadro (`modulos/02_referencia.md`; regra única em
  `@CLIENTES/_FLUXO/LEIA-ME.md`, seção "Ref no briefing") antes do banco e do plano. Sem decupagem, não há plano.
- **Banco antes de gerar:** toda batch nova passa pelo módulo `banco`; cada cena REUSE ou NEW em `08_auto/banco_reuso.tsv`;
  só o NEW entra no pedido de crédito.
- Script do CS e ref a 100% (Fefo, 19/11/2026): `brief_regras` e `brief_conflitos` no `plano.json` (o `lint_plano` trava sem eles). Notas que já
  voltaram do cliente: `_FLUXO_VSL/preferencias_daniel.md`, lido no plano de toda batch.

## Geração
- Kie da EV (`kie.py`; `kie.py saldo` antes). Higgsfield só com pedido do Fefo (`modulos/higgsfield.md`).
- **Vídeo por tipo (Fefo, 25/11/2026; substitui o "Seedance só em Drama ad" de 30/10):** avatares, pessoas e
  cenas-chave no **Seedance em 480p** (o `kie.py` recusa outra resolução); b-roll, animações e complementos no
  **Kling**. Gemini Omni segue liberado. Modelo falhou: pare e avise, sem trocar sozinho.
- Geração em `kie.py lote`, com `08_auto/pedidos_<etapa>.json`. Reserva de crédito em `scripts/monitor/reservas.json`;
  teto e gasto no `08_auto/ESTADO.md`.
- Clipe do Kling/Seedance entra depois do trecho parado do início (`inicio` ≥ 0,5 s, `scripts/inicio_movimento.py`);
  fala ~3,3 palavras/s; emendas no silêncio e antes do estalo do fim do Seedance.
- Hooks: `modulos/hooks.md` (tirado do board "Great hooks" do Hookd; o ref manda no estilo).

## Padrão de qualidade (Umut, 17/11/2026: vale para toda batch, nova ou revisão)
Origem: aviso do Umut no Slack e Loom "Why Our Meta Ads Videos Fail Sales" (17/11). Ele e os estrategistas conferem
cada vídeo; o que for quase todo IA, sem b-roll ou lento volta. Público: 50-60+ com degeneração macular e retinopatia
diabética, com medo de ficar cego e de injeção, com raiva e dor.
- **70% b-roll real, no máximo 30% IA.** Pessoas, situações e emoções reais de YouTube, TikTok, Pinterest e banco de
  imagens. IA só para o mecanismo médico (olho, retina) ou cena que não existe pronta.
- **B-roll novo a cada 2-3 s**, e cada frase do roteiro com o visual que combina. Nunca a mesma pessoa falando por muitos
  segundos sem corte (o Loom cita 17 s como o erro).
- **Mostrar os sintomas na tela:** visão borrada, manchas escuras, moscas volantes, ofuscamento, "janela suja".
- **Gancho que para o scroll nos 3 primeiros segundos.** Nenhum momento morto.
- **Som:** efeitos, risers e música que criam tensão; legenda em todo vídeo. Nada de música alegre para esse público.
- **Formatos fora para este público:** song ad, estilo Pixar e talking head sem b-roll. Bons: VSL "OG" (estilo Noroo),
  mecanismo médico, listicle e comparação (meio do funil), oferta (most aware). Drama ad funciona se bem feito.
- **Frasco certo:** foto real do produto; nunca frasco gerado por IA.
- **Ref do estrategista manda:** a edição tem de parecer com o vídeo de referência.
- **Estudar:** SmoothSpine, Relivex, Koprez, Noroo, Hike Footwear e LifeX. Referência interna: os VSLs da Ria.
- Conflito com regra antiga (ex. "AD do Daniel sempre com música"): a música fica, mas de tensão, não alegre.

## Call do time de edição (Umut e Daniel, 19/11/2026: vale para toda batch; Fefo: "pode por os 4")
Ata: segundo cérebro, `3 Recursos/Call de edição da EV - menos slop.md`. Exemplo negativo: BATCH#4614 (hook chato, VO robótica,
b-roll com cara de stock, sem música).
- **Mesma VO e mesma música do ref.** A trava do ref confere (bloco `audio` do `ref_estrutura.json`): gênero, ritmo da fala e BPM.
- **Filtro anti-stock.** B-roll com cara de banco de imagem, com filtro ou com cena encenada é slop, **mesmo vindo do banco**.
  Sinais: pessoa posando ou sorrindo para a câmera, luz de estúdio, fundo branco ou limpo demais, cor lavada de catálogo,
  marca d'água, gesto ensaiado. Na escolha (`modulos/05a_banco.md`): olhe o clipe em tamanho grande e recuse o que tiver um
  desses sinais. Sem clipe real que passe: diga ao Fefo, com a cena e o que buscou. Não troque por stock.
- **B-roll literal ao roteiro.** Falou de bilberry, mostra bilberry de verdade.
- **VO sem cara de robô.** Toda batch com VO de TTS manda ao Fefo a amostra de 15 a 20 s (trava 1 de `REGRAS_DA_SESSAO.md`)
  antes de gerar o resto. Voz plana, sem ênfase ou com respiração errada = refazer a voz antes de montar.
- **Hook cheio.** Muita coisa acontece nos 3 primeiros segundos: cortes rápidos, e zoom só quando o ref faz.
- **Primeiros 15 s com problema, dor e prova** (depoimento ou demonstração). Roteiro do CS sem prova nos 15 s: avise o Fefo
  antes de planejar; não reescreva o roteiro.
- **Algo novo a cada 2 a 3 s:** outra cena (`@CLIENTES/_FLUXO/LEIA-ME.md`, seção "Cenas, não punch-in").
- Legenda: não copia a do ref; segue a regra da casa (Fefo, 19/11/2026: "as legendas tem que adaptar pras nossas leis").
- Em aberto, com o Fefo: de onde vem o b-roll real (banco com filtro, footage licenciada ou geração documental).

## Loom do Daniel (18/11/2026: vale para toda batch, nova ou revisão)
Análise e quadros: `_FLUXO/feedback/2026-11-18_daniel_loom/`. Ele citou o Fefo pelo nome por causa de stills (4382).
- **Zero still.** Nenhuma imagem parada nem packshot parado; nada de 2 ou mais planos seguidos de frasco só trocando o fundo.
  Frasco entra em clipe real com ação (mão pegando, abrindo, cápsula na mão). O `checar` trata plano parado como falha.
- **B-roll segue a frase.** Cada plano mostra o que a voz diz no momento (sintoma, ação, resultado). Ação concreta
  (dirigir, jogar o óculos no lixo, ler) = vídeo REAL de banco, não IA nem stock com cara de stock.
- **Nada de clipe repetido** no mesmo AD, e nada que contradiga o produto (Neurobella não tem cápsula escura) ou a lógica
  da cena (objeto que some).
- **Texto todo dentro do 4:5**, fora das bordas vermelhas da sala. Texto de hook e de cabeçalho no estilo do board
  "good edited ads" do Daniel (nativo, caixa branca, letra preta, curto e médio): nem pequeno demais, nem gigante.
  Emoji só o da Apple e nunca cortado.
- **Uma ideia por legenda:** lista ("dry eyes, floaters, risks") quebra um item por legenda.
- **Avatar falando mexe o corpo:** mãos e gestos naturais no prompt, postura de quem fala com a câmera. Só a boca = falso.
- **Sem deadspace no hook** e espaço vazio de layout no mínimo.
- **Vídeo real vem do banco** (aba "Real footage", 18/11/2026): busca `real=1` em toda cena antes de pensar em IA (`modulos/05a_banco.md`).
- **Trava de 70% real em segundos** (skill do Matthew, 18/11/2026): `lint_plano.py` soma b-roll real x IA pelo campo `origem` de cada cena; IA só no mecanismo; nada passa de 3 s num plano. Palavras de busca: `modulos/broll_biblioteca.md`.
- **Export em 30 fps** (Fefo, 18/11/2026: o 60 fps com interpolação deixava rastro de movimento; voltou a 30). Em aberto: música a "30% de volume".

## Regras só da EV
- **ED descontinuado** nas duas marcas: card de ED não se pega; avisar o Fefo.
- **AD do Daniel sempre com música.** Sem trilha no banco ou no card: `kie.py suno` / `suno-ref` no Kie da EV, com ok de crédito.
- **VisioVance só em eye vitamin.** Outro nicho sai só Neurobella.
- **Criador real é intocável:** bruto de criador contratado usa vídeo e voz originais; nada de voz de IA nem avatar parecido.
  Bruto difícil: avisar a Louise antes.
- **Legenda (18/11/2026, aprovada pelo Daniel; SEMPRE na EV):** regra única em `@CLIENTES/_FLUXO/LEIA-ME.md`, seção Legenda
  (estilo, zona segura de Meta e TikTok, posição pelo enquadramento). Os valores não se repetem aqui.
- **Black Friday e promo:** só batch BF ou promo sai também em 1,91:1 (1200×628) e 1:1 (1200×1200); batch comum só vertical.
  Banners de BF Late e BFCM: `@EMPIRE VISION/CLAUDE.md`. Em aberto o pixel do vídeo: perguntar antes de exportar BF.
- Loudness −20 LUFS (no `empire-vision.json`).
- **Pods e QC (aviso da EV, 23/11/2026; o Fefo aplicou em 24/11):** todo vídeo passa pelo QC da **Jalila** (lead editor)
  antes do estrategista. Ela revê quadro a quadro no Frame.io e dá nota de 1 a 5. Editor com 5 a 10 rodadas sem melhorar
  sai da empresa. O Fefo (Felipe) passou do pod do Daniel para o do **Abhishek** (#team-abhishek). Em 24/11 os cards dele
  ainda estavam em "Not started Shahzad", com Assigned to = fefo: pegar pela atribuição, não pela coluna. Com a troca de
  pod, a regra "AD do Daniel sempre com música" vale só para card do Daniel.
- **QC quer doc realista (Jalilah, 4453 V1, 26/11/2026):** o vídeo tem um look só, realista, do começo ao fim. Terror, sangue, agulha gigante, bonequinhos, objeto que vira pó, borda vermelha e metáfora fantástica de sintoma voltam como nota, mesmo quando o brief pede ("FearAnimation", "short horror film"). Sintoma = efeito de visão literal (borrão, ofuscamento, mancha). Brief que pede terror, fantasia ou animação: pergunte ao Fefo no plano, antes de gerar, com este risco escrito.
- **Content Bank (SOP da EV):** além de procurar antes de gerar (`modulos/05a_banco.md`), guardar no banco os clipes
  reutilizáveis ao fim da batch.
- **Propostas do SOP ainda não aprovadas (24/11/2026; seguir o processo atual até a EV aprovar):** um link do Frame.io
  por marca (Neurobella e Visiovance) com pastas 9:16 e 4:5; 9:16 primeiro e 4:5 só depois do 9:16 aprovado; nome
  `Marca_TaskID_Variante_Formato_vNN` só quando o card não der nome; "Logging In/Out" em #daily-check-in.

## Nomes
- Falas: `03_avatar/hold/F01.mp4` (com marca: `F06_neurobella.mp4`); hooks `03_avatar/hooks/H1.mp4`.
- B-roll: `04_broll_hold/geral/S05_<nome>.mp4`; produto `04_broll_hold/<produto>/S03_<nome>.mp4`; hooks `05_broll_hooks/hook1/H1-01_<nome>.mp4`.
- IDs de geração em `08_auto/falas_ids.tsv` e `08_auto/broll_ids.tsv`. Corte à mão em `08_auto/cortes/<clipe>.manual.json` vence o automático.
- **AD final = título exato do card + marca + AD:** `BATCH#3215 - Thinning Shield - Macular Degeneration - L2 - Problem Aware - Daniel - Neurobella - AD1.mp4`.
  Título do `batch.json` → `card`. Só `/ : * ? " < > | \` viram "-". Nome antigo: `fluxo.py renomear "<batch>"`.
- Exports: `09_export/<p>/`; anteriores em `09_export/_old/V<k>/<p>/`. Sem XML do Premiere. O nome do AD não muda entre
  versões: no Frame.io a V2+ entra na pilha de versões do mesmo vídeo (`frameio.py nova`, desde 24/11/2026).

## Entrega
- Sala de revisão (`modulos/11_review_room.md`), OK escrito no chat, então na hora: Frame.io (conta de time, `frameio_ev.py`),
  "Ready for view" em texto normal, comentário no card do Notion, status **QC NEEDS TO REVIEW**, "Done - CS needs to Review"
  no `clock.dia_json`. O OK cita esses passos. Clock Out só quando o Fefo pedir. Detalhe: `modulos/09_entrega.md`.
- Por último: registro no segundo cérebro (Aprendizados das batches, diário, nota).
- Aprendizado novo: `py scripts/anotar.py "<título>" "- item"` (diário em `CALIBRACAO/`; consulta só com `grep -rn -i`).
