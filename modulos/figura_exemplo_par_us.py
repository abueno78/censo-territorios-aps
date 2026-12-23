"""Figura de exemplo do artigo: duas US vizinhas de Porto Alegre.

Exemplos do artigo:
  python modulos/figura_exemplo_par_us.py "US Vila Fátima" "US Mato Sampaio" vf_ms VF MS
  python modulos/figura_exemplo_par_us.py "US Esmeralda" "US Herdeiros" es_he ES HE

Compara três formas de levar os dados do Censo 2022 aos territórios das duas
unidades de saúde vizinhas:

  A. Setor inteiro (sem o método): cada setor censitário vai inteiro para a US
     que contém o seu centroide. É a prática mais comum quando não há
     ferramenta de geoprocessamento.
  B. Ponderação por área (interpolação areal simples): o setor é dividido pela
     fração da sua área dentro de cada território.
  C. Método do projeto (CNEFE): o setor é dividido pela fração dos seus
     endereços do CNEFE dentro de cada território (fatores em
     data/composicao_com_hrsl.csv). Contagens do próprio CNEFE (endereços,
     apartamentos, estabelecimentos) são feitas ponto a ponto dentro do
     polígono do território, como em agrega_territorio.py.

Saídas em outputs/figuras/ (<p> = prefixo):
  figura_<p>_metodos.png (600 dpi), .pdf e .svg
  tabela_<p>_metodos.csv e .md
  setores_<p>_fatores.csv (fator de cada setor nos três cenários)

Uso:
    python modulos/figura_exemplo_par_us.py "<US 1>" "<US 2>" <prefixo> <sigla1> <sigla2>
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg
from agrega_territorio import calcular_renda_winsorizada

import geopandas as gpd
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, FancyArrow
from matplotlib.lines import Line2D

warnings.filterwarnings("ignore", category=UserWarning)

VF, MS = "US Vila Fátima", "US Mato Sampaio"   # padrão; trocados por argumentos
SIG = {VF: "VF", MS: "MS"}
ALVO = [VF, MS]
COR = {VF: "#f47230", MS: "#257de0"}       # slots 2 e 1 da paleta validada


def configurar(us1, us2, sig1, sig2):
    global VF, MS, ALVO, COR, SIG
    VF, MS = us1, us2
    ALVO = [VF, MS]
    COR = {VF: "#f47230", MS: "#257de0"}
    SIG = {VF: sig1, MS: sig2}


def nome(u):
    return u.replace("US ", "").replace("CF ", "")
COR_OUTRA = "#d9d9d9"
TXT, TXT2 = "#191919", "#666666"
SAIDA = cfg.OUTPUTS / "figuras"


# ─── Dados ──────────────────────────────────────────────────────────────────

def carregar():
    us = (gpd.read_file(cfg.KMZ_US, driver="KML")
          .rename(columns={"Name": "US"})[["US", "geometry"]]
          .to_crs(cfg.EPSG_UTM))
    us["geometry"] = us.geometry.buffer(0)
    tr = gpd.read_file(cfg.TRACTS_GPKG).to_crs(cfg.EPSG_UTM)
    tr["CD_SETOR"] = tr["code_tract"].astype("int64").astype(str)
    tr = tr[["CD_SETOR", "geometry"]]

    comp = pd.read_csv(cfg.DATA / "composicao_com_hrsl.csv", dtype={"CD_SETOR": str})
    comp["fator_proporcao"] = pd.to_numeric(comp["fator_proporcao"], errors="coerce")
    comp = comp.rename(columns={"Unidade de Saúde": "US"})[["US", "CD_SETOR", "fator_proporcao"]]

    banco = pd.read_csv(cfg.BANCO_SETORES, dtype=str, low_memory=False)
    banco["CD_SETOR"] = banco["CD_SETOR"].str.strip()

    cnefe = pd.read_parquet(cfg.CNEFE_CSV)
    for c in ("LATITUDE", "LONGITUDE"):
        cnefe[c] = pd.to_numeric(cnefe[c], errors="coerce")
    cnefe["COD_ESPECIE"] = pd.to_numeric(cnefe["COD_ESPECIE"], errors="coerce").fillna(0).astype(int)
    cnefe["COD_TIPO_ESPECI"] = pd.to_numeric(cnefe["COD_TIPO_ESPECI"], errors="coerce").fillna(0).astype(int)
    pts = gpd.GeoDataFrame(
        cnefe, geometry=gpd.points_from_xy(cnefe["LONGITUDE"], cnefe["LATITUDE"]),
        crs=f"EPSG:{cfg.EPSG_GEO}").to_crs(cfg.EPSG_UTM)
    return us, tr, comp, banco, pts


def setores_do_estudo(us, tr, comp):
    """Setores com fator CNEFE > 0 para VF/MS ou que tocam os dois territórios."""
    alvo = us[us.US.isin(ALVO)].union_all()
    toca = tr[tr.intersection(alvo).area > 1.0].CD_SETOR
    pelo_comp = comp[comp.US.isin(ALVO) & (comp.fator_proporcao > 0)].CD_SETOR
    return tr[tr.CD_SETOR.isin(set(toca) | set(pelo_comp))].copy()


def fatores_setor_inteiro(st, us):
    cen = st.copy()
    cen["geometry"] = st.geometry.centroid
    j = gpd.sjoin(cen, us, how="left", predicate="within").drop_duplicates("CD_SETOR")
    # centroide fora de qualquer território: vai para o de maior interseção
    sem = j.US.isna()
    if sem.any():
        inter = gpd.overlay(st[st.CD_SETOR.isin(j.loc[sem, "CD_SETOR"])], us, how="intersection")
        inter["a"] = inter.area
        maior = inter.sort_values("a").drop_duplicates("CD_SETOR", keep="last").set_index("CD_SETOR").US
        j.loc[sem, "US"] = j.loc[sem, "CD_SETOR"].map(maior)
    return j[["CD_SETOR", "US"]].dropna().assign(fator_proporcao=1.0)


def fatores_area(st, us):
    inter = gpd.overlay(st, us, how="intersection")
    inter["a"] = inter.area
    inter["fator_proporcao"] = inter["a"] / inter.groupby("CD_SETOR")["a"].transform("sum")
    return inter[["CD_SETOR", "US", "fator_proporcao"]]


# ─── Indicadores ────────────────────────────────────────────────────────────

def num(df, cols):
    return df[cols].apply(pd.to_numeric, errors="coerce").fillna(0)


def indicadores(fat, banco, cnefe_setor, cnefe_us, df_renda, cenario):
    """fat: CD_SETOR, US, fator_proporcao (apenas US de interesse)."""
    f = fat[fat.US.isin(ALVO) & (fat.fator_proporcao > 0)]
    b = banco.set_index("CD_SETOR")
    m = f.join(b, on="CD_SETOR")
    w = m["fator_proporcao"]
    v = lambda *cs: num(m, list(cs)).sum(axis=1) * w
    m["pop"] = v("v0001")
    m["dppo"] = v("V00001")
    m["crian04"] = v("V01009", "V01020")
    m["idoso60"] = v("V01018", "V01019", "V01029", "V01030")
    m["pp"] = v("V01318", "V01320")
    m["raca"] = v("V01317", "V01318", "V01319", "V01320", "V01321")
    m["pop_fav"] = m["pop"] * (pd.to_numeric(m["CD_TIPO"], errors="coerce") == 1)
    m["inteiro"] = (w >= 0.999).astype(int)
    m["dividido"] = (w < 0.999).astype(int)
    g = m.groupby("US")
    out = pd.DataFrame({
        "pop": g["pop"].sum(),
        "n_setores": g.size(),
        "n_setores_inteiros": g["inteiro"].sum(),
        "n_setores_divididos": g["dividido"].sum(),
        "dppo": g["dppo"].sum(),
        "crian04": g["crian04"].sum(),
        "idoso60": g["idoso60"].sum(),
        "pct_pretos_pardos": g["pp"].sum() / g["raca"].sum() * 100,
        "pct_pop_favela": g["pop_fav"].sum() / g["pop"].sum() * 100,
    })
    ren = calcular_renda_winsorizada(f.rename(columns={"US": "Unidade de Saúde"}), df_renda)
    out["renda_media_resp"] = ren.set_index("Unidade de Saúde")["renda_media_winsor"]

    cols_cn = ["n_enderecos", "n_domic_part", "n_apartamentos", "n_est_outras", "n_est_ensino",
               "n_est_saude", "n_est_religiosos"]
    if cnefe_us is None:  # cenários A e B: contagens do setor × fator
        mc = f.merge(cnefe_setor, on="CD_SETOR", how="left").fillna(0)
        for c in cols_cn:
            out[c] = (mc[c] * mc["fator_proporcao"]).groupby(mc["US"]).sum()
    else:                 # cenário C: ponto a ponto no polígono
        for c in cols_cn:
            out[c] = cnefe_us[c]
    out.insert(0, "cenario", cenario)
    return out.reset_index().rename(columns={"index": "US"})


def contagens_cnefe(pts, chave):
    g = pts.groupby(chave)
    return pd.DataFrame({
        "n_enderecos": g.size(),
        "n_domic_part": g["COD_ESPECIE"].apply(lambda s: (s == 1).sum()),
        "n_apartamentos": g["COD_TIPO_ESPECI"].apply(lambda s: (s == 103).sum()),
        "n_est_outras": g["COD_ESPECIE"].apply(lambda s: (s == 6).sum()),
        "n_est_ensino": g["COD_ESPECIE"].apply(lambda s: (s == 4).sum()),
        "n_est_saude": g["COD_ESPECIE"].apply(lambda s: (s == 5).sum()),
        "n_est_religiosos": g["COD_ESPECIE"].apply(lambda s: (s == 8).sum()),
    })


# ─── Figura ─────────────────────────────────────────────────────────────────

def barra_escala(ax, x0, y0, metros=250):
    h = metros * 0.036
    ax.add_patch(plt.Rectangle((x0, y0), metros / 2, h, fc=TXT, ec=TXT, lw=0.6))
    ax.add_patch(plt.Rectangle((x0 + metros / 2, y0), metros / 2, h, fc="white", ec=TXT, lw=0.6))
    rot = (lambda v: f"{v / 1000:g} km") if metros >= 2000 else (lambda v: f"{v:g} m")
    for d, t in ((0, "0"), (metros / 2, f"{metros / 2:g}" if metros < 2000 else f"{metros / 2000:g}"),
                 (metros, rot(metros))):
        ax.text(x0 + d, y0 + h * 1.8, t, ha="center", va="bottom", fontsize=6.5, color=TXT)


def norte(ax, x, y, esc=1.0):
    ax.add_patch(FancyArrow(x, y, 0, 110 * esc, width=10 * esc, head_width=50 * esc,
                            head_length=55 * esc, length_includes_head=True, fc=TXT, ec=TXT))
    ax.text(x, y + 125 * esc, "N", ha="center", va="bottom", fontsize=8, color=TXT, weight="bold")


H_TIT, H_LEG = 0.42, 1.30


def extensao(us):
    xmin, ymin, xmax, ymax = us[us.US.isin(ALVO)].total_bounds
    pad = 180
    return (xmin - pad, xmax + pad, ymin - pad, ymax + pad)


def altura(ext, rotulo=None):
    """Altura (pol.) de um exemplo com largura de 7,1 pol."""
    return 3.48 * (ext[3] - ext[2]) / (ext[1] - ext[0]) + H_TIT + H_LEG + (0.26 if rotulo else 0)


def desenhar(st, us, fat_A, fat_C, pts_div, banco_pop, saida_base=None, fig=None,
             letras=("A", "B"), rotulo=None):
    alvo = us[us.US.isin(ALVO)]
    ext = extensao(us)
    vizinhas = us[~us.US.isin(ALVO) & us.intersects(
        gpd.GeoSeries.from_xy([ext[0], ext[1]], [ext[2], ext[3]], crs=us.crs).union_all().envelope)]
    from shapely.geometry import box
    caixa = box(ext[0], ext[2], ext[1], ext[3])
    fundo = gpd.read_file(cfg.TRACTS_GPKG).to_crs(cfg.EPSG_UTM)
    fundo = fundo[fundo.intersects(caixa)]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
    # altura ajustada à proporção do recorte (largura fixa de 7,1 pol.)
    fig_h, h_tit, h_leg = altura(ext, rotulo), H_TIT + (0.26 if rotulo else 0), H_LEG
    if fig is None:
        fig = plt.figure(figsize=(7.1, fig_h))
    if rotulo:
        fig.text(0.01, 1 - 0.05 / fig_h, rotulo, fontsize=8.5, weight="bold", color=TXT, va="top")
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.01, right=0.99, top=1 - h_tit / fig_h, bottom=h_leg / fig_h,
                        wspace=0.04)

    titulos = [f"{letras[0]}. Sem o método: setor inteiro para a US\nque contém o seu centroide",
               f"{letras[1]}. Com o método: setor dividido pela\nproporção de endereços do CNEFE"]

    # cores por setor
    a_us = fat_A.set_index("CD_SETOR").US
    c_main = (fat_C.sort_values("fator_proporcao").drop_duplicates("CD_SETOR", keep="last")
              .set_index("CD_SETOR"))
    divididos = set(fat_C[(fat_C.fator_proporcao < 0.999) & (fat_C.fator_proporcao > 0)
                          & fat_C.US.isin(ALVO)].CD_SETOR)

    # setores divididos entre as duas US (numerados nos dois painéis)
    piv = fat_C[fat_C.US.isin(ALVO)].pivot_table(index="CD_SETOR", columns="US",
                                                 values="fator_proporcao", aggfunc="sum").fillna(0)
    fronteira = piv[(piv.get(VF, 0) > 0) & (piv.get(MS, 0) > 0)]
    fronteira = fronteira.join(st.set_index("CD_SETOR").geometry)
    fronteira["rp"] = gpd.GeoSeries(fronteira.geometry, crs=st.crs).representative_point()
    fronteira = fronteira.sort_values("rp", key=lambda g: -gpd.GeoSeries(g).x)
    fronteira["n"] = range(1, len(fronteira) + 1)

    for k, ax in enumerate(axes):
        fundo.boundary.plot(ax=ax, color="#bdbdbd", lw=0.3, zorder=1)
        s = st.copy()
        if k == 0:
            s["cor"] = s.CD_SETOR.map(a_us).map(COR).fillna(COR_OUTRA)
            s.plot(ax=ax, color=s["cor"], alpha=0.45, edgecolor="white", lw=0.6, zorder=2)
            st.centroid.plot(ax=ax, color=TXT, markersize=3, zorder=6)
        else:
            inteiros = s[~s.CD_SETOR.isin(divididos)].copy()
            inteiros["cor"] = inteiros.CD_SETOR.map(c_main.US).map(COR).fillna(COR_OUTRA)
            inteiros.plot(ax=ax, color=inteiros["cor"], alpha=0.45, edgecolor="white", lw=0.6, zorder=2)
            dv = s[s.CD_SETOR.isin(divididos)]
            dv.plot(ax=ax, facecolor="white", edgecolor="#a6a6a6", hatch="////", lw=0.4, zorder=2)
            for u in (MS, VF):
                pts_div[pts_div.US_ponto == u].plot(ax=ax, color=COR[u], markersize=1.4, lw=0, zorder=5)
        gpd.GeoSeries(fronteira.geometry, crs=st.crs).boundary.plot(ax=ax, color=TXT, lw=0.9, zorder=6)
        for _, r in fronteira.iterrows():
            ax.text(r.rp.x, r.rp.y, str(r.n), ha="center", va="center", fontsize=6.5, color=TXT,
                    weight="bold", zorder=9,
                    bbox=dict(boxstyle="circle,pad=0.18", fc="white", ec=TXT, lw=0.5))
        vizinhas.boundary.plot(ax=ax, color="#8c8c8c", lw=0.6, ls=(0, (3, 2)), zorder=3)
        for u in ALVO:
            alvo[alvo.US == u].boundary.plot(ax=ax, color=COR[u], lw=1.8, zorder=4)
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
        ax.set_aspect("equal"); ax.set_axis_off()
        ax.set_title(titulos[k], fontsize=8, color=TXT, loc="left", pad=4)
        larg = ext[1] - ext[0]
        m_esc = min((250, 500, 1000, 2000, 5000), key=lambda v: abs(v - larg / 5))
        barra_escala(ax, ext[0] + larg * 0.025, ext[2] + (ext[3] - ext[2]) * 0.035, m_esc)
        esc = larg / 2700
        norte(ax, ext[1] - larg * 0.04, ext[2] + (ext[3] - ext[2]) * 0.035, esc)

    # chave dos setores numerados, sob os mapas
    pop = pd.to_numeric(banco_pop, errors="coerce")
    linhas = []
    for _, r in fronteira.iterrows():
        cd = r.name
        dest = nome(a_us[cd]) if a_us.get(cd) in ALVO else "outra US"
        linhas.append(f"{r.n}  {int(pop.get(cd, 0))} hab.   {letras[0]}: {dest}   "
                      f"{letras[1]}: {SIG[VF]} {r[VF]*100:.0f}% · {SIG[MS]} {r[MS]*100:.0f}%")
    fig.text(0.56, (h_leg - 0.06) / fig_h, "Setores na divisa das duas US (contorno preto)\n"
             f"{SIG[VF]} = {nome(VF)}; {SIG[MS]} = {nome(MS)}\n" + "\n".join(linhas),
             fontsize=6.3, color=TXT, va="top", linespacing=1.35)

    leg = [
        Line2D([0], [0], color=COR[VF], lw=2, label=f"Limite {VF}"),
        Line2D([0], [0], color=COR[MS], lw=2, label=f"Limite {MS}"),
        Line2D([0], [0], color="#8c8c8c", lw=0.8, ls=(0, (3, 2)), label="Outros territórios de US"),
        Patch(fc=COR[VF], alpha=0.45, ec="white", label=f"Setor atribuído a {nome(VF)}"),
        Patch(fc=COR[MS], alpha=0.45, ec="white", label=f"Setor atribuído a {nome(MS)}"),
        Patch(fc=COR_OUTRA, alpha=0.45, ec="white", label="Setor atribuído a outra US"),
        Patch(fc="white", ec="#a6a6a6", hatch="////", label=f"Setor dividido ({letras[1]})"),
        Line2D([0], [0], marker="o", ls="", color=TXT, ms=2.5, label=f"Centroide do setor ({letras[0]})"),
        Line2D([0], [0], marker="o", ls="", color=COR[VF], ms=2.5,
               label=f"Endereço CNEFE em setor dividido,\ndentro de {nome(VF)} ({letras[1]})"),
        Line2D([0], [0], marker="o", ls="", color=COR[MS], ms=2.5,
               label=f"Endereço CNEFE em setor dividido,\ndentro de {nome(MS)} ({letras[1]})"),
    ]
    fig.legend(handles=leg, loc="lower left", ncol=2, frameon=False, fontsize=6.5,
               handlelength=1.6, columnspacing=1.2, bbox_to_anchor=(0.0, 0.0))
    if saida_base is not None:
        for ext_ in ("png", "pdf", "svg"):
            kw = {"dpi": 600} if ext_ == "png" else {}
            fig.savefig(f"{saida_base}.{ext_}", **kw, facecolor="white")
        plt.close(fig)


# ─── Tabela em Markdown ─────────────────────────────────────────────────────

LINHAS_MD = [
    ("População (hab.)", "pop", 0), ("Setores censitários (n)", "n_setores", 0),
    ("  inteiros", "n_setores_inteiros", 0), ("  divididos", "n_setores_divididos", 0),
    ("Domicílios particulares permanentes ocupados", "dppo", 0),
    ("Crianças de 0 a 4 anos", "crian04", 0), ("Pessoas com 60 anos ou mais", "idoso60", 0),
    ("Pretos e pardos (%)", "pct_pretos_pardos", 1),
    ("População em favela/comunidade urbana (%)", "pct_pop_favela", 1),
    ("Renda média do responsável (R$)", "renda_media_resp", 0),
    ("Endereços CNEFE", "n_enderecos", 0), ("Domicílios particulares CNEFE", "n_domic_part", 0),
    ("Apartamentos CNEFE", "n_apartamentos", 0),
    ("Estab. de outras finalidades (comércio e serviços)", "n_est_outras", 0),
    ("Estab. de ensino", "n_est_ensino", 0), ("Estab. de saúde", "n_est_saude", 0),
    ("Estab. religiosos", "n_est_religiosos", 0),
]


def _br(x, d):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tabela_md(tab, fs, destino):
    cab = ["Indicador"]
    for u in ALVO:
        s = SIG[u]
        cab += [f"{s}: setor inteiro", f"{s}: área", f"{s}: CNEFE", f"{s}: dif. A x C"]
    out = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    for rot, c, d in LINHAS_MD:
        cel = [rot]
        for u in ALVO:
            g = tab[tab.US == u].set_index("cenario")[c]
            a, b, cc = g["A_setor_inteiro"], g["B_area"], g["C_cnefe"]
            if c.startswith("pct"):
                dif = _br(a - cc, 1) + " p.p."
                dif = ("+" if a - cc >= 0 else "") + dif
            elif c.startswith("n_setores"):
                dif = f"{a - cc:+.0f}"
            else:
                dif = (("+" if a >= cc else "") + _br((a - cc) / cc * 100, 1) + "%") if cc else "–"
            cel += [_br(a, d), _br(b, d), _br(cc, d), dif]
        out.append("| " + " | ".join(cel) + " |")
    for rot, col in (("População, Grade Estatística 2022 (referência)", "pop_grade2022"),
                     ("População, HRSL 2018 (referência independente)", "pop_hrsl")):
        cel = [rot]
        for u in ALVO:
            cel += [_br(tab[tab.US == u][col].iloc[0], 0), "", "", ""]
        out.append("| " + " | ".join(cel) + " |")
    f = fs[fs.US.isin(ALVO)].copy()
    f["d"] = (f["A"] - f["C"]) * f["pop_setor"]
    bruto = f.groupby("US")["d"].apply(lambda x: x.abs().sum())
    liq = f.groupby("US")["d"].sum()
    nota = "; ".join(f"{nome(u)} {_br(bruto[u], 0)} hab. (saldo {liq[u]:+.0f})" for u in ALVO)
    out += ["", "Notas: A = setor inteiro para a US que contém o centroide; B = ponderação por área; "
            "C = método do projeto (fator CNEFE de data/composicao_com_hrsl.csv; contagens CNEFE feitas "
            "ponto a ponto no polígono, como em agrega_territorio.py). Dif. A x C = (A − C)/C, ou diferença "
            "em pontos percentuais para proporções. Soma das diferenças de população por setor entre A e C: "
            + nota + ". Gerado por modulos/figura_exemplo_par_us.py."]
    Path(destino).write_text("\n".join(out) + "\n", encoding="utf-8")


# ─── Principal ──────────────────────────────────────────────────────────────

def principal(prefixo="vf_ms"):
    SAIDA.mkdir(parents=True, exist_ok=True)
    dados = carregar()
    r = calcular_par(*dados, prefixo)
    desenhar(*r["desenho"], SAIDA / f"figura_{prefixo}_metodos")
    print(r["tab"].T.to_string())


def calcular_par(us, tr, comp, banco, pts, prefixo):
    st = setores_do_estudo(us, tr, comp)
    print(f"{len(st)} setores no estudo")

    fat_A = fatores_setor_inteiro(st, us)
    fat_B = fatores_area(st, us)
    fat_C = comp[comp.CD_SETOR.isin(st.CD_SETOR)].copy()

    # CNEFE por setor (A, B) e por território (C, como no pipeline)
    p_st = gpd.sjoin(pts, st, predicate="within", how="inner").drop(columns="index_right")
    cn_setor = contagens_cnefe(p_st, "CD_SETOR").reset_index()
    p_us = gpd.sjoin(pts, us[us.US.isin(ALVO)], predicate="within", how="inner")
    p_us = p_us.drop_duplicates("COD_UNICO_ENDERECO")
    cn_us = contagens_cnefe(p_us, "US")

    df_renda = banco[["CD_SETOR", "V06001", "V06004", "V06005", "V06006"]].copy()
    tab = pd.concat([
        indicadores(fat_A, banco, cn_setor, None, df_renda, "A_setor_inteiro"),
        indicadores(fat_B, banco, cn_setor, None, df_renda, "B_area"),
        indicadores(fat_C, banco, cn_setor, cn_us, df_renda, "C_cnefe"),
    ], ignore_index=True)

    val = pd.read_csv(cfg.DATA / "validacao_tripla_por_us.csv")
    val = val[val["Unidade de Saúde"].isin(ALVO)].set_index("Unidade de Saúde")
    tab["pop_grade2022"] = tab.US.map(val.pop_grade2022)
    tab["pop_hrsl"] = tab.US.map(val.pop_hrsl)
    tab.to_csv(SAIDA / f"tabela_{prefixo}_metodos.csv", index=False)

    # fatores por setor nos três cenários
    fs = (fat_A.assign(cenario="A").pipe(lambda d: pd.concat([d, fat_B.assign(cenario="B"),
                                                              fat_C.assign(cenario="C")]))
          .pivot_table(index=["CD_SETOR", "US"], columns="cenario", values="fator_proporcao",
                       aggfunc="sum").fillna(0).reset_index())
    pop = pd.to_numeric(banco.set_index("CD_SETOR").v0001, errors="coerce")
    fs["pop_setor"] = fs.CD_SETOR.map(pop)
    fs.to_csv(SAIDA / f"setores_{prefixo}_fatores.csv", index=False)

    # pontos CNEFE dos setores divididos, com a US do ponto
    div = set(fat_C[(fat_C.fator_proporcao < 0.999) & fat_C.US.isin(ALVO)].CD_SETOR)
    pd_ = p_st[p_st.CD_SETOR.isin(div)].drop(columns=["index_right"], errors="ignore")
    pd_ = gpd.sjoin(pd_, us.rename(columns={"US": "US_ponto"}), predicate="within", how="left")
    pd_ = pd_.drop_duplicates("COD_UNICO_ENDERECO")
    tabela_md(tab, fs, SAIDA / f"tabela_{prefixo}_metodos.md")
    return {"tab": tab, "fs": fs,
            "desenho": (st, us, fat_A, fat_C, pd_, banco.set_index("CD_SETOR").v0001)}


if __name__ == "__main__":
    if len(sys.argv) == 6:
        configurar(sys.argv[1], sys.argv[2], sys.argv[4], sys.argv[5])
        principal(sys.argv[3])
    else:
        principal()
