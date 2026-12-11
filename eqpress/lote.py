"""Lote: .docx → equacoes/NNNN.{json,pdf[,eps,emf]} + relatorio.json (F1+F2+F3).

JSON da equação: EDITOR §2. Relatório: CA-01 (contagens) e CA-13 (nada some em silêncio).
"""
import hashlib
import json
import shutil
from pathlib import Path

from . import renderizador as R
from .conversor import converter
from .docx_saida import gerar as gerar_docx
from .extrator import extrair


INVALIDOS = set('/\\:*?"<>|')


def nomes(pasta):
    """equacoes/nomes.txt: uma linha EQ-0001=MAT6_CAP03_Eq001 por equação (nomes de vínculo
    exclusivos, exigidos por editoras que guardam o pacote numa plataforma sem pastas).
    Sem o arquivo: {} e cada equação se chama NNNN, como antes."""
    arq = Path(pasta) / "equacoes" / "nomes.txt"
    if not arq.exists():
        return {}
    linhas = arq.read_text(encoding="utf-8").splitlines()
    return dict(ln.strip().split("=", 1) for ln in linhas if "=" in ln)


def nome_de(mapa, id_):
    return mapa.get(id_) or id_.removeprefix("EQ-")


def montar_nomes(ids, base, prefixo="Eq", digitos=3):
    """{id: <base><prefixo><número com `digitos` dígitos>}. O número é o do id (EQ-0007 → 007)."""
    base, prefixo, digitos = (base or "").strip(), (prefixo or "").strip(), int(digitos or 3)
    if not base:
        raise R.ErroRender("Informe o nome dos vínculos.")
    ruins = INVALIDOS & set(base + prefixo)
    if ruins:
        raise R.ErroRender(f"O nome dos vínculos não pode ter {' '.join(sorted(ruins))}.")
    if not 1 <= digitos <= 6:
        raise R.ErroRender("Use de 1 a 6 dígitos.")
    mapa = {}
    for i in ids:
        n = int(i.removeprefix("EQ-"))
        if n >= 10 ** digitos:
            raise R.ErroRender(f"{i} não cabe em {digitos} dígitos. Use mais dígitos.")
        mapa[i] = f"{base}{prefixo}{n:0{digitos}d}"
    if len(set(mapa.values())) != len(mapa):
        raise R.ErroRender("Dois vínculos ficariam com o mesmo nome.")
    return mapa


def _gravar_nomes(pasta, mapa):
    eqdir = Path(pasta) / "equacoes"
    eqdir.mkdir(parents=True, exist_ok=True)
    (eqdir / "nomes.txt").write_text("".join(f"{i}={n}\n" for i, n in sorted(mapa.items())), encoding="utf-8")


def nomes_originais(pasta):
    """originais/vinculos.txt (gravado por "Preparar equações do documento"): EQ-0001=<nome do
    vínculo no InDesign, sem extensão>. Livro reaproveitado mantém a nomenclatura dos vínculos:
    FIS_GAB_001.eps vira FIS_GAB_001.pdf. O mesmo vínculo usado duas vezes ganha _2, _3…"""
    arq = Path(pasta) / "originais" / "vinculos.txt"
    if not arq.exists():
        return {}
    mapa, usados = {}, set()
    for ln in arq.read_text(encoding="utf-8").splitlines():
        if "=" not in ln:
            continue
        i, nome = ln.strip().split("=", 1)
        nome = "".join("_" if ch in INVALIDOS else ch for ch in nome.strip()) or i.removeprefix("EQ-")
        final, k = nome, 2
        while final.lower() in usados:
            final, k = f"{nome}_{k}", k + 1
        usados.add(final.lower())
        mapa[i] = final
    return mapa


