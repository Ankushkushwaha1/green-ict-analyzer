import re
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from energy import FIELDS, energy_use, saving_percent, suited_values
from file_reader import read_rows, sample_csv, sample_docx
from i18n import LANGUAGES, translator
from value_finder import find_values

# ---------- Language and form values ----------
# The form lives in st.session_state, so a file can fill it and a language change keeps it.
for field, (default, _, _) in FIELDS.items():
    st.session_state[field] = st.session_state.get(field, default)
st.session_state["lang"] = st.session_state.get("lang", "en")

t = translator(st.session_state["lang"])
st.set_page_config(page_title=t("app_title"), page_icon="🌿", layout="wide")

# ---------- Styling helpers ----------
css = (Path(__file__).parent / "assets" / "style.css").read_text(encoding="utf-8")
# Streamlit's own words in the upload box are English only, so the style sheet swaps them.
css += f':root{{ --browse:"{t("import_browse")}"; --drop:"{t("import_drop")}"; }}'
if not t("app_title")[0].isascii():  # joined scripts need more height and no gaps between letters
    css += ".stApp *{ letter-spacing:0 !important; } .card .lbl{ font-size:.88rem; }"
    css += ".hero h1, .sec h2, .card .val{ line-height:1.35 !important; }"
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

CLAY, MOSS = "#C2623A", "#4F7D3A"


def section(num, title, sub=""):
    st.markdown(
        f'<div class="sec"><div class="num">{num}</div><h2>{title}</h2></div>'
        + (f'<p class="sec-sub">{sub}</p>' if sub else ""),
        unsafe_allow_html=True,
    )


def card(label, value, unit="", tone=""):
    return (
        f'<div class="card {tone}"><div class="lbl">{label}</div>'
        f'<div class="val">{value}<span class="unit">{unit}</span></div></div>'
    )


def show(col, *args, **kwargs):
    col.markdown(card(*args, **kwargs), unsafe_allow_html=True)


def number(field, place=st, **options):
    """Number box for one value of the form."""
    _, low, high = FIELDS[field]
    return place.number_input(t(field), min_value=low, max_value=high, key=field, **options)


# ---------- Hero ----------
st.markdown(
    f"""
<div class="hero">
  <span class="tag">{t("hero_tag")}</span>
  <h1>{escape(t("hero_title")).replace(chr(10), "<br>")}</h1>
  <p>{t("hero_text")}</p>
  <div class="pills"><span>📶 {t("pill_wifi")}</span><span>📱 {t("pill_mobile")}</span><span>🖥️ {t("pill_lab")}</span><span>🌍 {t("pill_carbon")}</span></div>
  <svg viewBox="0 0 200 200" fill="#C9D86B"><path d="M100 10C40 40 20 110 60 170c10 14 30 22 50 18 50-10 80-60 70-110-2-26-30-60-80-68zm-6 40c4 40 6 80-14 120-2 4-8 2-6-3 14-36 12-76 20-117z"/></svg>
</div>
""",
    unsafe_allow_html=True,
)

# ---------- Sidebar ----------
st.sidebar.selectbox(
    f"🌐 {t('language')}", list(LANGUAGES), format_func=lambda code: LANGUAGES[code]["name"], key="lang"
)

st.sidebar.markdown(f"## 🌿 {t('side_electricity')}")
emission_factor = number("emission_factor", st.sidebar, step=0.01)

st.sidebar.markdown(f"## 📡 {t('side_network')}")
number("wifi_power", st.sidebar)
number("four_g_intensity", st.sidebar, format="%.4f")
number("five_g_intensity", st.sidebar, format="%.4f")
number("fibre_intensity", st.sidebar, format="%.4f")


# ---------- Values from a file ----------
@st.cache_data(show_spinner=False)
def read_plan(name, data):
    return find_values(read_rows(name, data))


@st.cache_data(show_spinner=False)
def sample_files(lang):
    return sample_csv(translator(lang)), sample_docx(translator(lang))


def use_values(values, file_id):
    """Button click: put the values from the file into the form."""
    st.session_state.update(values)
    st.session_state["filled_from"] = file_id


def plain(value):
    return f"{value:,.4f}".rstrip("0").rstrip(".")


def as_text(text):
    """Text from a file, so that signs like * or $ in it are shown and not used as formatting."""
    return re.sub(r"([^\w\s])", r"\\\1", text)


