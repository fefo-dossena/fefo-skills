# Parte do fluxo.py: montagem final do AD. Roda no mesmo espaço de nomes do fluxo.py (não importar sozinho).
import threading   # trava do hook<n>.mp4 dividido por hook e hold (02/12/2026)
import linha_do_tempo as LDT   # LDT.locais: overlay do Drive vira cópia no TEMP antes do ffmpeg (18/11/2026)


def _voz_ambiente(plano):
    """plano.estilo.voz_ambiente ("banheiro" ou dict): a voz ganha o som do cômodo na mixagem (ambiente_voz.py, Fefo
    18/11/2026). Sem a chave devolve None e nada muda. O stem [vzm] do checklist continua seco."""
    v = (plano.get("estilo") or {}).get("voz_ambiente")
    if not v: return None
    import ambiente_voz
    return ambiente_voz.config(v)
# ---------------------------------------------------------------- montagem final
# Regra do Fefo (02/11/2026): export sempre em 720p. A composição continua em 1080x1920 (posições em px de 1920)
# e só a saída desce; usado também em cartao.py e umtake.py.

# Prévia rápida (Fefo, 11/11/2026): com PREVIA=1 o encode final usa o chip do Mac (h264_videotoolbox, ~2,5 Mbps), que sai
# em segundos e quase não ocupa o processador. Serve para a sala e para o revisor julgarem corte, ritmo, legenda e som.
# O arquivo ganha um marcador "<saída>.PREVIA.txt" ao lado: enquanto ele existir, o vídeo NÃO é de entrega. O render
# normal (sem PREVIA) apaga o marcador. Entrega só de arquivo sem marcador.
def _codec_final(normal):
    if os.environ.get("PREVIA") == "1":
        return ["-c:v", "h264_nvenc" if sys.platform == "win32" else "h264_videotoolbox", "-b:v", "2500k", "-maxrate", "3500k", "-bufsize", "5M"]
    return normal

def _marca_previa(saida):
    m = saida + ".PREVIA.txt"
    if os.environ.get("PREVIA") == "1":
        open(m, "w").write("Prévia rápida (PREVIA=1): não entregar. Rode o render sem PREVIA depois do aprovado.\n")
    elif os.path.exists(m):
        os.remove(m)

# Loudnorm em 2 passadas: módulo único do núcleo, scripts/loudnorm.py (EV e TS chamam o mesmo; Central, 17/11/2026).
def _mede_loudnorm(mp4, lufs, tp):
    import loudnorm; return loudnorm.mede(mp4, lufs, tp, FF)

def _loudnorm_2p(mp4, lufs, tp=-1.5, tol=0.5):
    import loudnorm; return loudnorm.duas_passadas(mp4, lufs, tp, tol, FF)

