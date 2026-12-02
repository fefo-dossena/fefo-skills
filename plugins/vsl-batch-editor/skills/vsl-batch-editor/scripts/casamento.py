#!/usr/bin/env python3
"""Folha de casamento: b-roll x frase (Fefo, 27/11/2026: "Enxugar e dar olhos"; respostas: o montador marca, antes do
render final, trava no código, 1 quadro do meio por plano).

Por quê: na EV, 21 das 77 notas do cliente foram b-roll fora da frase. O montador conferia métrica, não conteúdo.

Para cada segmento da linha do tempo (`<auto>/segmentos.json`, EV e TS), a folha lista cada plano de b-roll com
o tempo, a frase da VO que ele cobre, o clipe e 1 quadro do meio, tirado do CLIPE DE ORIGEM (não do vídeo montado).
O montador olha cada quadro e marca a linha:
  - [x] 03 · 0:02.8–0:04.8 · frase: "..." · no plano: "..." · clipe: C-003 · quadro: casamento/<sid>/03.jpg · marca: casa
  - [x] 04 · ... · marca: não casa: mostra laptop, a frase fala de astaxantina · opções: 1) S012 do banco 2) cartela com o nome
"não casa" só passa com `ok Fefo: "<frase dele, data>"` na mesma linha. Sem isso, troque o plano (a timeline muda,
o segmento ganha outro id e a folha é refeita).

A folha é do segmento (`<auto>/casamento/<sid>.md`): timeline nova = id novo = folha nova. A frase vem da VO do
próprio segmento (Whisper na GPU, cache em `<sid>.words.json`); sem o arquivo do segmento, vem da chave "frase" do
plano, se houver.

Trava: segmento com `casamento_exigido` (todo segmento de job que começou depois desta trava, ou de job ligado com
`ligar`) só vai ao QA (`revisor.py pedido`) e só entra no final (`linha_do_tempo.faltam`) com a folha completa.

  casamento.py gerar <pasta_auto> [sid ...] [--forcar]   gera as folhas que faltam (sem sid: segmentos dos ADs e exigidos)
  casamento.py conferir <pasta_auto> [sid ...]            0 = completa; 1 = falta marca ou "não casa" sem ok do Fefo
  casamento.py ligar <pasta_auto>                         passa a exigir a folha nos segmentos novos deste job
"""
import argparse, datetime, json, os, re, shutil, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
NUCLEO = os.path.dirname(AQUI)
for _d in (AQUI, NUCLEO):
    if _d not in sys.path: sys.path.insert(0, _d)

LINHA = re.compile(r"^- \[(?P<x>[ xX])\] (?P<n>\d+) · (?P<resto>.*)$")


def mmss(t):
    t = max(0.0, float(t)); return f"{int(t // 60)}:{t % 60:04.1f}"


def _ff():
    f = shutil.which("ffmpeg")
    if f: return f
    try:
        import linha_do_tempo as L
        return L.ff()
    except Exception:
        return "ffmpeg"


def _estado(auto):
    try: return json.load(open(os.path.join(auto, "segmentos.json"), encoding="utf-8"))
    except (OSError, ValueError): return {"segmentos": {}, "ads": {}}


def pasta(auto): return os.path.join(auto, "casamento")
def folha_arq(auto, sid): return os.path.join(pasta(auto), f"{sid}.md")


def brolls(seg):
    return [p for p in (seg.get("planos") or []) if isinstance(p, dict) and p.get("tipo") == "broll"]


def exigido(seg):
    return bool(seg.get("casamento_exigido"))


# ---------------------------------------------------------------- frase da VO
def _idioma(auto):
    job = os.path.dirname(os.path.abspath(auto))
    for arq in ("job.json", "batch.json", os.path.join(os.path.basename(auto), "plano.json")):
        try:
            d = json.load(open(os.path.join(job, arq), encoding="utf-8-sig"))
            i = d.get("idioma") or (d.get("checklist") or {}).get("idioma")
            if i: return str(i)[:2].lower()
        except (OSError, ValueError, AttributeError):
            pass
    return "en"