def definir_nomes(pasta, base=None, prefixo="Eq", digitos=3):
    """Dá nomes de vínculo exclusivos a uma pasta _EqPress (nova ou já montada): grava nomes.txt e
    renomeia JSON/PDF/EPS/EMF. Sem `base`, usa os nomes dos vínculos originais (nomes_originais).
    Confere tudo antes de mexer em qualquer arquivo. Depois, no InDesign, "Vincular e alinhar" troca
    os vínculos pelos nomes novos."""
    import glob
    pasta = Path(pasta)
    eqdir = pasta / "equacoes"
    atual = {}  # id → nome atual (stem do JSON)
    for j in eqdir.glob("*.json"):
        atual[json.loads(j.read_text(encoding="utf-8"))["id"]] = j.stem
    for o in list((pasta / "originais").glob("*.wmf")) + list((pasta / "originais").glob("*.eps")):
        atual.setdefault(f"EQ-{o.stem}", None)  # ainda não importada: só entra no mapa
    if not atual:
        raise R.ErroRender("Nenhuma equação nesta pasta.")
    if base is None:
        orig = nomes_originais(pasta)
        if not orig:
            raise R.ErroRender("Esta pasta não tem os nomes dos vínculos originais. Rode de novo "
                               "\"EqPress - Preparar equações do documento\" no InDesign.")
        novo = {i: orig.get(i) or i.removeprefix("EQ-") for i in atual}
    else:
        novo = montar_nomes(atual, base, prefixo, digitos)
    trocas = []
    for i, velho in atual.items():
        if velho is None or velho == novo[i]:
            continue
        for arq in eqdir.glob(glob.escape(velho) + ".*"):
            trocas.append((arq, eqdir / (novo[i] + arq.suffix)))
    origens = {a for a, _ in trocas}
    for _, alvo in trocas:
        if alvo.exists() and alvo not in origens:
            raise R.ErroRender(f"Já existe {alvo.name} na pasta equacoes.")
    # duas etapas: troca de nomes entre equações (A↔B) não pisa em nenhum arquivo
    meio = [(arq.rename(arq.with_name(f".eqpress-{k}{arq.suffix}")), alvo) for k, (arq, alvo) in enumerate(trocas)]
    for tmp, alvo in meio:
        tmp.rename(alvo)
    _gravar_nomes(pasta, novo)
    return {"ok": True, "equacoes": len(novo), "renomeados": len(trocas),
            "exemplo": next(iter(sorted(novo.values())))}


