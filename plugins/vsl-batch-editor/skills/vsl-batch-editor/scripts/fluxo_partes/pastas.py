# Parte do fluxo.py: motor "pastas" (status e fazer de job sem plano.json) e o comando checar. Roda no mesmo espaço de
# nomes do fluxo.py (não importar sozinho). Usa os globais da ficha: AUTO, EXPORT, CFG, ROTEIRO, REFS, AUDIO, ELEMENTOS,
# PROJETO, BRUTOS, CHECAGENS. Nomes com prefixo pj_ para não esbarrar nos do motor plano.
# ---------------------------------------------------------------- motor "pastas"
PJ_VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
PJ_IMAGEM = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".gif"}
PJ_AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".aif", ".aiff"}
PJ_IGNORA_DIR = {"__pycache__", ".git"}
PJ_IGNORA_ARQ = {".DS_Store", "checagens.json"}

def pj_arquivos(base):
    """Todos os arquivos de uma pasta (recursivo), sem lixo do sistema. Pasta que não existe = lista vazia."""
    out = []
    if os.path.isfile(base): return [base]
    for raiz, dirs, arqs in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in PJ_IGNORA_DIR)
        out += [os.path.join(raiz, f) for f in sorted(arqs) if f not in PJ_IGNORA_ARQ and not f.endswith(".pyc") and not f.startswith("._")]
    return out

def pj_pastas_de(B, nomes): return [f"{B}/{n}" for n in ([nomes] if isinstance(nomes, str) else nomes)]

def pj_exports(B):
    """(exports, antigos): MP4 de <export>/ (qualquer subpasta, menos _old*) e os arquivos de _old*/."""
    base = f"{B}/{EXPORT}"; atuais, antigos = [], []
    del PJ_EXPORTS_FORA[:]
    for arq in pj_arquivos(base):
        rel = os.path.relpath(arq, base).split(os.sep)
        if any(x.startswith("_old") for x in rel[:-1]): antigos.append(arq)
        elif any(x.lower().startswith("_sala") for x in rel[:-1]):        # cópia da sala/painel: não é export (Naturva, 22/11/2026)
            if arq.lower().endswith(".mp4"): PJ_EXPORTS_FORA.append(arq)
        elif arq.lower().endswith(".mp4"): atuais.append(arq)
    # versão no nome (TS: "... - V3.mp4" ao lado do "... - V2.mp4"): só a maior, como o exports_atuais do checklist.py
    def vnome(p):
        m = re.search(r"[_ ]V(\d+)(?:[ ._-]|$)", os.path.splitext(os.path.basename(p))[0] + " "); return int(m[1]) if m else None
    vn = [vnome(p) for p in atuais if vnome(p) is not None]
    if vn:
        PJ_EXPORTS_FORA.extend(p for p in atuais if vnome(p) not in (None, max(vn)))
        atuais = [p for p in atuais if vnome(p) in (None, max(vn))]
    return atuais, antigos

PJ_EXPORTS_FORA = []      # MP4 de <export>/ que o pj_exports deixou de fora na última chamada (cópia da sala, versão anterior)

PJ_SAIDAS_AUTO = re.compile(r"^(mix_|camadas_|checklist_)|^(segmentos|qa_clipes|painel|checagens|ENTREGA_LIBERADA)\.json$"
                            r"|^tempo\.jsonl$")
PJ_SAIDAS_AUTO_DIR = {"qa_clipes", "checklist_previa", "eventos", "casamento"}

def pj_insumos(B):
    """Arquivos dos quais o export depende: brutos, áudio, elementos, auto (menos o que é saída) e a config do job.
    Auditoria 02/12/2026: o checar e o painel gravam na auto depois do export e o `fazer` refazia o final à toa."""
    out = []
    for nome in list(BRUTOS) + [AUDIO, ELEMENTOS]: out += pj_arquivos(f"{B}/{nome}")
    auto = f"{B}/{AUTO}"
    for f in pj_arquivos(auto):
        rel = os.path.relpath(f, auto).replace("\\", "/").split("/")
        if rel[0] in PJ_SAIDAS_AUTO_DIR or (len(rel) == 1 and PJ_SAIDAS_AUTO.search(rel[0])): continue
        out.append(f)
    if os.path.exists(f"{B}/{CFG}"): out.append(f"{B}/{CFG}")
    return out

def pj_desatualizado(B, mp4, insumos=None):
    """(True, arquivo_mais_novo) se algum insumo é mais novo que o export (1 s de folga, como o estado() do motor plano)."""
    t = os.path.getmtime(mp4); novo = None
    for d in (insumos if insumos is not None else pj_insumos(B)):
        m = os.path.getmtime(d)
        if m > t + 1 and (novo is None or m > os.path.getmtime(novo)): novo = d
    return (novo is not None), novo

def pj_config(B):
    arq = f"{B}/{CFG}"
    try: return json.load(open(arq, encoding="utf-8")) if os.path.exists(arq) else None
    except ValueError as e: return {"_erro": str(e)}

def pj_conta(arqs):
    v = sum(1 for x in arqs if os.path.splitext(x)[1].lower() in PJ_VIDEO)
    i = sum(1 for x in arqs if os.path.splitext(x)[1].lower() in PJ_IMAGEM)
    au = sum(1 for x in arqs if os.path.splitext(x)[1].lower() in PJ_AUDIO)
    return v, i, au

def pj_hooks_esperados(cfg):
    h = (cfg or {}).get("hooks")
    return h if isinstance(h, int) else None