def palavras_do_segmento(auto, sid, seg):
    """[(texto, ini, fim)] da VO do segmento, no tempo do segmento. Cache ao lado da folha."""
    cache = os.path.join(pasta(auto), f"{sid}.words.json")
    try: return [tuple(w) for w in json.load(open(cache, encoding="utf-8"))]
    except (OSError, ValueError): pass
    arq = seg.get("arquivo")
    if not arq or not os.path.exists(arq): return None
    import tempfile
    import checklist as C
    wav = os.path.join(tempfile.gettempdir(), f"casamento_{sid}.wav")
    C.audio16k(arq, wav)
    ws = [(t, round(a, 3), round(b, 3)) for t, a, b, *_ in C.transcrever(wav, _idioma(auto))]
    try: os.remove(wav)
    except OSError: pass
    os.makedirs(pasta(auto), exist_ok=True)
    json.dump(ws, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    return ws


def frase_do_plano(ws, ini, fim):
    """(sentença em que o plano começa, palavras que caem dentro do plano)."""
    if not ws: return "", ""
    dentro = [w for w in ws if ini - 0.05 <= (w[1] + w[2]) / 2 <= fim + 0.05]
    if not dentro: return "", "(sem fala no plano)"
    i0 = ws.index(dentro[0]); a = i0
    while a > 0 and not re.search(r"[.!?]$", ws[a - 1][0].strip()): a -= 1
    b = i0
    while b < len(ws) - 1 and not re.search(r"[.!?]$", ws[b][0].strip()): b += 1
    j = lambda xs: re.sub(r"\s+", " ", " ".join(w[0].strip() for w in xs)).strip()
    return j(ws[a:b + 1])[:200], j(dentro)[:160]


# ---------------------------------------------------------------- quadro
def quadro(fonte, t, destino):
    if not fonte or not os.path.exists(fonte): return False
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    r = subprocess.run([_ff(), "-nostdin", "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", fonte, "-frames:v", "1",
                        "-vf", "scale=360:-2", "-q:v", "4", destino], capture_output=True)
    return r.returncode == 0 and os.path.exists(destino)


# ---------------------------------------------------------------- folha
def gerar_folha(auto, sid, seg, forcar=False):
    arq = folha_arq(auto, sid)
    if os.path.exists(arq) and not forcar: return arq, False
    pl = brolls(seg)
    ws = palavras_do_segmento(auto, sid, seg) if pl else []
    linhas = [f"# Casamento · {sid} · {seg.get('papel', '?')} · {', '.join(seg.get('ads') or []) or 'sem AD'}",
              f"Gerada em {datetime.datetime.now():%d/%m/%Y %H:%M} · {len(pl)} plano(s) de b-roll · regra: "
              "`_FLUXO/scripts/checagens/casamento.py` (cabeçalho).",
              "Marque cada linha: `- [x]` e `marca: casa`, ou `marca: não casa: <porquê> · opções: 1) ... 2) ...`.",
              "\"não casa\" só passa com `ok Fefo: \"<frase dele, data>\"` na linha. Sem o ok, troque o plano.", ""]
    if ws is None: linhas.insert(4, "Sem o arquivo do segmento: a frase vem do plano, quando ele tem. Rode de novo depois da prévia do segmento.")
    for i, p in enumerate(pl, 1):
        ini, fim = float(p.get("ini", 0)), float(p.get("fim", 0))
        s0 = float(p.get("src_ini", 0) or 0); s1 = float(p.get("src_fim", s0 + (fim - ini)) or s0 + (fim - ini))
        rel = f"casamento/{sid}/{i:02d}.jpg"
        ok = quadro(p.get("fonte"), (s0 + s1) / 2, os.path.join(auto, rel.replace("/", os.sep)))
        fr, dentro = frase_do_plano(ws, ini, fim) if ws else (str(p.get("frase") or p.get("texto") or ""), "")
        nome = p.get("nome") or os.path.basename(str(p.get("fonte", "?")))
        linhas.append(f"- [ ] {i:02d} · {mmss(ini)}–{mmss(fim)} · frase: \"{fr}\" · no plano: \"{dentro}\" · clipe: {nome} · "
                      f"quadro: {rel if ok else '(fonte sumiu: ' + str(p.get('fonte')) + ')'} · marca: ")
    os.makedirs(pasta(auto), exist_ok=True)
    open(arq, "w", encoding="utf-8").write("\n".join(linhas) + "\n")
    return arq, True


def conferir_folha(auto, sid, seg=None):
    """Problemas da folha do segmento (lista vazia = completa)."""
    if seg is None: seg = _estado(auto)["segmentos"].get(sid, {})
    pl = brolls(seg)
    if not pl: return []
    arq = folha_arq(auto, sid)
    if not os.path.exists(arq):
        return [f"{sid}: sem folha de casamento (rode: casamento.py gerar \"{auto}\" {sid})"]
    probs, n = [], 0
    for l in open(arq, encoding="utf-8").read().splitlines():
        m = LINHA.match(l.strip())
        if not m: continue
        n += 1; num = m["n"]
        marca = l.split("marca:", 1)[1].strip() if "marca:" in l else ""
        if m["x"] == " " or not marca:
            probs.append(f"{sid} plano {num}: sem marca"); continue
        if re.match(r"n[aã]o casa", marca, re.I):
            ok = re.search(r'ok Fefo:\s*"([^"]{8,})"', l)
            if not ok: probs.append(f"{sid} plano {num}: \"não casa\" sem ok do Fefo (troque o plano ou peça o ok)")
        elif not re.match(r"casa\b", marca, re.I):
            probs.append(f"{sid} plano {num}: marca \"{marca[:40]}\" não é \"casa\" nem \"não casa: ...\"")
    if n != len(pl):
        probs.append(f"{sid}: a folha tem {n} linha(s) e o segmento tem {len(pl)} plano(s) de b-roll (gere de novo com --forcar)")
    return probs


def problemas(auto, sid, seg=None):
    """Para as travas: só cobra segmento com casamento_exigido."""
    if seg is None: seg = _estado(auto)["segmentos"].get(sid, {})
    return conferir_folha(auto, sid, seg) if exigido(seg) else []


def _alvos(st, sids):
    if sids: return sids
    usados = [i for ids in st.get("ads", {}).values() for i in ids]
    # 01/12/2026 (M8WK4B5): segmento que já foi de um AD e saiu dele numa remontagem (corpo velho, hook refeito) é
    # substituído: não entra na conta padrão (63 linhas de alarme falso). Fica só o que nunca foi ligado a AD nenhum.
    # Com sid explícito na linha de comando, confere qualquer um. O segmentos.json não é apagado.
    extra = [i for i, s in st.get("segmentos", {}).items() if exigido(s) and i not in usados and not s.get("ads")]
    return list(dict.fromkeys(usados + extra))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gerar"); g.add_argument("auto"); g.add_argument("sids", nargs="*"); g.add_argument("--forcar", action="store_true")
    c = sp.add_parser("conferir"); c.add_argument("auto"); c.add_argument("sids", nargs="*")
    l = sp.add_parser("ligar"); l.add_argument("auto")
    a = ap.parse_args()
    auto = os.path.abspath(a.auto)
    if a.cmd == "ligar":
        import linha_do_tempo as L
        L.Linha(auto).mexe(lambda st: st.__setitem__("casamento_desde", datetime.datetime.now().strftime("%d/%m %H:%M")))
        print(f"casamento ligado em {auto}: os segmentos novos deste job pedem a folha"); return 0
    st = _estado(auto)
    alvos = _alvos(st, a.sids)
    if a.cmd == "gerar":
        for sid in alvos:
            seg = st["segmentos"].get(sid)
            if not seg: print(f"  ! {sid}: não existe no segmentos.json"); continue
            if not brolls(seg): print(f"  {sid}: sem plano de b-roll gravado"); continue
            arq, novo = gerar_folha(auto, sid, seg, a.forcar)
            print(f"  {sid}: {'gerada' if novo else 'já existe (--forcar refaz e apaga as marcas)'} {arq}")
        return 0
    probs = [p for sid in alvos for p in conferir_folha(auto, sid, st["segmentos"].get(sid, {}))]
    for p in probs: print("  ✖ " + p)
    print("folha de casamento completa" if not probs else f"{len(probs)} problema(s) na folha de casamento")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
