#!/usr/bin/env python3
"""Confere o export quadro a quadro, em cada metade do split:
tela preta (mesmo de 1 quadro), plano curto e piscada (take que aparece por poucos quadros).
Uso: conferir_quadros.py arquivo.mp4 [mais.mp4 ...] [--min 8] [--planos arquivo.planos.json]
Sai com código 1 se achar algo; os quadros suspeitos ficam listados com tempo e quadro."""
import re, subprocess, sys
import numpy as np

W, H = 108, 192
# A legenda do meio fica fora das regiões para não contar como corte.
REGIOES = {"cima": (0, 88), "baixo": (104, 192)}
PLANOS = None   # --planos <arq.planos.json>
MIN_PADRAO = 8  # quadros (~0,27 s a 30 fps); em outro fps vira a mesma duração
FADE_FIM = 1.5  # s: preto contínuo até o fim, deste tamanho ou menos, é o fade-out do export (M1WK4B1, 17/11/2026)
DIF_TAKE = 8    # diferença média (0-255) para contar como outro take
DIF_HIST = 0.2  # na metade do b-roll, o histograma também precisa mudar


def hist(x, y):
    """Distância de histograma (0 a 1): câmera mexendo no mesmo take muda pouco; take diferente muda muito."""
    hx = np.histogram(x, bins=16, range=(0, 255))[0] / x.size
    hy = np.histogram(y, bins=16, range=(0, 255))[0] / y.size
    return np.abs(hx - hy).sum() / 2


def quadros(arq):
    cmd = ["ffmpeg", "-v", "error", "-i", arq, "-map", "0:v:0", "-vf", f"scale={W}:{H}:flags=area,format=gray",
           "-f", "rawvideo", "-"]
    dados = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(dados, np.uint8).reshape(-1, H, W).astype(np.float32)


def cortes(r):
    d = np.abs(r[1:] - r[:-1]).mean(axis=(1, 2))
    saida = []
    for i, v in enumerate(d):
        viz = np.r_[d[max(0, i - 8):i], d[i + 1:i + 9]]
        if v > 10 and v > 3 * (np.median(viz) + 1):
            saida.append(i + 1)
    return saida


def piscadas(r, maximo=4):
    """Trecho de 1 a `maximo` quadros que difere dos dois lados, com os dois lados parecidos entre si."""
    saida = []
    n = len(r)
    for t in range(1, maximo + 1):
        for i in range(1, n - t):
            antes, depois = r[i - 1], r[i + t]
            meio = r[i:i + t].mean(axis=0)
            lados = np.abs(antes - depois).mean()
            if lados < 6 and np.abs(meio - antes).mean() > 3 * lados + 10:
                saida.append((i, t))
    return saida


def resolucao(arq):
    """Regra da Trendscale: 720 no lado menor."""
    txt = subprocess.run(["ffmpeg", "-hide_banner", "-i", arq], capture_output=True, text=True).stderr
    m = re.search(r"Video:.*?(\d{3,5})x(\d{3,5})", txt)
    return int(m[1]), int(m[2])


