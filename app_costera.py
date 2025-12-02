import math
import numpy as np
import pandas as pd
from pathlib import Path
from io import BytesIO

import streamlit as st
import matplotlib.pyplot as plt

# ==============================
#   CONFIG STREAMLIT
# ==============================
st.set_page_config(page_title="Infraestructura Costera 2060", layout="wide")

st.title("🌊 Modelo de Esfuerzo, Costos y VAC - Infraestructura Costera 2060")


# ============================================================
# 1. PARÁMETROS EDITABLES EN LA INTERFAZ
# ============================================================

st.sidebar.header("⚙️ Parámetros generales")

base_year = st.sidebar.number_input("Año inicial", 2000, 2050, 2025)
end_year = st.sidebar.number_input("Año final", base_year + 1, 2100, 2060)
YEARS = list(range(base_year, end_year + 1))
HORIZON_YEARS = len(YEARS)

# Coberturas finales
st.sidebar.subheader("Cobertura al año final (%)")

bau_cov = st.sidebar.slider("Cobertura BAU 2060 (%)", 0, 100, 50)
ndc_cov = st.sidebar.slider("Cobertura NDC 2060 (%)", 0, 100, 60)
acel_cov = st.sidebar.slider("Cobertura Acelerado 2060 (%)", 0, 100, 70)

# Curva logística: T0 y LOG_K
st.sidebar.subheader("Curvas logísticas (cobertura)")

bau_t0 = st.sidebar.number_input("BAU T0 (punto inflexión)", 2000, 2100, 2040)
ndc_t0 = st.sidebar.number_input("NDC T0 (punto inflexión)", 2000, 2100, 2035)
acel_t0 = st.sidebar.number_input("Acelerado T0 (punto inflexión)", 2000, 2100, 2030)

bau_logk = st.sidebar.number_input("BAU LOG_K", 0.01, 1.0, 0.15)
ndc_logk = st.sidebar.number_input("NDC LOG_K", 0.01, 1.0, 0.20)
acel_logk = st.sidebar.number_input("Acelerado LOG_K", 0.01, 1.0, 0.30)

# Downtime fijo
st.sidebar.subheader("Reducción fija de downtime")
use_fixed_downtime = st.sidebar.checkbox("Usar reducción fija de downtime", True)
fixed_downtime_pct = st.sidebar.slider("Reducción downtime (%)", 0, 100, 30)


# ============================================================
# 2. ARCHIVOS DE ENTRADA (UPLOAD + FALLBACK A data/)
# ============================================================

st.header("📂 Archivos de entrada")

st.markdown(
    "Los archivos están previamente subidos, de todos modos, si existe una actualización de las cadenas de impacto, se pueden subir los archivos actualizados"
)

col_up1, col_up2 = st.columns(2)

with col_up1:
    file_caletas = st.file_uploader(
        "Subir ARCLIM caletas (ARCLIM_caletas_pescadores_costas_caletas.xlsx)",
        type=["xlsx"],
        key="caletas"
    )

with col_up2:
    file_puertos = st.file_uploader(
        "Subir ARCLIM puertos (ARCLIM_puertos_cbit_costas_puertos.xlsx)",
        type=["xlsx"],
        key="puertos"
    )

file_puertos_sup = st.file_uploader(
    "Subir catálogo de puertos con superficie (ARCLIM_puertos_cbit_costas_puertos_con_superficie.xlsx)",
    type=["xlsx"],
    key="puertos_sup"
)

st.markdown(
    """
**
"""
)

st.markdown("---")

DATA_DIR = Path("data")
DEFAULT_CAL_PATH = DATA_DIR / "ARCLIM_caletas_pescadores_costas_caletas.xlsx"
DEFAULT_PUE_PATH = DATA_DIR / "ARCLIM_puertos_cbit_costas_puertos.xlsx"
DEFAULT_PUE_SUP_PATH = DATA_DIR / "ARCLIM_puertos_cbit_costas_puertos_con_superficie.xlsx"


# ============================================================
# 3. CANASTAS HARD Y MIX HARD/MGMT (EDITABLES)
# ============================================================

st.header(" Canastas")

st.markdown("### Canastas HARD (porcentaje de participación, suma = 100% por portafolio)")

hard_measures = ["seawall", "revetment", "breakwater", "groynes", "nourishment", "dunes"]

col_calet, col_puert = st.columns(2)

with col_calet:
    st.subheader("Caletas")
    caletas_basket_inputs = {}
    default_calet = {
        "seawall": 20,
        "revetment": 20,
        "breakwater": 15,
        "groynes": 5,
        "nourishment": 20,
        "dunes": 20,
    }
    for m in hard_measures:
        caletas_basket_inputs[m] = st.number_input(
            f"{m} (%) - Caletas",
            min_value=0.0,
            max_value=100.0,
            value=float(default_calet.get(m, 0)),
            step=1.0,
            key=f"caletas_{m}"
        )
    suma_caletas = sum(caletas_basket_inputs.values())
    st.caption(f"Suma Caletas: {suma_caletas:.1f} %")

with col_puert:
    st.subheader("Puertos estatales")
    puertos_basket_inputs = {}
    default_puertos = {
        "seawall": 30,
        "revetment": 30,
        "breakwater": 20,
        "groynes": 10,
        "nourishment": 5,
        "dunes": 5,
    }
    for m in hard_measures:
        puertos_basket_inputs[m] = st.number_input(
            f"{m} (%) - Puertos",
            min_value=0.0,
            max_value=100.0,
            value=float(default_puertos.get(m, 0)),
            step=1.0,
            key=f"puertos_{m}"
        )
    suma_puertos = sum(puertos_basket_inputs.values())
    st.caption(f"Suma Puertos: {suma_puertos:.1f} %")

if abs(suma_caletas - 100.0) > 1e-6 or abs(suma_puertos - 100.0) > 1e-6:
    st.error("Las canastas HARD deben sumar 100% para Caletas y Puertos. Ajusta los porcentajes.")
    canastas_ok = False
else:
    canastas_ok = True

st.markdown("### 🚢 Mezcla Infraestrcutra / Gestión por escenario y portafolio (Porcentaje de infraestructura, Gestión = 100 - %infraestructura)")

