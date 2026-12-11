// EqPress — Preparar equações do documento (livro montado sem o EqPress, InDesign 2024+).
// As equações do MathType chegaram pelo Word como WMF ou foram salvas pelo MathType como EPS
// (incorporados ou vinculados) e saem em preto composto, sem sobreimpressão. Este script:
//   1. copia cada WMF e cada EPS do MathType para <documento>_EqPress/originais/NNNN.wmf|eps (o
//      documento não muda: os incorporados voltam a ser incorporados). EPS sem a equação dentro
//      (figuras, EPS do Illustrator) ficam de fora.
//   2. grava EQ-NNNN no texto alternativo do quadro, o mesmo canal do _EqPress.docx (INDESIGN ID-01)
// Depois: no EqPress, "Trocar o padrão de um livro já montado" com essa pasta; no InDesign,
// "EqPress - Vincular e alinhar equações" troca cada WMF pelo PDF 100K e alinha a baseline.
#target indesign

(function () {
    if (app.documents.length === 0) {
        alert("Abra o documento do InDesign antes de rodar o EqPress.");
        return;
    }
    var doc = app.activeDocument;
    if (!doc.saved) {
        alert("Salve o documento antes: a pasta _EqPress fica ao lado dele.");
        return;
    }
    var nome = doc.name.replace(/\.indd$/i, "");
    var pasta = Folder(doc.filePath + "/" + nome + "_EqPress");
    var originais = Folder(pasta + "/originais");
    var equacoes = Folder(pasta + "/equacoes");
    originais.create();
    equacoes.create();
    var res = { novas: 0, ja: 0, figuras: 0, faltando: [], erros: [] };
    app.doScript(function () { preparar(doc, originais, res); }, ScriptLanguage.JAVASCRIPT,
                 undefined, UndoModes.ENTIRE_SCRIPT, "EqPress: preparar equações do documento");
    doc.insertLabel("eqpress_pasta", equacoes.fullName);  // "Vincular e alinhar" já oferece esta pasta
    var linhas = [
        "EqPress — preparar equações do documento",
        "Pasta: " + pasta.fsName,
        "",
        "Equações copiadas agora: " + res.novas,
        "Já preparadas antes (mantidas): " + res.ja,
        "EPS sem equação do MathType (ficam como estão): " + res.figuras
    ];
    if (res.faltando.length) linhas.push("Vínculo ausente (não copiada): " + res.faltando.join(", "));
    if (res.erros.length) linhas.push("Erros:\n  " + res.erros.join("\n  "));
    linhas.push("", "Próximos passos:",
                "1. No EqPress, Início › Trocar o padrão de um livro já montado: escolha a pasta acima e o padrão.",
                "2. Aqui, rode \"EqPress - Vincular e alinhar equações\".");
    if ($.global.EQPRESS_TESTE) $.global.EQPRESS_TESTE.preparar = res;
    else alert(linhas.join("\n"));
})();

function preparar(doc, originais, res) {
    // numeração continua depois do maior EQ-NNNN do documento (não colide com equações já do EqPress)
    var gs = doc.allGraphics, maior = 0, i;
    for (i = 0; i < gs.length; i++) {
        var m = String(alt(gs[i].parent)).match(/^EQ-(\d{4})$/);
        if (m && +m[1] > maior) maior = +m[1];
    }
    var tmp = Folder(Folder.temp + "/eqpress-preparar");
    tmp.create();
    for (i = 0; i < gs.length; i++) {
        var g = gs[i], fr = g.parent, link = g.itemLink;
        var tipo = g.constructor.name;
        if ((tipo !== "WMF" && tipo !== "EPS") || !link || !link.isValid) continue;
        if (alt(fr)) { res.ja++; continue; }  // já tem EQ-NNNN (ou outro texto do usuário)
        var id = ("000" + (maior + 1)).slice(-4);
        var destino = File(originais + "/" + id + (tipo === "EPS" ? ".eps" : ".wmf"));
        try {
            if (link.status == LinkStatus.LINK_MISSING) {
                res.faltando.push(link.name);
                continue;
            }
            var embutido = link.status == LinkStatus.LINK_EMBEDDED;
            if (embutido) link.unembed(tmp);  // grava o arquivo e passa a vincular a ele…
            var f = File(link.filePath);
            var copiar = tipo === "WMF" || temEquacao(f);
            if (copiar) f.copy(destino);
            if (embutido) {
                link.unlink();  // …e volta a incorporar: o documento fica como estava
                f.remove();
            }
            if (!copiar) { res.figuras++; continue; }
            anotarVinculo(originais, "EQ-" + id, link.name);
            fr.objectExportOptions.altTextSourceType = SourceType.SOURCE_CUSTOM;
            fr.objectExportOptions.customAltText = "EQ-" + id;
            maior++;
            res.novas++;
        } catch (e) {
            res.erros.push(link.name + ": " + e.message);
        }
    }
    tmp.remove();
}

// originais/vinculos.txt: EQ-NNNN=<nome do vínculo sem extensão>. O EqPress dá esse nome ao PDF
// novo, e o livro reaproveitado mantém a nomenclatura dos vínculos (FIS_GAB_001.eps → .pdf).
function anotarVinculo(originais, id, nome) {
    var f = File(originais + "/vinculos.txt");
    f.encoding = "UTF-8";
    f.open(f.exists ? "a" : "w");
    f.writeln(id + "=" + String(nome).replace(/\.[^.]+$/, ""));
    f.close();
}

// EPS salvo pelo MathType: a equação vai num comentário %MathType!MTEF!
function temEquacao(f) {
    f.encoding = "BINARY";
    if (!f.open("r")) return false;
    var t = f.read();
    f.close();
    return t.indexOf("%MathType!MTEF!") >= 0;
}

function alt(fr) {
    try { return fr.objectExportOptions.customAltText; } catch (e) { return ""; }
}
