
import streamlit as st
import pandas as pd

st.set_page_config(page_title="Green ICT Analyzer", page_icon="🌱", layout="wide")

st.title("Green Communication Networks and Sustainable ICT")
st.write("Energy Consumption and Carbon Footprint Analyzer")
st.markdown("---")

st.sidebar.header("Electricity Parameters")
emission_factor = st.sidebar.number_input("Electricity emission factor (kg CO2/kWh)", min_value=0.01, value=0.70, step=0.01)

st.sidebar.header("Network Energy Assumptions")
wifi_intensity = st.sidebar.number_input("WiFi router power (Watts)", min_value=1.0, value=12.0)
four_g_intensity = st.sidebar.number_input("4G energy intensity (kWh/GB)", min_value=0.0001, value=0.0200, format="%.4f")
five_g_intensity = st.sidebar.number_input("5G energy intensity (kWh/GB)", min_value=0.0001, value=0.0100, format="%.4f")
fibre_intensity = st.sidebar.number_input("Fibre energy intensity (kWh/GB)", min_value=0.0001, value=0.0050, format="%.4f")

st.header("1. WiFi Energy Calculator")

c1, c2 = st.columns(2)

with c1:
    wifi_hours = st.number_input("Router operating hours per day", 1.0, 24.0, 12.0)
    wifi_off_hours = st.number_input("Hours switched off per day", 0.0, 24.0, 2.0)

with c2:
    st.info("The application estimates router electricity consumption using its rated power and operating hours.")

wifi_before = wifi_intensity * wifi_hours / 1000
wifi_after = wifi_intensity * (wifi_hours - min(wifi_off_hours, wifi_hours)) / 1000

st.metric("WiFi energy saved per day", f"{wifi_before - wifi_after:.3f} kWh")

st.markdown("---")

st.header("2. Mobile Data Energy Calculator")

mobile_data = st.number_input("Total mobile data used per day (GB)", min_value=0.0, value=5.0)

st.write("Select how the data is distributed across network types.")

four_g_share = st.slider("4G data percentage", 0, 100, 50)
five_g_share = st.slider("5G data percentage", 0, 100, 30)
fibre_share = 100 - four_g_share - five_g_share

if four_g_share + five_g_share > 100:
    st.warning("The combined 4G and 5G percentage cannot exceed 100%.")
    st.stop()

st.write(f"Fibre data percentage: {fibre_share}%")

mobile_before = mobile_data * four_g_intensity

mobile_after = mobile_data * (
    four_g_share / 100 * four_g_intensity +
    five_g_share / 100 * five_g_intensity +
    fibre_share / 100 * fibre_intensity
)

st.metric("Estimated mobile/network energy saved", f"{mobile_before - mobile_after:.3f} kWh")

st.caption("Illustrative energy-intensity assumptions are used. Actual network energy varies with traffic, coverage, equipment and infrastructure.")

st.markdown("---")

st.header("3. College Computer Lab Energy Calculator")

col1, col2 = st.columns(2)

with col1:
    computers = st.number_input("Number of computers", min_value=1, value=40)
    computer_power = st.number_input("Power per computer (Watts)", min_value=1.0, value=120.0)
    active_hours = st.number_input("Active hours per day", min_value=0.0, max_value=24.0, value=6.0)

with col2:
    idle_hours = st.number_input("Idle hours per day", min_value=0.0, max_value=24.0, value=2.0)
    sleep_power = st.number_input("Power per computer in sleep mode (Watts)", min_value=0.0, value=5.0)
    sleep_hours = st.number_input("Hours using sleep mode", min_value=0.0, max_value=24.0, value=2.0)

if active_hours + idle_hours > 24 or sleep_hours > idle_hours:
    st.error("Check the computer lab hours. Sleep hours cannot exceed idle hours.")
    st.stop()

lab_before = computers * computer_power * (active_hours + idle_hours) / 1000

lab_after = computers * (
    computer_power * active_hours +
    computer_power * (idle_hours - sleep_hours) +
    sleep_power * sleep_hours
) / 1000

st.metric("Computer lab energy saved per day", f"{lab_before - lab_after:.3f} kWh")

st.markdown("---")

st.header("4. Overall Energy and Carbon Footprint Analysis")

total_before = wifi_before + mobile_before + lab_before
total_after = wifi_after + mobile_after + lab_after

energy_saved = total_before - total_after
saving_percentage = (energy_saved / total_before * 100) if total_before > 0 else 0

carbon_before = total_before * emission_factor
carbon_after = total_after * emission_factor
carbon_saved = carbon_before - carbon_after

m1, m2, m3, m4 = st.columns(4)

m1.metric("Original energy/day", f"{total_before:.2f} kWh")
m2.metric("New energy/day", f"{total_after:.2f} kWh")
m3.metric("Energy saved/day", f"{energy_saved:.2f} kWh")
m4.metric("Energy savings", f"{saving_percentage:.2f}%")

st.subheader("Carbon Emission Comparison")

c1, c2 = st.columns(2)

c1.metric("Original carbon emissions", f"{carbon_before:.2f} kg CO2/day")
c2.metric("Carbon emissions after changes", f"{carbon_after:.2f} kg CO2/day")

st.success(f"Estimated carbon emissions reduced by {carbon_saved:.2f} kg CO2 per day.")

st.markdown("---")

st.header("5. Energy Consumption Comparison")

chart_data = pd.DataFrame({
    "Before": [wifi_before, mobile_before, lab_before],
    "After": [wifi_after, mobile_after, lab_after]
}, index=["WiFi", "Mobile Data", "Computer Lab"])

st.bar_chart(chart_data)

st.header("6. Monthly and Annual Savings")

monthly_saving = energy_saved * 30
annual_saving = energy_saved * 365

a, b = st.columns(2)

a.metric("Estimated monthly energy savings", f"{monthly_saving:.2f} kWh")
b.metric("Estimated annual energy savings", f"{annual_saving:.2f} kWh")

st.metric("Estimated annual carbon reduction", f"{carbon_saved * 365:.2f} kg CO2")

st.markdown("---")

st.header("7. Green ICT Recommendations")

st.write("🌱 Switch off WiFi routers when not required.")
st.write("🌱 Enable sleep mode on idle laboratory computers.")
st.write("🌱 Prefer energy-efficient fibre connections where appropriate.")
st.write("🌱 Select network technologies based on measured energy efficiency, not generation alone.")
st.write("🌱 Shut down unused monitors and networking equipment.")
st.write("🌱 Monitor electricity consumption regularly.")

st.markdown("---")

st.subheader("Project Conclusion")

st.write(
    "This project demonstrates how sustainable ICT practices can reduce "
    "electricity consumption and carbon emissions. By calculating the "
    "energy requirements of WiFi routers, mobile networks and computer "
    "laboratories, institutions can identify energy-saving opportunities "
    "and adopt greener communication technologies."
)

st.caption("Green ICT Analyzer | Environmental Studies Project No. 60")