scenios_policies = ["BAU", "NDC", "Acelerado"]
portafolios = ["Caletas", "Puertos estatales"]

mix_hard = {}
default_mix = {
    ("BAU", "Caletas"): 25,
    ("BAU", "Puertos estatales"): 25,
    ("NDC", "Caletas"): 35,
    ("NDC", "Puertos estatales"): 35,
    ("Acelerado", "Caletas"): 70,
    ("Acelerado", "Puertos estatales"): 70,
}

for pol in scenios_policies:
    st.subheader(f"Escenario {pol}")
    cols = st.columns(len(portafolios))
    for i, port in enumerate(portafolios):
        with cols[i]:
            val = default_mix.get((pol, port), 50)
            mix_hard[(pol, port)] = st.slider(
                f"infraestructura % - {port}",
                0, 100, int(val),
                key=f"mix_{pol}_{port}"
            )


# ============================================================
# 4. FUNCIONES (ADAPTADAS DE TUS SCRIPTS)
# ============================================================

PRINT_LOGS = True

def log(msg):
    if PRINT_LOGS:
        print(msg)

def normalize_0_1(s: pd.Series) -> pd.Series:
    s = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan).fillna(0.0)
    vmax = s[s > 0].max()
    if pd.isna(vmax) or vmax <= 0:
        return pd.Series(0.0, index=s.index)
    return (s.clip(lower=0) / vmax)

def find_first_col(df: pd.DataFrame, names):
    for n in names:
        if n in df.columns:
            return n
    low = [c.lower() for c in df.columns]
    for n in names:
        for i, c in enumerate(low):
            if n.lower() in c:
                return df.columns[i]
    return None

CAP_COLNAME_HINTS = ["infraestructuracostera_cbit_ca", "capacidad", "cap_adap", "capacidad_adaptativa"]
CAP_EXPONENT_COL  = "infraestructuracostera_cbit_k"
CAP_DEFAULT_EXP   = 1.0

EXCLUDE_NONPOS_RISK = True
USE_CAP_WEIGHT      = True

def logistic_coverage_traj(years, target, k, t0):
    def g(t):
        return 1.0 / (1.0 + np.exp(-k * (t - t0)))
    vals = np.array([g(y) for y in years], dtype=float)
    if vals[-1] > 0:
        factor = target / vals[-1]
    else:
        factor = 0.0
    cov = vals * factor
    cov = np.clip(cov, 0.0, target)
    return cov

def compute_portafolio(
    df: pd.DataFrame,
    scenario_name: str,
    coverage_target: float,
    downtime_reduction: float,
    name: str,
    id_col: str,
    label_col: str,
    region_col: str,
    comuna_col: str,
    risk_col: str,
    expo_col=None,
    sensi_col=None,
    cap_col=None,
    cap_exp_col=None,
    risk_filter_col=None,
):
    data = df.copy()

    data["risk_raw"] = pd.to_numeric(data[risk_col], errors="coerce").fillna(0.0)
    if EXCLUDE_NONPOS_RISK:
        data = data.loc[data["risk_raw"] > 0].copy()

    data["risk_norm"] = normalize_0_1(data["risk_raw"])

    data["expo"]  = pd.to_numeric(data[expo_col],  errors="coerce").fillna(1.0) if (expo_col  and expo_col  in data.columns) else 1.0
    data["sensi"] = pd.to_numeric(data[sensi_col], errors="coerce").fillna(1.0) if (sensi_col and sensi_col in data.columns) else 1.0

    if USE_CAP_WEIGHT and cap_col and cap_col in data.columns:
        cap_norm = normalize_0_1(data[cap_col])
        kexp = (pd.to_numeric(data.get(cap_exp_col, pd.Series(CAP_DEFAULT_EXP, index=data.index)), errors="coerce")
                .fillna(CAP_DEFAULT_EXP))
        data["cap_factor"] = (1.0 - (cap_norm ** kexp)).clip(0, 1)
    else:
        data["cap_factor"] = 1.0

    data["esfuerzo_proxy"] = data["risk_norm"] * data["expo"] * data["sensi"] * data["cap_factor"]

    if risk_filter_col and risk_filter_col in data.columns:
        rf = pd.to_numeric(data[risk_filter_col], errors="coerce").fillna(0.0)
        elig_mask = rf > 0
    else:
        elig_mask = pd.Series(True, index=data.index)

    data_sorted = data.sort_values(
        by=["esfuerzo_proxy", "risk_norm", "risk_raw"],
        ascending=False
    ).reset_index(drop=True)

    elig_mask_sorted = elig_mask.reindex(data_sorted.index, fill_value=False)
    data_sorted["eligible_cov"] = elig_mask_sorted.astype(bool)

    n_total_elig = int(data_sorted["eligible_cov"].sum())
    target_frac = coverage_target
    n_target = int(math.ceil(target_frac * n_total_elig)) if n_total_elig > 0 else 0
    n_total_sitios = n_total_elig  # para slide

    data_sorted["priorizado"] = 0
    if n_target > 0 and n_total_elig > 0:
        elig_idx = data_sorted.index[data_sorted["eligible_cov"]].tolist()
        selected_idx = elig_idx[:n_target]
        data_sorted.loc[selected_idx, "priorizado"] = 1

    MIX_HARD = 0.0  # mantenido por trazabilidad
    eff_min = eff_mean = eff_max = float(downtime_reduction)

    sel = data_sorted["priorizado"] == 1
    risk_sel = data_sorted.loc[sel, "risk_raw"].sum()
    risk_tot = data_sorted["risk_raw"].sum()

    mitig_min  = risk_sel * eff_min
    mitig_mean = risk_sel * eff_mean
    mitig_max  = risk_sel * eff_max

    pct_min  = (mitig_min  / risk_tot) if risk_tot > 0 else 0.0
    pct_mean = (mitig_mean / risk_tot) if risk_tot > 0 else 0.0
    pct_max  = (mitig_max  / risk_tot) if risk_tot > 0 else 0.0

    keep_cols = [c for c in [id_col, label_col, region_col, comuna_col,
                             risk_col, "expo", "sensi", "cap_factor",
                             "risk_norm", "esfuerzo_proxy", "priorizado", "eligible_cov"]
                 if c in data_sorted.columns]
    prior_table = data_sorted[keep_cols].copy()
    prior_table["escenario"] = scenario_name

    tmp = data_sorted[[region_col, "risk_raw", "priorizado", "eligible_cov"]].copy()
    tmp["riesgo_sel_part"] = tmp["risk_raw"] * tmp["priorizado"]
    tmp["one_elig"] = tmp["eligible_cov"].astype(int)

    by_region = (
        tmp.groupby(region_col, dropna=False)
        .agg(
            total_sitios=("one_elig", "sum"),
            priorizados=("priorizado", "sum"),
            riesgo_total=("risk_raw", "sum"),
            riesgo_sel=("riesgo_sel_part", "sum")
        )
        .reset_index()
    )
    by_region["escenario"] = scenario_name

    resumen = pd.DataFrame([{
        "escenario": scenario_name,
        "portafolio": name,
        "n_total_sitios": n_total_elig,
        "n_objetivo_cobertura": n_target,
        "cobertura_target_frac": target_frac,
        "riesgo_total_pos": float(risk_tot),
        "riesgo_sel": float(risk_sel),
        "mix_hard": MIX_HARD,
        "mix_mgmt": 1.0 - MIX_HARD,
        "eficacia_min_site":  round(eff_min*100, 1),
        "eficacia_mean_site": round(eff_mean*100, 1),
        "eficacia_max_site":  round(eff_max*100, 1),
        "%mitig_min":  round(pct_min*100, 2),
        "%mitig_mean": round(pct_mean*100, 2),
        "%mitig_max":  round(pct_max*100, 2),
    }])

    slide = pd.DataFrame([{
        "Escenario": scenario_name,
        "Portafolio": name,
        "Sitios totales (riesgo>0)": n_total_sitios,
        "Priorizar (cobertura)": n_target,
        "% riesgo/downtime mitigado (min)":  round(pct_min*100, 1),
        "% riesgo/downtime mitigado (prom)": round(pct_mean*100, 1),
        "% riesgo/downtime mitigado (max)":  round(pct_max*100, 1),
        "Eficacia media por sitio (%)": round(eff_mean*100, 1),
        "Cobertura 2060 (%)": round(target_frac*100, 1),
    }])

    return prior_table, by_region, resumen, slide, data_sorted


