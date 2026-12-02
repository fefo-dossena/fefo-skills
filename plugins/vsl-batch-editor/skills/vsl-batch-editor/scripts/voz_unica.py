#!/usr/bin/env python3
"""Voz única no VO (Fefo, 29/11/2026; notas do Dan na M2WK3B2 V7: "the voice changes in this scene").

Tira a impressão digital da voz (ECAPA do SpeechBrain, na GPU) de cada frase falada e compara com a voz do
vídeo inteiro (trechos de 1,6 s). Frase que foge da voz do vídeo = troca de voz (clipe com áudio nativo, TTS ou STS frase por frase,
emenda de takes). Também compara cada frase com a anterior: salto brusco na emenda conta.

Vozes esperadas: job.json/batch.json "vozes" (padrão 1). Com 2 ou mais (debate, diálogo), agrupa as frases em
N vozes e só marca a frase que não casa com nenhuma.

  py voz_unica.py <video.mp4> [--vozes N] [--z 4] [--z2 3] [--json]
Troca = trecho de 1,6 s com desvio robusto <= -4, ou dois seguidos <= -3. Isolado entre -3 e -4: aviso para ouvir.
Sai com 0 (passou), 1 (troca de voz) ou 2 (erro).

Correção quando falha (regra "uma fonte de voz"): VO do vídeo inteiro numa passada (mesmo voice_id, configurações
e seed; previous_text/next_text se dividir), fala nativa dos clipes descartada e lip-sync em cima do VO; STS só no
trecho inteiro, nunca frase por frase; uma masterização só no VO todo.
"""
import argparse, json, os, subprocess, sys, tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import transcricao_cache as tc  # noqa: E402

SR = 16000
MIN_DUR = 1.2      # frase mais curta que isso não tem voz suficiente: junta com a vizinha
MAX_DUR = 6.0
PAUSA = 0.35


def _ts(s):
    m, s = divmod(s, 60)
    return f"{int(m)}:{s:05.2f}"


def _vozes_do_job(video):
    d = os.path.dirname(os.path.abspath(video))
    for _ in range(3):
        for nome in ("job.json", "batch.json"):
            p = os.path.join(d, nome)
            if os.path.isfile(p):
                try:
                    v = json.load(open(p, encoding="utf-8")).get("vozes")
                    if v: return int(v)
                except (ValueError, OSError, TypeError):
                    pass
        d = os.path.dirname(d)
    return 1


def _ffmpeg():
    import shutil, glob
    f = shutil.which("ffmpeg")
    if f: return f
    g = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe"))
    return g[0] if g else "ffmpeg"


def _audio(video, pasta):
    wav = os.path.join(pasta, "voz.wav")
    subprocess.run([_ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", str(SR),
                    "-af", "highpass=f=80,lowpass=f=7600", wav], check=True)
    import soundfile as sf
    a, _ = sf.read(wav, dtype="float32")
    return a


def _transcreve(video):
    """Só a transcrição (roda em processo próprio, sem torch: whisper e torch juntos caem com cudnnGetLibConfig)."""
    idi = tc.idioma(video) if hasattr(tc, "idioma") else "en"
    import tempfile, checklist   # receita única do checklist (auditoria 02/12/2026: o cache do voz_unica valia para o item 3)
    with tempfile.TemporaryDirectory() as d:
        return checklist.palavras_video(video, idi, d)


def _palavras(video):
    idi = tc.idioma(video) if hasattr(tc, "idioma") else "en"
    w = tc.ler(video, idi)
    if w: return w
    subprocess.run([sys.executable, os.path.abspath(__file__), "--so-transcrever", video], check=True)
    w = tc.ler(video, idi)
    if not w: raise RuntimeError("transcrição não gravou o cache")
    return w


def _janelas(pal, W=1.6):
    """Trechos de fala de até W s (palavras contíguas). Janela curta acha a troca no meio da frase
    (calibrado na M2WK3B2 H1 V7: frase inteira só achava 1 das 3 notas do Dan; 1,6 s acha as 3)."""
    jan, cur = [], []
    def fecha():
        if cur and cur[-1][2] - cur[0][1] >= 0.8:
            jan.append({"ini": cur[0][1], "fim": cur[-1][2], "texto": " ".join(x[0] for x in cur)})
    for w in pal:
        if cur and (w[1] - cur[-1][2] > 0.4 or w[2] - cur[0][1] > W):
            fecha(); cur = []
        cur.append(w)
    fecha()
    return jan


def _modelo():
    import torch
    from speechbrain.inference.speaker import EncoderClassifier
    dev = "cuda:0" if torch.cuda.is_available() else "cpu"
    salva = os.path.join(tempfile.gettempdir(), "fluxo_ecapa")
    from speechbrain.utils.fetching import LocalStrategy   # Windows sem privilégio de symlink (WinError 1314): copia
    return EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb", savedir=salva,
                                          run_opts={"device": dev}, local_strategy=LocalStrategy.COPY), dev


