"""Nomes de vínculo exclusivos (equacoes/nomes.txt): editoras guardam o pacote numa plataforma sem
pastas, então cada PDF precisa de um nome único como MAT6_CAP03_Eq001.pdf desde a P1."""
import json
from pathlib import Path

import pytest

from eqpress import renderizador as R
from eqpress.lote import definir_nomes, estilizar, montar_nomes, nomes, reestilizar

RAIZ = Path(__file__).parent.parent
DOCX = RAIZ / "samples/corpus_mt_questoes.docx"
PRESET = RAIZ / "spec/exemplos/exemplo_atual_v1.json"
PRESET_RES = RAIZ / "spec/exemplos/exemplo_resolucao_v1.json"


def test_montar_nomes():
    m = montar_nomes(["EQ-0001", "EQ-0012"], "MAT6_CAP03_", "Eq", 3)
    assert m == {"EQ-0001": "MAT6_CAP03_Eq001", "EQ-0012": "MAT6_CAP03_Eq012"}
    with pytest.raises(R.ErroRender, match="dígitos"):
        montar_nomes(["EQ-1000"], "X", "E", 3)
    with pytest.raises(R.ErroRender, match="não pode ter"):
        montar_nomes(["EQ-0001"], "cap/3", "E", 3)
    with pytest.raises(R.ErroRender, match="nome dos vínculos"):
        montar_nomes(["EQ-0001"], "  ", "E", 3)


def _pronto():
    try:
        return DOCX.exists() and not R.ferramentas_ausentes() and R.preambulo(R.carregar_preset(PRESET))
    except R.ErroRender:
        return False


@pytest.mark.skipif(not _pronto(), reason="samples/, tectonic/gs/inkscape ou fontes ausentes")
def test_fluxo_com_nomes(tmp_path):
    pasta = tmp_path / "livro_EqPress"
    rel = estilizar(DOCX, PRESET, pasta, {"base": "MAT6 CAP03_", "prefixo": "Eq", "digitos": 3})
    eqdir = pasta / "equacoes"
    mapa = nomes(pasta)
    assert len(mapa) == rel["equacoes"] and mapa["EQ-0001"] == "MAT6 CAP03_Eq001"
    assert not list(eqdir.glob("0*.pdf"))  # nada com o nome antigo NNNN
    assert len(list(eqdir.glob("MAT6 CAP03_Eq*.pdf"))) == rel["pdfs"]

    # trocar o padrão mantém os nomes e refaz os PDFs no lugar
    novo = tmp_path / "resolucao.json"  # resolvido: o exemplo herda de outro arquivo (baseado_em)
    resolvido = R.carregar_preset(PRESET_RES)
    resolvido.pop("baseado_em", None)
    novo.write_text(json.dumps(resolvido, ensure_ascii=False), encoding="utf-8")
    r = reestilizar(pasta, novo)
    assert r["refeitas"] == r["equacoes"] and not r["com_erro"]
    assert sorted(p.name for p in eqdir.glob("*.pdf")) == sorted(f"{n}.pdf" for n in mapa.values()
                                                                 if (eqdir / f"{n}.pdf").exists())
    assert not list(eqdir.glob("0*.pdf"))

    # editar uma equação regrava o mesmo nome
    from eqpress.editor import salvar
    j = eqdir / "MAT6 CAP03_Eq001.json"
    assert salvar(j, r"x=\frac{1}{2}", mathml="<math/>")["ok"]
    assert json.loads(j.read_text(encoding="utf-8"))["fonte"]["latex"] == r"x=\frac{1}{2}"
    assert not (eqdir / "0001.pdf").exists()

    # renomear depois (outra editora, outro padrão) sem perder nada
    antes = len(list(eqdir.glob("*.pdf")))
    r = definir_nomes(pasta, "CN8_", "E", 4)
    assert r["exemplo"].startswith("CN8_E0") and nomes(pasta)["EQ-0001"] == "CN8_E0001"
    assert len(list(eqdir.glob("CN8_E*.pdf"))) == antes and not list(eqdir.glob("MAT6*"))


@pytest.mark.skipif(not _pronto(), reason="samples/, tectonic/gs/inkscape ou fontes ausentes")
def test_pasta_antiga_ganha_nomes(tmp_path):
    pasta = tmp_path / "antigo_EqPress"
    rel = estilizar(DOCX, PRESET, pasta)
    eqdir = pasta / "equacoes"
    assert nomes(pasta) == {} and (eqdir / "0001.pdf").exists()
    definir_nomes(pasta, "LIVRO_", "Eqn", 3)
    assert (eqdir / "LIVRO_Eqn001.pdf").exists() and (eqdir / "LIVRO_Eqn001.json").exists()
    assert len(list(eqdir.glob("LIVRO_Eqn*.pdf"))) == rel["pdfs"]
    assert not list(eqdir.glob("0*.*"))