def run_esfuerzo(
    cal: pd.DataFrame,
    pue: pd.DataFrame,
    years,
    cfg_scenarios,
    downtime_reduction: float
):
    # Detectar columnas
    risk_cal  = "riesgo_Futuro" if "riesgo_Futuro" in cal.columns else (
                "riesgo_Caletas_Futuro" if "riesgo_Caletas_Futuro" in cal.columns else None)
    expo_cal  = "expo_Caletas_Presente" if "expo_Caletas_Presente" in cal.columns else None
    sensi_cal = "sensi_Caletas_Presente" if "sensi_Caletas_Presente" in cal.columns else None
    cap_cal   = find_first_col(cal, CAP_COLNAME_HINTS)
    cap_kcal  = CAP_EXPONENT_COL if CAP_EXPONENT_COL in cal.columns else None

    assert risk_cal is not None, "No se encontró la columna de riesgo futuro en caletas."

    if "ind_sensiCierre_Puerto" in pue.columns:
        risk_pue = "ind_sensiCierre_Puerto"
    else:
        cand_list = ["riesgo_Puerto_Futuro", "infraestructuracostera_cbit_riesgo_norm"]
        risk_pue = next((c for c in cand_list if c in pue.columns), None)
    expo_pue  = "expo_Puerto_Presente" if "expo_Puerto_Presente" in pue.columns else None
    sensi_pue = "sensi_Puerto_Presente" if "sensi_Puerto_Presente" in pue.columns else None
    cap_pue   = find_first_col(pue, CAP_COLNAME_HINTS)
    cap_kpue  = CAP_EXPONENT_COL if CAP_EXPONENT_COL in pue.columns else None
    risk_filter_pue = "infraestructuracostera_cbit_riesgo_norm" if "infraestructuracostera_cbit_riesgo_norm" in pue.columns else None

    assert risk_pue is not None, "No se encontró indicador de riesgo futuro en puertos."

    SCENARIOS = ["BAU_2060", "NDC_2060", "Acelerado_2060"]

    slides_total   = []
    res_total      = []
    cal_prior_tabs = {}
    cal_reg_tabs   = {}
    cal_all_tabs   = {}
    pue_prior_tabs = {}
    pue_reg_tabs   = {}
    pue_all_tabs   = {}

    traj_by = {}
    n_total_by = {}

    for scen in SCENARIOS:
        cfg = cfg_scenarios[scen]
        log(f">>> Escenario: {scen}")

        # Caletas
        cal_prior, cal_region, cal_resumen, cal_slide, cal_sorted = compute_portafolio(
            cal, scen, cfg["COVERAGE_TARGET"], downtime_reduction,
            name="Caletas",
            id_col="Unnamed: 0" if "Unnamed: 0" in cal.columns else cal.columns[0],
            label_col="NOM_CALETA" if "NOM_CALETA" in cal.columns else (cal.columns[1] if cal.shape[1]>1 else "NOMBRE"),
            region_col="REGION" if "REGION" in cal.columns else "Region",
            comuna_col="NOM_COMUNA" if "NOM_COMUNA" in cal.columns else "Comuna",
            risk_col=risk_cal, expo_col=expo_cal, sensi_col=sensi_cal,
            cap_col=cap_cal, cap_exp_col=cap_kcal,
            risk_filter_col=None
        )

        # Puertos estatales
        pue_prior, pue_region, pue_resumen, pue_slide, pue_sorted = compute_portafolio(
            pue, scen, cfg["COVERAGE_TARGET"], downtime_reduction,
            name="Puertos estatales",
            id_col="Unnamed: 0" if "Unnamed: 0" in pue.columns else pue.columns[0],
            label_col="NOM_Puerto" if "NOM_Puerto" in pue.columns else (pue.columns[1] if pue.shape[1]>1 else "NOMBRE"),
            region_col="REGION" if "REGION" in pue.columns else "Region",
            comuna_col="NOM_COMUNA" if "NOM_COMUNA" in pue.columns else "Comuna",
            risk_col=risk_pue, expo_col=expo_pue, sensi_col=sensi_pue,
            cap_col=cap_pue, cap_exp_col=cap_kpue,
            risk_filter_col=risk_filter_pue
        )

        if risk_pue in pue_prior.columns:
            pue_prior.rename(columns={risk_pue: "horas_cierre_raw"}, inplace=True)
        if risk_pue in pue_sorted.columns:
            pue_sorted.rename(columns={risk_pue: "horas_cierre_raw"}, inplace=True)

        slides_total  += [cal_slide, pue_slide]
        res_total     += [cal_resumen, pue_resumen]

        cal_prior_tabs[scen] = cal_prior
        cal_reg_tabs[scen]   = cal_region
        cal_all_tabs[scen]   = cal_sorted

        pue_prior_tabs[scen] = pue_prior
        pue_reg_tabs[scen]   = pue_region
        pue_all_tabs[scen]   = pue_sorted

    slide_total   = pd.concat(slides_total, ignore_index=True)
    resumen_total = pd.concat(res_total,   ignore_index=True)

    # Trayectorias logísticas
    for scen in SCENARIOS:
        cfg = cfg_scenarios[scen]
        for portafolio in ["Caletas", "Puertos estatales"]:
            mask = (resumen_total["escenario"] == scen) & (resumen_total["portafolio"] == portafolio)
            if not mask.any():
                continue
            row = resumen_total.loc[mask].iloc[0]
            n_total = int(row["n_total_sitios"])
            cov_traj = logistic_coverage_traj(
                years,
                cfg["COVERAGE_TARGET"],
                cfg["LOG_K"],
                cfg.get("T0", (years[0] + years[-1])/2.0)
            )
            traj_by[(scen, portafolio)] = cov_traj
            n_total_by[(scen, portafolio)] = n_total

    # Ajuste BAU <= NDC <= Acelerado
    for portafolio in ["Caletas", "Puertos estatales"]:
        key_b = ("BAU_2060", portafolio)
        key_n = ("NDC_2060", portafolio)
        key_a = ("Acelerado_2060", portafolio)
        if (key_b in traj_by) and (key_n in traj_by) and (key_a in traj_by):
            cov_B = traj_by[key_b].copy()
            cov_N = traj_by[key_n].copy()
            cov_A = traj_by[key_a].copy()
            for i in range(len(years)):
                if cov_B[i] > cov_N[i]:
                    cov_N[i] = cov_B[i]
                if cov_A[i] < cov_N[i]:
                    cov_A[i] = cov_N[i]
            traj_by[key_b] = cov_B
            traj_by[key_n] = cov_N
            traj_by[key_a] = cov_A

    traj_rows = []
    for (scen, portafolio), cov_traj in traj_by.items():
        n_total = n_total_by.get((scen, portafolio), 0)
        for year, cov_frac in zip(years, cov_traj):
            n_sites_year = int(math.ceil(cov_frac * n_total)) if n_total > 0 else 0
            traj_rows.append({
                "escenario": scen,
                "Portafolio": portafolio,
                "Year": year,
                "Cobertura_frac": cov_frac,
                "Cobertura_%": cov_frac * 100.0,
                "Sitios_totales_riesgo>0": n_total,
                "Sitios_acumulados": n_sites_year,
            })

    trayectorias_df = pd.DataFrame(traj_rows)

    # Construcción de comparador
    comparador = (slide_total
                  .pivot_table(index=["Escenario","Portafolio"],
                               values=["% riesgo/downtime mitigado (prom)","Cobertura 2060 (%)","Eficacia media por sitio (%)"],
                               aggfunc="first")
                  .reset_index()
                  .sort_values(["Portafolio","Escenario"]))

    return (slide_total, resumen_total, comparador,
            trayectorias_df,
            cal_prior_tabs, cal_reg_tabs, cal_all_tabs,
            pue_prior_tabs, pue_reg_tabs, pue_all_tabs)