def _silencio_real(mp4, ini=0.0, dur=None, db=-42):
    """[(inicio, fim|None)] dos silêncios do áudio (silencedetect), no tempo do trecho lido."""
    cmd = [FF, "-nostats", "-hide_banner"] + (["-ss", f"{ini:.3f}"] if ini else []) + (["-t", f"{dur:.3f}"] if dur else []) + ["-i", mp4, "-af", f"silencedetect=n={db}dB:d=0.05", "-vn", "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr
    out, aberto = [], None
    for m in re.finditer(r"silence_(start|end): (-?[\d.]+)", err):
        if m.group(1) == "start": aberto = max(0.0, float(m.group(2)))
        else: out.append((aberto if aberto is not None else 0.0, float(m.group(2)))); aberto = None
    if aberto is not None: out.append((aberto, None))
    return out
SAIDA_720 = "[vout]scale=720:1280:flags=lanczos,setsar=1[v720]"
# O estilo vem SEMPRE de plano.json -> "estilo", definido a partir de 01_refs/ da batch (módulo referencia).
ESTILOS = {
    "amarelo_contorno": "FontName=Arial Black,FontSize=16,PrimaryColour=&H0000E6FF,OutlineColour=&H00000000,BorderStyle=1,Outline=2.2,Shadow=0",
    "caixa_branca":     "FontName=Arial Black,FontSize=15,PrimaryColour=&H00000000,OutlineColour=&H00FFFFFF,BackColour=&H00FFFFFF,BorderStyle=3,Outline=6,Shadow=0",
    "caixa_branca_pequena": "FontName=Arial Black,FontSize=10,PrimaryColour=&H00000000,OutlineColour=&H00FFFFFF,BackColour=&H00FFFFFF,BorderStyle=3,Outline=4,Shadow=0",
    # caixa_branca 25% menor e caixa com metade da altura (pedido do Fefo, BATCH#2820)
    "caixa_branca_compacta": "FontName=Arial Black,FontSize=11,PrimaryColour=&H00000000,OutlineColour=&H00FFFFFF,BackColour=&H00FFFFFF,BorderStyle=3,Outline=1.5,Shadow=0",
    # caixa_branca 40% menor e caixa justa, quase do tamanho da fonte (pedido do Fefo, BATCH#2822)
    "caixa_branca_justa": "FontName=Arial Black,FontSize=9,PrimaryColour=&H00000000,OutlineColour=&H00FFFFFF,BackColour=&H00FFFFFF,BorderStyle=3,Outline=1,Shadow=0",
    "branca_contorno":  "FontName=Arial Black,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2.2,Shadow=0",
    # branca sem caixa, sans meio-negrito, contorno preto fino + sombra leve; usar com estilo.legenda.caixa_alta (ref
    # mini-filme "I lied" da Resilia, BATCH#2480: 1-2 linhas curtas na altura do peito). A Montserrat variável do Mac
    # sai fina/vazada no libass: usar Avenir Next Demi Bold.
    "branca_fina_caps": "FontName=Avenir Next Demi Bold,Bold=0,FontSize=11,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H99000000,BorderStyle=1,Outline=0.5,Shadow=0.3,Spacing=0.2",
    # branca regular, caixa normal, contorno preto fino + sombra leve, frase inteira em 1-2 linhas (ref cartoon da Resilia,
    # BATCH#2481): "Somebody called about a" ocupa ~60% da largura como no ref; usar com posicao peito_alto (~67% da altura)
    "branca_fina":      "FontName=Helvetica Neue,FontSize=10,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=1,Outline=0.4,Shadow=0.25",
    # branca_fina legível: negrito, 30% maior, contorno preto grosso + sombra; mesma posição, sem caixa, linha longa
    # quebra sozinha em 2 ("hard to read" na branca_fina sobre fundo cartoon vermelho, Zane, BATCH#2481 V2)
    "branca_legivel":   "FontName=Helvetica Neue,Bold=1,FontSize=13,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H99000000,BorderStyle=1,Outline=1.8,Shadow=0.9",
    # branca_legivel sem a sombra deslocada (a sombra semitransparente "sujava" a letra: Daniel, BATCH#3831 V2, 06/11/2026):
    # mesma fonte e tamanho, só contorno preto
    "branca_limpa":     "FontName=Helvetica Neue,Bold=1,FontSize=13,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=1.5,Shadow=0",
    # branca_limpa para o PC Windows (sem Helvetica Neue Bold: o libass caía na HelveticaNeue-Italic). Arial Bold 11 cabe
    # 33 caracteres em 1 linha. Contorno 0.6 ("contorno fino", nota do Fefo na sala da 3855 V2). "looks 3d and hard to read" (Frame.io, BATCH#3855 V2, 12/11/2026; escolha do Fefo):
    "branca_limpa_arial": "FontName=Arial,Bold=1,FontSize=11,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=0.6,Shadow=0",
    # palavra por vez, caixa alta, branca com brilho (ref Dr. Kegel, BATCH_2078). No layout "cartao" vira ASS próprio.
    "palavra_brilho":   "FontName=Helvetica Neue Medium,FontSize=14,PrimaryColour=&H00FFFFFF,OutlineColour=&H60000000,BorderStyle=1,Outline=1,Shadow=0",
    # PADRÃO ÚNICO desde 13/11/2026 (regra do Fefo, EV e TS): TikTok Sans Medium preta em pílula branca, nas proporções do
    # PSD _FLUXO/legenda/EXEMPLO LEGENDA.psd. Desenhada em PNG por _FLUXO/scripts/pilula.py (o header do hook vai junto,
    # no mesmo desenho); não usa o filtro subtitles. Os estilos acima ficam só para job antigo com manter_antigo (ok do Fefo).
    "pilula":           None,
}
LEGENDA_PADRAO = "pilula"
POSICOES = {"divisao": "Alignment=2,MarginV=150", "centro_baixo": "Alignment=2,MarginV=100", "centro": "Alignment=10,MarginV=0",   # 10 = meio (numeração antiga); 5 caía no topo (BATCH#3378)
            "meio_alto": "Alignment=6,MarginV=65",
            "peito_alto": "Alignment=2,MarginV=96",     # linha centrada em ~64% da altura (ref BATCH#2480)
            "peito": "Alignment=2,MarginV=55"}      # ~78% da altura, abaixo do rosto nas selfies (BATCH#2824)   # ~30% do topo (ref Paleovalley, BATCH#2824). force_style no .srt usa a
                                                     # numeração antiga do SSA: 1-3 base, +4 topo, +8 meio (6 = topo centralizado)

def ass_textos(B, plano, plan, HD, out, n=None, sem_header=False):
    """Textos fixos por cima do vídeo, lidos do plano: 'header' (topo, só durante o hook), 'hook_header' (um por hook:
    [1ª metade em faixa branca, 2ª metade em caixa vermelha], ref Smdge, BATCH#2820), 'titulo_hook' (um por hook, caixa azul
    na altura do peito, estilo.titulo_hook_y), 'callout' de cena
    (texto grande no meio; continua nas cenas seguintes que reaproveitam o mesmo clipe) e 'destaque' (pílula menor).
    Devolve False se não houver nada para escrever."""
    cen = {c["id"]: c for c in plano["cenas"]}; ev = []
    t = lambda x: "%d:%02d:%05.2f" % (x // 3600, x % 3600 // 60, x % 60)
    esc = lambda x: x.replace("{", "(").replace("}", ")")
    if plano.get("header") and not sem_header:
        ev.append(f"Dialogue: 0,{t(0)},{t(HD)},Header,,0,0,0,,{esc(plano['header'])}")
    tg = plano.get("tag_hook")      # tag curta no topo durante o hook, sem esconder a legenda (ref Smdge "WE LIED", BATCH#2822)
    if tg and (not tg.get("hooks") or n in tg["hooks"]):
        fim = HD
        if tg.get("so_broll"):    # some quando o avatar aparece (não cobre o rosto)
            fim = max([bb for cid, aa, bb, _ in plan if cen.get(cid, {}).get("tipo") == "hook"] or [HD])
        ev.append(f"Dialogue: 2,{t(0)},{t(min(fim, tg.get('dur', HD)))},Tag,,0,0,{tg.get('y', 360)},,{esc(tg['texto'])}")
    hh = plano.get("hook_header", {}).get(str(n)) if n is not None else None
    if hh and plano.get("hook_card", {}).get(str(n)): hh = None      # card em PNG no lugar (montar, BATCH#3375)
    if hh:
        import textwrap
        y = plano.get("estilo", {}).get("hook_header_y", 120)   # topo do bloco (px de 1920); 2820: terço inferior
        y = plano.get("estilo", {}).get("hook_header_y_hook", {}).get(str(n), y)   # outra altura só num hook (BATCH#3829 H2: lente do marido)
        for k, parte in enumerate(hh):
            ln = textwrap.wrap(esc(parte), plano.get("estilo", {}).get("hook_header_quebra", 24))   # 3214: 32 (24 deixava "vision" sozinha)
            txt = "\\N".join(ln)
            hdur = plano.get("estilo", {}).get("hook_header_dur")   # header só nos primeiros N s (ref: "banner first 5 s", 3855)
            ev.append(f"Dialogue: 0,{t(0)},{t(min(HD, hdur) if hdur else HD)},{'HookBranco' if k == 0 else 'HookVermelho'},,0,0,{y},,{txt}")
            y += 74 * len(ln) + 6
    th = plano.get("titulo_hook", {}).get(str(n)) if n is not None else None   # título que muda por hook (BATCH#3214: "Eye doctor")
    if th:
        ev.append(f"Dialogue: 0,{t(0)},{t(HD)},TituloHook,,0,0,{plano.get('estilo', {}).get('titulo_hook_y', 1240)},,{esc(th)}")
    for k, (cid, a, b, fl) in enumerate(plan):
        c = cen.get(cid, {})
        if c.get("callout"):
            b2 = b
            for cid2, a2, bb, _ in plan[k + 1:]:
                if cen.get(cid2, {}).get("usa") == cid: b2 = bb
                else: break
            txt = esc(c["callout"]).replace(" GET", "\\NGET")
            if c.get("callout_y"):   # topo do texto em px de 1920 (no meio cobria o nome no rótulo do frasco, BATCH#3222)
                txt = f"{{\\an8\\pos(540,{int(c['callout_y'])})}}" + txt
            ev.append(f"Dialogue: 1,{t(a)},{t(b2)},{'CalloutTopo' if c.get('formato') == 'cta_final' else 'Callout'},,0,0,0,,{txt}")
        if c.get("destaque"):
            b2, j = b, k
            for cid2, a2, bb, _ in plan[k + 1:]:
                if cen.get(cid2, {}).get("usa") == cid: b2, j = bb, j + 1
                else: break
            # avatar logo depois: o b-roll fica 0,1 s a mais na tela (montar) e o destaque sumia 3 quadros antes do corte
            # (BATCH#3215 V2, S37 -> médico; lascas.py acusava 3 quadros)
            if j + 1 < len(plan) and plan[j + 1][1] - b2 > 0.05: b2 += 0.1
            dy = plano.get("estilo", {}).get("destaque_y")   # centro em px de 1920 (no meio batia na legenda; BATCH#3217)
            pos = "{\\an5\\pos(540,%d)}" % int(dy) if dy else ""
            ev.append(f"Dialogue: 1,{t(a)},{t(b2)},Destaque,,0,0,0,,{pos}{esc(c['destaque'])}")
    if not ev: return False
    open(out, "w").write(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Header,Arial Black,56,&H00000000,&H00000000,&H00FFFFFF,&H00000000,0,0,0,0,100,100,0,0,1,5,0,8,70,70,190,1\n"
        "Style: HookBranco,Arial Black,62,&H00000000,&H00000000,&H00FFFFFF,&H00FFFFFF,0,0,0,0,100,100,0,0,3,8,0,8,60,60,210,1\n"
        "Style: HookVermelho,Arial Black,62,&H00FFFFFF,&H00FFFFFF,&H001E1ED8,&H001E1ED8,0,0,0,0,100,100,0,0,3,8,0,8,60,60,210,1\n"
        "Style: Callout,Arial Black,112,&H00FFFFFF,&H00FFFFFF,&H00193A6B,&H00000000,0,0,0,0,100,100,0,0,1,9,0,5,60,60,0,1\n"
        "Style: CalloutTopo,Arial Black,112,&H00FFFFFF,&H00FFFFFF,&H00193A6B,&H00000000,0,0,0,0,100,100,0,0,1,9,0,8,60,60,170,1\n"
        "Style: TituloHook,Arial Black,54,&H00FFFFFF,&H00FFFFFF,&H00512A1A,&H00512A1A,0,0,0,0,100,100,1,0,3,12,0,8,60,60,1240,1\n"
        "Style: Tag,Arial Black,66,&H00FFFFFF,&H00FFFFFF,&H002B1BE0,&H002B1BE0,0,0,0,0,100,100,1,0,3,16,0,8,60,60,360,1\n"
        "Style: Destaque,Arial Black,64,&H00FFFFFF,&H00FFFFFF,&H001E7BE0,&H001E7BE0,0,0,0,0,100,100,0,0,3,14,0,5,60,60,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(ev) + "\n")
    return True

def estilo_do_plano(plano, cfg):
    e = plano.get("estilo")
    if not e:
        raise SystemExit("plano.json não tem 'estilo'. Rode o módulo referencia (analisa 01_refs/ desta batch) antes de montar.")
    leg = e.get("legenda", {})
    # legenda SEMPRE pílula TikTok Sans Medium (regra do Fefo, 13/11/2026): o estilo da ficha/config não vale mais;
    # outro estilo no plano só passa com estilo.legenda.manter_antigo = true (job já em revisão, com ok do Fefo)
    nome = leg.get("estilo") or LEGENDA_PADRAO
    # checklist da Louise (Frente 4, 13/11/2026): lista fechada da ficha (checklist.estilos_legenda); fora dela, só com
    # estilo.legenda.pedido_brief = "<frase do brief que pede>". O ok do Fefo (manter_antigo) não vale com o checklist ligado.
    ck = FICHA.get("checklist", {})
    if ck.get("ativo"):
        lista_ok = ck.get("estilos_legenda", [LEGENDA_PADRAO])
        if nome not in lista_ok and not str(leg.get("pedido_brief", "")).strip():
            raise SystemExit(f"plano.json pede a legenda '{nome}', fora da lista do checklist da Louise ({', '.join(lista_ok)}). "
                             "Outro estilo só com o pedido escrito no brief: estilo.legenda.pedido_brief = \"<frase do brief>\". "
                             "Dispensa do Fefo não vale para este item.")
    elif nome != LEGENDA_PADRAO and not leg.get("manter_antigo"):
        raise SystemExit(f"plano.json pede a legenda '{nome}'. Desde 13/11/2026 a legenda é SEMPRE pílula TikTok Sans Medium "
                         "(regra do Fefo, EV e TS): troque estilo.legenda.estilo para \"pilula\" ou tire o campo. Job já em "
                         "revisão com o estilo antigo: só com ok do Fefo, estilo.legenda.manter_antigo = true.")
    if nome not in ESTILOS: raise SystemExit(f"Estilo de legenda '{nome}' ainda não existe em ESTILOS (fluxo.py): implemente antes.")
    av = e.get("avatar", {})
    return {"pb": bool(av.get("pb", False)),
            "pip": av.get("pip") if av.get("enquadramento") == "pip" else None,
            "layout": e.get("broll", {}).get("layout", "tela_cheia"),
            "pilula": nome == "pilula",
            "sub": (ESTILOS[nome] or "") + "," + POSICOES.get(leg.get("posicao", "centro_baixo"), POSICOES["centro_baixo"])}

def pip_pngs(w, h, raio, borda, pasta, s=12):
    """Máscara de cantos arredondados (w x h) e moldura da janela do picture-in-picture: borda branca de `borda` px e sombra
    leve de `s` px em volta (BATCH#3217). Devolve (máscara, moldura, s); a moldura vai em (x - borda - s, y - borda - s)."""
    from PIL import Image, ImageDraw, ImageFilter
    os.makedirs(pasta, exist_ok=True)
    mk = Image.new("L", (w, h), 0); ImageDraw.Draw(mk).rounded_rectangle([0, 0, w - 1, h - 1], raio, fill=255)
    W, H = w + 2 * (borda + s), h + 2 * (borda + s)
    sombra = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sombra).rounded_rectangle([s, s + 4, W - s - 1, H - s + 3], raio + borda, fill=110)
    fr = Image.new("RGBA", (W, H), (0, 0, 0, 0)); fr.putalpha(sombra.filter(ImageFilter.GaussianBlur(7)))
    ImageDraw.Draw(fr).rounded_rectangle([s, s, W - s - 1, H - s - 1], raio + borda, fill=(255, 255, 255, 255))
    mk.save(f"{pasta}/pip_mascara.png", compress_level=1); fr.save(f"{pasta}/pip_moldura.png", compress_level=1)
    return f"{pasta}/pip_mascara.png", f"{pasta}/pip_moldura.png", s

def srt_com_altura(sub, out, evs, alt, div=()):
    """SRT -> ASS (conversão do ffmpeg, mesma PlayRes 384x288 do SRT) com \\an5\\pos nas falas cuja altura mudou.
    alt = [(ini, fim, y)]; y <= 1 = fração da altura, > 1 = px de 1920; y = centro da legenda. Mesma regra da pílula
    (a primeira entrada que cobre o início da fala vale)."""
    subprocess.run([FF, "-nostdin", "-v", "error", "-y", "-i", sub, out], check=True)
    ls = open(out, encoding="utf-8").read().split("\n"); k = 0
    for i, l in enumerate(ls):
        if not l.startswith("Dialogue:") or k >= len(evs): continue
        ini = evs[k][0]; k += 1
        y = next((yy for s, f, yy in alt if s - 0.05 <= ini < f), None)
        if y is None: continue
        y = float(y); y = y if y > 1 else y * 1920
        a, b = l.split(",,0,0,0,,", 1)
        pos = lambda yy: "{\\an5\\pos(192,%.1f)}" % ((yy if yy > 1 else yy * 1920) * 288 / 1920)
        ls[i] = f"{a},,0,0,0,,{pos(float(y))}{b}"
        for s0, f0, cut, y2 in div:       # fala que cruza a troca de cena: 2ª parte em outra altura
            if abs(ini - s0) < 0.01 and ini < cut < evs[k - 1][1]:
                h = a.split(",")                       # Dialogue: layer,start,end,style
                t = lambda x: "%d:%02d:%05.2f" % (x // 3600, x % 3600 // 60, x % 60)
                ls[i] = ",".join([h[0], h[1], t(cut), *h[3:]]) + f",,0,0,0,,{pos(float(y))}{b}"
                ls[i] += "\n" + ",".join([h[0], t(cut), h[2], *h[3:]]) + f",,0,0,0,,{pos(float(y2))}{b}"
    open(out, "w", encoding="utf-8").write("\n".join(ls))
    return out

def _lado():
    """Módulo comum (núcleo, checagens/lado_montagem.py) que grava mix e camadas para o checklist; o mesmo da Trendscale."""
    for d in (os.path.join(AQUI, "checagens"), AQUI):  # PC: checagens/; plugin: scripts/
        if os.path.exists(os.path.join(d, "lado_montagem.py")) and d not in sys.path: sys.path.insert(0, d)
    import lado_montagem
    return lado_montagem

def _digital(path): return _lado().digital(path)

def _grava_lado(B, nome, dg, dados): return _lado().grava(f"{B}/{AUTO}", nome, dg, dados)

def _mede_mix(voz, trilha): return _lado().mede_mix(voz, trilha)

def _camadas_pilula(lista, y_leg, alt=()): return _lado().camadas_pilula(lista, [y_leg] + [x[2] for x in alt])

def trilha_do_ad(B, plano, p, n):
    """[arquivo da trilha] ou []. Campo "trilha" do plano (BATCH#4607, 17/11/2026; antes era sempre o 1º .mp3 da pasta):
    texto = a mesma trilha em todos os ADs; dict = por AD, com chave "AD<n>_<p>", "<p>", "<n>" ou "*" (nessa ordem).
    O valor é o nome do arquivo em <audio>/trilha/ ou um caminho relativo à batch; "" ou null = AD sem trilha.
    Sem o campo: o 1º .mp3/.wav da pasta (como antes), com aviso quando há mais de um."""
    pasta = f"{B}/{AUDIO}/trilha"
    todas = sorted(glob.glob(f"{glob.escape(pasta)}/*.mp3") + glob.glob(f"{glob.escape(pasta)}/*.wav"))
    if "trilha" not in plano:
        if len(todas) > 1:
            print(f"   ! {len(todas)} trilhas em {AUDIO}/trilha; usando {os.path.basename(todas[0])}. "
                  'Escolha com "trilha" no plano.json.')
        return todas[:1]
    t = plano["trilha"]
    if isinstance(t, dict):
        t = next((t[k] for k in (f"AD{n}_{p}", p, str(n), "*") if k in t), None)
    if not t:
        return []
    for c in (f"{pasta}/{t}", f"{B}/{t}", t):
        if os.path.isfile(c):
            return [c]
    raise SystemExit(f'plano.json "trilha" aponta para {t!r}, que não existe em {AUDIO}/trilha nem na batch')


def _banner(B, plano, evs, plan, fim_v, ins, g, cur, n, p):
    """Banner/sticker com alfa (.mov 1080x1920, em loop) por cima do vídeo, em trechos do AD (BATCH#2822: Halloween 71% OFF):
    estilo.overlays = [{"arquivo": "06_elementos/x.mov", "trechos": [{"cena": "S14"}, {"de": "<legenda>", "ate": "fim"}]}].
    Tempos no AD inteiro: no modo por segmentos ele entra só no final (atravessa a emenda hook -> hold). Devolve o rótulo."""
    nt = lambda s: re.sub(r"[^a-z0-9% ]", "", s.lower())
    jan = {cid: (a, b) for cid, a, b, _ in plan}
    for q, ov in enumerate(plano.get("estilo", {}).get("overlays", [])):
        fd = float(ov.get("fade", 0.12))
        for r, t in enumerate(ov["trechos"]):
            if "cena" in t:
                if t["cena"] not in jan: continue                      # cena que não entra neste AD
                a, b = jan[t["cena"]]
            else:
                # "de": "inicio" = desde o quadro 0 do AD, hook incluído (faixa de BF "o vídeo todo", BATCH#3467)
                ini0 = t["de"] == "inicio"
                i = 0 if ini0 else next((k for k, e in enumerate(evs) if nt(t["de"]) in nt(e[2])), None)
                fim = t.get("ate", "fim")
                j = None if i is None or fim == "fim" else next((k for k in range(i, len(evs)) if nt(fim) in nt(evs[k][2])), None)
                if i is None or (fim != "fim" and j is None): raise SystemExit(f"overlays: não achei {t} na legenda AD{n}_{p}")
                a, b = (0.0 if ini0 else evs[i][0]), (fim_v + 0.5 if fim == "fim" else evs[j][1])
            jo = ins.count("-i"); ins += ["-stream_loop", "-1", "-i", f"{B}/{ov['arquivo']}"]
            sai = f",fade=out:st={b - fd:.3f}:d={fd}:alpha=1" if b < fim_v - 0.05 else ""
            g.append(f"[{jo}:v]trim=0:{b - a:.3f},setpts=PTS-STARTPTS+{a:.3f}/TB,fps={FPS},format=rgba,"
                     f"fade=in:st={a:.3f}:d={fd}:alpha=1{sai}[ov{q}_{r}]")
            # "y": desloca o .mov em px de 1920 (faixa BF de cima para dentro do 4:5, 285–1635: "text wont fit within 4:5", 3465 V1)
            g.append(f"[{cur}][ov{q}_{r}]overlay=0:{int(ov.get('y', 0))}:eof_action=pass:format=auto:enable='between(t,{a:.3f},{b:.3f})'[ovo{q}_{r}]")
            cur = f"ovo{q}_{r}"
    return cur


def _planos_trava(B, plano, p, n, plan, HD, T):
    """Linha do tempo do AD em planos visíveis, para a trava (checagens/trava_timeline.py, Fefo 18/11/2026). Pela previsão
    (cortes das falas e broll_posicoes), sem ler vídeo: avatar = trechos entre emendas (cortes do hook, hook -> hold,
    cortes e trocas de fala da hold); b-roll por cima com a mesma conta de quadros do overlay (entra no quadro round(a),
    fica até t <= b + 0,1 por baixo da seguinte)."""
    q = lambda t: int(round(t * FPS)); NT = q(T); lab = [None] * NT
    f, pm, _ = hook_marca(plano, n, p); cen = {c["id"]: c for c in plano["cenas"]}
    def pinta(a, b, fonte, tipo, s0, ex):
        qa = max(0, q(a))
        for k in range(qa, min(NT, b)): lab[k] = (fonte, tipo, None if s0 is None else s0 + (k - qa) / FPS, ex)
    st = fala_stem(f, pm); qt = 0
    for i, (s, e) in enumerate(json.load(open(corte(B, st)))):
        nq = q(e) - q(s); pinta(qt / FPS, qt + nq, f"avatar:{st}", "avatar", s, {"_id": f"{st}#{i}", "nome": f"avatar {st} corte {i + 1}"}); qt += nq
    qh = q(HD); PL = q(pulo_hold(B, plano, p, n)); acc = 0; ult = None
    for fa in falas_hold(plano):
        sh = fala_stem(fa, p if fa.get("marca") else None)
        for i, (s, e) in enumerate(json.load(open(corte(B, sh)))):
            nq = q(e) - q(s); a0 = qh + acc - PL; acc += nq
            if a0 + nq <= qh: continue
            ult = (sh, i, s); pinta(max(a0, qh) / FPS, a0 + nq, f"avatar:{sh}", "avatar", s + max(0, qh - a0) / FPS,
                                    {"_id": f"{sh}#{i}", "nome": f"avatar {sh} corte {i + 1}"})
    for k in range(NT):           # tela final depois da fala: o último quadro do avatar segura (tpad)
        if lab[k] is None and k and lab[k - 1] is not None and lab[k - 1][1] == "avatar": lab[k] = lab[k - 1]
    for k, (cid, a, b, fl) in enumerate(plan):
        c = cen.get(cid, {}); b2 = b + 0.1 if k + 1 < len(plan) else b
        if c.get("formato") == "inset" and (k + 1 == len(plan) or plan[k + 1][1] - b > 0.02): b2 = b
        fim = int(b2 * FPS + 1e-6) + 1 if k + 1 < len(plan) else q(b2)
        pinta(a, fim, fl, "broll", cena_inicio(c, p), {"_id": cid, "nome": cid, **({"dur_min": c["dur_min"]} if c.get("dur_min") is not None else {}),
                                                         **({"zoom": True} if (c.get("push_in") or c.get("zoom")) else {})})   # trava do hook parado: zoom do ref
    import trava_timeline as TT
    return TT.de_quadros(lab, FPS)


def trava_ad(B, p, n, plan=None, HD=None, T=None):
    """Recusa o render do AD se a linha do tempo tiver lasca (sai com código 3). Escape: plano.aceitar_lasca."""
    import trava_timeline as TT
    import trava_ref; trava_ref.trava(B, f"AD{n}_{p}")      # estrutura igual à do ref (Fefo, 19/11/2026)
    plano, _ = carregar(B); n = int(n)
    if plano.get("one_take") or estilo_do_plano(plano, carregar(B)[1])["layout"] == "cartao": return []
    if plan is None:
        plan, HD = segmentos(B, p, n)
        PL = pulo_hold(B, plano, p, n); DP = duracao(previa(B, p)) - PL
        T = max([HD + DP] + [b for _, _, b, _ in plan])
    return TT.trava(_planos_trava(B, plano, p, n, plan, HD, T), FPS, f"AD{n}_{p}", T, plano.get("aceitar_lasca", []), ad=f"AD{n}_{p}")


_HOOK_TRAVA, _HOOK_FEITO = {}, set()     # hook<n>.mp4 já codificado neste processo (N7)


def montar(B, p, n, janela=None):
    """Monta o AD<n>_<p> inteiro (modo antigo) ou, com `janela`, só um pedaço dele num intermediário (modo por segmentos,
    Fefo 17/11/2026, ver montar_por_segmentos): janela = {"parte": "hook"|"hold", "saida": <.mkv>, "trilha_ofs": s,
    "stems": <prefixo dos WAVs do checklist>}. A janela usa o MESMO grafo do AD (corte, b-roll, legenda, textos, SFX) e
    recorta o trecho; o banner, o loudnorm e o 720p ficam para o final. Devolve um dict com a duração e a emenda."""
    if carregar(B)[0].get("one_take"):
        import umtake; return umtake.montar(sys.modules[__name__], B, p, n)
    plano, cfg = carregar(B); n = int(n); f, pm, hs = hook_marca(plano, n, p); est = estilo_do_plano(plano, cfg)
    if est["layout"] == "cartao":
        import cartao; return cartao.montar(sys.modules[__name__], B, p, n)
    # por segmentos: pasta própria por pedaço (hook e hold rodam ao mesmo tempo; Fefo, 17/11/2026)
    tmp = tmp_montar(B, f"_tmp_{janela['parte']}_AD{n}_{p}") if janela else tmp_montar(B, f"_tmp_montar_AD{n}_{p}"); os.makedirs(tmp, exist_ok=True)
    segs = g30(json.load(open(corte(B, fala_stem(f, pm))))); hook = f"{tmp}/hook{n}.mp4"
    if janela:   # um encode do hook por AD e processo, dividido por hook e hold (auditoria 02/12/2026)
        hd = tmp_montar(B, f"_tmp_hookmp4_AD{n}_{p}"); os.makedirs(hd, exist_ok=True); hook = f"{hd}/hook{n}.mp4"
    import qa_clipes                                                        # QA dos clipes antes de montar (Fefo, 23/11/2026)
    qa_clipes.exige(B, [fala_mp4(B, f, pm)] + _clipes_do_ad(B, plano, p, n), f"AD{n}_{p}")
    prepara_fontes([fala_mp4(B, f, pm)] + _clipes_do_ad(B, plano, p, n))     # 60 fps: clipes de 24 interpolados uma vez (cache)
    fc = ";".join(f"[0:v]{vtrim(s, e)[0]},scale=720:1280{punch(plano, i)},fps={FPS}{vtrim(s, e)[1]},setsar=1[v{i}];[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS{afade(e - s)}{ganho(f, pm)},aresample=44100,aformat=channel_layouts=stereo[a{i}]" for i, (s, e) in enumerate(segs))
    fc += ";" + "".join(f"[v{i}][a{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=1[v][a]"
    with _HOOK_TRAVA.setdefault(hook, threading.Lock()):
        if hook not in _HOOK_FEITO:
            subprocess.run([FF, "-nostdin", "-v", "error", "-y", "-i", fonte(fala_mp4(B, f, pm)), "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                            "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k", hook], check=True)
            if janela: _HOOK_FEITO.add(hook)
    plan, HD = segmentos(B, p, n)
    if not janela or janela["parte"] == "hook":
        json.dump(plan, open(f"{B}/{AUTO}/broll_posicoes_AD{n}_{p}.json", "w"), indent=1)
    sub = f"{tmp}/AD{n}_{p}.srt"; shutil.copy(L(B, f"AD{n}_{p}.srt"), sub)
    if plano.get("estilo", {}).get("legenda", {}).get("caixa_alta"):      # legenda em caixa alta (ref BATCH#2480)
        escrever_srt([(a, b, t.upper()) for a, b, t in ler_srt(sub)], sub)
    cen = {c["id"]: c for c in plano["cenas"]}
    PL = pulo_hold(B, plano, p, n); DP = duracao(previa(B, p)) - PL     # hold sem a(s) fala(s) pulada(s) neste AD
    ext = max([b for cid, a, b, fl in plan if pos_fala(cen[cid])] + [0]) - (HD + DP)   # tela final depois da fala
    pad = f",tpad=stop_mode=clone:stop_duration={ext:.3f}" if ext > 0 else ""; apad = f",apad=pad_dur={ext:.3f}" if ext > 0 else ""
    ins = ["-i", hook, "-i", previa(B, p)]
    # o AAC do hook completa o último pacote (1024 amostras): o áudio saía até 23 ms mais longo que o vídeo, o concat
    # começava a hold depois dele e o AD pulava 2 quadros na emenda hook -> hold (hooks 1 e 3, BATCH#3215)
    hq = sum(int((e - s) * FPS + 1e-6) for s, e in segs) / FPS
    # Silêncio REAL entre o fim da fala do hook e a 1ª palavra da hold (o ruído do clipe do Kling, -38 a -45 dB, enchia a pausa e o
    # envelope mostrava ~0,1 s, V2 da 4083): o áudio do hook cai a zero 40 ms depois da última palavra e a hold só entra 30 ms antes da
    # 1ª palavra. Total medido impresso abaixo; meta >= 0,30 s (`respiro_hook_s_<hook>` no batch.json aumenta o fim do hook).
    sh = _silencio_real(hook); ts = sh[-1][0] if sh and (sh[-1][1] is None or sh[-1][1] >= hq - 0.12) else hq
    ts = min(ts, hq)
    sp = _silencio_real(previa(B, p), PL, 1.5); tl = next((e for a0, e in sp if a0 < 0.05 and e is not None), 0.0)
    sil = (hq - ts - 0.04) + max(tl - 0.03, 0)
    print(f"   hook {n}: silêncio real hook→hold {sil:.2f} s (fala do hook acaba em {ts:.2f}, hold entra em {tl:.2f})" + ("  AVISO < 0,30 s" if sil < 0.30 else ""))
    g = [f"[0:v]scale=720:1280,fps={FPS},setsar=1[hv];[0:a]atrim=end={hq:.6f},afade=t=out:st={ts:.3f}:d=0.04[ha];[1:v]trim=start={PL:.6f},setpts=PTS-STARTPTS,scale=720:1280,fps={FPS},setsar=1[pv];[1:a]atrim=start={PL:.6f},asetpts=PTS-STARTPTS,afade=t=in:st={max(tl - 0.03, 0):.3f}:d=0.03[pa];[hv][ha][pv][pa]concat=n=2:v=1:a=1[av0][aa0]",
         f"[av0]null{pad}[av];[aa0]anull{apad}" + (",asplit=3[aa][voz][vzm]" if os.environ.get("DUMP_VOZ") else ",asplit=2[aa][vzm]")]
    if est["pip"]: g.append("[av]split[avb][avp]")      # avp = o médico na janela (picture-in-picture, BATCH#3217)
    g.append(f"[{'avb' if est['pip'] else 'av'}]scale=1080:1920" + (",hue=s=0,eq=contrast=1.08" if est["pb"] else "") + "[b0]")
    if est["layout"] == "metade_baixo": geo, oy = "scale=1080:-2,crop=1080:960:0:(ih-960)/2", 960
    else: geo, oy = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920", 0
    cur = "b0"
    import elementos_hook as EH
    for k, (cid, a, b, fl) in enumerate(plan):
        c = cen.get(cid, {}); j = ins.count("-i"); ins += ["-i", fonte(fl)]
        i0 = cena_inicio(c, p)
        # cada cena passa 3 quadros do fim por baixo da seguinte: sem isso o 1º quadro do clipe novo cai depois
        # do corte e aparece 1 quadro do fundo (preto quando não tem avatar)
        b2 = b + 0.1 if k + 1 < len(plan) else b
        # PiP (inset) seguido de avatar: os 3 quadros a mais ficavam à vista depois do corte (lascas, BATCH#3375)
        if c.get("formato") == "inset" and (k + 1 == len(plan) or plan[k + 1][1] - b > 0.02): b2 = b
        if c.get("formato") == "inset" and oy == 0:
            # antes/depois num cartão por cima do avatar, que continua falando (BATCH#3223; elementos_hook.inset_*)
            mk, mo, (ix, iy, il) = EH.inset_pngs(plano.get("estilo", {}).get("inset"), c.get("rotulo"), f"{tmp}/inset", cid)
            jm = ins.count("-i"); ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{b2 - a + 0.3:.3f}", "-i", mk]
            jf = ins.count("-i"); ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{b2 + 0.3:.3f}", "-i", mo]
            g.append(EH.inset_filtro(j, jm, i0, b2 - a, a, k, il, float(c.get("inset_cy", 0.4)), c.get("inset_filtro", ""), c.get("recorte")))
            g.append(f"[{cur}][x{k}]overlay={ix}:{iy}:eof_action=pass:format=auto:enable='between(t,{a},{b2})'[oi{k}]")
            g.append(f"[{jf}:v]format=rgba[fm{k}];[oi{k}][fm{k}]overlay=0:0:eof_action=pass:format=auto:"
                     f"enable='between(t,{a},{b2})'[o{k}]"); cur = f"o{k}"
            continue
        if clipe_direita(B, c, p):       # tela dividida (tipo B de hooks.md): esquerda = resultado, direita = produto
            jr = ins.count("-i"); ins += ["-i", fonte(clipe_direita(B, c, p))]
            g.append(EH.split_filtro(j, jr, i0, float(c.get("inicio_direita", 0)), b2 - a, a, k, 1920 - oy, int(c.get("divisoria", 0))))
        else:
            # quadros do b-roll meio quadro antes da grade do FPS: com a hold começando exatamente na grade (emenda AAC,
            # 3215) o overlay empatava por microssegundos com o quadro principal e pulava/triplicava quadros (BATCH#3214 AD2)
            # cena com "push_in" (zoom por segundo): b-roll com trecho parado ou clipe mais curto que a cena; o último
            # quadro se repete e o zoom continua, em subpixel (BATCH#3825: freezedetect em 9 cenas do Kling)
            r = float(c.get("push_in") or 0); z0 = float(c.get("zoom") or 0)   # "zoom": 0.18 = enquadramento 1,18x fixo (corte em punch-in no 2º corte do mesmo clipe)
            zp = ""
            if (r or z0) and oy == 0:
                kz = f"({z0}+{r}*in/{FPS})"
                x0, y0, w, h = f"540*{kz}/(1+{kz})", f"960*{kz}/(1+{kz})", f"1080/(1+{kz})", f"1920/(1+{kz})"
                zp = (f",tpad=stop_mode=clone:stop_duration=3,trim=end_frame={int((b2 - a) * FPS) + max(2, FPS // 15)},"
                      f"perspective=x0='{x0}':y0='{y0}':x1='{x0}+{w}':y1='{y0}':x2='{x0}':y2='{y0}+{h}':"
                      f"x3='{x0}+{w}':y3='{y0}+{h}':interpolation=cubic:eval=frame")
            rc = c.get("recorte")    # [x, y, w, h] em fração do clipe: recorte antes do enquadramento (ex.: organizador sem o frasco)
            rec = f"crop=trunc(iw*{rc[2]}/2)*2:trunc(ih*{rc[3]}/2)*2:iw*{rc[0]}:ih*{rc[1]}," if rc else ""
            g.append(f"[{j}:v]trim={i0:.3f}:{i0+b2-a:.3f},setpts=PTS-STARTPTS,{rec}{geo},fps={FPS}{zp},settb=1/90000,"
                     f"setpts=PTS+{round(a * FPS) / FPS - 0.5 / FPS:.6f}/TB,setsar=1[x{k}]")
        g.append(f"[{cur}][x{k}]overlay=0:{oy}:eof_action=repeat:enable='between(t,{a},{b2})'[o{k}]"); cur = f"o{k}"
    evs = ler_srt(sub); nt = lambda s: re.sub(r"[^a-z0-9% ]", "", s.lower())
    total = HD + DP + max(ext, 0)
    if est["pip"]:
        # médico em picture-in-picture (BATCH#3217): recorte do avatar 720x1280 numa janela de cantos arredondados, com
        # borda branca e sombra leve, por cima do b-roll e por baixo da legenda. estilo.avatar.pip = {x, y, w, h, raio,
        # borda, recorte: [x, y, w, h] no quadro 720x1280 do avatar}
        pp = est["pip"]; x, y, w, h = (int(pp[k]) for k in ("x", "y", "w", "h")); bd = int(pp.get("borda", 6))
        rx, ry, rw, rh = pp.get("recorte", [0, 40, 720, 960])
        mk, fr, s = pip_pngs(w, h, int(pp.get("raio", 28)), bd, f"{tmp}/pip")
        jm = ins.count("-i"); ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total + 1:.3f}", "-i", mk]
        jf = ins.count("-i"); ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total + 1:.3f}", "-i", fr]
        # cena com "pip": false (frasco em close, rótulo no canto da janela): a janela some só durante a cena
        fora = [(a, b) for cid, a, b, _ in plan if cen.get(cid, {}).get("pip") is False]
        en = (":enable='not(" + "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in fora) + ")'") if fora else ""
        g.append(f"[avp]crop={rw}:{rh}:{rx}:{ry},scale={w}:{h},setsar=1,format=rgba[pv];[{jm}:v]format=gray[pm];[pv][pm]alphamerge[pa]")
        g.append(f"[{cur}][{jf}:v]overlay={x - bd - s}:{y - bd - s}:eof_action=pass:format=auto{en}[pf];"
                 f"[pf][pa]overlay={x}:{y}:eof_action=pass:format=auto{en}[pip]"); cur = "pip"
    fim_v = max([total] + [b for _, _, b, _ in plan])     # a última cena pode passar uns quadros do fim da fala
    trava_ad(B, p, n, plan, HD, fim_v)                    # trava da linha do tempo: lasca = não renderiza (Fefo, 18/11/2026)
    if not janela:                                        # por segmentos: o banner entra no final (atravessa a emenda)
        cur = _banner(B, plano, evs, plan, fim_v, ins, g, cur, n, p)
    # card de abertura do hook em PNG (caixa branca, emoji colorido, BATCH#3375): plano.hook_card = {"<n>": {"linhas":
    # [...], "png": "06_elementos/card_H<n>.png"}}, geometria em estilo.hook_card; fica do quadro 0 ao fim do hook
    hc = plano.get("hook_card", {}).get(str(n))
    if hc:
        import elementos_hook as EH2
        png = f"{B}/{hc['png']}".replace("{p}", p)     # "{p}" = card por marca (BATCH#3846)
        if not os.path.exists(png): EH2.hook_card(hc["linhas"], plano.get("estilo", {}).get("hook_card", {}), png)
        # estilo.hook_card_ate_corte (4680 V3, QC: "caption extends beyond the scene"): o card sai no ultimo quadro antes do corte
        # para a 1a cena que nao e do hook (o hook acaba 0,08 s depois do corte do b-roll e o card ficava 2-3 quadros sobre a cena nova)
        hc_fim = HD
        if plano.get("estilo", {}).get("hook_card_ate_corte"):
            import math
            cortes_h = [a0 for cid0, a0, b0, _ in plan if cen.get(cid0, {}).get("tipo") != "hook" and 0 < a0 < HD]
            if cortes_h: hc_fim = min(HD, (math.ceil(min(cortes_h) * FPS - 1e-6) - 0.5) / FPS)
        jc = ins.count("-i"); ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{HD:.3f}", "-i", png]
        g.append(f"[{cur}][{jc}:v]overlay=0:0:eof_action=pass:format=auto:enable='between(t,0,{hc_fim:.4f})'[hcard]"); cur = "hcard"
    # elementos de hook (modulos/hooks.md, scripts/elementos_hook.py), por baixo da legenda:
    # estilo.barra_tempo = barra de progresso dos marcos no topo (tipo A, ref NoMore), troca pelo texto da legenda;
    # estilo.tag_nativa = legenda "nativa" estilo Snapchat nos primeiros segundos do hook (tipo F, ref Pureskin)
    es = plano.get("estilo", {})
    if EH.vale(es.get("barra_tempo"), n):
        lb, yb = EH.barra_tempo(es["barra_tempo"], evs, fim_v, f"{tmp}/barra")
        jb = ins.count("-i"); ins += ["-f", "concat", "-safe", "0", "-i", lb]
        g.append(f"[{jb}:v]fps={FPS},format=rgba[bt];[{cur}][bt]overlay=0:{yb}:eof_action=pass:format=auto[bto]"); cur = "bto"
    if EH.vale(es.get("tag_nativa"), n):
        tn, yt = EH.tag_nativa(es["tag_nativa"], tmp); ta, tb = EH.janela_tag(es["tag_nativa"], HD)
        jt = ins.count("-i"); ins += ["-loop", "1", "-t", f"{tb + 0.2:.3f}", "-i", tn]
        g.append(f"[{jt}:v]fps={FPS},format=rgba[tn];[{cur}][tn]overlay=0:{yt}:eof_action=pass:format=auto:"
                 f"enable='between(t,{ta:.3f},{tb:.3f})'[tno]"); cur = "tno"
    ass = f"{tmp}/textos_AD{n}_{p}.ass"
    alt = [(a, b, cen[cid]["legenda_y"]) for cid, a, b, _ in plan if "legenda_y" in cen.get(cid, {})]; div = []
    # trecho de fala (sem cena de b-roll) com a legenda em outra altura, achado pelo texto da legenda:
    # estilo.legenda.y_trechos = [{"de": "...", "ate": "...", "y": 0.8}] (BATCH#2822: placa "68% OFF" na mão do avatar)
    for t in plano.get("estilo", {}).get("legenda", {}).get("y_trechos", []):
        i = next((k for k, e in enumerate(evs) if nt(t["de"]) in nt(e[2])), None)
        j = next((k for k in range(i or 0, len(evs)) if nt(t.get("ate", t["de"])) in nt(evs[k][2])), None)
        if i is None or j is None: raise SystemExit(f"y_trechos: não achei {t} na legenda AD{n}_{p}")
        alt.insert(0, (evs[i][0], evs[j][1], t["y"]))
        # y_depois + cena: a fala cruza a troca de cena e muda de altura na troca (BATCH#3829: "even on empty bottles", mão -> frasco vazio)
        if t.get("y_depois") is not None:
            cut = next((a0 for cid, a0, b0, _ in plan if cid == t.get("cena_depois")), None)
            if cut is not None: div.append((evs[i][0], evs[j][1], cut, t["y_depois"]))
    if est["pilula"]:
        import pilula
        # header_pilula.y_hook = {"3": 960}: outra altura do header num hook (BATCH#3465: no topo cobria o rosto do H3-01)
        hp = plano.get("estilo", {}).get("header_pilula", {}); hy = hp.get("y_hook", {}).get(str(n))
        pl = plano if hy is None else {**plano, "estilo": {**plano["estilo"], "header_pilula": {**hp, "y": hy}}}
        pl = {**pl, "_ad": {"n": n, "p": p, "marca": plano.get("marca_nome", {}).get(p, p)}}   # camadas_remotion: hooks, marcas, {marca}
        lista = pilula.gerar(evs, plano.get("header"), total if plano.get("estilo", {}).get("header_ate_fim") else HD, total, f"{tmp}/pilula", pl, alt, fps=FPS)   # header_ate_fim: header no AD inteiro (ref 4380, 16/11/2026)
        jc = ins.count("-i"); ins += ["-f", "concat", "-safe", "0", "-i", lista]
        g.append(f"[{jc}:v]fps={FPS},format=rgba[cap];[{cur}][cap]overlay=0:0:eof_action=pass:format=auto[pl]")
        g.append(f"[pl]subtitles={fpath(ass)}[vout]" if ass_textos(B, plano, plan, HD, ass, n, sem_header=True) else "[pl]null[vout]")
    else:
        if alt:   # legenda ASS/subtitles com altura por cena (legenda_y) ou trecho (y_trechos); sem o campo, nada muda (BATCH#3829)
            sub = srt_com_altura(sub, f"{tmp}/AD{n}_{p}_leg.ass", evs, alt, div)
        if ass_textos(B, plano, plan, HD, ass, n):
            g.append(f"[{cur}]subtitles={fpath(sub)}:force_style='{est['sub']}'[vs];[vs]subtitles={fpath(ass)}[vout]")
        else:
            g.append(f"[{cur}]subtitles={fpath(sub)}:force_style='{est['sub']}'[vout]")
    trilha = trilha_do_ad(B, plano, p, n)
    lufs = cfg.get("audio", {}).get("loudness_lufs", -20)
    if janela:
        return _janela(B, plano, p, n, janela, ins, g, trilha, cfg, hq, ts, tl, HD, DP, ext, total,
                       tmp, lista if est["pilula"] else None, alt, est)
    va = "aa"; amb = _voz_ambiente(plano)
    if amb:
        import ambiente_voz
        g.append(ambiente_voz.cadeia(amb, "aa", "aamb", sr=44100)); va = "aamb"
    if trilha:
        vol = cfg.get("audio", {}).get("trilha_volume_db", -22); it = ins.count("-i"); ins += ["-stream_loop", "-1", "-i", trilha[0]]
        fim_db = plano.get("estilo", {}).get("trilha_final_db")      # trilha sobe quando a voz acaba (tela final)
        if fim_db is not None and ext > 0:
            T, v1, v2 = HD + DP, 10 ** (vol / 20), 10 ** (fim_db / 20)
            gv = f"volume='{v1:.5f}+({v2 - v1:.5f})*clip((t-{T:.3f})/0.5,0,1)':eval=frame"
        else: gv = f"volume={vol}dB"
        gv += f",volume=0.25:enable='between(t,{ts + 0.04:.3f},{hq + max(tl - 0.03, 0):.3f})'"   # trilha cai ~12 dB no silêncio hook -> hold (a pausa aparece no mix)
        g.append(f"[{it}:a]{gv},aresample=44100,aformat=channel_layouts=stereo,atrim=end={total + 0.5:.3f},asplit=2[tr][trm];[{va}][tr]amix=inputs=2:duration=first:normalize=0[mx]")
        g.append(f"[mx]loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000,asetpts=N/SR/TB[aout]")
    else:
        g.append(f"[{va}]loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000,asetpts=N/SR/TB[aout]")
    # asetpts=N/SR/TB (17/11/2026, BATCH#4382): no fim do arquivo o loudnorm solta os ~3 s da janela dele com o PTS errado e o
    # AAC grava um salto de ~0,07 s nos tempos (VisioVance em 65,22 s): o player toca a voz atrasada daí até o fim. Refazer o
    # PTS pela contagem de amostras tira o salto sem mexer no som (teste: atraso 0 ms antes e depois do ponto do salto).
    g.append(SAIDA_720)
    sc = f"{tmp}/fc_AD{n}_{p}.txt"; open(sc, "w").write(";".join(g))
    out = export(B, plano, p, n); os.makedirs(os.path.dirname(out), exist_ok=True)
    guarda_export_anterior(B, out)      # export anterior -> 09_export/_old/V<k>/ antes de gravar (4680, 23/11/2026)
    vz = os.environ.get("DUMP_VOZ")     # pasta: grava a trilha de VOZ isolada (antes da música/loudnorm) para medir pausas
    extra = ["-map", "[voz]", "-c:a", "pcm_s16le", f"{vz}/voz_AD{n}_{p}.wav"] if vz else []
    # stems para o checklist da Louise (item 4, Frente 4): voz e trilha antes do loudnorm, só no tmp
    # -t em cada stem: a trilha entra com -stream_loop -1 e o ramo dela não passa pelo amix (duration=first); sem o -t o
    # stem não acaba nunca (teste de 13/11/2026 na cópia da 4083: 30 GB antes de ser parado)
    extra += ["-map", "[vzm]", "-t", f"{total + 0.5:.3f}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", f"{tmp}/stem_voz.wav"]
    if trilha: extra += ["-map", "[trm]", "-t", f"{total + 0.5:.3f}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", f"{tmp}/stem_trilha.wav"]
    subprocess.run([FF, "-nostdin", "-v", "error", "-y", *LDT.locais(ins), FCS, sc, *extra, "-map", "[v720]", "-map", "[aout]",
                    *_codec_final(["-c:v", "libx264", "-preset", "medium", "-crf", "20"]), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", out], check=True)
    _loudnorm_2p(out, lufs)
    _marca_previa(out)
    try:      # lado do checklist da Louise: voz x trilha pelos stems e posição das camadas de texto (por impressão digital)
        dg = _digital(out)
        _grava_lado(B, f"mix_AD{n}_{p}", dg, _mede_mix(f"{tmp}/stem_voz.wav", f"{tmp}/stem_trilha.wav" if trilha else None))
        if est["pilula"]:
            _grava_lado(B, f"camadas_AD{n}_{p}", dg, {"estilo_legenda": "pilula",
                        "camadas": _camadas_pilula(lista, plano.get("estilo", {}).get("legenda", {}).get("y", 0.63), alt)})
        else:
            _grava_lado(B, f"camadas_AD{n}_{p}", dg, {"estilo_legenda": plano.get("estilo", {}).get("legenda", {}).get("estilo"), "camadas": []})
    except Exception as e:
        print(f"   aviso: não gravei mix/camadas do checklist ({e}); o checklist estima pelo vídeo")
    shutil.rmtree(tmp, ignore_errors=True); tira_export_antigo(B, plano, p, n)
    print(f"   ok {os.path.basename(out)} (hook {HD:.2f}s, {len(plan)} b-rolls{', com trilha' if trilha else ''})")



# ---------------------------------------------------------------- montagem por segmentos (Fefo, 17/11/2026)
# "Trabalha uma vez no hold e nos hooks e no fim junta tudo; não remonta a cada ajuste; monta o final só quando eu aprovo
# hold e hooks individualmente." Música: "um momento pro hook e um pra hold" (plano.trilha_momentos = {"hook": s, "hold": s};
# sem o campo: hook do 0 e hold do fim do hook mais longo da marca). Motor comum: scripts/linha_do_tempo.py.
# Liga com "por_segmentos": true no plano.json (batch nova já nasce com ele; batch em curso segue no montar antigo).

def _janela(B, plano, p, n, janela, ins, g, trilha, cfg, hq, ts, tl, HD, DP, ext, total, tmp, lista, alt, est):
    """Recorta o grafo do AD no trecho do hook [0, hq) ou da hold [hq, fim) e grava o intermediário (sem loudnorm)."""
    import linha_do_tempo as LDT
    parte = janela["parte"]
    f0 = 0 if parte == "hook" else int(round(hq * FPS))
    f1 = int(round(hq * FPS)) if parte == "hook" else int(round((hq + DP + max(ext, 0)) * FPS))
    t0, d = f0 / FPS, (f1 - f0) / FPS
    if parte == "hold":     # fim real do vídeo: o último b-roll pode passar do fim da voz (trilha e fade vão até ele)
        d = max(d, max([b for _, _, b, _ in segmentos(B, p, n)[0]] + [0]) - t0)
    aud = "aa"; amb = _voz_ambiente(plano)
    if amb:
        import ambiente_voz
        g.append(ambiente_voz.cadeia(amb, "aa", "aamb", sr=44100)); aud = "aamb"
    if trilha:
        vol = cfg.get("audio", {}).get("trilha_volume_db", -22); it = ins.count("-i"); ins += ["-stream_loop", "-1", "-i", trilha[0]]
        fim_db = plano.get("estilo", {}).get("trilha_final_db")
        if fim_db is not None and ext > 0:
            T, v1, v2 = HD + DP, 10 ** (vol / 20), 10 ** (fim_db / 20)
            gv = f"volume='{v1:.5f}+({v2 - v1:.5f})*clip((t-{T:.3f})/0.5,0,1)':eval=frame"
        else: gv = f"volume={vol}dB"
        gv += f",volume=0.25:enable='between(t,{ts + 0.04:.3f},{hq + max(tl - 0.03, 0):.3f})'"
        # o momento da música deste segmento: posição `trilha_ofs` da faixa cai no 1º quadro do segmento (tempo t0 do AD)
        mom = f"atrim=start={float(janela.get('trilha_ofs', 0)):.3f},asetpts=PTS-STARTPTS,adelay={int(round(t0 * 1000))}:all=1,"
        # BATCH#4607 (17/11/2026): a música cortava seca no fim da voz. Na hold a trilha cobre a janela inteira, até o último
        # quadro, e sai em fade-out (estilo.trilha_fade_s, padrão 1 s); a voz é completada com silêncio até o fim da janela.
        fim = t0 + d
        fade = ""
        if parte == "hold":
            fd = float(plano.get("estilo", {}).get("trilha_fade_s", 1.0))
            fade = f",afade=t=out:st={max(t0, fim - fd):.3f}:d={min(fd, d):.3f}"
        g.append(f"[{aud}]apad=whole_dur={fim:.6f}[aaj]")
        g.append(f"[{it}:a]{mom}{gv}{fade},aresample=44100,aformat=channel_layouts=stereo,atrim=end={fim + 0.1:.3f},asplit=2[tr][trm];[aaj][tr]amix=inputs=2:duration=first:normalize=0[mx]")
        aud = "mx"
    corta = lambda r: f"aresample=48000,asetpts=N/SR/TB,atrim=start={t0:.6f}:end={t0 + d:.6f},asetpts=PTS-STARTPTS,apad=whole_dur={d:.6f},atrim=end={d:.6f}"
    if parte == "hook":
        g.append(f"[vout]trim=start_frame={f0}:end_frame={f1},setpts=PTS-STARTPTS[vseg]")
        g.append(f"[{aud}]{corta(aud)}[aseg]")
    else:
        # hold: o vídeo acaba onde o AD antigo acabava (o último b-roll pode passar 1-2 quadros do fim da voz: o overlay
        # segue até ele). Áudio completado com silêncio e cortado no fim do vídeo (-shortest).
        g.append(f"[vout]trim=start_frame={f0},setpts=PTS-STARTPTS[vseg]")
        g.append(f"[{aud}]aresample=48000,asetpts=N/SR/TB,atrim=start={t0:.6f},asetpts=PTS-STARTPTS,apad[aseg]")
    g.append(f"[vzm]{corta('vzm')}[vzs]")
    if trilha: g.append(f"[trm]{corta('trm')}[trs]")
    sc = f"{tmp}/fc_seg_{parte}_AD{n}_{p}.txt"; open(sc, "w").write(";".join(g))
    pre = janela["saida"].replace(".part.mkv", "").replace(".mkv", "")
    extra = ["-map", "[vzs]", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", pre + ".voz.wav"]
    if trilha: extra += ["-map", "[trs]", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", pre + ".trilha.wav"]
    elif os.path.exists(pre + ".trilha.wav"): os.remove(pre + ".trilha.wav")
    subprocess.run([FF, "-nostdin", "-v", "error", "-y", *LDT.locais(ins), FCS, sc, *extra, "-map", "[vseg]", "-map", "[aseg]",
                    *LDT.codec_intermediario(), *LDT.audio_intermediario(), *(["-shortest"] if parte == "hold" else []),
                    "-f", "matroska", janela["saida"]], check=True)
    cam = []
    if lista:
        try:
            for c in _camadas_pilula(lista, plano.get("estilo", {}).get("legenda", {}).get("y", 0.63), alt):
                a, b = max(c["t0"], t0), min(c["t1"], t0 + d)
                if b > a: cam.append(dict(c, t0=round(a - t0, 2), t1=round(b - t0, 2)))
        except Exception as e:
            print(f"   aviso: camadas do segmento não medidas ({e})")
    json.dump({"estilo_legenda": "pilula" if est["pilula"] else plano.get("estilo", {}).get("legenda", {}).get("estilo"),
               "camadas": cam}, open(pre + ".camadas.json", "w", encoding="utf-8"))
    shutil.rmtree(tmp, ignore_errors=True)
    return {"hq": hq, "dur": d, "HD": HD}


def _chaves_segmentos(B, plano, cfg, p, n):
    """(chave_hook, fontes_hook, chave_hold, fontes_hold, info): tudo o que muda cada pedaço e nada do outro."""
    f, pm, hs = hook_marca(plano, n, p); cen = {c["id"]: c for c in plano["cenas"]}
    if any(c.get("formato") == "inset" for c in plano["cenas"]) and not os.path.exists(hook_tmp(B, p, n)):
        print("   (inset no plano: as emendas do avatar saem da previsão até a 1ª montagem)")
    plan, HD = segmentos(B, p, n)
    evs = ler_srt(L(B, f"AD{n}_{p}.srt")); r3 = lambda x: round(float(x), 3)
    es = {k: v for k, v in plano.get("estilo", {}).items() if k not in ("overlays", "status", "fonte", "obs")}
    trilha = trilha_do_ad(B, plano, p, n); mom = plano.get("trilha_momentos", {})
    ofs_hook = float(mom.get("hook", 0))
    if mom.get("hold") is not None: ofs_hold = float(mom["hold"])
    else: ofs_hold = round(max(dur_corte(corte(B, fala_stem(*hook_marca(plano, k, p)[:2]))) for k in hooks(plano)), 2)
    arq = lambda cid, fl: [fl] + ([clipe_direita(B, cen[cid], p)] if cid in cen and clipe_direita(B, cen[cid], p) else [])
    aud = cfg.get("audio", {})
    barra = EH_vale(es.get("barra_tempo"), n)
    # tudo o que muda imagem ou som (Central, 18/11/2026: prévia saiu do cache velho com fim e título mudados):
    # início e fim de cada pedaço, títulos/textos e posição (estilo, hook_header, titulo_hook...), fps e legenda da ficha.
    cen_ = {c["id"]: c for c in plano["cenas"]}
    DP = duracao(previa(B, p)) - pulo_hold(B, plano, p, n)
    ext = max([b for cid, a, b, fl in plan if pos_fala(cen_.get(cid, {}))] + [0]) - (HD + DP)
    fim_v = max([HD + DP + max(ext, 0)] + [b for _, _, b, _ in plan])
    comum = {"fps": FPS, "ficha_legenda": FICHA.get("legenda"), "ficha_fps": [FICHA.get("fps"), FICHA.get("fps_interp")],
             "layout": plano.get("estilo", {}).get("broll", {}).get("layout"), "formato": plano.get("formato")}
    k_hook = {"parte": "hook", "fala": f, "pm": pm, "corte": json.load(open(corte(B, fala_stem(f, pm)))), "HD": r3(HD),
              "inicio": 0.0, "fim": r3(HD), "comum": comum,
              "legenda": [[r3(a), r3(b), t] for a, b, t in evs if a < HD - 0.01],
              "cenas": [[cid, r3(a), r3(b), cen.get(cid, {})] for cid, a, b, _ in plan if a < HD - 0.01],
              "estilo": es, "header": plano.get("header"), "tag_hook": plano.get("tag_hook"),
              "hook_header": plano.get("hook_header", {}).get(str(n)), "hook_card": plano.get("hook_card", {}).get(str(n)),
              "titulo_hook": plano.get("titulo_hook", {}).get(str(n)), "trilha": trilha, "ofs": ofs_hook, "audio": aud,
              "barra": [[r3(a), r3(b), t] for a, b, t in evs] if barra else None}
    if _voz_ambiente(plano): k_hook["voz_ambiente"] = _voz_ambiente(plano)
    hc = plano.get("hook_card", {}).get(str(n))
    f_hook = [fala_mp4(B, f, pm)] + [x for cid, a, b, fl in plan if a < HD - 0.01 for x in arq(cid, fl)] + trilha
    if hc: f_hook.append(f"{B}/{hc['png']}".replace("{p}", p))
    k_hold = {"parte": "hold", "PL": pulo_hold(B, plano, p, n), "falas": falas_hold(plano),
              "fim": r3(fim_v - HD), "DP": r3(DP), "ext": r3(ext), "comum": comum,
              "legenda": [[r3(a - HD), r3(b - HD), t] for a, b, t in evs if b > HD + 0.01],
              "cenas": [[cid, r3(a - HD), r3(b - HD), cen.get(cid, {})] for cid, a, b, _ in plan if b + 0.1 > HD + 0.01],
              "estilo": es, "header": plano.get("header") if es.get("header_ate_fim") else None,
              "trilha": trilha, "ofs": ofs_hold, "audio": aud, "barra": [r3(HD)] + k_hook["barra"] if barra else None}
    if _voz_ambiente(plano): k_hold["voz_ambiente"] = _voz_ambiente(plano)
    f_hold = [previa(B, p)] + [x for cid, a, b, fl in plan if b + 0.1 > HD + 0.01 for x in arq(cid, fl)] + trilha
    return k_hook, f_hook, ofs_hook, k_hold, f_hold, ofs_hold, plan, HD, evs


def _clipes_do_ad(B, plano, p, n):
    """Clipes de vídeo do AD que passam pela montagem (b-roll, metade direita), para a interpolação de fps."""
    plan, _ = segmentos(B, p, n); cen = {c["id"]: c for c in plano["cenas"]}
    out = [fl for _, _, _, fl in plan]
    out += [clipe_direita(B, cen[cid], p) for cid, _, _, _ in plan if cid in cen and clipe_direita(B, cen[cid], p)]
    return out


def EH_vale(v, n):
    import elementos_hook as EH
    return EH.vale(v, n)


def segmentos_do_ad(B, p, n, forcar=()):
    """Renderiza (ou pega do cache) o hook<n> e a hold_<p> do AD e grava a sala de aprovação. Devolve (Linha, ids, info)."""
    import linha_do_tempo as LDT
    plano, cfg = carregar(B); n = int(n); ad = f"AD{n}_{p}"
    est = estilo_do_plano(plano, cfg)
    if plano.get("one_take") or est["layout"] == "cartao":
        raise SystemExit("montagem por segmentos ainda não cobre one_take nem layout cartao: use `montar` (modo antigo)")
    Ldt = LDT.Linha(f"{B}/{AUTO}")
    k_hook, f_hook, ofs_hook, k_hold, f_hold, ofs_hold, plan, HD, evs = _chaves_segmentos(B, plano, cfg, p, n)
    papel_hold = f"hold_{p}" if not k_hold["PL"] else f"hold_{p}_sem{k_hold['PL']:.1f}s"
    # 60 fps (18/11/2026): todos os clipes de 24 do AD interpolados de uma vez, em paralelo, antes de hook e hold
    prepara_fontes([fala_mp4(B, *hook_marca(plano, n, p)[:2])] + _clipes_do_ad(B, plano, p, n))
    # hook e hold ao mesmo tempo (independentes; LDT_PARALELO=0 = um depois do outro)
    import concurrent.futures
    tarefas = [(f"hook{n}", k_hook, f_hook, lambda dst: montar(B, p, n, {"parte": "hook", "saida": dst, "trilha_ofs": ofs_hook}),
                f"hook{n}" in forcar),
               (papel_hold, k_hold, f_hold, lambda dst: montar(B, p, n, {"parte": "hold", "saida": dst, "trilha_ofs": ofs_hold}),
                papel_hold in forcar or "hold" in forcar)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=1 if os.environ.get("LDT_PARALELO") == "0" else 2) as ex:
        fut = [ex.submit(Ldt.segmento, pa, k, fo, r, ad, fz, None, FPS) for pa, k, fo, r, fz in tarefas]
        (ih, hook), (io, hold) = [f.result() for f in fut]
    Ldt.liga_ad(ad, [ih, io])
    # sala por segmento: a hold sozinha; o hook com 2 s da hold depois dele
    # sala: uma pasta por segmento (08_auto/segmentos/<hook1|hold_<marca>>/<id>.mp4), ao lado da do intermediário no TEMP
    sd = f"{B}/{AUTO}/segmentos"; lufs = cfg.get("audio", {}).get("loudness_lufs", -20)
    for sid, a, b in ((ih, hook, hold), (io, hold, None)):
        out = f"{sd}/{Ldt.st['segmentos'][sid]['papel']}/{sid}.mp4"
        if not os.path.exists(out) and not Ldt.st["segmentos"][sid].get("aprovado"):
            LDT.sala(a, b, out, 2.0, lufs); print(f"   sala: {out}")
    return Ldt, ad, (ih, io, hook, hold, plan, HD, evs, plano, cfg)


def montar_por_segmentos(B, p, n, forcar=()):
    """Segmentos do AD (cache) e, se o Fefo já aprovou todos, o final (um encode). Sem todos aprovados, só a sala."""
    import linha_do_tempo as LDT
    Ldt, ad, (ih, io, hook, hold, plan, HD, evs, plano, cfg) = segmentos_do_ad(B, p, n, forcar)
    falta = Ldt.faltam(ad)
    if falta:
        print(f"   {ad}: final espera o OK de {', '.join(falta)} (sala em {AUTO}/segmentos/<segmento>/). "
              f"Depois do OK: fluxo.py segmentos <batch> aprovar <id|papel>")
        return False
    n = int(n); cen = {c["id"]: c for c in plano["cenas"]}
    DP = duracao(previa(B, p)) - pulo_hold(B, plano, p, n)
    ext = max([b for cid, a, b, fl in plan if pos_fala(cen[cid])] + [0]) - (HD + DP)
    total = HD + DP + max(ext, 0); fim_v = max([total] + [b for _, _, b, _ in plan])
    def banner(k):
        if not plano.get("estilo", {}).get("overlays"): return [], [], "vj"
        ins = ["-i", "_"] * k; g = []
        cur = _banner(B, plano, evs, plan, fim_v, ins, g, "vj", n, p)
        return ins[2 * k:], g, cur
    out = export(B, plano, p, n); os.makedirs(os.path.dirname(out), exist_ok=True)
    lufs = cfg.get("audio", {}).get("loudness_lufs", -20)
    tmp = tmp_montar(B, f"_tmp_final_AD{n}_{p}"); os.makedirs(tmp, exist_ok=True)
    trava_ad(B, p, n, plan, HD, fim_v)       # trava da linha do tempo do AD inteiro antes do final (18/11/2026)
    guarda_export_anterior(B, out)      # export anterior -> 09_export/_old/V<k>/ antes de gravar (4680, 23/11/2026)
    LDT.final([hook, hold], out, lufs, -1.5, 720, 1280, banner, _codec_final(["-c:v", "libx264", "-preset", "medium", "-crf", "20"]), tmp)
    _marca_previa(out)
    try:      # lado do checklist: stems e camadas dos segmentos juntados
        pre = [x[:-4] for x in (hook, hold)]
        voz = LDT.junta_wavs([x + ".voz.wav" for x in pre], f"{tmp}/stem_voz.wav")
        tri = LDT.junta_wavs([x + ".trilha.wav" for x in pre], f"{tmp}/stem_trilha.wav")
        dg = _digital(out); _grava_lado(B, f"mix_AD{n}_{p}", dg, _mede_mix(voz, tri))
        cam, off, estl = [], 0.0, None
        for x, sid in zip(pre, (ih, io)):
            c = json.load(open(x + ".camadas.json", encoding="utf-8")); estl = c.get("estilo_legenda")
            cam += [dict(k, t0=round(k["t0"] + off, 2), t1=round(k["t1"] + off, 2)) for k in c.get("camadas", [])]
            off += Ldt.st["segmentos"][sid]["dur"]
        _grava_lado(B, f"camadas_AD{n}_{p}", dg, {"estilo_legenda": estl, "camadas": cam})
    except Exception as e:
        print(f"   aviso: não gravei mix/camadas do checklist ({e}); o checklist estima pelo vídeo")
    shutil.rmtree(tmp, ignore_errors=True); tira_export_antigo(B, plano, p, n)
    print(f"   ok {os.path.basename(out)} (juntado de {ih} + {io})")
    return True


def cmd_trava(a):
    """fluxo.py trava <batch> [--so AD1_neurobella]: confere a linha do tempo de cada AD (sem render). Código 3 = lasca."""
    B = a.batch.rstrip("/"); plano, _ = carregar(B); ruim = 0
    if plano.get("take_unico"):
        import take_unico; take_unico.trava_batch(B, plano, FPS, FPS_MODO); return
    for n in hooks(plano):
        for p in plano["produtos"]:
            if a.so and a.so not in (p, f"AD{n}_{p}"): continue
            try: e = trava_ad(B, p, n)
            except SystemExit as x:
                if x.code != 3: raise
                ruim += 1; continue
            print(f"   AD{n}_{p}: linha do tempo ok")
    if ruim: raise SystemExit(3)


def cmd_segmentos(a):
    """fluxo.py segmentos <batch> [status | aprovar X.. | reabrir X.. | montar [--so AD1_neurobella] | limpar]"""
    import linha_do_tempo as LDT
    B = a.batch.rstrip("/"); Ldt = LDT.Linha(f"{B}/{AUTO}"); cmd = a.acao or "status"
    if cmd == "status": print(Ldt.resumo())
    elif cmd in ("aprovar", "reabrir"):
        for x in a.alvos: print(("aprovado: " if cmd == "aprovar" else "reaberto: ") + ", ".join(Ldt.aprovar(x, cmd == "aprovar")))
        print(Ldt.resumo())
    elif cmd == "limpar": print(f"{Ldt.limpar()} intermediários sem uso apagados")
    elif cmd == "montar":
        plano, _ = carregar(B)
        if plano.get("take_unico"):      # hold em take único com mapa A1/A7 (núcleo take_unico.py, 18/11/2026; origem 4614/4615)
            import take_unico
            ps = [p for p in plano["produtos"] if not a.so or a.so in (p, f"AD1_{p}")]
            take_unico.montar_batch(B, plano, ps, Ldt, FPS, modo=FPS_MODO); return
        for p in plano["produtos"]:
            for n in hooks(plano):
                if a.so and a.so != f"AD{n}_{p}": continue
                print(f"-- AD{n}_{p}"); montar_por_segmentos(B, p, n, tuple(a.alvos))
    else: raise SystemExit(cmd_segmentos.__doc__)