def cmd_status_pastas(a):
    B = a.batch.rstrip("/")
    if not os.path.isdir(B): raise SystemExit(f"Pasta não existe: {B}")
    print(f"== {os.path.basename(B)}  ({_nome_cliente(CLIENTE)}, motor pastas)")
    prox = None
    cfg = pj_config(B)
    if cfg is None: print(f"• Config ({CFG}): falta"); prox = f"criar {CFG}"
    elif "_erro" in cfg: print(f"✖ Config ({CFG}): JSON inválido ({cfg['_erro']})"); prox = f"corrigir {CFG}"
    else:
        fm = ", ".join(f"{f.get('nome', '?')} {f.get('largura', '?')}x{f.get('altura', '?')}@{f.get('fps', '?')}" for f in cfg.get("formatos", []) if isinstance(f, dict))
        print(f"✔ Config ({CFG}): job {cfg.get('job', '?')} · marca {cfg.get('marca', '?')} · hooks {cfg.get('hooks', '?')} · formatos {fm or '?'}")
    etapas = [("Roteiro/briefing", ROTEIRO, "roteiro"), ("Refs", REFS, "refs")]
    for nome, pasta, _ in etapas:
        n = len(pj_arquivos(f"{B}/{pasta}")); print(f"{'✔' if n else '•'} {nome} ({pasta}): {n} arquivo(s)")
        if not n and not prox: prox = f"preencher {pasta}"
    brutos = [x for d in pj_pastas_de(B, BRUTOS) for x in pj_arquivos(d)]; v, i, _ = pj_conta(brutos)
    print(f"{'✔' if brutos else '•'} Brutos ({', '.join(BRUTOS)}): {v} vídeo(s), {i} imagem(ns), {len(brutos)} arquivo(s) no total")
    if not brutos and not prox: prox = "gerar ou baixar os brutos (módulos de falas e b-roll; gasta crédito: pedir ok)"
    au = pj_arquivos(f"{B}/{AUDIO}"); print(f"{'✔' if au else '•'} Áudio ({AUDIO}): {len(au)} arquivo(s)")
    if not au and not prox: prox = f"pôr o áudio em {AUDIO}"
    for nome, pasta in (("Elementos", ELEMENTOS), ("Projeto", PROJETO)):
        n = len(pj_arquivos(f"{B}/{pasta}")); print(f"{'✔' if n else '•'} {nome} ({pasta}): {n} arquivo(s)")
    mont = f"{B}/{AUTO}/montar.py"; na = len(pj_arquivos(f"{B}/{AUTO}"))
    print(f"{'✔' if os.path.exists(mont) else '•'} Auto ({AUTO}): {na} arquivo(s); montar.py {'presente' if os.path.exists(mont) else 'ausente'}")
    atuais, antigos = pj_exports(B); insumos = pj_insumos(B); velhos = 0
    print(f"{'✔' if atuais else '•'} Exports ({EXPORT}): {len(atuais)} arquivo(s)")
    for e in atuais:
        velho, novo = pj_desatualizado(B, e, insumos); velhos += velho
        print(f"     {'desatualizado' if velho else 'ok':13s} {os.path.relpath(e, f'{B}/{EXPORT}')}" + (f"   (mais novo: {os.path.relpath(novo, B)})" if velho else ""))
    if antigos: print(f"     em _old: {len(antigos)} arquivo(s)")
    esp = pj_hooks_esperados(cfg); faltam = max(0, esp - len(atuais)) if esp else 0
    if faltam: print(f"     faltam {faltam} export(s): o config pede {esp} hook(s)")
    if not prox:
        if not atuais or faltam or velhos:
            prox = (f'python3 fluxo.py fazer "{B}"  (roda {AUTO}/montar.py)' if os.path.exists(mont)
                    else f"montar à mão ({AUTO}/montar.py não existe)")
        else: prox = f'python3 fluxo.py checar "{B}"  (checagens antes de mandar ao Fefo)'
    print(f"\nPróximo: {prox}")

def cmd_fazer_pastas(a):
    B = a.batch.rstrip("/"); mont = f"{B}/{AUTO}/montar.py"
    if not os.path.isdir(B): raise SystemExit(f"Pasta não existe: {B}")
    if not os.path.exists(mont): print(f"Sem {AUTO}/montar.py neste job: nada que o `fazer` possa rodar."); return
    atuais, _ = pj_exports(B); insumos = pj_insumos(B)
    velhos = [e for e in atuais if pj_desatualizado(B, e, insumos)[0]]
    esp = pj_hooks_esperados(pj_config(B)); faltam = max(0, esp - len(atuais)) if esp else 0
    if not (atuais and not velhos and not faltam) or a.forcar:
        motivo = "sem export" if not atuais else (f"{len(velhos)} export(s) desatualizado(s)" if velhos else f"faltam {faltam} export(s)" if faltam else "forçado")
        cmd = [sys.executable, mont]                     # o mesmo Python que roda o fluxo (Mac e Windows; "python3" falha no PC)
        print(f"→ montar ({motivo}): {' '.join(cmd)}   (cwd {B})")
        if a.teste: print("  --teste: não rodei."); return
        r = subprocess.run(cmd, cwd=B)
        if r.returncode: raise SystemExit(f"montar.py saiu com código {r.returncode}")
    else: print("Nada a fazer: todos os exports estão atualizados.")


# ---------------------------------------------------------------- checar
PJ_TODAS = ["freeze", "lascas", "ritmo", "energia", "voz", "quadros", "qc", "lint", "checklist"]   # checklist: Frente 4 (13/11/2026)

def pj_uso(msg):
    """Erro de uso ou de execução do checar: mensagem no stderr e código 2 (0 = passou, 1 = checagem falhou)."""
    print(msg, file=sys.stderr); sys.exit(2)

def pj_lint(B):
    """lint_plano.py <batch>, uma vez por batch (script de outra thread; se não existir, pula e avisa)."""
    s = os.path.join(AQUI, "lint_plano.py")
    if not os.path.exists(s): return None, f"lint_plano.py não existe em {AQUI}; pulado"
    rc, saida = pj_roda([sys.executable, s, B]); linhas = [l.strip() for l in saida.strip().splitlines() if l.strip()]
    if rc not in (0, 1): return "erro", "lint_plano.py falhou (código %s): %s" % (rc, linhas[-1][:120] if linhas else "sem saída")
    return rc == 0, (linhas[-1][:200] if linhas else ("sem problemas" if rc == 0 else "lint achou problema"))