# ================== COSTOS (RESUMIDO PARA INTERFAZ) ==================

COSTOS_HARD = {
    "seawall": {
        "moneda": "USD_per_m",
        "capex": {"min": 5000, "mean": 8000, "max": 15000},
        "ciclos": [ {"cada_anios": 10, "frac_capex": 0.10} ],
    },
    "revetment": {
        "moneda": "USD_per_m",
        "capex": {"min": 3000, "mean": 6000, "max": 10000},
        "ciclos": [ {"cada_anios": 12, "frac_capex": 0.08} ],
    },
    "breakwater": {
        "moneda": "USD_per_m",
        "capex": {"min": 20000, "mean": 40000, "max": 200000},
        "ciclos": [ {"cada_anios": 15, "frac_capex": 0.10} ],
    },
    "groynes": {
        "moneda": "USD_per_m",
        "capex": {"min": 1200, "mean": 4000, "max": 6000},
        "ciclos": [ {"cada_anios": 20, "frac_capex": 0.15} ],
    },
    "nourishment": {
        "moneda": "GBP_per_m3",
        "capex": {"min": 3, "mean": 7, "max": 11},
        "dosificacion_m3_por_m": 100.0,
        "ciclos": [ {"cada_anios": 7, "frac_capex": 1.00} ],
        "ancho_W": "W_NOURL"
    },
    "dunes": {
        "moneda": "USD_per_m",
        "capex": {"min": 80, "mean": 110, "max": 140},
        "opex_usd_per_m_per_year": {"min": 3, "mean": 12, "max": 25},
        "ciclos": [ {"cada_anios": 5, "frac_capex": 0.10} ],
        "ancho_W": 100
    },
}

W_HARD  = 100.0
W_DUNES = 100.0
W_NOURL = 100.0

USD_CLP = 966.3
GBP_USD = 1.27
GBP_CLP = GBP_USD * USD_CLP
DISCOUNT_R = 0.055