def _json(caminho, dados):
    Path(caminho).write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def estilizar(docx, preset_path, pasta, nomeacao=None):
    """Converte e renderiza todas as equações do .docx. Devolve o relatório (também gravado).
    nomeacao: {"base", "prefixo", "digitos"} para nomes de vínculo exclusivos (definir_nomes)."""
    docx, pasta = Path(docx), Path(pasta)
    p = R.carregar_preset(preset_path)
    if p["saida"].get("imagem_docx", "emf") != "emf":
        raise R.ErroRender("saida.imagem_docx: só 'emf' está implementado (SPIKE S1)")
    # a imagem do .docx é o EMF (F4), mesmo que o preset não peça EMF como extra
    p = {**p, "saida": {**p["saida"], "extras": sorted(set(p["saida"].get("extras", [])) | {"emf"})}}
    ref_preset = f"{p['nome']}_v{p['versao']}"
    pasta.mkdir(parents=True, exist_ok=True)
    if Path(preset_path).resolve() != (pasta / "padrao.json").resolve():
        shutil.copy(preset_path, pasta / "padrao.json")
    destino = pasta / "equacoes"
    destino.mkdir(parents=True, exist_ok=True)
    ex = extrair(docx)
    if nomeacao:
        mapa = montar_nomes([e.id for e in ex.equacoes], **nomeacao)
        _gravar_nomes(pasta, mapa)
    else:
        mapa = nomes(pasta)
    conv = {e.id: converter(e.mtef) for e in ex.equacoes}
    itens = [(i, c.latex) for i, c in conv.items() if c.erro is None]
    saidas, avisos_preset = R.renderizar_lote(itens, p, destino, mapa)
    por_id = {s.id: s for s in saidas}
    linhas = []
    for e in ex.equacoes:
        c, s = conv[e.id], por_id.get(e.id)
        erro = c.erro and f"não suportada: {c.erro}" or (s.erro if s else None)
        reg = {
            "id": e.id,
            "fonte": {"latex": c.latex, "mathml": c.mathml},
            "origem": {"docx": docx.name, "ole": e.ole, "mtef_sha1": hashlib.sha1(e.mtef).hexdigest()},
            "preset": ref_preset,
            "preset_sha1": R.sha1_preset(p),
            "metricas": s.metricas() if s and s.pdf else None,
            "destacada": e.destacada,
            "avisos": c.avisos + (s.avisos if s else []),
            "erro": erro,
        }
        _json(destino / f"{nome_de(mapa, e.id)}.json", reg)
        linhas.append({k: reg[k] for k in ("id", "avisos", "erro")})
    pdfs = sorted(destino.glob("*.pdf"))
    docx_out = pasta / f"{docx.stem}_EqPress.docx"
    prontas = {s.id: {"emf": s.extras["emf"], "metricas": s.metricas()} for s in saidas if s.pdf}
    troca = gerar_docx(docx, docx_out, prontas)
    # cópia editável: objetos MathType mantidos, só a aparência nova (para passar adiante)
    docx_editavel = pasta / f"{docx.stem}_EqPress_editavel.docx"
    gerar_docx(docx, docx_editavel, prontas, manter_ole=True)
    rel = {
        "docx": docx.name,
        "preset": ref_preset,
        "w_object_total": ex.total_w_object,
        "equacoes": len(ex.equacoes),
        "outros_objetos": ex.outros_objetos,
        "pdfs": len(pdfs),
        "docx_saida": docx_out.name,
        "docx_editavel": docx_editavel.name,
        "imagens_no_docx": len(troca["trocadas"]),
        "ole_mantidos": troca["mantidas"],
        "com_erro": [x for x in linhas if x["erro"]],
        "com_aviso": [x for x in linhas if x["avisos"] and not x["erro"]],
        "avisos_preset": avisos_preset,
    }
    # CA-01: toda equação de entrada tem PDF, ou aparece em com_erro
    rel["divergencias"] = (ex.total_w_object - len(pdfs) - len(rel["com_erro"]) - len(ex.outros_objetos)
                           + abs(len(pdfs) - len(troca["trocadas"])))
    rel["status"] = "ok" if not rel["com_erro"] and not rel["divergencias"] else "com divergências"
    _json(pasta / "relatorio.json", rel)
    return rel


def renderizar_json(json_path, preset_path):
    """`eqpress renderizar NNNN.json` (EDITOR ED-21): regrava o PDF ao lado e atualiza as métricas."""
    json_path = Path(json_path)
    reg = json.loads(json_path.read_text(encoding="utf-8"))
    p = R.carregar_preset(preset_path)
    s = R.renderizar(reg["id"], reg["fonte"]["latex"], p, json_path.parent, json_path.stem)
    reg.update(preset=f"{p['nome']}_v{p['versao']}", preset_sha1=R.sha1_preset(p),
               metricas=s.metricas() if s.pdf else None, erro=s.erro)
    _json(json_path, reg)
    return s


def importar_originais(pasta):
    """Livro montado sem o EqPress: o script "Preparar equações do documento" copia cada WMF do
    InDesign para originais/NNNN.wmf ou .eps. Aqui o MTEF de cada um vira equacoes/NNNN.json (LaTeX);
    o PDF sai no reestilizar. Já importadas (JSON existe) ficam como estão. Devolve os erros."""
    from .extrator import mtef_de_eps, mtef_de_wmf
    pasta = Path(pasta)
    eqdir = pasta / "equacoes"
    eqdir.mkdir(exist_ok=True)
    if not (eqdir / "nomes.txt").exists() and nomes_originais(pasta):
        _gravar_nomes(pasta, nomes_originais(pasta))  # livro reaproveitado: mantém os nomes dos vínculos
    mapa = nomes(pasta)
    erros = []
    origs = sorted([*(pasta / "originais").glob("*.wmf"), *(pasta / "originais").glob("*.eps")])
    for orig in origs:
        j = eqdir / f"{nome_de(mapa, 'EQ-' + orig.stem)}.json"
        if j.exists():
            continue
        mtef = (mtef_de_eps if orig.suffix.lower() == ".eps" else mtef_de_wmf)(orig.read_bytes())
        c = converter(mtef) if mtef else None
        erro = "imagem sem MathType (não é equação?)" if not mtef else c.erro and f"não suportada: {c.erro}"
        _json(j, {
            "id": f"EQ-{orig.stem}",
            "fonte": {"latex": None if erro else c.latex, "mathml": None if erro else c.mathml},
            "origem": {"indesign": orig.name, "mtef_sha1": hashlib.sha1(mtef).hexdigest()},
            "destacada": False,
            "avisos": c.avisos if c else [],
            "erro": erro,
        })
        if erro:
            erros.append({"id": f"EQ-{orig.stem}", "erro": erro})
    return erros