def pj_script_checagem(nome):
    """Script de checagem: scripts/checagens/<nome>.py no núcleo, ou scripts/<nome>.py na skill empacotada."""
    for d in (os.path.join(AQUI, "checagens"), AQUI):
        p = os.path.join(d, nome + ".py")
        if os.path.exists(p): return p
    return None

def pj_env():
    """Ambiente dos scripts de checagem: o PYTHONPATH enxerga os módulos do cliente (ex. alinha_palavras da Trendscale)."""
    env = dict(os.environ); extra = [p for p in sys.path if os.path.isdir(p)]
    env["PYTHONPATH"] = os.pathsep.join(extra + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    env["PYTHONIOENCODING"] = "utf-8"   # Windows: sem isso o filho escreve em cp1252 e o "até" do lascas não casava (BATCH#3858, 12/11)
    env["FLUXO_CLIENTE_ID"] = CLIENTE    # checklist.py: cliente certo mesmo numa cópia fora da pasta do cliente
    return env

def pj_roda(cmd, timeout=None):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=pj_env(), timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")

def _deitado_pj(mp4):
    try:
        o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", mp4], capture_output=True, text=True).stdout.strip().split(",")
        return int(o[0]) > int(o[1]) * 1.3
    except Exception:
        return False

def _freeze_vf(vf, mp4):
    r = subprocess.run([FF, "-nostdin", "-hide_banner", "-nostats", "-i", mp4, "-an", "-vf", vf, "-f", "null", "-"],
                       capture_output=True, text=True)
    return r, re.findall(r"freeze_start: ([\d.]+)", r.stderr), re.findall(r"freeze_duration: ([\d.]+)", r.stderr)

def pj_freeze(mp4):
    # Tela deitada (1200x628 de BF, split com painel fixo): mede em 3 faixas verticais e vale a faixa com MENOS
    # congelamento, porque o painel parado fazia o quadro inteiro parecer congelado (4611, 4614; 18/11/2026).
    if _deitado_pj(mp4):
        res = [_freeze_vf(f"crop=iw/3:ih:{i}*iw/3:0,freezedetect=n=0.008:d=0.4", mp4) for i in range(3)]
        r, ini, dur = min(res, key=lambda x: sum(float(d) for d in x[2]) + 999 * max(0, len(x[1]) - len(x[2])))
    else:
        r, ini, dur = _freeze_vf("freezedetect=n=0.008:d=0.4", mp4)
    if r.returncode and not ini: return "erro", f"ffmpeg falhou (código {r.returncode})", []
    trechos = [f"{float(s):.2f}s por {float(d):.2f}s" for s, d in zip(ini, dur)]
    if len(ini) > len(dur): trechos.append(f"{float(ini[-1]):.2f}s até o fim")      # congelou até o fim: sem freeze_duration
    return (not trechos), (f"{len(trechos)} trecho(s) congelado(s): " + "; ".join(trechos[:6]) if trechos else "nenhum quadro congelado"), trechos

def pj_posicoes(B, mp4):
    """Json de posições do b-roll do AD (motor plano: <auto>/broll_posicoes_AD<n>_<marca>.json), se existir."""
    nome = os.path.basename(mp4); m = re.search(r"AD(\d+)", nome)
    if not m or not os.path.exists(f"{B}/{AUTO}/plano.json"): return None
    try: plano = json.load(open(f"{B}/{AUTO}/plano.json"))
    except ValueError: return None
    for p in plano.get("produtos", []):
        if p.lower() in nome.lower() or marca_nome(plano, p).lower() in nome.lower():
            arq = f"{B}/{AUTO}/broll_posicoes_AD{m[1]}_{p}.json"
            if os.path.exists(arq): return arq
    return None

def _whips_hf(B, mp4):
    """Janelas (ini, fim) dos whips declarados no <auto>/montagem_hf.json para o vídeo (4614 V2, 19/11/2026): o whip muda
    a imagem a cada quadro de propósito, e o lascas.py lia cada quadro do borrão como um plano de 1 quadro."""
    arq = f"{B}/{AUTO}/montagem_hf.json"
    if not os.path.exists(arq): return []
    try: d = json.load(open(arq, encoding="utf-8"))
    except ValueError: return []
    nome = os.path.basename(mp4).lower(); J = []
    for fmt in (d.get("formatos") or {}).values():
        cam = fmt.get("camadas")
        if isinstance(cam, dict):
            cam = next((v for k, v in cam.items() if k.lower() in nome or str((d.get("marcas", {}).get(k) or {}).get("nome", "")).lower() in nome), [])
        for c in cam or []:
            t0, t1 = c.get("t0", 0), c.get("t1", d.get("dur", 0))
            if "whip" in (c.get("entra") or {}): J.append((t0 - 0.05, t0 + c["entra"]["whip"] + 0.05))
            if "whip" in (c.get("sai") or {}): J.append((t1 - c["sai"]["whip"] - 0.05, t1 + 0.05))
        break                                   # só o 1º formato (9x16); recortes derivados herdam os tempos
    return J

def _lascas_aceitas(B):
    """[(segundo, tolerância)] dos `aceitar_lasca` com motivo, na mesma régua do trava_timeline._seg ("mm:ss" = 1 s;
    "mm:ss.d" = 0,15 s). Entradas presas a um segmento ("<segmento>@mm:ss") não valem no export inteiro."""
    out = []
    for arq in (f"{B}/{AUTO}/montagem_hf.json", f"{B}/{CFG}", f"{B}/{AUTO}/plano.json"):
        try: lst = json.load(open(arq, encoding="utf-8")).get("aceitar_lasca") or []
        except (OSError, ValueError, AttributeError): continue
        for a in lst:
            t = str((a or {}).get("t", "")) if isinstance(a, dict) else ""
            if not t or "@" in t or not str(a.get("motivo", "")).strip(): continue
            try:
                mm, _, ss = t.rpartition(":"); out.append((float(mm or 0) * 60 + float(ss), 0.15 if "." in ss else 1.0))
            except ValueError: pass
    return out

def _ass_hf(B, mp4):
    """Job do HyperFrames não tem .ass: escreve um no TEMP com as legendas do <auto>/montagem_hf.json (estilo legenda e
    check; mesma duração do vídeo), só com os tempos e o texto que o qc_export lê. None se o spec não é deste vídeo."""
    arq = f"{B}/{AUTO}/montagem_hf.json"
    if not os.path.exists(arq): return None
    try:
        d = json.load(open(arq, encoding="utf-8"))
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                                   capture_output=True, text=True).stdout.strip())
    except (OSError, ValueError): return None
    if abs(float(d.get("dur", 0)) - dur) > 0.2: return None
    nome = os.path.basename(mp4).lower(); cam = []
    for fmt in (d.get("formatos") or {}).values():
        cam = fmt.get("camadas")
        if isinstance(cam, dict):
            cam = next((v for k, v in cam.items() if k.lower() in nome or str((d.get("marcas", {}).get(k) or {}).get("nome", "")).lower() in nome), [])
        break                                   # só o 1º formato; recortes derivados herdam os tempos
    def hms(t):
        c = round(t * 100); return f"{c // 360000}:{c % 360000 // 6000:02d}:{c % 6000 / 100:05.2f}"
    ls = [f"Dialogue: 0,{hms(c.get('t0', 0))},{hms(c.get('t1', dur))},Default,,0,0,0,,{' '.join(c.get('linhas') or [c.get('texto', '')])}"
          for c in cam or [] if c.get("tipo") == "texto" and c.get("estilo", "legenda") in ("legenda", "check")]
    if not ls: return None
    dst = os.path.join(tempfile.gettempdir(), "qc_hf_" + re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(os.path.basename(mp4))[0]) + ".ass")
    open(dst, "w", encoding="utf-8").write("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(ls) + "\n")
    return dst

def pj_lascas(B, mp4, loc):
    s = pj_script_checagem("lascas")
    if not s: return "erro", "lascas.py não encontrado"
    pos = pj_posicoes(B, mp4); cmd = [sys.executable, s, loc] + ([pos] if pos else [])
    rc, saida = pj_roda(cmd); m = re.search(r"(\d+) plano\(s\) com até (\d+) quadros", saida)
    if not m: return "erro", "saída inesperada do lascas.py: " + (saida.strip().splitlines() or ["(vazia)"])[-1][:120]
    n = int(m[1]); linhas = [l.strip() for l in saida.splitlines() if "quadros" in l and "plano(s)" not in l]
    W = _whips_hf(B, mp4)
    if W:                                       # plano curto inteiro dentro de um whip declarado não é lasca
        def _no_whip(l):
            x = re.match(r"([\d.]+)-\s*([\d.]+)s", l)
            return bool(x) and any(a <= float(x[1]) and float(x[2]) <= b for a, b in W)
        fora = [l for l in linhas if not _no_whip(l)]; n = n - (len(linhas) - len(fora)); linhas = fora
    # lasca já aceita com motivo na trava da timeline (`aceitar_lasca` do montagem_hf.json, job.json/batch.json ou plano.json):
    # o export repete a mesma lasca e o checar seguia vermelho depois do aceite (M1WK4B2 Naturva LFS, 22/11/2026)
    ac = _lascas_aceitas(B); na = 0
    if ac and linhas:
        def _aceita(l):
            x = re.match(r"([\d.]+)-\s*([\d.]+)s", l)
            return bool(x) and any(v - 0.15 <= float(x[1]) < v + tol or float(x[1]) - 0.15 <= v <= float(x[2]) + 0.15 for v, tol in ac)
        fora = [l for l in linhas if not _aceita(l)]; na = len(linhas) - len(fora); n = n - na; linhas = fora
    if na:
        return n == 0, (f"{n} plano(s) de até {m[2]} quadros" + (": " + "; ".join(re.sub(r"\s+", " ", l.split("(antes")[0]).strip() for l in linhas[:4]) if linhas else "")
                        + f" ({na} aceito(s) com motivo no aceitar_lasca)")
    return n == 0, (f"{n} plano(s) de até {m[2]} quadros" + (": " + "; ".join(re.sub(r"\s+", " ", l.split("(antes")[0]).strip() for l in linhas[:4]) if linhas else "")
                    + (" (com posições do b-roll)" if pos and n == 0 else ""))

def pj_talking_head(B, mp4):
    """[(t0, t1)] de avatar falando no vídeo (Fefo, 27/11/2026: falso positivo que ele dispensava em todo job com avatar,
    M1WK3B8 V1-V7). Chave "talking_head" no job.json/batch.json ou no <auto>/plano.json:
      "talking_head": [{"video": "Hook1", "t0": 15.7, "t1": 248.1, "fonte": "04_clipes/avatar_corpo.mp4"}]
    "video" (trecho do nome do arquivo) é opcional. "fonte" é o clipe do avatar, relativo à pasta do job (aceita glob), e
    tem de existir: sem ela a entrada não vale. Freeze e ritmo dentro desses trechos viram aviso, não somem."""
    out = []; nome = os.path.basename(mp4).lower()
    for arq in (f"{B}/{CFG}", f"{B}/{AUTO}/plano.json"):
        try: lst = json.load(open(arq, encoding="utf-8-sig")).get("talking_head") or []
        except (OSError, ValueError, AttributeError): continue
        for e in lst if isinstance(lst, list) else []:
            if not isinstance(e, dict): continue
            if e.get("video") and str(e["video"]).lower() not in nome: continue
            fonte = str(e.get("fonte") or "").strip()
            if not fonte or not glob.glob(os.path.join(B, fonte)): continue
            try: out.append((float(e["t0"]), float(e["t1"])))
            except (KeyError, TypeError, ValueError): continue
    return out

def _dentro_th(a, b, th, folga=0.2):
    return any(t0 - folga <= a and b <= t1 + folga for t0, t1 in th)

def pj_freeze_job(B, mp4, loc):
    """pj_freeze com os trechos de talking head do job como aviso (o resto segue falha)."""
    ok, motivo, trechos = pj_freeze(loc)
    th = pj_talking_head(B, mp4)
    if ok in (True, "erro") or not th: return ok, motivo
    fora, avisos = [], []
    for t in trechos:
        x = re.match(r"([\d.]+)s (?:por ([\d.]+)s|até o fim)", t)
        if x:
            a = float(x[1]); b = a + float(x[2]) if x[2] else a + 0.4
            if _dentro_th(a, b, th): avisos.append(t); continue
        fora.append(t)
    if not avisos: return ok, motivo
    txt = (f"{len(fora)} trecho(s) congelado(s): " + "; ".join(fora[:6]) if fora else "nenhum quadro congelado fora do talking head")
    return (not fora), txt + f" (aviso: {len(avisos)} no talking head declarado; confira no ouvido e no olho)"

def pj_ritmo(B, mp4, loc):
    s = pj_script_checagem("ritmo")
    if not s: return "erro", "ritmo.py não encontrado"
    rc, saida = pj_roda([sys.executable, s, loc, "--limite", "3.0"])
    linhas = [l.strip() for l in saida.strip().splitlines()]
    if rc not in (0, 1): return "erro", "ritmo.py falhou: " + (linhas[-1][:120] if linhas else "sem saída")
    th = pj_talking_head(B, mp4) if rc == 1 else []
    if th:                                       # trecho longo dentro do talking head declarado: aviso (27/11/2026)
        def _s(t): m, _, s_ = t.partition(":"); return int(m) * 60 + float(s_)
        fora, av = [], 0
        for l in linhas[1:]:
            x = re.match(r"(\d+:[\d.]+) a (\d+:[\d.]+)", l)
            if x and _dentro_th(_s(x[1]), _s(x[2]), th): av += 1
            else: fora.append(l)
        if av:
            return (not fora), (f"{len(fora)} trecho(s) acima de 3 s fora do talking head" + (" — " + "; ".join(fora[:3]) if fora else "")
                                + f" (aviso: {av} no talking head declarado)")
    return rc == 0, (linhas[0].split(": ", 1)[-1] if linhas else "sem saída") + ("" if rc == 0 else " — " + "; ".join(linhas[1:4]))

def pj_energia(B, mp4, loc):
    """Energia contra o ref (método Katana do Lucas, 19/11/2026): cortes, flashes e movimento por segundo; abaixo de
    60% do ref, falha. O ref vem do <auto>/ref_estrutura.json. Job sem ref ou sem o arquivo: pulada."""
    s = pj_script_checagem("energia")
    if not s: return "erro", "energia.py não encontrado"
    arq = f"{B}/{AUTO}/ref_estrutura.json"
    if not os.path.exists(arq): return None, "sem ref_estrutura.json (job sem ref ou de antes da trava do ref)"
    try:
        d = json.load(open(arq, encoding="utf-8"))
        if d.get("sem_ref"): return None, "job sem ref"
        b = d["refs"][0] if isinstance(d.get("refs"), list) and d["refs"] else d
        if any(isinstance(e, dict) and str(e.get("de", "")).strip().lower() == "energia" and str(e.get("fefo", "")).strip()
               for e in b.get("excecoes") or []): return None, "energia dispensada pelo Fefo (exceção no ref_estrutura.json)"
        ref = os.path.join(B, str((b.get("ref") or {}).get("arquivo") or ""))
    except Exception as e: return "erro", f"ref_estrutura.json ilegível: {e}"
    if not os.path.isfile(ref): return "erro", "o ref do ref_estrutura.json não está no disco"
    # O ref no Drive falhava dentro do checar e rodava com cópia no TEMP (M1WK4B2 Naturva LFS, 19/11/2026): lê do TEMP.
    try:
        import hashlib, shutil, tempfile
        st = os.stat(ref); chave = hashlib.md5(f"{ref}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:12]
        pasta = os.path.join(tempfile.gettempdir(), "fluxo_refs"); os.makedirs(pasta, exist_ok=True)
        local = os.path.join(pasta, f"{chave}{os.path.splitext(ref)[1]}")
        if not os.path.isfile(local) or os.path.getsize(local) != st.st_size: shutil.copyfile(ref, local)
        ref = local
    except OSError:
        pass
    rc, saida = pj_roda([sys.executable, s, ref, loc]); linhas = [l.strip() for l in saida.strip().splitlines() if l.strip()]
    if rc not in (0, 1): return "erro", "energia.py falhou: " + (linhas[-1][:120] if linhas else "sem saída")
    return rc == 0, (linhas[-1][:260] if linhas else "sem saída")

def pj_voz(B, mp4, loc):
    """Voz única no VO (Fefo, 29/11/2026; notas do Dan na M2WK3B2 V7): ECAPA por trecho de 1,6 s contra a voz do
    vídeo. Troca = falha com o tempo. Vozes esperadas: "vozes" no job.json (padrão 1). Roda também na prévia."""
    s = pj_script_checagem("voz_unica")
    if not s: return "erro", "voz_unica.py não encontrado"
    cmd = [sys.executable, s, loc]
    try:
        v = json.load(open(f"{B}/job.json", encoding="utf-8")).get("vozes") if os.path.exists(f"{B}/job.json") else None
        if v: cmd += ["--vozes", str(int(v))]
    except Exception: pass
    rc, saida = pj_roda(cmd); linhas = [l.strip() for l in saida.strip().splitlines() if l.strip()]
    if rc not in (0, 1): return "erro", "voz_unica.py falhou: " + (linhas[-1][:120] if linhas else "sem saída")
    det = "; ".join(l for l in linhas if l.startswith("✖"))[:200]
    resumo = next((l for l in reversed(linhas) if l.startswith(("voz única", "pulada")) or "troca(s) de voz" in l), linhas[-1] if linhas else "sem saída")
    return rc == 0, resumo[:200] + (" — " + det if det else "")

def pj_quadros(B, mp4, loc):
    s = pj_script_checagem("conferir_quadros")
    if not s: return "erro", "conferir_quadros.py não encontrado"
    pj = os.path.splitext(mp4)[0] + ".planos.json"      # CURTO dentro de plano reamostrado vira aviso (01/12/2026)
    rc, saida = pj_roda([sys.executable, s, loc] + (["--planos", pj] if os.path.exists(pj) else [])); linhas = [l.strip() for l in saida.strip().splitlines() if l.strip()]
    if rc not in (0, 1): return "erro", "conferir_quadros.py falhou: " + (linhas[-1][:120] if linhas else "sem saída")
    if rc == 0: return True, "sem tela preta, plano curto, piscada nem resolução fora de 720"
    ocorr = [l for l in linhas if l.startswith(("PRETO", "CURTO", "PISCADA"))]; conta = {k: sum(1 for l in ocorr if l.startswith(k)) for k in ("PRETO", "CURTO", "PISCADA")}
    resol = next((l.replace("tem que ser 720 no lado menor", "(deve ser 720 no lado menor)") for l in linhas if l.startswith("RESOLUCAO")), None)
    partes = ([resol] if resol else []) + [f"{n} {k}" for k, n in conta.items() if n] + ([f"primeiro em {re.sub(chr(32) + '+', chr(32), ocorr[0])}"] if ocorr else [])
    return False, "; ".join(partes) or linhas[-1][:160]

PJ_ARQUIVO_DIR = ("_old", "old", "_antigo", "antigo", "_arquivo", "arquivo", "_lixo", "lixo", "_bak", "backup")

def pj_e_arquivo(base, arq):
    """True se <arq> está numa subpasta de arquivo (_old, antigos, _lixo...) abaixo de <base>."""
    return any(d.lower().startswith(PJ_ARQUIVO_DIR) for d in os.path.relpath(arq, base).split(os.sep)[:-1])

def pj_acha_ass(B, mp4):
    """Legenda .ass do export: mesmo nome do vídeo (sem espaços, caixa baixa) ao lado do vídeo, em <auto> ou em <export>.
    Ignora subpastas de arquivo (_old, antigos...) e prefere o nível mais raso de cada pasta (17/11/2026, M1WK4B2 V6: o qc
    leu um .ass velho de 07_export/_old/V6b no lugar do atual em 06_auto)."""
    chave = lambda p: re.sub(r"[^a-z0-9]", "", os.path.splitext(os.path.basename(p))[0].lower())
    alvo = chave(mp4)
    for base in (os.path.dirname(mp4), f"{B}/{AUTO}", f"{B}/{EXPORT}"):
        achados = [a for a in pj_arquivos(base) if a.lower().endswith(".ass") and chave(a) == alvo and not pj_e_arquivo(base, a)]
        if achados: return min(achados, key=lambda a: (os.path.relpath(a, base).count(os.sep), -os.path.getmtime(a)))
    return None

def pj_qc(B, mp4, loc):
    s = pj_script_checagem("qc_export")
    if not s: return "erro", "qc_export.py não encontrado"
    ass = pj_acha_ass(B, mp4); do_hf = False
    if not ass: ass = _ass_hf(B, mp4); do_hf = bool(ass)   # HyperFrames: legendas do montagem_hf.json (22/11/2026)
    if not ass: return None, f"sem .ass do export em {AUTO}/ nem ao lado do vídeo (qc_export precisa da legenda)"
    saida = os.path.join(tempfile.gettempdir(), "qc_" + re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(os.path.basename(mp4))[0]))
    # sem `fila` aqui, como no checklist: o checar já roda na fila, e o qc numa 2ª fila segurava a vaga do pai
    # esperando outra (auditoria 02/12/2026)
    cmd = [sys.executable, s, loc, ass, "--saida", saida]
    voz = os.path.join(os.path.dirname(ass), "dialogo16k.wav")
    if os.path.exists(voz): cmd += ["--voz", voz]
    rc, texto = pj_roda(cmd); linhas = [l.strip() for l in texto.strip().splitlines() if l.strip()]
    if rc not in (0, 1): return "erro", "qc_export.py falhou: " + (linhas[-1][:120] if linhas else "sem saída")
    cab = [re.sub(r"\s+", " ", l.split(":")[0] + ":" + l.split(":", 1)[1].split(" (")[0])[:80] for l in texto.splitlines()
           if l and not l[0].isspace() and ":" in l and not l.startswith("Folha")]        # uma linha por seção do qc.txt
    if rc == 1 and do_hf:
        # Job do HyperFrames: LEGENDA × VOZ é aviso, não falha (Fefo, 23/11/2026: "Vira aviso"; Naturva V3: 436 de 639 com
        # a legenda saindo ~0,2 s antes do fim da fala pela transcrição). Formato, buraco de áudio e voz sem legenda seguem falha.
        lv = re.search(r"LEGENDA × VOZ: (\d+) de (\d+) fora", texto); sl = re.search(r"VOZ SEM LEGENDA: (\d+) trechos", texto)
        if lv and sl and int(sl[1]) == 0 and "FORMATO:" not in texto and "ÁUDIO COM BURACO" not in texto:
            return True, f"qc ok; aviso: LEGENDA × VOZ {lv[1]} de {lv[2]} fora (job HyperFrames: aviso, não falha; ver {saida}/qc.txt)"
    return rc == 0, (f"qc ok (detalhes em {saida}/qc.txt)" if rc == 0 else "; ".join(cab) + f" (ver {saida}/qc.txt)")

def pj_local(mp4, pasta):
    """Cópia local do vídeo para as checagens (o Drive em streaming é lento para o ffmpeg ler quatro vezes). Mesmo nome de arquivo."""
    if os.path.normcase(os.path.abspath(mp4)).startswith(os.path.normcase(tempfile.gettempdir())): return mp4
    os.makedirs(pasta, exist_ok=True); dst = os.path.join(pasta, os.path.basename(mp4))
    if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(mp4): shutil.copyfile(mp4, dst)
    return dst

PJ_FN = {"lascas": pj_lascas, "ritmo": pj_ritmo, "energia": pj_energia, "voz": pj_voz, "quadros": pj_quadros, "qc": pj_qc}

def pj_checklist_ativo():
    return bool(FICHA.get("checklist", {}).get("ativo")) or os.environ.get("FLUXO_CHECKLIST_FORCAR") == "1"

def pj_checklist(B, videos):
    """Checklist da Louise (Frente 4, 13/11/2026): checagens/checklist.py uma vez para todos os vídeos, pela fila.
    Grava <auto>/checklist_V<k>.json. Devolve {video: {"ok": bool|"erro", "motivo": str, "itens": {...}}}."""
    s = pj_script_checagem("checklist")
    if not s: return {v: {"ok": "erro", "motivo": "checklist.py não encontrado"} for v in videos}
    # sem `fila` aqui: o checar já costuma rodar dentro da fila pesada, e o filho na mesma fila esperaria a vaga que o
    # pai ocupa (trava; 13/11/2026, M8WK3B13). Quem chama o checar decide a fila, como nas outras checagens.
    rc, saida = pj_roda([sys.executable, "-X", "utf8", s, B] + videos)
    print("\n".join("  │ " + l for l in saida.rstrip().splitlines() if l.strip()), flush=True)
    if rc not in (0, 1):
        return {v: {"ok": "erro", "motivo": "checklist.py falhou (código %s)" % rc} for v in videos}
    out = {}
    os.environ["FLUXO_CLIENTE_ID"] = CLIENTE
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("checklist_mod", s); cm = _iu.module_from_spec(spec); spec.loader.exec_module(cm)
    for v in videos:
        try:
            e = cm.estado_de(v)
        except Exception as ex:
            out[v] = {"ok": "erro", "motivo": f"não li o estado do checklist: {ex}"}; continue
        verm = sorted(e.get("falhas", {}), key=int)
        out[v] = {"ok": bool(e.get("verde")), "versao": e.get("versao"), "itens": e.get("itens", {}),
                  "motivo": (f"{e.get('versao')}: 6 itens verdes" if e.get("verde") else
                             (f"{e.get('versao')}: vermelho no(s) item(ns) {', '.join(verm)}" if verm else e.get("motivo", "sem checklist")))}
    return out

PJ_ITENS_PREVIA = "1,3,6"      # itens do checklist da Louise que rodam na prévia (--baratas)

def pj_checklist_baratas(B, videos):
    """Itens 3 (VO limpa: pausa no mix, palavra) e 6 (notas) do checklist da Louise na prévia (--baratas). São rápidos
    e foram os que recusaram a entrega da M1WK3B6 duas vezes depois do OK do Fefo (17/11/2026). Grava em
    <auto>/checklist_previa/, fora dos checklist_V<k>.json: não conta para a trava da entrega, que segue no export final.
    27/11/2026 (Fefo: "faz o 5º"): o item 1 (texto na área segura, OCR) também roda aqui. Em 10 dias, 31 entregas foram
    recusadas só no render final, muitas por L1 (título fora do 1:1, legenda no rosto). Na prévia o conserto é barato."""
    s = pj_script_checagem("checklist")
    if not s: return {v: {"ok": "erro", "motivo": "checklist.py não encontrado"} for v in videos}
    saida = os.path.join(B, AUTO, "checklist_previa")
    antes = {f: os.path.getmtime(f) for f in glob.glob(os.path.join(glob.escape(saida), "checklist_*.json"))}
    rc, texto = pj_roda([sys.executable, "-X", "utf8", s, B] + videos + ["--so", PJ_ITENS_PREVIA, "--saida", saida])
    print("\n".join("  │ " + l for l in texto.rstrip().splitlines() if l.strip()), flush=True)
    if rc not in (0, 1):
        return {v: {"ok": "erro", "motivo": "checklist.py falhou (código %s)" % rc} for v in videos}
    novos = [f for f in glob.glob(os.path.join(glob.escape(saida), "checklist_*.json")) if antes.get(f) != os.path.getmtime(f)]
    vids = {}
    for f in novos:
        try: vids.update({os.path.normcase(os.path.abspath(r.get("caminho", n))): r for n, r in json.load(open(f, encoding="utf-8")).get("videos", {}).items()})
        except (OSError, ValueError): pass
    out = {}
    for v in videos:
        r = vids.get(os.path.normcase(os.path.abspath(v)))      # caminho inteiro: o mesmo nome pode estar em duas versões
        if not r: out[v] = {"ok": "erro", "motivo": f"sem resultado dos itens {PJ_ITENS_PREVIA}"}; continue
        ruins = sorted((k for k, it in r.get("itens", {}).items() if not it.get("ok")), key=int)
        out[v] = {"ok": not ruins, "itens": {k: it.get("ok") for k, it in r.get("itens", {}).items()},
                  "motivo": f"itens {PJ_ITENS_PREVIA} verdes (o resto do checklist roda no export final)" if not ruins else
                            ("vermelho no(s) item(ns) " + ", ".join(ruins) + ": " + " | ".join(
                                o["msg"] for k in ruins for o in r["itens"][k].get("ocorrencias", []) if o.get("nivel") == "erro"))[:240]}
    return out

def cmd_checar(a):
    B = a.batch.rstrip("/")
    if not os.path.isdir(B): pj_uso(f"Pasta não existe: {B}")
    ficha = list(CHECAGENS) or ["freeze"]
    if pj_checklist_ativo() and "checklist" not in ficha: ficha.append("checklist")   # ligado na ficha: roda sempre (sem dispensa)
    so = [x.strip() for x in a.so.split(",") if x.strip()] if a.so else None
    if so:
        ruim = [x for x in so if x not in PJ_TODAS]
        if ruim: pj_uso(f"Checagem desconhecida: {', '.join(ruim)}. Disponíveis: {', '.join(PJ_TODAS)}")
        fora = [x for x in so if x not in ficha]
        if fora: print(f"(aviso: {', '.join(fora)} não está na ficha de {_nome_cliente(CLIENTE)}; rodo mesmo assim)")
        ficha = so
    ck36 = False
    if getattr(a, "baratas", False):     # prévia de ajuste (Fefo, 16/11/2026): só as baratas; qc e checklist no export final
        ck36 = "checklist" in ficha        # itens 3 e 6 do checklist são baratos: rodam já na prévia (M1WK3B6, 17/11/2026)
        ficha = [x for x in ficha if x not in ("qc", "checklist")]
        print(f"(--baratas: sem qc; do checklist só os itens {PJ_ITENS_PREVIA}. O resto roda no export final, antes da entrega)" if ck36 else
              "(--baratas: sem qc e sem checklist; eles rodam no export final, antes da entrega)")
    so_lint = ficha == ["lint"]
    if so_lint: videos = []
    elif a.videos:
        videos = []
        for v in a.videos:
            p = v if os.path.exists(v) else f"{B}/{v}"
            if not os.path.exists(p): pj_uso(f"Vídeo não existe: {v}")
            videos.append(os.path.abspath(p))
    else:
        videos, _ = pj_exports(B)
        if PJ_EXPORTS_FORA:
            print(f"(fora da conta: {len(PJ_EXPORTS_FORA)} MP4 de versão anterior ou da sala em {EXPORT}/: "
                  + ", ".join(os.path.relpath(p, f"{B}/{EXPORT}") for p in PJ_EXPORTS_FORA[:4]) + (" ..." if len(PJ_EXPORTS_FORA) > 4 else "")
                  + ". Para checar um deles, passe o arquivo na linha de comando)")
    if not videos and not so_lint: pj_uso(f"Sem vídeos: {EXPORT}/ não tem MP4 (fora do _old). Passe os vídeos na linha de comando.")
    print(f"== checar {os.path.basename(B)}  ({_nome_cliente(CLIENTE)}: {', '.join(ficha)})")
    resultado = []; falhas = 0; puladas = 0; erros = 0; tmp = tempfile.mkdtemp(prefix="checar_"); lint = None
    def conta(ok):
        nonlocal falhas, puladas, erros
        if ok == "erro": erros += 1
        elif ok is False: falhas += 1
        elif ok is None: puladas += 1
    def marca(ok): return "!" if ok == "erro" else "-" if ok is None else ("✔" if ok else "✖")
    if "lint" in ficha:
        ok, motivo = pj_lint(B); print(f"\nbatch\n  {marca(ok)} {'lint':8s} {motivo}", flush=True)
        lint = {"ok": ok, "motivo": motivo}; conta(ok)
    # Do barato ao caro (PDF do Lucas, 16/11/2026): as baratas rodam em todos os vídeos primeiro; com falha nelas, as
    # pesadas (qc e checklist, que transcrevem) ficam para a próxima versão, salvo --tudo. Sem checklist verde a
    # versão continua travada no revisor, na sala e na entrega.
    PESADAS = ("qc",)
    leves = [x for x in ficha if x not in ("lint", "checklist") + PESADAS]
    pesadas = [x for x in ficha if x in PESADAS]
    locs = {}
    for v in videos:
        nome = os.path.relpath(v, B) if v.startswith(B + os.sep) else v
        print(f"\n{nome}", flush=True); linha = {}; loc = locs[v] = pj_local(v, tmp)
        for c in leves:
            ok, motivo = (pj_freeze_job(B, v, loc) if c == "freeze" else PJ_FN[c](B, v, loc))
            print(f"  {marca(ok)} {c:8s} {motivo}", flush=True)
            linha[c] = {"ok": ok, "motivo": motivo}; conta(ok)
        resultado.append({"video": v, "checagens": linha})
    corta = bool(falhas or erros) and not getattr(a, "tudo", False)
    if corta and (pesadas or "checklist" in ficha):
        print(f"\n{falhas} falha(s) nas checagens baratas: pulei {', '.join(pesadas + (['checklist'] if 'checklist' in ficha else []))} "
              "(corrija e rode de novo; --tudo roda mesmo assim). A versão segue travada até o checklist ficar verde.", flush=True)
    else:
        for r in resultado:
            for c in pesadas:
                ok, motivo = PJ_FN[c](B, r["video"], locs[r["video"]])
                print(f"  {marca(ok)} {c:8s} {os.path.basename(r['video'])[-40:]}: {motivo}", flush=True)
                r["checagens"][c] = {"ok": ok, "motivo": motivo}; conta(ok)
    for v, loc in locs.items():
        if loc != v and os.path.exists(loc): os.remove(loc)
    shutil.rmtree(tmp, ignore_errors=True)
    if "checklist" in ficha and videos and not corta:            # checklist da Louise: 6 itens por vídeo, json por versão
        print(f"\nchecklist da Louise (6 itens, sem dispensa)", flush=True)
        ck = pj_checklist(B, videos)
        for r in resultado:
            x = ck.get(r["video"], {"ok": "erro", "motivo": "sem resultado"})
            r["checagens"]["checklist"] = x; conta(x["ok"])
            print(f"  {marca(x['ok'])} {'checklist':8s} {os.path.basename(r['video'])[-40:]}: {x['motivo']}", flush=True)
    if ck36 and videos:                  # na prévia, mesmo com falha nas outras baratas: tudo o que é barato aparece de uma vez
        print(f"\nchecklist da Louise na prévia: itens {PJ_ITENS_PREVIA} (texto na área segura, VO limpa, notas)", flush=True)
        ck = pj_checklist_baratas(B, videos)
        for r in resultado:
            x = ck.get(r["video"], {"ok": "erro", "motivo": "sem resultado"})
            r["checagens"]["checklist_3_6"] = x; conta(x["ok"])
            print(f"  {marca(x['ok'])} {'ck previa':8s} {os.path.basename(r['video'])[-40:]}: {x['motivo']}", flush=True)
    print(f"\nResumo: {len(videos)} vídeo(s), {falhas} falha(s)" + (f", {erros} erro(s) de execução (!)" if erros else "") + (f", {puladas} checagem(ns) puladas (-)" if puladas else "")
          + (". Tudo certo; assistir no celular do começo ao fim ainda é do Fefo/revisor." if not (falhas or erros) else ""))
    if a.json:
        os.makedirs(f"{B}/{AUTO}", exist_ok=True)
        json.dump({"cliente": CLIENTE, "checagens": ficha, "lint": lint, "resultado": resultado}, open(f"{B}/{AUTO}/checagens.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(f"gravei {AUTO}/checagens.json")
    sys.exit(2 if erros else 1 if falhas else 0)