def _embs(audio, frases):
    import numpy as np, torch
    m, dev = _modelo()
    E = []
    with torch.no_grad():
        for f in frases:
            s = audio[int(f["ini"] * SR):int(f["fim"] * SR)]
            e = m.encode_batch(torch.tensor(s).unsqueeze(0).to(dev)).squeeze().cpu().numpy()
            E.append(e / (np.linalg.norm(e) + 1e-9))
    return np.array(E)


def _centros(E, k):
    import numpy as np
    if k <= 1:
        c = E.mean(0); c /= np.linalg.norm(c)
        for _ in range(2):   # tira os 20% mais longe e recalcula: a voz da maioria vira a referência
            s = E @ c; keep = s >= np.quantile(s, 0.2) if len(E) > 4 else np.ones(len(E), bool)
            c = E[keep].mean(0); c /= np.linalg.norm(c)
        return c[None]
    rng = np.random.default_rng(0); C = E[rng.choice(len(E), k, replace=False)]
    for _ in range(25):
        lab = (E @ C.T).argmax(1)
        C = np.array([E[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
        C /= np.linalg.norm(C, axis=1, keepdims=True)
    return C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--vozes", type=int)
    ap.add_argument("--z", type=float, default=4.0, help="desvio robusto que marca troca numa janela só")
    ap.add_argument("--z2", type=float, default=3.0, help="desvio que marca troca em 2 janelas seguidas")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    import numpy as np
    try:
        k = a.vozes or _vozes_do_job(a.video)
        jan = _janelas(_palavras(a.video))
        if len(jan) < 8:
            print("pulada: fala curta demais para comparar a voz (menos de 8 trechos)"); return 0
        with tempfile.TemporaryDirectory(prefix="voz_unica_") as t:
            audio = _audio(a.video, t)
        E = _embs(audio, jan)
        C = _centros(E, min(k, len(jan) // 4 or 1))
        S = E @ C.T; lab = S.argmax(1); sim = S.max(1)
        z = np.zeros(len(jan))
        for j in set(lab.tolist()):   # desvio robusto (mediana e MAD) dentro de cada voz
            m = lab == j; med = np.median(sim[m]); mad = np.median(np.abs(sim[m] - med)) * 1.4826 or 1e-3
            z[m] = (sim[m] - med) / mad
        for i, f in enumerate(jan):
            f["sim"] = round(float(sim[i]), 3); f["z"] = round(float(z[i]), 1); f["voz"] = int(lab[i]) + 1
        ruim = [z[i] <= -a.z or (z[i] <= -a.z2 and ((i and z[i - 1] <= -a.z2) or (i + 1 < len(z) and z[i + 1] <= -a.z2)))
                for i in range(len(jan))]
        aviso = [not ruim[i] and z[i] <= -a.z2 for i in range(len(jan))]
        trechos = []
        for i, f in enumerate(jan):
            if not ruim[i]: continue
            if trechos and i - trechos[-1]["ultimo"] == 1:
                t_ = trechos[-1]; t_["fim"] = f["fim"]; t_["texto"] += " " + f["texto"]; t_["z"] = min(t_["z"], f["z"]); t_["ultimo"] = i
            else:
                trechos.append({"ini": f["ini"], "fim": f["fim"], "texto": f["texto"], "z": f["z"], "ultimo": i})
        avisos = [jan[i] for i in range(len(jan)) if aviso[i]]
    except Exception as e:
        print(f"erro: {type(e).__name__}: {e}"); return 2
    if a.json:
        print(json.dumps({"vozes": k, "janelas": jan, "trocas": trechos, "avisos": avisos}, ensure_ascii=False, indent=1))
    else:
        for t_ in trechos:
            print(f"  ✖ {_ts(t_['ini'])}–{_ts(t_['fim'])}  voz diferente (z {t_['z']})  \"{t_['texto'][:60]}\"")
        for f in avisos:
            print(f"  ? {_ts(f['ini'])}  voz um pouco fora (z {f['z']}), ouvir  \"{f['texto'][:50]}\"")
        av = f"; {len(avisos)} aviso(s) para ouvir" if avisos else ""
        if trechos:
            print(f"{len(trechos)} troca(s) de voz (vozes esperadas {k}): " + ", ".join(_ts(t_["ini"]) for t_ in trechos[:8]) + av)
        else:
            print(f"voz única em {len(jan)} trechos (vozes esperadas {k}){av}")
    return 1 if trechos else 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--so-transcrever":
        _transcreve(sys.argv[2]); sys.exit(0)
    sys.exit(main())
