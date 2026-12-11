"""EPS avulso, como no MathType: abrir um EPS (do MathType ou já salvo pelo EqPress), editar e salvar
no mesmo arquivo. O EPS salvo carrega a própria equação (LaTeX, padrão e ajustes) num comentário
%EqPress!, então não precisa de pasta _EqPress nem de JSON ao lado.

Fonte do MathType que não existe no Mac: a pessoa escolhe outra no Ajuste do editor e a troca fica
lembrada em P.DADOS/fontes_mathtype.json ({"nome no MathType": "família"}).
"""
import base64
import hashlib
import json
import re
from pathlib import Path

from . import padrao as PADRAO
from . import plataforma as P
from . import renderizador as R
from .conversor import converter
from .extrator import mtef_de_eps
from .mtef import ler

MARCA = b"%EqPress!"
ALIAS = P.DADOS / "fontes_mathtype.json"
# EQN_PREFS do MathType: estilos 1..8 na ordem texto, função, variável, grego min., grego mai.,
# símbolo, vetor/matriz, número
CATEGORIAS = ["texto", "funcao", "variavel", "grego_min", "grego_mai", "simbolo", "vetor_matriz", "numero"]
TAMANHOS = ["completo", "subscrito", "sub_subscrito", "simbolo", "sub_simbolo"]


def eh_eps(caminho):
    return Path(caminho).suffix.lower() == ".eps"


def dados_eqpress(dados):
    """O registro gravado pelo EqPress no EPS, ou None."""
    linhas = re.findall(rb"^%EqPress!([A-Za-z0-9+/=]*)\r?$", dados, re.M)
    if not linhas:
        return None
    return json.loads(base64.b64decode(b"".join(linhas)).decode("utf-8"))


def _gravar_marca(eps, reg):
    """Põe o registro antes do %%EOF (fora do cabeçalho DSC, que termina na 1ª linha sem %%)."""
    b64 = base64.b64encode(json.dumps(reg, ensure_ascii=False).encode("utf-8"))
    bloco = b"".join(MARCA + b64[i:i + 200] + b"\n" for i in range(0, len(b64), 200))
    dados = Path(eps).read_bytes()
    k = dados.rfind(b"%%EOF")
    dados = dados[:k] + bloco + dados[k:] if k >= 0 else dados + bloco
    Path(eps).write_bytes(dados)


def _trocas():
    try:
        return json.loads(ALIAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def lembrar_troca(nomes, familia):
    """As fontes ausentes do MathType passam a abrir nesta família."""
    t = _trocas()
    t.update({n: familia for n in nomes})
    ALIAS.parent.mkdir(parents=True, exist_ok=True)
    ALIAS.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")


def _familia(nome, idx, ausentes):
    """Nome de fonte do MathType ("Times New Roman", "Truetype Nova Light") → família instalada."""
    for n in (_trocas().get(nome), nome, re.sub(r"\s+(Regular|Bold|Italic|Bold Italic)$", "", nome)):
        if n and n.lower() in idx:
            return R.NOMES_FONTES.get(n.lower(), n)
    ausentes.add(nome)
    return None


def preset_de_mtef(eq):
    """Padrão do EqPress com as fontes, os tamanhos e os espaçamentos do próprio MathType."""
    p = json.loads(PADRAO.BASE.read_text(encoding="utf-8"))
    p.update(nome="mathtype", versao=1, titulo="Preferências do MathType")
    p.pop("colecao", None)
    p["saida"] = {**p["saida"], "extras": ["eps"], "vinculo": "eps"}
    ausentes = set()
    if not eq.prefs:
        return p, ausentes
    idx = R.indice_fontes()
    for cat, e in zip(CATEGORIAS, eq.prefs["estilos"]):
        if not e:
            continue
        fam = _familia(eq.fontes[e[0] - 1][1], idx, ausentes) if 0 < e[0] <= len(eq.fontes) else None
        if fam:
            p["categorias"][cat] = {"familia": fam, **({"peso": "negrito"} if e[1] & 1 else {}),
                                    **({"italico": True} if e[1] & 2 else {})}
    p["categorias"]["extra"] = dict(p["categorias"]["texto"])
    for k, (u, v) in zip(TAMANHOS, eq.prefs["tamanhos"]):
        p["tamanhos"][k] = f"{v}{u}"
    for k, (u, v) in zip(p["espacamentos"], eq.prefs["espacos"]):
        p["espacamentos"][k] = f"{v}{u}"
    return p, ausentes


def _cache_preset(p):
    d = P.CACHE / "eps-avulso"
    d.mkdir(parents=True, exist_ok=True)
    f = d / (hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16] + ".json")
    f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    return f


def abrir(caminho):
    """{"id", "latex", "preset" (arquivo), "ajustes", "avisos"} de um EPS do EqPress ou do MathType."""
    dados = Path(caminho).read_bytes()
    reg = dados_eqpress(dados)
    if reg:
        return {"id": Path(caminho).stem, "latex": reg["latex"], "preset": str(_cache_preset(reg["preset"])),
                "ajustes": reg.get("ajustes") or {}, "avisos": [], "fontes_ausentes": []}
    mtef = mtef_de_eps(dados)
    if not mtef:
        raise R.ErroRender("este EPS não tem equação do MathType nem do EqPress")
    c = converter(mtef)
    if c.erro:
        raise R.ErroRender(f"equação do MathType não suportada: {c.erro}")
    p, ausentes = preset_de_mtef(ler(mtef))
    avisos = [f"Fonte do MathType não instalada: {n}. Escolha outra em Ajuste; o EqPress lembra a troca."
              for n in sorted(ausentes)]
    return {"id": Path(caminho).stem, "latex": c.latex, "preset": str(_cache_preset(p)),
            "ajustes": {}, "avisos": avisos, "fontes_ausentes": sorted(ausentes)}