def show_plan(file):
    """Show what was found in a file and what was worked out, with a button to use it."""
    safe_name = as_text(file.name)
    try:
        plan = read_plan(file.name, file.getvalue())
    except Exception:  # a damaged, protected or wrongly named file can fail in many ways
        st.error(t("import_error", file=safe_name))
        return
    if not (plan.found or plan.targets or plan.has_actions):
        st.warning(t("import_none", file=safe_name))
        return

    form = {field: st.session_state[field] for field in FIELDS}
    given = {field: reading.value for field, reading in plan.found.items()}
    targets = {area: reading.value for area, reading in plan.targets.items()}
    values, reasons = suited_values(form, given, targets)

    rows, kept = "", []
    order = list(FIELDS)
    order.insert(order.index("five_g_share") + 1, "fibre_share")
    for field in order:
        if field in plan.found:
            number_shown, tone, source = given[field], "file", t("from_file")
            why = f"“{escape(plan.found[field].line)}”"
            if field in plan.repeated:
                why += f"<br><b>{t('import_repeated')}</b>"
        elif field in reasons:
            key, details = reasons[field]
            number_shown, tone, source = values[field], "plan", t("worked_out")
            why = t(key, **{k: plain(v) for k, v in details.items() if v is not None})
        else:
            if field in FIELDS:
                kept.append(f"{t(field)} = {plain(values[field])}")
            continue
        rows += (
            f'<tr><td>{t(field)}</td><td class="n">{plain(number_shown)}</td>'
            f'<td><span class="src {tone}">{source}</span></td><td>{why}</td></tr>'
        )

    st.markdown(f"**{t('import_found', file=safe_name, found=len(given), suited=len(reasons))}**")
    st.markdown(
        f'<div class="found"><table><tr><th>{t("col_item")}</th><th class="n">{t("col_value")}</th>'
        f'<th>{t("col_source")}</th><th>{t("col_why")}</th></tr>{rows}</table></div>',
        unsafe_allow_html=True,
    )

    if "all" in targets:
        reached = saving_percent(values)
        numbers = {"target": plain(targets["all"]), "saving": f"{reached:.1f}"}
        if reached >= targets["all"]:
            st.success(t("target_met", **numbers))
        else:
            st.warning(t("target_missed", **numbers))
    shares = [given[f] for f in ("four_g_share", "five_g_share", "fibre_share") if f in given]
    if len(shares) == 3 and abs(sum(shares) - 100) > 1 or sum(shares) > 100:
        st.warning(t("import_shares", total=plain(sum(shares))))

    st.button(t("import_apply"), type="primary", on_click=use_values, args=(values, file.file_id))
    if st.session_state.get("filled_from") == file.file_id:
        st.success(t("import_applied", file=safe_name))
    if plan.unused:
        with st.expander(t("import_unused", count=len(plan.unused)), expanded=len(plan.unused) <= 3):
            st.markdown("\n".join(f"- {as_text(line)}" for line in plan.unused))
    if kept:
        st.caption(t("import_kept", items="; ".join(kept)))


section("📄", t("import_title"), t("import_sub"))
upload_col, sample_col = st.columns([1.7, 1])
with upload_col:
    uploaded = st.file_uploader(t("import_upload"), type=["csv", "docx", "doc"], key="plan_file")
with sample_col:
    st.markdown(t("import_sample"))
    csv_file, word_file = sample_files(st.session_state["lang"])
    csv_col, word_col = st.columns(2)
    csv_col.download_button(f"⬇ {t('import_sample_csv')}", csv_file, "green-ict-sample.csv", width="stretch")
    word_col.download_button(f"⬇ {t('import_sample_word')}", word_file, "green-ict-sample.docx", width="stretch")
if uploaded:
    show_plan(uploaded)

# ---------- Calculation ----------
form = {field: st.session_state[field] for field in FIELDS}
use = energy_use(form)
saved = {area: before - after for area, (before, after) in use.items()}

# ---------- 1. WiFi ----------
section(1, t("wifi_title"), t("wifi_sub"))

c1, c2, c3, c4 = st.columns([1, 1, 1, 1.2])
number("routers", c1)
number("wifi_hours", c2)
number("wifi_off_hours", c3)
show(c4, t("wifi_saved"), f"{saved['wifi']:.3f}", "kWh", "good")

# ---------- 2. Mobile ----------
section(2, t("mobile_title"), t("mobile_sub"))

m_left, m_right = st.columns([1.3, 1])
with m_left:
    number("mobile_data")
    four_g_share = st.slider(t("four_g_share"), 0, 100, key="four_g_share")
    five_g_share = st.slider(t("five_g_share"), 0, 100, key="five_g_share")

fibre_share = 100 - four_g_share - five_g_share
if fibre_share < 0:
    st.warning(t("share_warning"))
    st.stop()

with m_right:
    show(st, t("fibre_share"), f"{fibre_share}", "%", "gold")
    st.write("")
    show(st, t("mobile_saved"), f"{saved['mobile']:.3f}", "kWh", "good")

