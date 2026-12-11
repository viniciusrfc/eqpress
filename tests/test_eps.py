"""Livro montado com EPS salvos pelo MathType: MTEF em texto nos comentários (extrator.mtef_de_eps)
e a fonte "pi" MathSymbol_JSD, em que "5" desenha "=" (conversor.PI_JSD)."""
import json

from eqpress.conversor import converter
from eqpress.extrator import mtef_de_eps
from eqpress.lote import importar_originais

# trecho de um EPS do MathType 7.4.4 (y = x²/16 + x/4 − 1, sinais na fonte MathSymbol_TrueType_JSD)
EPS = b"""%!PS-Adobe-3.0 EPSF-3.0\r
%%Creator: MathType 7.4.4\r
%MathType!MTEF!1!1!+-\r
%faaahqart1ev3aaaKnaaaaWenf2ys9wBH5garuavYvxz0LhCLb\r
%ItVzxyGWuANHgDaeXatLxBI9gBaerbnfgDOnvETj2BS9fvYvxz\r
%uLhCL9Lstreisv2z1XwyYbqef0uy0H2u51MyVX2xujxDLrxEWv\r
%2xknfrGi0BSrgarqqtubsr4rNCHbGeaGak0Jf9crFfpeea0xh9\r
%v8qiWhsqqrFfpeea0xe9Lq-Jc9vqaqpepm0xbba9pwe9Q8fs0-\r
%yqaqpepae9pg0FirpepeKkFr0xfr-xfr-xb9Gqpi0dc9adbaqa\r
%aeaacaGaaiaabaqaamaaeeqbaaGcbaGaamyEaiaaykW7caaMc8\r
%ocdaGaa8xnaiaaykW7caaMc8+aaSaaaeaacaWG4bWaaWbaaSqa\r
%beaacaaIYaaaaaGcbaGaaGymaiaaiAdaaaGaaGPaVlaaykW7ca\r
%WFXaGaaGPaVlaaykW7daWcaaqaaiaadIhaaeaacaaI0aaaaiaa\r
%ykW7caaMc8Uaa8NmaiaaykW7caaMc8UaaGymaaaa!64B1!\r
%%EOF\r
"""


def test_mtef_de_eps():
    m = mtef_de_eps(EPS)
    assert m[:1] == b"\x05" and b"DSMT7" in m
    assert mtef_de_eps(EPS.replace(b"!64B1!", b"!64B2!")) == b""  # soma errada: não confia
    assert mtef_de_eps(b"%!PS-Adobe-3.0 EPSF-3.0\n%%Creator: Adobe Illustrator\n") == b""


def test_fonte_pi_jsd():
    c = converter(mtef_de_eps(EPS))
    assert c.erro is None and c.avisos == []
    assert c.latex == r"y\,\,=\,\,\frac{x^{2}}{16}\,\,+\,\,\frac{x}{4}\,\,-\,\,1"


def test_importar_eps(tmp_path):
    (tmp_path / "originais").mkdir()
    (tmp_path / "originais" / "0001.eps").write_bytes(EPS)
    (tmp_path / "originais" / "0002.eps").write_bytes(b"%!PS-Adobe-3.0 EPSF-3.0\n")
    erros = importar_originais(tmp_path)
    assert [e["id"] for e in erros] == ["EQ-0002"]
    reg = json.loads((tmp_path / "equacoes" / "0001.json").read_text(encoding="utf-8"))
    assert reg["fonte"]["latex"].startswith(r"y\,\,=") and reg["origem"]["indesign"] == "0001.eps"


def test_nomes_originais(tmp_path):
    """Livro reaproveitado mantém a nomenclatura dos vínculos (originais/vinculos.txt)."""
    from eqpress.lote import definir_nomes, nomes, nomes_originais
    (tmp_path / "originais").mkdir()
    for k in (1, 2, 3):
        (tmp_path / "originais" / f"000{k}.eps").write_bytes(EPS)
    (tmp_path / "originais" / "vinculos.txt").write_text(
        "EQ-0001=FIS_GAB_001\nEQ-0002=Aulas [21]\nEQ-0003=FIS_GAB_001\n", encoding="utf-8")
    assert nomes_originais(tmp_path) == {"EQ-0001": "FIS_GAB_001", "EQ-0002": "Aulas [21]", "EQ-0003": "FIS_GAB_001_2"}
    importar_originais(tmp_path)  # sem nomes.txt: já importa com os nomes originais
    eqdir = tmp_path / "equacoes"
    assert sorted(p.name for p in eqdir.glob("*.json")) == ["Aulas [21].json", "FIS_GAB_001.json", "FIS_GAB_001_2.json"]
    definir_nomes(tmp_path, "X_", "Eq", 3)
    assert (eqdir / "X_Eq002.json").exists()
    definir_nomes(tmp_path)  # volta aos nomes originais
    assert nomes(tmp_path)["EQ-0002"] == "Aulas [21]" and (eqdir / "Aulas [21].json").exists()
    assert not list(eqdir.glob("X_*"))


def test_eps_avulso(tmp_path, monkeypatch):
    """Como no MathType: abre o EPS, edita e salva no próprio arquivo (equação gravada dentro dele)."""
    from eqpress import editor, eps_avulso
    monkeypatch.setattr(eps_avulso, "ALIAS", tmp_path / "fontes_mathtype.json")
    f = tmp_path / "Exe_4.eps"
    f.write_bytes(EPS)
    r = editor.abrir(str(f))
    assert r["latex"].startswith("y") and r["padrao_livro"]["corpo"] == 8.0  # corpo das preferências do MathType
    assert r["fontes_ausentes"] == ["Truetype Nova Light"]
    assert editor.salvar(str(f), r["latex"], {}) == {"ok": True, "sem_mudancas": True}
    assert f.read_bytes() == EPS  # sem mudança, o EPS do MathType fica intacto
    novo = r"y=\frac{x^{2}}{16}"
    from eqpress.padrao import familias
    fam = next(n for n in familias() if n.lower() in ("arial", "helvetica", "calibri"))  # Mac e Windows
    assert editor.salvar(str(f), novo, {"familia": fam})["ok"]
    dados = f.read_bytes()
    assert dados.startswith(b"%!PS-Adobe-3.0 EPSF-3.0") and b"%%BoundingBox:" in dados
    r2 = editor.abrir(str(f))
    assert r2["latex"] == novo and r2["ajustes"] == {"familia": fam}
    assert len(list((tmp_path / ".historico").glob("*.eps"))) == 1
    # a troca de fonte fica lembrada para os próximos EPS do MathType
    assert json.loads((tmp_path / "fontes_mathtype.json").read_text())["Truetype Nova Light"] == fam