CALETA_DATA = pd.DataFrame({
    "nro": [1,2,3,4,5,6,7,8,9,10],
    "embarcaciones": [26,23,224,24,26,19,221,19,61,15],
    "superficie": [1.1,1.7,11.2,0.8,0.38,1.7,1.8,2.3,0.39,12.0],
    "frente":      [248,240,581,205,140,350,120,259,68,890],
})
CALETA_SUPERFICIE_SCALE = 10_000.0

USE_BOOTSTRAP_CALETAS = True
N_MONTECARLO = 0  # desactivo MC en esta versión interfaz
RNG_SEED = 42
rng = np.random.default_rng(RNG_SEED)

def gbp_to_clp(x): return x * GBP_CLP
def usd_to_clp(x): return x * USD_CLP
def clp_to_usd(x): return (x / USD_CLP) if USD_CLP else np.nan
def per_m_or_m3_to_per_m2(value_per_m, W): return value_per_m / W

def calc_unit_costs_m2(cost_scen="mean"):
    rows = []
    for m, spec in COSTOS_HARD.items():
        moneda = spec["moneda"]
        W = W_HARD
        if spec.get("ancho_W") == "W_DUNES": W = W_DUNES
        if spec.get("ancho_W") == "W_NOURL": W = W_NOURL

        if moneda == "GBP_per_m":
            capex_per_m_clp = gbp_to_clp(spec["capex"][cost_scen])
            capex_m2_clp = per_m_or_m3_to_per_m2(capex_per_m_clp, W)
            opex_m2_year_clp = 100

        elif moneda == "GBP_per_m3":
            dosif = spec.get("dosificacion_m3_por_m", 0.0)
            capex_per_m_clp = gbp_to_clp(spec["capex"][cost_scen] * dosif)
            capex_m2_clp = per_m_or_m3_to_per_m2(capex_per_m_clp, W)
            opex_m2_year_clp = 100

        elif moneda == "USD_per_m":
            capex_per_m_clp = usd_to_clp(spec["capex"][cost_scen])
            capex_m2_clp = per_m_or_m3_to_per_m2(capex_per_m_clp, W)
            opex_usd_m_year = spec.get("opex_usd_per_m_per_year", {}).get(cost_scen, 0.0)
            opex_m2_year_clp = per_m_or_m3_to_per_m2(usd_to_clp(opex_usd_m_year), W)
        else:
            raise ValueError(f"Moneda no soportada para {m}: {moneda}")

        rows.append({
            "medida": m,
            "cost_scenario": cost_scen,
            "W_m": W,
            "capex_CLP_per_m2": capex_m2_clp,
            "opex_CLP_per_m2_year": opex_m2_year_clp
        })
    return pd.DataFrame(rows)

def basket_costs_m2(unit_df, basket, cost_scen="mean"):
    df = unit_df[unit_df["cost_scenario"] == cost_scen]
    capex = 0.0
    opex  = 0.0
    ciclos = []
    for medida, peso in basket.items():
        if peso <= 0: 
            continue
        row = df[df["medida"] == medida].iloc[0]
        capex += peso * row["capex_CLP_per_m2"]
        opex  += peso * row["opex_CLP_per_m2_year"]
        for c in COSTOS_HARD[medida].get("ciclos", []):
            ciclos.append({"cada_anios": c["cada_anios"], "frac_capex": c["frac_capex"], "peso": peso})
    return capex, opex, ciclos

def pv_annual_coeff(T, r):
    t = np.arange(1, T+1)
    return np.sum(1.0 / ((1.0 + r) ** t))

def pv_cycles_coeff(ciclos, r, T):
    total = 0.0
    for c in ciclos:
        cada = int(c["cada_anios"])
        frac = float(c["frac_capex"])
        peso = float(c["peso"])
        if cada <= 0:
            continue
        K = (T - 1) // cada
        if K <= 0:
            continue
        ks = np.arange(1, K+1)
        total += np.sum((frac * peso) / ((1.0 + r) ** (ks * cada + 1)))
    return total

def per_m2_coeffs(cost_scen, unit_df, basket, r, T):
    hard_capex_m2, hard_opex_m2_year, hard_ciclos = basket_costs_m2(unit_df, basket, cost_scen)
    pv_annual = pv_annual_coeff(T, r)
    pv_cycles = pv_cycles_coeff(hard_ciclos, r, T) * hard_capex_m2
    pv_hard_per_m2 = hard_capex_m2 + hard_opex_m2_year * pv_annual + pv_cycles

    mgmt_capex_m2 = 5000.0
    mgmt_opex_m2_year = {"min": 1000.0, "mean": 2000.0, "max": 3000.0}[cost_scen]
    pv_mgmt_per_m2  = mgmt_capex_m2 + mgmt_opex_m2_year * pv_annual

    return {
        "hard": {"pv": pv_hard_per_m2, "capex": hard_capex_m2,
                 "opex_year": hard_opex_m2_year, "ciclos": hard_ciclos},
        "mgmt": {"pv": pv_mgmt_per_m2,  "capex": mgmt_capex_m2,
                 "opex_year": mgmt_opex_m2_year}
    }

def build_flows(policy_scen, subportafolio_name, area_m2, capex_m2, opex_m2_year, ciclos, base_year, end_year):
    years = list(range(base_year, end_year + 1))
    recs = []
    for y in years:
        capex = capex_m2 * area_m2 if y == base_year else 0.0
        opex  = opex_m2_year * area_m2
        for c in ciclos:
            if (y - base_year) > 0 and ((y - base_year) % c["cada_anios"] == 0):
                opex += capex_m2 * c["frac_capex"] * c["peso"] * area_m2
        total = capex + opex
        recs.append({
            "policy_scenario": policy_scen,
            "Portafolio": subportafolio_name,
            "Year": y,
            "CAPEX_CLP": capex,
            "OPEX_CLP": opex,
            "TOTAL_CLP": total,
            "CAPEX_USD": clp_to_usd(capex),
            "OPEX_USD":  clp_to_usd(opex),
            "TOTAL_USD": clp_to_usd(total),
        })
    return pd.DataFrame(recs)