def fps_de(arq):
    """fps real do vídeo (M1WK4B1, 17/11/2026: export de 24 fps tinha o tempo contado como i/30)."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=avg_frame_rate,r_frame_rate", "-of", "default=nw=1:nk=1", arq],
                           capture_output=True, text=True).stdout.split()
        for x in r:
            a, _, b = x.partition("/")
            v = float(a) / float(b or 1)
            if 1 < v < 241: return v
    except (OSError, ValueError, ZeroDivisionError):
        pass
    return 30.0


def fade_final(escuro, n, fps):
    """Quadros pretos do fade-out do fim: a corrida contínua que vai até o último quadro, se cabe em FADE_FIM s.
    Preto mais longo que isso no fim, ou no meio do vídeo, continua sendo erro."""
    k = n
    while k > 0 and (k - 1) in escuro: k -= 1
    return set(range(k, n)) if k < n and (n - k) / fps <= FADE_FIM else set()


def planos_reamostrados(arq, fps):
    """Intervalos (quadro_ini, quadro_fim) dos planos com velocidade mudada ("mapa": true no <video>.planos.json da TS;
    01/12/2026, M2WK3B2 V9). Dentro deles a reamostragem junta passos de movimento rápido e cria "cortes" que não são
    da montagem: CURTO ali vira aviso."""
    import json, os
    pj = PLANOS or os.path.splitext(arq)[0] + ".planos.json"
    try:
        return [(round(p["start"] * fps), round(p["end"] * fps)) for p in json.load(open(pj, encoding="utf-8")) if p.get("mapa")]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def conferir(arq, minimo):
    q = quadros(arq)
    problemas = 0
    w, h = resolucao(arq)
    fps = fps_de(arq)
    if minimo is None: minimo = max(1, round(MIN_PADRAO * fps / 30))   # mesma duração (~0,27 s) em qualquer fps
    print(f"{arq.rsplit('/', 1)[-1]}: {len(q)} quadros, {w}x{h}, {fps:g} fps")
    if min(w, h) != 720:
        print(f"  RESOLUCAO {w}x{h}: tem que ser 720 no lado menor")
        problemas += 1
    for nome, (a, b) in REGIOES.items():
        r = q[:, a:b]
        escuro = [i for i in range(len(r)) if np.percentile(r[i], 99.5) < 40]   # só preto mesmo: fundo preto com objeto ou cena escura não contam
        fim = fade_final(set(escuro), len(r), fps)
        if fim:
            print(f"  {nome}: fade-out final de {len(fim) / fps:.2f} s ({len(fim)} quadros pretos no fim), não conta como erro")
            escuro = [i for i in escuro if i not in fim]
        cs = cortes(r)
        limites = [0] + cs + [len(r)]
        # Plano curto só conta se o take for outro: diferente do quadro antes e do quadro depois (movimento forte não é take).
        curtos = [(a_, b_ - a_) for a_, b_ in zip(limites, limites[1:]) if b_ - a_ < minimo and 0 < a_ and b_ < len(r)
                  and np.abs(r[a_:b_].mean(axis=0) - r[a_ - 1]).mean() > DIF_TAKE
                  and np.abs(r[a_:b_].mean(axis=0) - r[b_]).mean() > DIF_TAKE
                  and (nome == "cima" or min(hist(r[a_:b_], r[a_ - 1]), hist(r[a_:b_], r[b_])) > DIF_HIST)]
        ream = planos_reamostrados(arq, fps)
        dentro = [(a_, n) for a_, n in curtos if any(x < a_ and a_ + n < y for x, y in ream)]
        curtos = [c for c in curtos if c not in dentro]
        pisc = piscadas(r)
        print(f"  {nome}: {len(cs)} cortes, menor plano {min(limites[i + 1] - limites[i] for i in range(len(limites) - 1))} quadros")
        for i in escuro:
            print(f"    PRETO   {i / fps:7.2f} s (quadro {i})")
        for i, n in curtos:
            print(f"    CURTO   {i / fps:7.2f} s (quadro {i}), {n} quadros")
        for i, n in dentro:
            print(f"    aviso: curto dentro de plano reamostrado {i / fps:7.2f} s (quadro {i}), {n} quadros: não conta")
        for i, n in pisc:
            print(f"    PISCADA {i / fps:7.2f} s (quadro {i}), {n} quadros")
        problemas += len(escuro) + len(curtos) + len(pisc)
    return problemas


if __name__ == "__main__":
    args = sys.argv[1:]
    minimo = None   # padrão: MIN_PADRAO ajustado ao fps de cada vídeo
    if "--min" in args:
        k = args.index("--min")
        minimo = int(args[k + 1])
        del args[k:k + 2]
    if "--planos" in args:      # planos.json do vídeo quando ele é conferido numa cópia (pastas.pj_quadros)
        k = args.index("--planos")
        PLANOS = args[k + 1]
        del args[k:k + 2]
    total = sum(conferir(a, minimo) for a in args)
    print("OK: nada encontrado" if not total else f"{total} ocorrências para olhar")
    sys.exit(1 if total else 0)