st.caption(t("mobile_note"))

# ---------- 3. Lab ----------
section(3, t("lab_title"), t("lab_sub"))

col1, col2, col3 = st.columns(3)
with col1:
    number("computers")
    number("computer_power")
with col2:
    active_hours = number("active_hours")
    idle_hours = number("idle_hours")
with col3:
    number("sleep_power")
    sleep_hours = number("sleep_hours")

if active_hours + idle_hours > 24 or sleep_hours > idle_hours:
    st.error(t("lab_error"))
    st.stop()

show(st, t("lab_saved"), f"{saved['lab']:.3f}", "kWh", "good")

# ---------- 4. Overall ----------
section(4, t("total_title"), t("total_sub"))

total_before = sum(before for before, _ in use.values())
total_after = sum(after for _, after in use.values())
energy_saved = total_before - total_after

carbon_before = total_before * emission_factor
carbon_after = total_after * emission_factor
carbon_saved = carbon_before - carbon_after

k1, k2, k3, k4 = st.columns(4)
show(k1, t("energy_before"), f"{total_before:.2f}", "kWh", "warn")
show(k2, t("energy_after"), f"{total_after:.2f}", "kWh")
show(k3, t("energy_saved"), f"{energy_saved:.2f}", "kWh", "good")
show(k4, t("energy_percent"), f"{saving_percent(form):.1f}", "%", "good")

st.write("")
e1, e2 = st.columns(2)
show(e1, t("carbon_before"), f"{carbon_before:.2f}", t("kg_per_day"), "warn")
show(e2, t("carbon_after"), f"{carbon_after:.2f}", t("kg_per_day"), "good")

st.markdown(
    f'<div class="impact"><div class="big">🌱 {carbon_saved:.2f} kg</div>'
    f'<div class="txt">{t("impact", kg=f"{carbon_saved * 365:,.0f}")}</div></div>',
    unsafe_allow_html=True,
)

# ---------- 5. Chart ----------
section(5, t("chart_title"), t("chart_sub"))

names = {"lab": t("chart_lab"), "mobile": t("chart_mobile"), "wifi": t("chart_wifi")}
scenarios = [t("before"), t("after")]
chart_df = pd.DataFrame(
    [
        {"Category": names[area], "Scenario": scenario, "kWh": kwh}
        for area in names
        for scenario, kwh in zip(scenarios, use[area])
    ]
)
chart = (
    alt.Chart(chart_df)
    .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
    .encode(
        x=alt.X("Category:N", sort=None, axis=alt.Axis(labelAngle=0, title=None, labelFontSize=13)),
        xOffset=alt.XOffset("Scenario:N", sort=scenarios),
        y=alt.Y("kWh:Q", title=t("chart_axis")),
        color=alt.Color(
            "Scenario:N",
            scale=alt.Scale(domain=scenarios, range=[CLAY, MOSS]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("Category:N", title=" "),
            alt.Tooltip("Scenario:N", title="  "),
            alt.Tooltip("kWh:Q", format=".3f"),
        ],
    )
    .properties(height=340)
    .configure_view(strokeWidth=0)
    .configure_axis(gridColor="#E3DAC0", labelColor="#5B4A36", titleColor="#5B4A36")
    .configure_legend(labelColor="#22301E", labelFontSize=13)
)
st.altair_chart(chart, width="stretch")

# ---------- 6. Monthly / annual ----------
section(6, t("period_title"), t("period_sub"))

a, b, c = st.columns(3)
show(a, t("month_energy"), f"{energy_saved * 30:.2f}", "kWh", "good")
show(b, t("year_energy"), f"{energy_saved * 365:.2f}", "kWh", "good")
show(c, t("year_carbon"), f"{carbon_saved * 365:.2f}", "kg CO₂", "gold")

# ---------- 7. Recommendations ----------
section(7, t("tips_title"))

icons = ["📶", "🖥️", "🧵", "📊", "🔌", "🔍"]
for first in (0, 3):
    for i, col in enumerate(st.columns(3), start=first):
        col.markdown(
            f'<div class="tip"><div class="ic">{icons[i]}</div>'
            f'<div><b>{t(f"tip{i + 1}_title")}</b><br>{t(f"tip{i + 1}_text")}</div></div>',
            unsafe_allow_html=True,
        )
    st.write("")

# ---------- Conclusion ----------
st.markdown(
    f"""
<div class="conclusion">
  <h3>{t("end_title")}</h3>
  {t("end_text")}
</div>
<div class="footer">{t("footer")}</div>
""",
    unsafe_allow_html=True,
)