def mgmt_eff_factor(policy_name: str) -> float:
    key = policy_name
    if key == "BAU":
        return 1.0 / 0.8
    if key == "NDC":
        return 1.0 / 0.9
    if key == "Acelerado":
        return 1.0
    return 1.0

def run_costos(
    resumen_total: pd.DataFrame,
    slide_total: pd.DataFrame,
    puertos_sup_df: pd.DataFrame,
    basket_caletas: dict,
    basket_puertos: dict,
    mix_hard_ui: dict,
    base_year: int,
    end_year: int
):
    policy_map = {
        "BAU": "BAU_2060",
        "NDC": "NDC_2060",
        "Acelerado": "Acelerado_2060"
    }
    unit_cost_df = calc_unit_costs_m2("mean")

    assert "NOM_Puerto" in puertos_sup_df.columns, "Falta NOM_Puerto en catálogo de superficie"
    assert "superficie" in puertos_sup_df.columns, "Falta superficie (ha) en catálogo de superficie"
    puertos_sup_df["Superficie_ha"] = pd.to_numeric(puertos_sup_df["superficie"], errors="coerce")
    puertos_sup_df["Superficie_m2"] = puertos_sup_df["Superficie_ha"] * 10000.0
    mean_puerto_area = float(puertos_sup_df["Superficie_m2"].mean()) if not puertos_sup_df["Superficie_m2"].isna().all() else 0.0

    flows_all = []
    resumen_rows = []

    for pol in ["BAU", "NDC", "Acelerado"]:
        scen_name = policy_map[pol]
        for port in ["Caletas", "Puertos estatales"]:
            mask = (resumen_total["escenario"] == scen_name) & (resumen_total["portafolio"] == port)
            if not mask.any():
                continue
            row = resumen_total.loc[mask].iloc[0]
            N_sites = int(row["n_objetivo_cobertura"])

            # área total
            if port == "Caletas":
                if USE_BOOTSTRAP_CALETAS and N_sites > 0:
                    pool_m2 = (CALETA_DATA["superficie"].values.astype(float) * CALETA_SUPERFICIE_SCALE)
                    counts = rng.multinomial(N_sites, [1/len(pool_m2)]*len(pool_m2))
                    area_total = float(np.dot(counts, pool_m2))
                else:
                    area_total = float(N_sites * 20000.0)
            else:
                area_total = float(N_sites * mean_puerto_area)

            # canasta
            if port == "Caletas":
                basket_pct = basket_caletas
            else:
                basket_pct = basket_puertos

            basket = {k: v/100.0 for k, v in basket_pct.items()}

            mixH = mix_hard_ui[(pol, port)] / 100.0
            mixM = 1.0 - mixH

            per_m2 = per_m2_coeffs("mean", unit_cost_df, basket, DISCOUNT_R, end_year - base_year + 1)
            hard_capex_m2      = per_m2["hard"]["capex"]
            hard_opex_m2_year  = per_m2["hard"]["opex_year"]
            hard_ciclos        = per_m2["hard"]["ciclos"]

            mgmt_capex_m2      = per_m2["mgmt"]["capex"]
            mgmt_opex_m2_year  = per_m2["mgmt"]["opex_year"]

            f_mgmt = mgmt_eff_factor(pol)
            mgmt_capex_m2     *= f_mgmt
            mgmt_opex_m2_year *= f_mgmt

            area_hard = area_total * mixH
            area_mgmt = area_total * mixM

            fl_hard = build_flows(pol, f"{port} - HARD", area_hard, hard_capex_m2, hard_opex_m2_year, hard_ciclos, base_year, end_year)
            fl_mgmt = build_flows(pol, f"{port} - MGMT", area_mgmt, mgmt_capex_m2, mgmt_opex_m2_year, [], base_year, end_year)

            flows_all += [fl_hard, fl_mgmt]

            total_pv_clp = 0.0
            for df in [fl_hard, fl_mgmt]:
                for _, rr in df.iterrows():
                    y = int(rr["Year"])
                    t = (y - base_year) + 1
                    total_pv_clp += rr["OPEX_CLP"] / ((1 + DISCOUNT_R) ** t)
                    if y == base_year:
                        total_pv_clp += rr["CAPEX_CLP"]

            total_pv_usd = clp_to_usd(total_pv_clp)
            total_nom_clp = fl_hard["TOTAL_CLP"].sum() + fl_mgmt["TOTAL_CLP"].sum()
            total_nom_usd = clp_to_usd(total_nom_clp)

            resumen_rows.append({
                "policy_scenario": pol,
                "portafolio": port,
                "sitios": N_sites,
                "area_total_m2": area_total,
                "VP_total_CLP": round(total_pv_clp, 0),
                "VP_total_USD": round(total_pv_usd, 2),
                "TOTAL_nominal_CLP": round(total_nom_clp, 0),
                "TOTAL_nominal_USD": round(total_nom_usd, 2),
                "mix_hard": mixH, "mix_mgmt": mixM,
            })

    df_flows   = pd.concat(flows_all, ignore_index=True) if flows_all else pd.DataFrame()
    df_resumen = pd.DataFrame(resumen_rows)

    slide_rows = []
    for _, r in df_resumen.iterrows():
        slide_rows.append({
            "Policy": r["policy_scenario"],
            "Portafolio": r["portafolio"],
            "Sitios priorizados": r["sitios"],
            "Área (m2)": r["area_total_m2"],
            "TOTAL VP (CLP)": r["VP_total_CLP"],
            "TOTAL VP (USD)": r["VP_total_USD"],
        })
    df_slide = pd.DataFrame(slide_rows)

    return df_flows, df_resumen, df_slide


# ================== VAC (a partir de df_flows) ==================

