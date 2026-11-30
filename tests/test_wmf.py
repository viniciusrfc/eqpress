"""Livro montado sem o EqPress: MTEF dentro do WMF que o InDesign guarda (extrator.mtef_de_wmf)."""
import json
import struct

from eqpress.extrator import ASSINATURA_DS, mtef_de_wmf
from eqpress.lote import importar_originais


def _comentario(corpo):
    return b"AppsMFCC" + struct.pack("<HII", 1, len(corpo), len(corpo)) + ASSINATURA_DS + corpo


def test_mtef_de_wmf():
    mtef = b"\x05\x01\x00\x06\x09DSMT6\x00resto"
    mathml = b"<?xml version='1.0'?><math/>"
    wmf = b"\xd7\xcd\xc6\x9a" + b"\x00" * 40 + _comentario(mathml) + _comentario(mtef) + b"\x03\x00\x00\x00\x00\x00"
    assert mtef_de_wmf(wmf) == mtef  # o comentário com MathML é ignorado
    assert mtef_de_wmf(b"\xd7\xcd\xc6\x9a" + b"\x00" * 60) == b""


def test_importar_originais_sem_mathtype(tmp_path):
    (tmp_path / "originais").mkdir()
    (tmp_path / "originais" / "0001.wmf").write_bytes(b"\xd7\xcd\xc6\x9a" + b"\x00" * 60)
    erros = importar_originais(tmp_path)
    assert [e["id"] for e in erros] == ["EQ-0001"]
    reg = json.loads((tmp_path / "equacoes" / "0001.json").read_text(encoding="utf-8"))
    assert reg["fonte"]["latex"] is None and reg["erro"]
    assert importar_originais(tmp_path) == []  # já importada: não refaz
