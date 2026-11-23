from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Green ICT Analyzer", page_icon="🌿", layout="wide")

# ---------- Styling helpers ----------
css = (Path(__file__).parent / "assets" / "style.css").read_text(encoding="utf-8")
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


# ---------- Hero ----------
st.markdown(
    """
<div class="hero">
  <span class="tag">Sustainable ICT</span>
  <h1>Green Communication Networks<br>&amp; Carbon Footprint Analyzer</h1>
  <p>Estimate how much electricity and CO&#8322; you can save by switching off routers,
     enabling sleep mode and choosing efficient network technologies.</p>
  <div class="pills"><span>📶 WiFi</span><span>📱 Mobile data</span><span>🖥️ Computer lab</span><span>🌍 Carbon</span></div>
  <svg viewBox="0 0 200 200" fill="#C9D86B"><path d="M100 10C40 40 20 110 60 170c10 14 30 22 50 18 50-10 80-60 70-110-2-26-30-60-80-68zm-6 40c4 40 6 80-14 120-2 4-8 2-6-3 14-36 12-76 20-117z"/></svg>
</div>
""",
    unsafe_allow_html=True,
)

# ---------- Sidebar ----------
st.sidebar.markdown("## 🌿 Electricity")
emission_factor = st.sidebar.number_input(
    "Emission factor (kg CO2/kWh)", min_value=0.01, value=0.70, step=0.01
)

st.sidebar.markdown("## 📡 Network assumptions")
wifi_intensity = st.sidebar.number_input("WiFi router power (Watts)", min_value=1.0, value=12.0)
four_g_intensity = st.sidebar.number_input("4G intensity (kWh/GB)", min_value=0.0001, value=0.0200, format="%.4f")
five_g_intensity = st.sidebar.number_input("5G intensity (kWh/GB)", min_value=0.0001, value=0.0100, format="%.4f")
fibre_intensity = st.sidebar.number_input("Fibre intensity (kWh/GB)", min_value=0.0001, value=0.0050, format="%.4f")

# ---------- 1. WiFi ----------
section(1, "WiFi Energy", "Router consumption from its rated power and operating hours.")

c1, c2, c3 = st.columns([1, 1, 1.2])
with c1:
    wifi_hours = st.number_input("Router operating hours per day", 1.0, 24.0, 12.0)
with c2:
    wifi_off_hours = st.number_input("Hours switched off per day", 0.0, 24.0, 2.0)

wifi_before = wifi_intensity * wifi_hours / 1000
wifi_after = wifi_intensity * (wifi_hours - min(wifi_off_hours, wifi_hours)) / 1000
show(c3, "WiFi energy saved / day", f"{wifi_before - wifi_after:.3f}", "kWh", "good")

# ---------- 2. Mobile ----------
section(2, "Mobile Data Energy", "How the data is spread across 4G, 5G and fibre.")

m_left, m_right = st.columns([1.3, 1])
with m_left:
    mobile_data = st.number_input("Total data used per day (GB)", min_value=0.0, value=5.0)
    four_g_share = st.slider("4G data percentage", 0, 100, 50)
    five_g_share = st.slider("5G data percentage", 0, 100, 30)

fibre_share = 100 - four_g_share - five_g_share
if fibre_share < 0:
    st.warning("The combined 4G and 5G percentage cannot exceed 100%.")
    st.stop()

mobile_before = mobile_data * four_g_intensity
mobile_after = mobile_data * (
    four_g_share / 100 * four_g_intensity
    + five_g_share / 100 * five_g_intensity
    + fibre_share / 100 * fibre_intensity
)

with m_right:
    show(st, "Fibre share (auto)", f"{fibre_share}", "%", "gold")
    st.write("")
    show(st, "Network energy saved / day", f"{mobile_before - mobile_after:.3f}", "kWh", "good")

st.caption(
    "Illustrative energy-intensity assumptions are used. Actual network energy varies "
    "with traffic, coverage, equipment and infrastructure."
)

# ---------- 3. Lab ----------
section(3, "College Computer Lab", "Active, idle and sleep-mode usage across the lab.")

col1, col2, col3 = st.columns(3)
with col1:
    computers = st.number_input("Number of computers", min_value=1, value=40)
    computer_power = st.number_input("Power per computer (Watts)", min_value=1.0, value=120.0)
with col2:
    active_hours = st.number_input("Active hours per day", 0.0, 24.0, 6.0)
    idle_hours = st.number_input("Idle hours per day", 0.0, 24.0, 2.0)
with col3:
    sleep_power = st.number_input("Sleep-mode power (Watts)", min_value=0.0, value=5.0)
    sleep_hours = st.number_input("Hours using sleep mode", 0.0, 24.0, 2.0)

if active_hours + idle_hours > 24 or sleep_hours > idle_hours:
    st.error("Check the computer lab hours. Sleep hours cannot exceed idle hours, and active + idle cannot exceed 24.")
    st.stop()