def run_vac(df_flows: pd.DataFrame, base_year: int, end_year: int):

    DISCOUNT_R_local = DISCOUNT_R

    def pv_amount(year, amount):
        t = (year - base_year) + 1
        return amount / ((1 + DISCOUNT_R_local) ** t)

    flows = df_flows.copy()
    flows["Policy"] = flows["policy_scenario"]

    flows["CAPEX_PV_CLP"] = flows.apply(lambda r: pv_amount(int(r["Year"]), float(r["CAPEX_CLP"])), axis=1)
    flows["OPEX_PV_CLP"]  = flows.apply(lambda r: pv_amount(int(r["Year"]), float(r["OPEX_CLP"])),  axis=1)
    flows["TOTAL_PV_CLP"] = flows["CAPEX_PV_CLP"] + flows["OPEX_PV_CLP"]

    flows["CAPEX_PV_USD"] = flows["CAPEX_PV_CLP"] / USD_CLP
    flows["OPEX_PV_USD"]  = flows["OPEX_PV_CLP"]  / USD_CLP
    flows["TOTAL_PV_USD"] = flows["TOTAL_PV_CLP"] / USD_CLP

    vac_summary = (flows
                   .groupby("Policy", as_index=False)[["CAPEX_PV_USD","OPEX_PV_USD","TOTAL_PV_USD"]]
                   .sum())
    vac_summary["VAC_CAPEX_MMUSD"] = vac_summary["CAPEX_PV_USD"] / 1e6
    vac_summary["VAC_OPEX_MMUSD"]  = vac_summary["OPEX_PV_USD"]  / 1e6
    vac_summary["VAC_TOTAL_MMUSD"] = vac_summary["TOTAL_PV_USD"] / 1e6
    vac_summary = vac_summary[["Policy","VAC_CAPEX_MMUSD","VAC_OPEX_MMUSD","VAC_TOTAL_MMUSD"]].sort_values("Policy")

    def sheet_for(policy, objeto_prefix):
        df = flows[(flows["Policy"]==policy) & (flows["Portafolio"].str.startswith(objeto_prefix))] \
             .groupby("Year", as_index=False)[["CAPEX_PV_USD","OPEX_PV_USD","TOTAL_PV_USD"]].sum()
        if df.empty:
            return pd.DataFrame(columns=["Year","VAC_CAPEX_MMUSD","VAC_OPEX_MMUSD","VAC_TOTAL_MMUSD"])
        df["VAC_CAPEX_MMUSD"] = df["CAPEX_PV_USD"] / 1e6
        df["VAC_OPEX_MMUSD"]  = df["OPEX_PV_USD"]  / 1e6
        df["VAC_TOTAL_MMUSD"] = df["TOTAL_PV_USD"] / 1e6
        df = df[["Year","VAC_CAPEX_MMUSD","VAC_OPEX_MMUSD","VAC_TOTAL_MMUSD"]].sort_values("Year")
        return df

    sheets = {
        "VAC_MMUSD_por_escenario": vac_summary,
        "Caletas_BAU_MMUSD":       sheet_for("BAU", "Caletas"),
        "Puertos_BAU_MMUSD":       sheet_for("BAU", "Puertos estatales"),
        "Caletas_NDC_MMUSD":       sheet_for("NDC", "Caletas"),
        "Puertos_NDC_MMUSD":       sheet_for("NDC", "Puertos estatales"),
        "Caletas_Acelerado_MMUSD": sheet_for("Acelerado", "Caletas"),
        "Puertos_Acelerado_MMUSD": sheet_for("Acelerado", "Puertos estatales"),
    }

    return vac_summary, sheets


# ============================================================
# 5. BOTÓN PARA EJECUTAR TODO
# ============================================================

st.markdown("---")
run_button = st.button("▶️ Ejecutar modelo completo")

