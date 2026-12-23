"""Figura e tabela dos dois exemplos de aplicação do artigo (seção Resultados).

Exemplo 1: US Vila Fátima x US Mato Sampaio (Distrito Sanitário Leste), área urbana densa.
Exemplo 2: US Esmeralda x US Herdeiros (Distrito Sanitário Lomba do Pinheiro), área periurbana.

Saídas em outputs/figuras/:
  figura_exemplos_artigo.png (600 dpi), .pdf e .svg  (painéis A-D)
  tabela_exemplos_artigo.md                           (Tabela do artigo)
  e, para cada par, as saídas de figura_exemplo_par_us.py (tabela completa e fatores).

Uso:
    python modulos/figura_exemplos_artigo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figura_exemplo_par_us as F

import matplotlib.pyplot as plt

PARES = [
    ("US Vila Fátima", "US Mato Sampaio", "vf_ms", "VF", "MS",
     "Exemplo 1. US Vila Fátima e US Mato Sampaio (Distrito Sanitário Leste)", ("A", "B")),
    ("US Esmeralda", "US Herdeiros", "es_he", "ES", "HE",
     "Exemplo 2. US Esmeralda e US Herdeiros (Distrito Sanitário Lomba do Pinheiro)", ("C", "D")),
]

LINHAS = [
    ("População (hab.)", "pop", 0, "pct"),
    ("Setores censitários (n)", "n_setores", 0, "abs"),
    ("Setores divididos (n)", "n_setores_divididos", 0, "abs"),
    ("Domicílios particulares permanentes ocupados", "dppo", 0, "pct"),
    ("Crianças de 0 a 4 anos", "crian04", 0, "pct"),
    ("Pessoas com 60 anos ou mais", "idoso60", 0, "pct"),
    ("População em favela ou comunidade urbana (%)", "pct_pop_favela", 1, "pp"),
    ("Renda média do responsável (R$)", "renda_media_resp", 0, "pct"),
    ("Endereços (CNEFE)", "n_enderecos", 0, "pct"),
    ("Apartamentos (CNEFE)", "n_apartamentos", 0, "pct"),
    ("Estabelecimentos de comércio e serviços (CNEFE)", "n_est_outras", 0, "pct"),
]


def celula(a, c, d, tipo):
    br = F._br
    if tipo == "pct":
        dif = (("+" if a >= c else "") + br((a - c) / c * 100, 1) + "%") if c else "–"
    elif tipo == "pp":
        dif = ("+" if a >= c else "") + br(a - c, 1) + " p.p."
    else:
        dif = f"{a - c:+.0f}"
    return f"{br(a, d)} / {br(c, d)} ({dif})"


def principal():
    F.SAIDA.mkdir(parents=True, exist_ok=True)
    dados = F.carregar()
    res, alturas = [], []
    for us1, us2, pref, s1, s2, rot, let in PARES:
        F.configurar(us1, us2, s1, s2)
        r = F.calcular_par(*dados, pref)
        r["ext"] = F.extensao(dados[0])
        alturas.append(F.altura(r["ext"], rot))
        res.append(r)

    fig = plt.figure(figsize=(7.1, sum(alturas)))
    sub = fig.subfigures(len(PARES), 1, height_ratios=alturas, hspace=0)
    for (us1, us2, pref, s1, s2, rot, let), r, sf in zip(PARES, res, sub):
        F.configurar(us1, us2, s1, s2)
        F.desenhar(*r["desenho"], fig=sf, letras=let, rotulo=rot)
    base = F.SAIDA / "figura_exemplos_artigo"
    for ext in ("png", "pdf", "svg"):
        fig.savefig(f"{base}.{ext}", **({"dpi": 600} if ext == "png" else {}), facecolor="white")
    plt.close(fig)

    # Tabela do artigo: "setor inteiro / CNEFE (diferença)"
    cab, cols = ["Indicador"], []
    for (us1, us2, *_), r in zip(PARES, res):
        for u in (us1, us2):
            cab.append(F.nome(u))
            cols.append((r["tab"], u))
    out = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    for rot, c, d, tipo in LINHAS:
        cel = [rot]
        for tab, u in cols:
            g = tab[tab.US == u].set_index("cenario")[c]
            cel.append(celula(g["A_setor_inteiro"], g["C_cnefe"], d, tipo))
        out.append("| " + " | ".join(cel) + " |")
    for rot, c in (("População na Grade Estatística 2022", "pop_grade2022"),
                   ("População na HRSL 2018", "pop_hrsl")):
        out.append("| " + " | ".join([rot] + [F._br(t[t.US == u][c].iloc[0], 0) for t, u in cols]) + " |")
    # soma das diferenças por setor
    linha = ["Soma das diferenças de população por setor, A x C (hab.)"]
    for (us1, us2, *_), r in zip(PARES, res):
        f = r["fs"]
        for u in (us1, us2):
            g = f[f.US == u]
            linha.append(F._br(((g.A - g.C) * g.pop_setor).abs().sum(), 0))
    out.append("| " + " | ".join(linha) + " |")
    (F.SAIDA / "tabela_exemplos_artigo.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    principal()