lab_before = computers * computer_power * (active_hours + idle_hours) / 1000
lab_after = computers * (
    computer_power * active_hours
    + computer_power * (idle_hours - sleep_hours)
    + sleep_power * sleep_hours
) / 1000

show(st, "Computer lab energy saved / day", f"{lab_before - lab_after:.3f}", "kWh", "good")

# ---------- 4. Overall ----------
section(4, "Overall Energy & Carbon", "Combined results across all three areas.")

total_before = wifi_before + mobile_before + lab_before
total_after = wifi_after + mobile_after + lab_after
energy_saved = total_before - total_after
saving_percentage = (energy_saved / total_before * 100) if total_before > 0 else 0

carbon_before = total_before * emission_factor
carbon_after = total_after * emission_factor
carbon_saved = carbon_before - carbon_after

k1, k2, k3, k4 = st.columns(4)
show(k1, "Original energy / day", f"{total_before:.2f}", "kWh", "warn")
show(k2, "New energy / day", f"{total_after:.2f}", "kWh")
show(k3, "Energy saved / day", f"{energy_saved:.2f}", "kWh", "good")
show(k4, "Energy savings", f"{saving_percentage:.1f}", "%", "good")

st.write("")
e1, e2 = st.columns(2)
show(e1, "Original carbon emissions", f"{carbon_before:.2f}", "kg CO₂ / day", "warn")
show(e2, "Carbon after changes", f"{carbon_after:.2f}", "kg CO₂ / day", "good")

st.markdown(
    f'<div class="impact"><div class="big">🌱 {carbon_saved:.2f} kg</div>'
    f'<div class="txt">of CO₂ avoided every day, about <b>{carbon_saved * 365:,.0f} kg</b> per year.</div></div>',
    unsafe_allow_html=True,
)

# ---------- 5. Chart ----------
section(5, "Energy Consumption Comparison", "Before vs after, per category (kWh per day).")

chart_df = pd.DataFrame(
    {
        "Category": ["WiFi", "Mobile Data", "Computer Lab"] * 2,
        "Scenario": ["Before"] * 3 + ["After"] * 3,
        "kWh": [wifi_before, mobile_before, lab_before, wifi_after, mobile_after, lab_after],
    }
)
chart = (
    alt.Chart(chart_df)
    .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
    .encode(
        x=alt.X("Category:N", axis=alt.Axis(labelAngle=0, title=None, labelFontSize=13)),
        xOffset="Scenario:N",
        y=alt.Y("kWh:Q", title="kWh per day"),
        color=alt.Color(
            "Scenario:N",
            scale=alt.Scale(domain=["Before", "After"], range=[CLAY, MOSS]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=["Category", "Scenario", alt.Tooltip("kWh:Q", format=".3f")],
    )
    .properties(height=340)
    .configure_view(strokeWidth=0)
    .configure_axis(gridColor="#E3DAC0", labelColor="#5B4A36", titleColor="#5B4A36")
    .configure_legend(labelColor="#22301E", labelFontSize=13)
)
st.altair_chart(chart, width="stretch")

# ---------- 6. Monthly / annual ----------
section(6, "Monthly & Annual Savings", "Projected from the daily saving.")

a, b, c = st.columns(3)
show(a, "Monthly energy savings", f"{energy_saved * 30:.2f}", "kWh", "good")
show(b, "Annual energy savings", f"{energy_saved * 365:.2f}", "kWh", "good")
show(c, "Annual carbon reduction", f"{carbon_saved * 365:.2f}", "kg CO₂", "gold")

# ---------- 7. Recommendations ----------
section(7, "Green ICT Recommendations")

tips = [
    ("📶", "Switch off WiFi", "Turn routers off when they are not required."),
    ("🖥️", "Use sleep mode", "Enable sleep on idle laboratory computers."),
    ("🧵", "Prefer fibre", "Use energy-efficient fibre where appropriate."),
    ("📊", "Measure, don't assume", "Pick network technology on measured efficiency, not generation alone."),
    ("🔌", "Power down extras", "Shut down unused monitors and networking equipment."),
    ("🔍", "Monitor regularly", "Track electricity consumption over time."),
]
for row in (tips[:3], tips[3:]):
    cols = st.columns(3)
    for col, (icon, title, text) in zip(cols, row):
        col.markdown(
            f'<div class="tip"><div class="ic">{icon}</div><div><b>{title}</b><br>{text}</div></div>',
            unsafe_allow_html=True,
        )
    st.write("")

# ---------- Conclusion ----------
st.markdown(
    """
<div class="conclusion">
  <h3>Project Conclusion</h3>
  This project demonstrates how sustainable ICT practices can reduce electricity consumption
  and carbon emissions. By calculating the energy requirements of WiFi routers, mobile networks
  and computer laboratories, institutions can identify energy-saving opportunities and adopt
  greener communication technologies.
</div>
<div class="footer">Green ICT Analyzer · Environmental Studies Project No. 60</div>
""",
    unsafe_allow_html=True,
)