if run_button:

    # ===== Cargar caletas =====
    if file_caletas is not None:
        cal_df = pd.read_excel(file_caletas, sheet_name="DATOS")
    else:
        if not DEFAULT_CAL_PATH.exists():
            st.error("No se encontró archivo de caletas. Sube uno o deja el archivo en data/.")
            st.stop()
        cal_df = pd.read_excel(DEFAULT_CAL_PATH, sheet_name="DATOS")

    # ===== Cargar puertos =====
    if file_puertos is not None:
        pue_df = pd.read_excel(file_puertos, sheet_name="DATOS")
    else:
        if not DEFAULT_PUE_PATH.exists():
            st.error("No se encontró archivo de puertos. Sube uno o deja el archivo en data/.")
            st.stop()
        pue_df = pd.read_excel(DEFAULT_PUE_PATH, sheet_name="DATOS")

    # ===== Cargar catálogo de superficie =====
    if file_puertos_sup is not None:
        pu_sup_df = pd.read_excel(file_puertos_sup, sheet_name="DATOS")
    else:
        if not DEFAULT_PUE_SUP_PATH.exists():
            st.error("No se encontró el catálogo de superficie de puertos. Sube uno o deja el archivo en data/.")
            st.stop()
        pu_sup_df = pd.read_excel(DEFAULT_PUE_SUP_PATH, sheet_name="DATOS")

    if not canastas_ok:
        st.stop()

    # CFG de escenarios desde interfaz
    CFG = {
        "BAU_2060": {
            "COVERAGE_TARGET": bau_cov/100.0,
            "LOG_K": bau_logk,
            "T0": bau_t0,
        },
        "NDC_2060": {
            "COVERAGE_TARGET": ndc_cov/100.0,
            "LOG_K": ndc_logk,
            "T0": ndc_t0,
        },
        "Acelerado_2060": {
            "COVERAGE_TARGET": acel_cov/100.0,
            "LOG_K": acel_logk,
            "T0": acel_t0,
        }
    }

    downtime_reduction = fixed_downtime_pct/100.0 if use_fixed_downtime else 0.30

    st.success("Archivos cargados y parámetros configurados. Ejecutando esfuerzo de adaptación...")

    (slide_total, resumen_total, comparador,
     trayectorias_df,
     cal_prior_tabs, cal_reg_tabs, cal_all_tabs,
     pue_prior_tabs, pue_reg_tabs, pue_all_tabs) = run_esfuerzo(
        cal_df, pue_df, YEARS, CFG, downtime_reduction
    )

    st.subheader("📊 Resumen de escenarios (esfuerzo / mitigación)")
    st.dataframe(comparador, use_container_width=True)

    # ================== GRÁFICOS DE TRAYECTORIAS ==================
    st.subheader("📈 Trayectorias de cobertura (%) y sitios acumulados")

    def plot_cobertura_lineas(df_traj, portafolio):
        dfp = df_traj[df_traj["Portafolio"] == portafolio].copy()
        fig, ax = plt.subplots(figsize=(7,4))
        for esc, label in [("BAU_2060","Tendencial"),("NDC_2060","Intermedio"),("Acelerado_2060","Acelerado")]:
            dfe = dfp[dfp["escenario"] == esc].sort_values("Year")
            if dfe.empty:
                continue
            ax.plot(dfe["Year"], dfe["Cobertura_%"], label=label, linewidth=2)
        ax.set_title(f"Trayectoria de cobertura ({portafolio})")
        ax.set_xlabel("Año")
        ax.set_ylabel("Cobertura (%)")
        ax.grid(True, alpha=0.3)
        ax.legend()
        st.pyplot(fig)

    def plot_sitios_barras(df_traj, portafolio):
        dfp = df_traj[df_traj["Portafolio"] == portafolio].copy()
        if dfp.empty:
            return
        years = sorted(dfp["Year"].unique())
        x = np.arange(len(years))
        fig, ax = plt.subplots(figsize=(8,4))
        width = 0.25
        offsets = [-width, 0, width]
        escs = [("BAU_2060","Tendencial"),("NDC_2060","Intermedio"),("Acelerado_2060","Acelerado")]
        for i, (esc, label) in enumerate(escs):
            dfe = dfp[dfp["escenario"] == esc].set_index("Year")
            vals = [dfe.loc[y,"Sitios_acumulados"] if y in dfe.index else 0 for y in years]
            ax.bar(x+offsets[i], vals, width, label=label)
        ax.set_xticks(x)
        ax.set_xticklabels(years, rotation=45)
        ax.set_ylabel("Sitios acumulados")
        ax.set_title(f"Cobertura acumulada de sitios ({portafolio})")
        ax.grid(True, axis="y", alpha=0.3)
        ax.legend()
        st.pyplot(fig)

    col_g1, col_g2 = st.columns(2)
    with col_g1:
        plot_cobertura_lineas(trayectorias_df, "Caletas")
    with col_g2:
        plot_cobertura_lineas(trayectorias_df, "Puertos estatales")

    col_g3, col_g4 = st.columns(2)
    with col_g3:
        plot_sitios_barras(trayectorias_df, "Caletas")
    with col_g4:
        plot_sitios_barras(trayectorias_df, "Puertos estatales")

    # ================== EXPORTAR ESFUERZO A EXCEL (para descarga) ==================
    st.subheader("💾 Descargar Excel de esfuerzo (priorización y trayectorias)")

    buf_esfuerzo = BytesIO()
    with pd.ExcelWriter(buf_esfuerzo, engine="openpyxl") as w:
        slide_total.to_excel(w, sheet_name="00_slide_resumen", index=False)
        resumen_total.to_excel(w, sheet_name="01_resumen_detalle", index=False)
        comparador.to_excel(w, sheet_name="02_comparador_esc", index=False)
        trayectorias_df.to_excel(w, sheet_name="03_trayectoria_cobertura", index=False)
        for scen, suf in [("BAU_2060","BAU"),("NDC_2060","NDC"),("Acelerado_2060","Acel")]:
            cal_prior_tabs[scen].to_excel(w, sheet_name=f"caletas_prior_{suf}", index=False)
            cal_reg_tabs[scen].to_excel(w,   sheet_name=f"caletas_region_{suf}", index=False)
            cal_all_tabs[scen].to_excel(w,   sheet_name=f"caletas_todas_{suf}", index=False)
            pue_prior_tabs[scen].to_excel(w, sheet_name=f"puertos_prior_{suf}", index=False)
            pue_reg_tabs[scen].to_excel(w,   sheet_name=f"puertos_region_{suf}", index=False)
            pue_all_tabs[scen].to_excel(w,   sheet_name=f"puertos_todos_{suf}", index=False)
    buf_esfuerzo.seek(0)

    st.download_button(
        "⬇️ Descargar EA_costera_priorizacion_escenarios_2060.xlsx",
        data=buf_esfuerzo.getvalue(),
        file_name="EA_costera_priorizacion_escenarios_2060.xlsx"
    )

    # ================== COSTOS ==================
    st.markdown("---")
    st.subheader("💰 Cálculo de costos")

    df_flows, df_resumen_costos, df_slide_costos = run_costos(
        resumen_total,
        slide_total,
        pu_sup_df,
        caletas_basket_inputs,
        puertos_basket_inputs,
        mix_hard,
        base_year,
        end_year
    )

    st.write("Resumen de costos por escenario y portafolio (VP y total nominal):")
    st.dataframe(df_resumen_costos, use_container_width=True)

    buf_costos = BytesIO()
    with pd.ExcelWriter(buf_costos, engine="openpyxl") as w:
        df_resumen_costos.to_excel(w, sheet_name="02_costos_carteras", index=False)
        df_slide_costos.to_excel(w,   sheet_name="03_slide_costos",   index=False)
        if not df_flows.empty:
            df_flows.to_excel(w, sheet_name="20_flujos_anuales", index=False)
    buf_costos.seek(0)

    st.download_button(
        "⬇️ Descargar EA_costera_costos_2060.xlsx",
        data=buf_costos.getvalue(),
        file_name="EA_costera_costos_2060.xlsx"
    )

    # ================== VAC ==================
    st.markdown("---")
    st.subheader("📉 Valor Actualizado de Costos (VAC)")

    vac_summary, vac_sheets = run_vac(df_flows, base_year, end_year)

    st.write("Tabla VAC_resumen_escenarios (MMUSD):")
    st.dataframe(vac_summary, use_container_width=True)

    buf_vac = BytesIO()
    with pd.ExcelWriter(buf_vac, engine="openpyxl") as w:
        for sh, dfout in vac_sheets.items():
            dfout.to_excel(w, sheet_name=sh, index=False)
    buf_vac.seek(0)

    st.download_button(
        "⬇️ Descargar VAC_resumen_escenarios.xlsx",
        data=buf_vac.getvalue(),
        file_name="VAC_resumen_escenarios.xlsx"
    )

    st.success("Modelo ejecutado completo: esfuerzo, trayectorias, costos y VAC.")
