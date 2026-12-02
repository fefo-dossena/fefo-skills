#!/usr/bin/env python3
"""Linha do tempo por segmentos (EV e TS): monta cada pedaço uma vez e junta no fim, como no Premiere (Fefo, 17/11/2026).

Pedido do Fefo: "trabalha uma vez no hold e nos hooks e no fim junta tudo; não remonta a cada ajuste; monta o final
só quando eu aprovo hold e hooks individualmente". Música: "um momento pro hook e um pra hold" (cada segmento leva o
próprio trecho da trilha; nada atravessa a emenda além do banner e do loudness).

Peças
  segmento   pedaço da linha do tempo (EV: hook<n> e hold_<marca>; TS: hook<n> e corpo), renderizado SOZINHO num
             intermediário de alta qualidade (MKV: H.264 crf 14 em 1080x1920 + PCM 48 kHz estéreo), com vídeo, voz,
             SFX, trilha (o momento dele), legenda e textos já aplicados. Sem loudnorm.
  hash       das entradas (dict `chave` + tamanho e data de cada arquivo de `fontes` + MOTOR). O mesmo hash = o mesmo
             arquivo (`cache/<papel>/<hash>.mkv`: uma pasta por hook e uma pela hold/corpo): nada é refeito. Hook igual nas duas marcas = um arquivo só.
  aprovado   o segmento que o Fefo aprovou na sala fica TRAVADO: o AD continua usando aquele arquivo mesmo que as entradas
             mudem; só volta a ser refeito com `reabrir` (pedido do Fefo).
  final      só roda com todos os segmentos do AD aprovados. Junta os pedaços e aplica só o que atravessa a emenda: banner
             (quem chama passa o filtro), loudnorm em 2 passadas, export 720p e o lado do checklist. Um encode só.
  sala       prévia de aprovação por segmento: hold sozinha; hook + 2 s da hold depois dele (NVENC, 720p, só para ver).

Estado: <pasta_auto>/segmentos.json (fora do plano.json de propósito: gravar no plano mudaria a data dele e o `fazer` da EV
acharia a batch inteira desatualizada). Formato:
  {"segmentos": {"<id>": {"papel", "hash", "arquivo", "dur", "feito_em", "aprovado": bool, "aprovado_em", "ads": [...]}},
   "ads": {"<AD>": ["<id do hook>", "<id da hold/corpo>"]}}

Linha de comando (a sessão da task roda; o Fefo aprova na sala):
  py linha_do_tempo.py <pasta_auto> status
  py linha_do_tempo.py <pasta_auto> aprovar <id|papel> [...]     papel = hook1, hold_neurobella, corpo... (a pasta do segmento)
  py linha_do_tempo.py <pasta_auto> reabrir <id|papel> [...]     destrava (só com pedido do Fefo)
  py linha_do_tempo.py <pasta_auto> limpar                       apaga do cache os .mkv que nenhum AD usa
  py linha_do_tempo.py <pasta_auto> liberar-qa <id|papel> [...] "<palavras do Fefo e data>"
                 QA ainda vermelho depois da correção única e o Fefo mandou montar assim (ou ajuste mecânico sem QA)

Trava do QA (Fefo, 22/11/2026: "QA antes da montagem final, em cima dos trechos isolados; só monta quando o QA liberar"):
segmento novo nasce com `qa_exigido`; `faltam()` só libera o final com o OK do Fefo E o QA liberado. O selo chega sozinho
quando o `revisor.py selo` sela a sala do segmento (<papel>/<id>.mp4). Segmento de antes da trava não pede QA.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

MOTOR = "ldt-1"                    # muda quando o jeito de renderizar o segmento muda (invalida o cache, não o aprovado)
TIMEOUT = int(os.environ.get("TS_TIMEOUT_FF", "900"))
FPS = int(os.environ.get("FLUXO_FPS", "30"))   # padrão do processo (fluxo.py grava da ficha); segmento() recebe o dele
SR = 48000
# Intermediário: H.264 crf 14 veryfast (perda invisível; o final recodifica uma vez só). LDT_INTER=nvenc usa a placa.
INTER_X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p"]
INTER_NVENC = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "15", "-b:v", "0", "-pix_fmt", "yuv420p"]


EXT_OVERLAY = (".mov", ".png", ".webm", ".apng", ".gif", ".webp", ".mxf")
_TRAVA_OV = threading.Lock()


def local(arq):
    """Overlay (.mov/.png...) fora do TEMP vira cópia local antes do ffmpeg (18/11/2026: o banner ProRes 4444 lido do
    Drive com loop travou o ffmpeg 43 min na prova da 4614). Cache por hash de caminho+tamanho+data em
    %TEMP%/linha_do_tempo/_overlays; arquivo mudou = cópia nova. Outros arquivos voltam como vieram."""
    if not isinstance(arq, str) or not arq.lower().endswith(EXT_OVERLAY): return arq
    a = os.path.abspath(arq); tmp = os.path.abspath(tempfile.gettempdir())
    if os.path.normcase(a).startswith(os.path.normcase(tmp)) or not os.path.isfile(a): return arq
    st = os.stat(a)
    h = hashlib.sha1(f"{os.path.normcase(a)}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:16]
    dst = os.path.join(tmp, "linha_do_tempo", "_overlays", h + os.path.splitext(a)[1].lower())
    with _TRAVA_OV:
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            parte = f"{dst}.{os.getpid()}.part"
            shutil.copyfile(a, parte); os.replace(parte, dst)
    return dst


def locais(cmd):
    """Troca por cópia local todo overlay de entrada (-i X) e de movie='X' num comando do ffmpeg."""
    out, ant = [], None
    for c in cmd:
        if ant == "-i": c = local(c)
        elif isinstance(c, str) and "movie=" in c:
            c = re.sub(r"movie='([^']+)'", lambda m: "movie='" + local(m[1].replace(r"\:", ":")).replace(chr(92), "/").replace(":", r"\:") + "'", c)
        out.append(c); ant = c
    return out


def ff():
    return shutil.which("ffmpeg") or "ffmpeg"


def codec_intermediario():
    return INTER_NVENC if os.environ.get("LDT_INTER") == "nvenc" else INTER_X264


def audio_intermediario():
    return ["-c:a", "pcm_s16le", "-ar", str(SR), "-ac", "2"]


def agora():
    return datetime.datetime.now().strftime("%d/%m %H:%M")


def _assina(f):
    try:
        st = os.stat(f)
        return f"{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        return "-"


_ASS_MEM = {}
_ASS_ARQ = os.path.join(tempfile.gettempdir(), "linha_do_tempo", "_assinaturas.json")


def _assina_conteudo(f):
    """Assinatura pelo CONTEÚDO (Fefo, 27/11/2026: na M1WK3B8 V7 o analise.json foi regravado igual às 11:03, a data mudou,
    o hash do segmento mudou e o OK e o QA se perderam). Tamanho + sha1; arquivo acima de 64 MB: 8 MB do começo + 8 MB do
    fim (mídia). Guarda por (caminho, tamanho, data) no TEMP para não reler o Drive a cada rodada."""
    try:
        st = os.stat(f)
    except OSError:
        return "-"
    k = f"{os.path.normcase(os.path.abspath(f))}|{st.st_size}|{st.st_mtime_ns}"
    if k in _ASS_MEM: return _ASS_MEM[k]
    if not _ASS_MEM:
        try: _ASS_MEM.update(json.load(open(_ASS_ARQ, encoding="utf-8")))
        except (OSError, ValueError): pass
        if k in _ASS_MEM: return _ASS_MEM[k]
    h = hashlib.sha1()
    try:
        with open(f, "rb") as fh:
            if st.st_size <= 64 << 20:
                for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
            else:
                h.update(fh.read(8 << 20)); fh.seek(-(8 << 20), os.SEEK_END); h.update(fh.read())
    except OSError:
        return _assina(f)
    v = f"{st.st_size}:c{h.hexdigest()[:16]}"
    _ASS_MEM[k] = v
    try:
        os.makedirs(os.path.dirname(_ASS_ARQ), exist_ok=True)
        tmp = f"{_ASS_ARQ}.{os.getpid()}.tmp"
        json.dump(dict(list(_ASS_MEM.items())[-5000:]), open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, _ASS_ARQ)
    except OSError:
        pass
    return v


_CODIGO = (".py", ".pyc", ".md", ".json.bak")


def hash_de(chave, fontes=(), formato=None, fps=30, conteudo=True):
    """Hash do segmento: SÓ entradas e parâmetros que mudam imagem e som (Central, 17/11/2026: na M1WK3B8 o corpo montou
    2x porque o código do montador entrou no cache). Script (.py) passado em `fontes` é ignorado com aviso; o código não
    entra. Mudou o jeito de renderizar e a saída muda: troque à mão `formato` (ex. "corpo-v2") ou o MOTOR daqui."""
    codigo = [f for f in fontes if f and str(f).lower().endswith(_CODIGO)]
    if codigo:
        print(f"   aviso: código fora do hash do segmento ({', '.join(os.path.basename(str(f)) for f in codigo)})")
    if isinstance(chave, dict) and any(k in chave for k in ("codigo", "script", "fonte_py")):
        print("   aviso: a chave do segmento tem código do montador; mudança no script que não muda a saída refaz o segmento")
    fontes = [f for f in fontes if f and f not in codigo]
    assina = _assina_conteudo if conteudo else _assina      # conteudo=False: o jeito de antes (tamanho:data), só para achar segmento antigo
    blob = [MOTOR, formato, chave, sorted({os.path.normpath(f): assina(f) for f in fontes}.items())]
    if int(fps) != 30: blob.append({"fps": int(fps)})   # 60 fps da EV (18/11/2026); 30 fica fora para não refazer o cache antigo
    blob = json.dumps(blob, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha1(blob.encode()).hexdigest()[:10]


def dur(arq):
    err = subprocess.run([ff(), "-nostdin", "-hide_banner", "-i", arq], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


class _TravaArquivo:
    """Trava entre processos no segmentos.json (Central, 17/11/2026: corpo e hook em faixas diferentes da fila
    sobrescreviam o estado um do outro). Arquivo <estado>.lock criado com O_EXCL; trava velha (> 10 min) é desfeita."""

    def __init__(self, alvo, espera=600, velha=600):
        self.arq, self.espera, self.velha = alvo + ".lock", espera, velha

    def __enter__(self):
        import time
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.arq, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {agora()}".encode()); os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.arq) > self.velha:
                        os.remove(self.arq); continue
                except OSError:
                    continue
                if time.time() - t0 > self.espera:
                    raise SystemExit(f"segmentos.json travado há mais de {self.espera} s por outro processo ({self.arq})")
                time.sleep(0.2)

    def __exit__(self, *a):
        try:
            os.remove(self.arq)
        except OSError:
            pass


class Linha:
    """Estado da linha do tempo de uma batch (EV) ou job (TS)."""

    def __init__(self, pasta_auto, cache=None):
        self.auto = pasta_auto
        self.arq = os.path.join(pasta_auto, "segmentos.json")
        # cache dos intermediários fora do Drive (MKV de alta qualidade é grande e o Drive trava leitura no meio do render)
        nome = re.sub(r"[^\w#.-]+", "_", os.path.basename(os.path.dirname(os.path.abspath(pasta_auto))))[:60]
        self.cache = cache or os.path.join(tempfile.gettempdir(), "linha_do_tempo", nome)
        os.makedirs(self.cache, exist_ok=True)
        self.trava = threading.Lock()      # segmentos renderizados ao mesmo tempo (hook e hold) mexem no mesmo estado
        self._job_novo = not os.path.exists(self.arq)   # job que nasce agora já pede a folha de casamento (27/11/2026)
        try:
            self.st = json.load(open(self.arq, encoding="utf-8"))
        except (OSError, ValueError):
            self.st = {}
        self.st.setdefault("segmentos", {})
        self.st.setdefault("ads", {})

    def _ler(self):
        try:
            st = json.load(open(self.arq, encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        st.setdefault("segmentos", {}); st.setdefault("ads", {})
        return st

    def _gravar(self):
        tmp = f"{self.arq}.{os.getpid()}.tmp"           # escrita atômica: tmp + replace
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.st, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.arq)

    def mexe(self, fn):
        """Lê o estado do disco, aplica fn(st) e grava, tudo sob a trava entre processos (e entre threads)."""
        with self.trava, _TravaArquivo(self.arq):
            self.st = self._ler()
            r = fn(self.st)
            self._gravar()
            return r

    def salvar(self):
        self.mexe(lambda st: None)

    # ------------------------------------------------------------ segmentos
    def fresco(self):
        """Relê o estado do disco (outro processo pode ter mexido)."""
        with self.trava, _TravaArquivo(self.arq):
            self.st = self._ler()
        return self.st

    def segmento(self, papel, chave, fontes, render, ad=None, forcar=False, formato=None, fps=30, planos=None, aceitas=()):
        """Devolve o caminho do intermediário do segmento `papel` para o AD `ad`.
        render(dst) grava o MKV em dst (só chamado se o hash é novo). Segmento já aprovado para este AD com outro hash:
        continua o aprovado (travado) e avisa. Exceção: aprovado em outro fps com as MESMAS entradas (só o fps do cliente
        mudou, EV 30 -> 60 em 18/11/2026): refaz no fps novo e o OK passa para o novo (a imagem e o som são os mesmos)."""
        h = hash_de(chave, fontes, formato, fps)
        sid = f"{papel}_{h}"
        self.fresco()
        if sid not in self.st["segmentos"]:     # segmento de antes de 27/11 (hash por data): continua o mesmo, com OK e QA
            h0 = hash_de(chave, fontes, formato, fps, conteudo=False)
            if f"{papel}_{h0}" in self.st["segmentos"]: h, sid = h0, f"{papel}_{h0}"
        trav = self._travado(papel, sid, ad, chave, fontes, formato, fps)
        if trav == "herda":
            herda = True
        elif trav:
            return trav
        else:
            herda = False
        if planos is not None:     # trava da linha do tempo (Fefo, 18/11/2026): lasca = não renderiza (sai com código 3)
            _trava().trava(planos, fps, f"segmento {papel}" + (f" ({ad})" if ad else ""), _fim_planos(planos), aceitas, papel=papel, ad=ad)
        # uma pasta por segmento (Fefo, 17/11/2026: "uma pasta pra cada hook e uma pra hold"): <cache>/<papel>/<hash>.mkv
        os.makedirs(os.path.join(self.cache, papel), exist_ok=True)
        dst = os.path.join(self.cache, papel, h + ".mkv")
        novo = False
        if forcar or not (os.path.exists(dst) and os.path.getsize(dst) > 0):
            tmp = dst + ".part.mkv"
            t0 = datetime.datetime.now()
            render(tmp)
            os.replace(tmp, dst)
            print(f"   {papel}: renderizado {sid} em {(datetime.datetime.now() - t0).total_seconds():.0f} s")
            novo = True
        else:
            print(f"   {papel}: do cache ({sid})")
        r = self.mexe(lambda st: self._registra(papel, h, sid, dst, ad, novo, fps))
        if planos is not None:
            pl = [{k: v for k, v in _trava()._norm(x).items() if k in ("ini", "fim", "fonte", "tipo", "src_ini", "src_fim", "dur_min", "nome", "_id",
                                                                             "mapa", "editada", "multiplano", "kenburns", "zoom")}
                  for x in planos]
            self.mexe(lambda st: st["segmentos"][sid].update(planos=pl))
        if herda:
            self.mexe(lambda st: st["segmentos"][sid].update(aprovado=True, aprovado_em=agora(), obs=f"OK herdado: só o fps mudou ({fps})"))
            print(f"   {papel}: OK do aprovado mantido em {sid} (mesmas entradas, só o fps mudou para {fps})")
        return r

    def planos_de(self, ids):
        """Planos gravados de cada segmento (na ordem), para a trava do final. None se algum não tem."""
        self.fresco(); out = [self.st["segmentos"].get(i, {}).get("planos") for i in ids]
        return None if any(x is None for x in out) else out

    def _travado(self, papel, sid, ad, chave=None, fontes=(), formato=None, fps=30):
        seg = self.st["segmentos"]
        # trava: este AD já tem um segmento aprovado com o mesmo papel
        if ad and ad in self.st["ads"]:
            for antigo in self.st["ads"][ad]:
                s = seg.get(antigo)
                if s and s["papel"] == papel and s.get("aprovado") and antigo != sid:
                    fa = int(s.get("fps") or 30)
                    if fa != int(fps):
                        if chave is not None and antigo in (f"{papel}_{hash_de(chave, fontes, formato, fa)}",
                                                            f"{papel}_{hash_de(chave, fontes, formato, fa, conteudo=False)}"):
                            print(f"   {papel}: aprovado {antigo} em {fa} fps, mesmas entradas: refazendo em {fps} fps com o OK")
                            return "herda"
                        raise SystemExit(f"   {papel}: aprovado {antigo} em {fa} fps e as entradas mudaram depois do OK; o final não "
                                         f"mistura {fa} e {fps} fps. Rode `reabrir {antigo}` (o Fefo aprova de novo) ou fixe "
                                         f"\"fps\": {fa} no plano.json da batch.")
                    if os.path.exists(s["arquivo"]):
                        print(f"   {papel}: aprovado e travado ({antigo}); entradas mudaram depois do OK. "
                              f"Para refazer, o Fefo pede e roda-se `reabrir {antigo}`.")
                        return antigo, s["arquivo"]
                    print(f"   ! {papel}: o aprovado {antigo} sumiu do cache; refazendo com as entradas atuais")
        return None

    def _registra(self, papel, h, sid, dst, ad, novo, fps=30):
        seg = self.st["segmentos"]
        # casamento_exigido (Fefo, 27/11/2026): job novo, ou ligado com `casamento.py ligar`, pede a folha b-roll x frase
        if self._job_novo and "casamento_desde" not in self.st: self.st["casamento_desde"] = agora()
        if sid not in seg and "casamento_desde" in self.st:
            seg[sid] = {"papel": papel, "hash": h, "arquivo": dst, "aprovado": False, "ads": [], "qa_exigido": True, "casamento_exigido": True}
        # qa_exigido: segmento nascido depois da trava do QA (22/11/2026) só junta com o selo do QA; os antigos não pedem
        s = seg.setdefault(sid, {"papel": papel, "hash": h, "arquivo": dst, "aprovado": False, "ads": [], "qa_exigido": True})
        s["arquivo"] = dst; s["fps"] = int(fps)
        if novo or "dur" not in s:
            s["dur"] = round(dur(dst), 3)
            s["feito_em"] = agora()
            if novo and s.get("aprovado"):      # refeito por forçar: perde o OK
                s["aprovado"] = False
        if ad and ad not in s["ads"]:
            s["ads"].append(ad)
        return sid, dst

    def liga_ad(self, ad, ids):
        self.mexe(lambda st: st["ads"].__setitem__(ad, list(ids)))

    def ids_de(self, alvo):
        seg = self.st["segmentos"]
        if alvo in seg:
            return [alvo]
        usados = {i for ids in self.st["ads"].values() for i in ids}
        return [i for i, s in seg.items() if s["papel"] == alvo and i in usados]

    def aprovar(self, alvo, sim=True):
        def fn(st):
            ids = self.ids_de(alvo)
            for i in ids:
                s = st["segmentos"][i]
                s["aprovado"] = sim
                s["aprovado_em" if sim else "reaberto_em"] = agora()
            return ids
        ids = self.mexe(fn)
        if not ids:
            raise SystemExit(f"segmento {alvo!r} não existe na linha do tempo ({self.arq})")
        return ids

    def faltam(self, ad):
        """O que falta para o final do AD: segmento sem o OK do Fefo ou sem o QA liberado (trava do QA, Fefo, 22/11/2026:
        "só monta quando o QA liberar"). Lista vazia = pode juntar. Cada item é o id, com "(falta QA)" quando é o QA."""
        self.fresco(); out = []
        for i in self.st["ads"].get(ad, []):
            s = self.st["segmentos"].get(i, {})
            cas = _casamento(self.auto, i, s)
            if cas: out.append(f"{i} (falta folha de casamento: {cas[0]}" + (f" e mais {len(cas) - 1}" if len(cas) > 1 else "") + ")")
            elif not qa_ok(s): out.append(f"{i} (falta QA: revisor.py pedido com {s.get('papel', '?')}/{i}.mp4)")
            elif not s.get("aprovado"): out.append(i)
        return out

    def marca_qa(self, sid, veredito, parecer, rodada=None, digital=None):
        """Selo do QA no segmento (chamado pelo `revisor.py selo` quando o vídeo revisado é a sala de um segmento)."""
        def fn(st):
            s = st["segmentos"].get(sid)
            if not s: return False
            s["qa"] = {"veredito": veredito, "em": agora(), "parecer": parecer, "rodada": rodada, "digital": digital}
            return True
        return self.mexe(fn)

    def liberar_qa(self, alvo, palavras):
        """O Fefo manda juntar com o QA ainda vermelho (depois da correção única) ou dispensa o QA (ajuste mecânico).
        `palavras` = as palavras dele e a data, gravadas no segmento."""
        if not palavras or len(palavras.strip()) < 8:
            raise SystemExit('liberar-qa pede as palavras do Fefo e a data, ex.: "Fefo 22/11: monta assim"')
        def fn(st):
            ids = self.ids_de(alvo)
            for i in ids:
                q = st["segmentos"][i].setdefault("qa", {})
                q.update(liberado=palavras.strip(), liberado_em=agora())
            return ids
        ids = self.mexe(fn)
        if not ids:
            raise SystemExit(f"segmento {alvo!r} não existe na linha do tempo ({self.arq})")
        return ids

    def limpar(self):
        return self.mexe(lambda st: self._limpar())

    def _limpar(self):
        usados = {self.st["segmentos"][i]["arquivo"] for ids in self.st["ads"].values() for i in ids if i in self.st["segmentos"]}
        usados |= {s["arquivo"] for s in self.st["segmentos"].values() if s.get("aprovado")}
        n = 0
        for raiz, _, arqs in os.walk(self.cache):
            for f in arqs:
                p = os.path.join(raiz, f)
                if f.endswith(".mkv") and p not in usados:
                    os.remove(p)
                    n += 1
        self.st["segmentos"] = {i: s for i, s in self.st["segmentos"].items() if s["arquivo"] in usados}
        return n

    def resumo(self):
        linhas = []
        for ad, ids in sorted(self.st["ads"].items()):
            partes = []
            for i in ids:
                s = self.st["segmentos"].get(i, {})
                partes.append(f"{i} ({s.get('dur', 0):.2f} s, {'APROVADO' if s.get('aprovado') else 'falta OK'}, {qa_txt(s)})")
            linhas.append(f"{ad}: " + " + ".join(partes))
        return "\n".join(linhas) or "(linha do tempo vazia)"


def _casamento(auto, sid, s):
    """Problemas da folha de casamento do segmento (checagens/casamento.py); vazio se não é exigida ou está completa."""
    if not s.get("casamento_exigido"): return []
    try:
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checagens")
        if d not in sys.path: sys.path.insert(0, d)
        import casamento
        return casamento.problemas(auto, sid, s)
    except Exception as e:
        return [f"casamento.py falhou ({e})"]


QA_VERDE = ("APROVADO", "APROVADO COM AJUSTES")


def qa_ok(s):
    """Segmento liberado pelo QA: selo verde (ou só NÃO VI), ou o Fefo liberou com as palavras dele. Segmento de antes
    da trava (sem `qa_exigido`) passa."""
    q = s.get("qa") or {}
    return not s.get("qa_exigido") or q.get("veredito") in QA_VERDE or bool(q.get("liberado"))


def qa_txt(s):
    q = s.get("qa") or {}
    if q.get("liberado"): return f"QA liberado pelo Fefo ({q['liberado']})"
    if q.get("veredito"): return f"QA {q['veredito']}"
    return "QA não pedido (antigo)" if not s.get("qa_exigido") else "falta QA"


def segmento_do_video(caminho):
    """Acha (pasta_auto, sid) do vídeo da sala de um segmento: <...>/<papel>/<papel>_<hash>.mp4, com o segmentos.json
    num dos pais (EV: <batch>/08_auto; TS: <job>/06_auto). None se o vídeo não é sala de segmento."""
    base = os.path.splitext(os.path.basename(caminho))[0]
    m = re.fullmatch(r"(.+)_([0-9a-f]{10})", base)
    if not m or os.path.basename(os.path.dirname(caminho)) != m[1]: return None
    d = os.path.dirname(os.path.abspath(caminho))
    for _ in range(5):
        d = os.path.dirname(d)
        for cand in (d, os.path.join(d, "08_auto"), os.path.join(d, "06_auto")):
            arq = os.path.join(cand, "segmentos.json")
            try:
                if base in json.load(open(arq, encoding="utf-8")).get("segmentos", {}): return cand, base
            except (OSError, ValueError):
                pass
    return None


# ---------------------------------------------------------------- sala e final
def sala(hook, depois, saida, seg_depois=2.0, lufs=-14):
    """Prévia de aprovação: `hook` + os primeiros `seg_depois` s de `depois` (None = o segmento sozinho). 720p NVENC
    (libx264 rápido fora do Windows), loudnorm de uma passada só para ouvir. Marcador .PREVIA.txt ao lado."""
    os.makedirs(os.path.dirname(saida), exist_ok=True)
    ins = ["-i", hook] + (["-t", f"{seg_depois:.3f}", "-i", depois] if depois else [])
    n = 2 if depois else 1
    fc = "".join(f"[{i}:v][{i}:a]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v0][a0];" \
         f"[v0]scale=720:1280:flags=lanczos,setsar=1[v];[a0]loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample={SR},asetpts=N/SR/TB[a]"
    vc = ["-c:v", "h264_nvenc", "-b:v", "2500k", "-maxrate", "3500k", "-bufsize", "5M"] if sys.platform == "win32" else \
         ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
    subprocess.run([ff(), "-nostdin", "-v", "error", "-y", *ins, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", *vc,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", saida],
                   check=True, timeout=TIMEOUT)
    open(saida + ".PREVIA.txt", "w", encoding="utf-8").write(
        "Sala por segmento (linha_do_tempo.py): não entregar. O final sai do `final` depois do OK de todos os segmentos.\n")
    camadas_da_sala(hook, depois, saida, seg_depois)
    return saida


def camadas_da_sala(hook, depois, saida, seg_depois=2.0):
    """Camadas da legenda da sala para o item 1 do checklist (27/11/2026, M2WK3B1 V14: sem isso a prévia adivinhava a
    legenda pelo OCR e lia a tela de busca e o timer "10:00" do b-roll como legenda fora da zona). Junta o
    <segmento>.camadas.json do hook e o do começo do `depois` (deslocado e cortado em seg_depois) e grava
    <auto>/camadas_<sala>.json com a digital da sala. Sem o .camadas.json do segmento (EV, job antigo): não faz nada."""
    try:
        cam0 = os.path.splitext(hook)[0] + ".camadas.json"
        if not os.path.exists(cam0): return None
        c0 = json.load(open(cam0, encoding="utf-8")); cams = list(c0.get("camadas", []))
        if depois:
            cam1 = os.path.splitext(depois)[0] + ".camadas.json"
            if os.path.exists(cam1):
                d0 = dur(hook)
                for k in json.load(open(cam1, encoding="utf-8")).get("camadas", []):
                    if k["t0"] >= seg_depois: continue
                    cams.append(dict(k, t0=round(k["t0"] + d0, 2), t1=round(min(k["t1"], seg_depois) + d0, 2)))
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checagens")
        if d not in sys.path: sys.path.insert(0, d)
        import lado_montagem as LM
        auto = LM.pasta_auto(saida)
        if not auto: return None
        nome = os.path.splitext(os.path.basename(saida))[0]
        return LM.grava(auto, f"camadas_{nome}", LM.digital(saida),
                        {"estilo_legenda": "pilula" if c0.get("pilula") else None, "camadas": cams, "sala": True})
    except Exception as e:
        print(f"   aviso: camadas da sala não gravadas ({e}); o checklist estima pelo vídeo")
        return None


def _trava():
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checagens")
    if d not in sys.path: sys.path.insert(0, d)
    import trava_timeline
    return trava_timeline


def _fim_planos(planos):
    return max((float(_trava()._norm(p)["fim"]) for p in planos), default=0.0)


def final(segs, saida, lufs=-14, tp=-1.5, w_out=720, h_out=1280, overlay=None, codec=None, tmp=None, planos=None, aceitas=(), ad=None):
    """Junta os intermediários `segs` (na ordem) e exporta o AD. Um encode de vídeo só.
    overlay(ins_base) -> (ins_extra, filtros, rotulo_saida) aplica o que atravessa a emenda (banner) sobre "[vj]" (o vídeo
    já juntado, na tela de trabalho); None = nada por cima.
    Áudio: PCM juntado -> 1ª passada mede -> loudnorm LINEAR com os valores medidos num WAV à parte (mix e vídeo no mesmo
    comando já deu buraco no áudio, EV e TS) -> mux AAC. Depois, a 2ª passada do módulo loudnorm confere (não refaz se ok)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import loudnorm
    tmp = tmp or tempfile.mkdtemp(prefix="ldt_final_")
    os.makedirs(tmp, exist_ok=True)
    n = len(segs)
    fpss = {round(fps_de(s), 2) for s in segs}
    if len(fpss) > 1:      # o concat de 30 com 60 sai com fps variável: recusa (18/11/2026)
        raise SystemExit(f"final: segmentos com fps diferentes ({', '.join(f'{os.path.basename(s)} {fps_de(s):g}' for s in segs)}). "
                         f"Refaça o segmento fora do fps (reabrir + montar) antes de juntar.")
    if planos:      # trava da linha do tempo no AD juntado (as emendas entre segmentos), antes do render
        # o miolo de cada segmento já passou na trava dele (com os escapes "segmento@mm:ss"): aqui só o que nasce na
        # emenda (lasca, A-B-A ou buraco a até 0,6 s de cada junção)
        T = _trava(); tl, ofs, emendas = [], 0.0, []
        for s_, pl in zip(segs, planos):
            tl += T.deslocar(pl, ofs); ofs += _dur_video(s_); emendas.append(ofs)
        if os.environ.get("TRAVA_TIMELINE") != "0":
            fps_f = round(fps_de(segs[0]))
            er = [e for e in T.conferir(tl, fps_f, ofs, aceitas, saltos=False, ad=ad)
                  if any(abs(e["t"] - x) <= 0.6 for x in emendas[:-1]) or (e["tipo"] == "buraco" and e["t"] >= ofs - 0.6)]
            T.recusar(er, f"final {ad or os.path.basename(saida)}")
    ins = sum([["-i", s] for s in segs], [])
    cru = os.path.join(tmp, "audio_cru.wav")
    # áudio completado até o fim do vídeo juntado: o -shortest do encode cortava 1-2 quadros do fim (prova 4382 VV, 17/11)
    tot_v = sum(_dur_video(x) for x in segs)
    subprocess.run([ff(), "-nostdin", "-v", "error", "-y", *ins, "-filter_complex",
                    "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1,apad=whole_dur={tot_v:.6f}[a]", "-map", "[a]",
                    "-c:a", "pcm_s16le", "-ar", str(SR), cru], check=True, timeout=TIMEOUT)
    m = loudnorm.mede(cru, lufs, tp, ff())
    af = (f"loudnorm=I={lufs}:TP={tp}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
          f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample={SR},asetpts=N/SR/TB")
    norm = os.path.join(tmp, "audio_norm.wav")
    subprocess.run([ff(), "-nostdin", "-v", "error", "-y", "-i", cru, "-af", af, "-c:a", "pcm_s16le", norm],
                   check=True, timeout=TIMEOUT)
    fc = ["".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vj]"]
    ia = n
    ins_v = list(ins) + ["-i", norm]
    cur = "vj"
    if overlay:
        extra, filtros, cur = overlay(_conta_entradas(ins_v))
        ins_v += extra
        fc += filtros
    fc.append(f"[{cur}]scale={w_out}:{h_out}:flags=lanczos,setsar=1[vout]")
    sc = os.path.join(tmp, "final_fc.txt")
    open(sc, "w", encoding="utf-8").write(";".join(fc))
    local = os.path.join(tmp, os.path.basename(saida))
    fcs = "-/filter_complex" if _ff_versao() >= 7 else "-filter_complex_script"
    vc = codec or ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]
    subprocess.run([ff(), "-nostdin", "-v", "error", "-y", *locais(ins_v), fcs, sc, "-map", "[vout]", "-map", f"{ia}:a", *vc,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", local],
                   check=True, timeout=TIMEOUT)
    r = loudnorm.duas_passadas(local, lufs, tp, 0.5, ff())
    os.makedirs(os.path.dirname(saida) or ".", exist_ok=True)
    if os.path.abspath(local) != os.path.abspath(saida):
        shutil.copyfile(local, saida)
    return saida, r


def fps_de(arq):
    """fps do vídeo (r_frame_rate); FPS do processo se não ler."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                        "-of", "csv=p=0", arq], capture_output=True, text=True)
    try:
        a, _, b = r.stdout.strip().split(",")[0].partition("/"); v = float(a) / float(b or 1)
        return v if 1 < v < 241 else FPS
    except (ValueError, ZeroDivisionError):
        return FPS


def _dur_video(arq):
    """Duração do vídeo pelo nº de quadros e o fps real do intermediário (30 na TS, 60 na EV desde 18/11/2026)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", arq], capture_output=True, text=True)
    try:
        return int(r.stdout.strip().split(",")[0]) / fps_de(arq)
    except ValueError:
        return dur(arq)


def _conta_entradas(ins):
    return sum(1 for x in ins if x == "-i")


_FFV = None


def _ff_versao():
    global _FFV
    if _FFV is None:
        try:
            _FFV = int(re.search(r"version n?(\d+)\.", subprocess.run([ff(), "-version"], capture_output=True, text=True).stdout)[1])
        except Exception:
            _FFV = 0
    return _FFV


def junta_wavs(wavs, saida):
    """Concatena WAVs (stems do checklist) na ordem; ignora os que não existem. Devolve saida ou None."""
    wavs = [w for w in wavs if w and os.path.exists(w)]
    if not wavs:
        return None
    ins = sum([["-i", w] for w in wavs], [])
    subprocess.run([ff(), "-nostdin", "-v", "error", "-y", *ins, "-filter_complex",
                    "".join(f"[{i}:a]" for i in range(len(wavs))) + f"concat=n={len(wavs)}:v=0:a=1[a]", "-map", "[a]",
                    "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", saida], check=True, timeout=TIMEOUT)
    return saida


# ---------------------------------------------------------------- linha de comando
if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    L = Linha(a[0])
    cmd, alvos = a[1], a[2:]
    if cmd == "status":
        print(L.resumo())
    elif cmd in ("aprovar", "reabrir"):
        for x in alvos:
            ids = L.aprovar(x, cmd == "aprovar")
            print(f"{'aprovado' if cmd == 'aprovar' else 'reaberto'}: {', '.join(ids)}")
            for i in ids:
                if cmd == "aprovar" and not qa_ok(L.st["segmentos"][i]):
                    print(f"   ! {i}: OK do Fefo gravado, mas o final só junta com o QA liberado (revisor.py selo ou liberar-qa)")
        print(L.resumo())
    elif cmd == "liberar-qa":
        if len(alvos) < 2: sys.exit('liberar-qa <id|papel> [...] "<palavras do Fefo e data>"')
        print("QA liberado pelo Fefo: " + ", ".join(sum((L.liberar_qa(x, alvos[-1]) for x in alvos[:-1]), [])))
        print(L.resumo())
    elif cmd == "limpar":
        print(f"{L.limpar()} intermediários sem uso apagados de {L.cache}")
    else:
        sys.exit(__doc__)