def reestilizar(pasta, preset_novo):
    """Troca o padrão de um livro já montado (INDESIGN §6, F7): refaz todas as equações da pasta
    no lugar, a partir do LaTeX de cada JSON (com as edições e os ajustes individuais). No InDesign
    basta rodar "Vincular e alinhar": os vínculos são atualizados e a baseline é refeita."""
    import datetime
    import os
    import tempfile

    from . import padrao as PADRAO

    pasta = Path(pasta)
    eqdir = pasta / "equacoes"
    nao_importadas = importar_originais(pasta) if (pasta / "originais").is_dir() else []
    novo = R.carregar_preset(preset_novo)
    novo = {**novo, "saida": {**novo["saida"], "extras": sorted(set(novo["saida"].get("extras", [])) | {"emf"})}}
    hist = eqdir / ".historico"
    hist.mkdir(exist_ok=True)
    carimbo = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    if (pasta / "padrao.json").exists():
        shutil.copy2(pasta / "padrao.json", hist / f"padrao-{carimbo}.json")  # O3: nada se perde
    if Path(preset_novo).resolve() != (pasta / "padrao.json").resolve():
        shutil.copy(preset_novo, pasta / "padrao.json")
    regs = {}
    for j in sorted(eqdir.glob("*.json")):
        reg = json.loads(j.read_text(encoding="utf-8"))
        if reg.get("fonte", {}).get("latex"):
            regs[j] = reg
    # equações com o mesmo ajuste individual são renderizadas juntas (um lote por ajuste)
    grupos = {}
    for j, reg in regs.items():
        grupos.setdefault(json.dumps(reg.get("ajustes") or {}, sort_keys=True), []).append(j)
    ref = f"{novo['nome']}_v{novo['versao']}"
    erros, avisos_preset = [], []
    for chave, js in grupos.items():
        a = json.loads(chave)
        p = PADRAO.aplicar(novo, a.get("familia"), a.get("corpo"), a.get("italico")) if a else novo
        with tempfile.TemporaryDirectory(prefix="eqpress-reest-", dir=eqdir) as tmp:
            saidas, av = R.renderizar_lote([(regs[j]["id"], regs[j]["fonte"]["latex"]) for j in js], p, tmp,
                                           {regs[j]["id"]: j.stem for j in js})
            avisos_preset = avisos_preset or av
            for j, s in zip(js, saidas):
                reg = regs[j]
                if s.erro:
                    erros.append({"id": reg["id"], "erro": s.erro})  # fica o PDF anterior
                    continue
                for arq in Path(tmp).glob(f"{j.stem}.*"):  # troca atômica (ED-22)
                    os.replace(arq, eqdir / arq.name)
                reg.update(metricas=s.metricas(), preset=ref, preset_sha1=R.sha1_preset(p), avisos=s.avisos, erro=None)
                _json(j, reg)
    rel = {"pasta": str(pasta), "preset": ref, "equacoes": len(regs), "refeitas": len(regs) - len(erros),
           "com_erro": erros, "nao_importadas": nao_importadas, "avisos_preset": avisos_preset,
           "ajustes_individuais": sum(len(js) for k, js in grupos.items() if k != "{}")}
    _json(pasta / "relatorio_reestilizar.json", rel)
    return rel
