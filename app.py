import streamlit as st
import pandas as pd
import datetime
import io
import json
from streamlit_javascript import st_javascript

# Importaciones de ReportLab para el PDF
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

# Configuración de página
st.set_page_config(
    page_title="Informe de Predicación",
    page_icon="📋",
    layout="wide"
)

# --- ESTILOS VISUALES ---
st.markdown("""
    <style>
    [data-testid="stSidebar"] { background-color: #F8FAFC; border-right: 2px solid #DBEAFE; }
    h1 { color: #1E3A8A !important; font-weight: 700 !important; }
    h2, h3 { color: #1D4ED8 !important; font-weight: 600 !important; }
    [data-testid="stMetricValue"] { color: #1E40AF !important; font-weight: 700 !important; }
    [data-testid="stDataEditor"] { background-color: #F0F4F8; border-radius: 10px; padding: 8px; border: 1px solid #BFDBFE; }
    div.stDownloadButton > button { background-color: #2563EB !important; color: white !important; font-weight: bold !important; border-radius: 8px !important; border: none !important; padding: 0.5rem 1rem !important; }
    div.stDownloadButton > button:hover { background-color: #1D4ED8 !important; }
    </style>
""", unsafe_allow_html=True)

meses = ['Septiembre', 'Octubre', 'Noviembre', 'Diciembre', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto']
DIAS_ESP = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

hoy = datetime.date.today()

# Lógica para determinar el año de inicio del servicio (Septiembre - Agosto)
if hoy.month >= 9:
    start_year_default = hoy.year
else:
    start_year_default = hoy.year - 1

meses_nombres = {
    9: 'Septiembre', 10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre',
    1: 'Enero', 2: 'Febrero', 3: 'Marzo', 4: 'Abril',
    5: 'Mayo', 6: 'Junio', 7: 'Julio', 8: 'Agosto'
}
mes_actual_default = meses_nombres.get(hoy.month, 'Septiembre')

def formatear_fecha_con_dia(year, month_idx, day):
    """Genera una cadena como 'martes 2' basada en la fecha real."""
    dt = datetime.date(year, month_idx, day)
    nombre_dia = DIAS_ESP[dt.weekday()]
    return f"{nombre_dia} {day}"

def crear_df_mes_vacio(mes, index_mes, start_year):
    year = start_year if index_mes < 4 else start_year + 1
    month_idx = ((index_mes + 8) % 12) + 1
    num_days = pd.Period(f'{year}-{month_idx:02d}').days_in_month

    dates = [formatear_fecha_con_dia(year, month_idx, d) for d in range(1, num_days + 1)]

    return pd.DataFrame({
        'Fecha': dates,
        'Horas': [0] * num_days,
        'Minutos': [0] * num_days,
        'Otras Labores (min)': [0] * num_days,
        'Estudios / Personas': [''] * num_days,
        'Notas': [''] * num_days
    })

def normalizar_df_mes(df_in, mes, index_mes, year):
    """Asegura columnas, tipos y fechas válidas incluso con respaldos antiguos."""
    vac = crear_df_mes_vacio(mes, index_mes, year)
    df = df_in.copy()

    for col in ['Horas', 'Minutos', 'Otras Labores (min)']:
        if col not in df.columns:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)

    for col in ['Estudios / Personas', 'Notas']:
        if col not in df.columns:
            df[col] = ''
        df[col] = df[col].fillna('').astype(str)

    if len(df) == len(vac):
        df['Fecha'] = vac['Fecha']
    else:
        df = vac

    return df[['Fecha', 'Horas', 'Minutos', 'Otras Labores (min)', 'Estudios / Personas', 'Notas']]

def horas_predicacion_mes(df):
    """Devuelve las horas decimales de predicación (sin otras labores)."""
    h_s = pd.to_numeric(df.get('Horas', 0), errors='coerce').fillna(0)
    m_s = pd.to_numeric(df.get('Minutos', 0), errors='coerce').fillna(0)
    return float((h_s * 60 + m_s).sum()) / 60.0

def recalcular_arrastres():
    """Arrastra las horas de predicación de cada mes al campo 'Horas del mes anterior' del siguiente."""
    nuevo_carryover = {meses[0]: 0.0}
    for i in range(1, len(meses)):
        mes_prev = meses[i - 1]
        mes_curr = meses[i]
        horas_prev = horas_predicacion_mes(st.session_state.data[mes_prev])
        nuevo_carryover[mes_curr] = round(horas_prev, 2)
    st.session_state.carryover = nuevo_carryover

# --- PERSISTENCIA CON LOCALSTORAGE ---
LOCAL_STORAGE_KEY = "informe_predicacion_local_data"
raw_local_data = st_javascript(f"localStorage.getItem('{LOCAL_STORAGE_KEY}')")

if 'data' not in st.session_state:
    st.session_state.nombre_publicador = ""
    st.session_state.service_year = start_year_default
    st.session_state.carryover = {mes: 0.0 for mes in meses}
    st.session_state.goals = {mes: 50.0 for mes in meses}
    st.session_state.data = {mes: crear_df_mes_vacio(mes, i, start_year_default) for i, mes in enumerate(meses)}
    st.session_state.loaded_from_storage = False

if raw_local_data and not st.session_state.loaded_from_storage:
    try:
        saved_data = json.loads(raw_local_data)
        saved_year = saved_data.get("service_year", start_year_default)

        if start_year_default > saved_year:
            st.session_state.service_year = start_year_default
            st.session_state.nombre_publicador = saved_data.get("nombre_publicador", "")
            st.session_state.carryover = {mes: 0.0 for mes in meses}
            st.session_state.goals = {mes: 50.0 for mes in meses}
            st.session_state.data = {mes: crear_df_mes_vacio(mes, i, start_year_default) for i, mes in enumerate(meses)}
            st.toast("✨ ¡Nuevo Año de Servicio iniciado automáticamente!", icon="🎉")
        else:
            st.session_state.service_year = saved_year
            st.session_state.nombre_publicador = saved_data.get("nombre_publicador", "")
            st.session_state.carryover = saved_data.get("carryover", {mes: 0.0 for mes in meses})
            st.session_state.goals = saved_data.get("goals", {mes: 50.0 for mes in meses})

            df_dict = {}
            for i, mes in enumerate(meses):
                if mes in saved_data.get("tables", {}):
                    df_s = pd.DataFrame(saved_data["tables"][mes])
                    df_dict[mes] = normalizar_df_mes(df_s, mes, i, saved_year)
                else:
                    df_dict[mes] = crear_df_mes_vacio(mes, i, saved_year)
            st.session_state.data = df_dict

        st.session_state.loaded_from_storage = True
        st.rerun()
    except Exception:
        pass

def guardar_en_dispositivo():
    data_to_save = {
        "service_year": st.session_state.get("service_year", start_year_default),
        "nombre_publicador": st.session_state.get("nombre_publicador", ""),
        "carryover": st.session_state.get("carryover", {}),
        "goals": st.session_state.get("goals", {}),
        "tables": {}
    }
    for mes, df in st.session_state.get("data", {}).items():
        data_to_save["tables"][mes] = df.to_dict(orient="records")

    json_str = json.dumps(data_to_save, ensure_ascii=False)
    json_escaped = json_str.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "")
    st_javascript(f"localStorage.setItem('{LOCAL_STORAGE_KEY}', '{json_escaped}')")

# --- BARRA LATERAL ---
st.sidebar.header("👤 Perfil del Publicador")

nombre_input = st.sidebar.text_input(
    "Nombre del Publicador",
    value=st.session_state.nombre_publicador,
    placeholder="Ej. Juan Pérez"
)
if nombre_input != st.session_state.nombre_publicador:
    st.session_state.nombre_publicador = nombre_input
    guardar_en_dispositivo()

uploaded_file = st.sidebar.file_uploader("Cargar archivo Excel de respaldo", type=["xlsx"])
if uploaded_file is not None:
    try:
        xls = pd.ExcelFile(uploaded_file)
        for i, sheet in enumerate(meses):
            if sheet in xls.sheet_names:
                df_cargado = pd.read_excel(uploaded_file, sheet_name=sheet)
                st.session_state.data[sheet] = normalizar_df_mes(
                    df_cargado, sheet, i, st.session_state.service_year
                )
        guardar_en_dispositivo()
        st.sidebar.success("¡Tus datos se cargaron y guardaron!")
    except Exception:
        st.sidebar.error("Error al leer el archivo Excel.")

st.sidebar.markdown("---")

idx_default = meses.index(mes_actual_default) if mes_actual_default in meses else 0
mes_activo = st.sidebar.selectbox("Selecciona el Mes", meses, index=idx_default)

st.sidebar.header("⚙️ Configuración del Mes")

val_carry = st.sidebar.number_input(
    "Horas del mes anterior",
    min_value=0.0,
    value=float(st.session_state.carryover.get(mes_activo, 0.0)),
    step=0.25
)
if val_carry != st.session_state.carryover.get(mes_activo, 0.0):
    st.session_state.carryover[mes_activo] = val_carry
    guardar_en_dispositivo()

val_goal = st.sidebar.number_input(
    "Meta del mes (Horas)",
    min_value=0.0,
    value=float(st.session_state.goals.get(mes_activo, 50.0)),
    step=1.0
)
if val_goal != st.session_state.goals.get(mes_activo, 50.0):
    st.session_state.goals[mes_activo] = val_goal
    guardar_en_dispositivo()

st.sidebar.markdown("---")
st.sidebar.header("🗑️ Acciones")

if st.sidebar.button("🔄 Recalcular arrastres (mes anterior)", use_container_width=True):
    recalcular_arrastres()
    guardar_en_dispositivo()
    st.sidebar.success("¡Horas del mes anterior recalculadas!")
    st.rerun()

if st.sidebar.button(f"Borrar datos de {mes_activo}", type="secondary", use_container_width=True):
    i_mes = meses.index(mes_activo)
    st.session_state.data[mes_activo] = crear_df_mes_vacio(mes_activo, i_mes, st.session_state.service_year)
    st.session_state.carryover[mes_activo] = 0.0
    guardar_en_dispositivo()
    st.sidebar.success(f"¡Datos de {mes_activo} limpiados!")
    st.rerun()

# --- CABECERA PRINCIPAL ---
sy = st.session_state.service_year
st.title("📋 Informe de Predicación")
if st.session_state.nombre_publicador.strip():
    st.subheader(f"Publicador: {st.session_state.nombre_publicador}")
st.caption(f"Año de Servicio {sy} - {sy + 1} (Septiembre {sy} – Agosto {sy + 1})")

# --- EDITOR DE DATOS ---
st.subheader(f"📅 Registro Diario de Actividad: {mes_activo}")

df_mes_original = normalizar_df_mes(
    st.session_state.data[mes_activo], mes_activo, meses.index(mes_activo), sy
)
df_edited = st.data_editor(
    df_mes_original,
    num_rows="fixed",
    column_config={
        "Fecha": st.column_config.TextColumn("Día / Fecha", disabled=True),
        "Horas": st.column_config.NumberColumn("Horas", min_value=0, max_value=24, step=1, format="%d h"),
        "Minutos": st.column_config.NumberColumn("Minutos", min_value=0, max_value=59, step=5, format="%d m"),
        "Otras Labores (min)": st.column_config.NumberColumn("Otras Labores (min)", min_value=0, max_value=1440, step=5, format="%d m"),
        "Estudios / Personas": st.column_config.TextColumn("Estudios Bíblicos / Nombres", width="medium"),
        "Notas": st.column_config.TextColumn("Notas Adicionales", width="large")
    },
    hide_index=True,
    use_container_width=True,
    key=f"editor_{mes_activo}"
)

if not df_edited.equals(st.session_state.data[mes_activo]):
    st.session_state.data[mes_activo] = df_edited
    guardar_en_dispositivo()

# --- DASHBOARD Y CÁLCULOS (SOLO PREDICACIÓN PARA METAS) ---
h_series = pd.to_numeric(df_edited['Horas'], errors='coerce').fillna(0)
m_series = pd.to_numeric(df_edited['Minutos'], errors='coerce').fillna(0)
lab_series = pd.to_numeric(df_edited['Otras Labores (min)'], errors='coerce').fillna(0)

total_minutos_mes = int((h_series * 60 + m_series).sum())
tot_h, tot_m = divmod(total_minutos_mes, 60)
horas_mes_decimal = total_minutos_mes / 60.0

total_labores_mes = int(lab_series.sum())
lab_h, lab_m = divmod(total_labores_mes, 60)

horas_acumuladas_mes = horas_mes_decimal + st.session_state.carryover[mes_activo]
meta_mes = st.session_state.goals[mes_activo]
diferencia_mes = horas_acumuladas_mes - meta_mes

estudios_serie = df_edited['Estudios / Personas'].astype(str).str.strip()
total_estudiantes = (estudios_serie != '').sum()

st.markdown("---")
st.subheader(f"📊 Resumen del Mes: {mes_activo}")
col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Horas Predicación", f"{tot_h}h {tot_m}m")
col2.metric("Suma con Mes Ant.", f"{horas_acumuladas_mes:.2f} hrs")
col3.metric("Meta del Mes", f"{meta_mes:.0f} hrs")
col4.metric("Diferencia Mes", f"{diferencia_mes:+.2f} hrs", delta_color="normal" if diferencia_mes >= 0 else "inverse")
col5.metric("Estudios Bíblicos", f"{total_estudiantes}")
col6.metric("Otras Labores", f"{lab_h}h {lab_m}m")

st.progress(min(max(horas_acumuladas_mes / meta_mes if meta_mes > 0 else 0.0, 0.0), 1.0))

total_minutos_anuales = 0
total_labores_anuales = 0
for m, df in st.session_state.data.items():
    h_s = pd.to_numeric(df['Horas'], errors='coerce').fillna(0)
    m_s = pd.to_numeric(df['Minutos'], errors='coerce').fillna(0)
    total_minutos_anuales += int((h_s * 60 + m_s).sum())

    if 'Otras Labores (min)' in df.columns:
        l_s = pd.to_numeric(df['Otras Labores (min)'], errors='coerce').fillna(0)
        total_labores_anuales += int(l_s.sum())

total_horas_anuales = total_minutos_anuales / 60.0
meta_anual = 600.0
faltante_anual = meta_anual - total_horas_anuales
porcentaje_anual = min(max(total_horas_anuales / meta_anual, 0.0), 1.0)

st.markdown("---")
st.subheader("🎯 Progreso Anual del Precursor (Meta: 600 hrs)")
col_a1, col_a2, col_a3, col_a4 = st.columns(4)
tot_h_anual, tot_m_anual = divmod(total_minutos_anuales, 60)
lab_h_anual, lab_m_anual = divmod(total_labores_anuales, 60)

col_a1.metric("Horas Predicación Acum.", f"{tot_h_anual}h {tot_m_anual}m")
col_a2.metric("Restantes para las 600h", f"{max(0.0, faltante_anual):.2f} hrs" if faltante_anual > 0 else "¡Meta Anual Alcanzada!")
col_a3.metric("Porcentaje del Año", f"{porcentaje_anual * 100:.1f}%")
col_a4.metric("Otras Labores (Año)", f"{lab_h_anual}h {lab_m_anual}m")

st.progress(porcentaje_anual)

st.markdown("---")
st.subheader("📊 Resumen del Año de Servicio (Septiembre - Agosto)")

resumen_anual = []
acumulado_progresivo = 0.0

for m in meses:
    df = st.session_state.data[m]
    h_s = pd.to_numeric(df['Horas'], errors='coerce').fillna(0)
    m_s = pd.to_numeric(df['Minutos'], errors='coerce').fillna(0)
    m_tot = int((h_s * 60 + m_s).sum())
    h_m = m_tot / 60.0
    th, tm = divmod(m_tot, 60)

    l_tot = int(pd.to_numeric(df.get('Otras Labores (min)', 0), errors='coerce').fillna(0).sum())
    lh, lm = divmod(l_tot, 60)

    c_o = st.session_state.carryover[m]
    tot = h_m + c_o
    g = st.session_state.goals[m]

    acumulado_progresivo += h_m
    e_ser = df['Estudios / Personas'].astype(str).str.strip()
    n_est = (e_ser != '').sum()

    resumen_anual.append({
        "Mes": m,
        "Horas Mes": f"{th}h {tm}m",
        "Viene Mes Ant.": c_o,
        "Total Mes": round(tot, 2),
        "Meta Mes": g,
        "Diferencia": round(tot - g, 2),
        "Horas Acum. Año": f"{int(acumulado_progresivo)}h {int((acumulado_progresivo % 1) * 60)}m",
        "Otras Labores": f"{lh}h {lm}m",
        "Estudios": n_est
    })

df_resumen = pd.DataFrame(resumen_anual)
st.dataframe(df_resumen, hide_index=True, use_container_width=True)

# --- EXPORTACIÓN DE ARCHIVOS ---
st.markdown("---")
st.subheader("💾 Exportar Informe")

def to_excel():
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        for m in meses:
            st.session_state.data[m].to_excel(writer, sheet_name=m, index=False)
        df_resumen.to_excel(writer, sheet_name="Resumen_Anual", index=False)
    return output.getvalue()

def generar_pdf_planilla(nombre, df_resumen_data, tot_h_a, tot_m_a, s_year):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=1.2*cm, leftMargin=1.2*cm, topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()

    titulo_style = ParagraphStyle('TituloPDF', parent=styles['Heading1'], fontSize=16, leading=20, textColor=colors.HexColor('#1E3A8A'), alignment=1, spaceAfter=6)
    subtitulo_style = ParagraphStyle('SubtituloPDF', parent=styles['Normal'], fontSize=10, leading=14, textColor=colors.HexColor('#475569'), alignment=1, spaceAfter=15)
    meta_style = ParagraphStyle('MetaPDF', parent=styles['Normal'], fontSize=10, leading=14, textColor=colors.HexColor('#1E293B'))
    cell_style = ParagraphStyle('CellPDF', parent=styles['Normal'], fontSize=7.5, leading=9.5, alignment=1)
    header_cell_style = ParagraphStyle('HeaderCellPDF', parent=styles['Normal'], fontSize=7.5, leading=9.5, fontName='Helvetica-Bold', textColor=colors.white, alignment=1)

    story = []
    story.append(Paragraph("<b>INFORME DE SERVICIO DEL PRECURSOR</b>", titulo_style))
    story.append(Paragraph(f"Año de Servicio {s_year} – {s_year + 1} (Septiembre {s_year} – Agosto {s_year + 1})", subtitulo_style))

    nombre_txt = nombre.strip() if nombre.strip() else "No especificado"
    info_text = f"<b>Publicador:</b> {nombre_txt} &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <b>Total Predicación:</b> {tot_h_a}h {tot_m_a}m / 600h"
    story.append(Paragraph(info_text, meta_style))
    story.append(Spacer(1, 0.4 * cm))

    headers = ["Mes", "Horas Mes", "Viene Ant.", "Total Mes", "Meta", "Dif.", "Acum. Año", "Otras Labores", "Estudios"]
    table_data = [[Paragraph(h, header_cell_style) for h in headers]]

    for row in df_resumen_data.to_dict(orient='records'):
        table_data.append([
            Paragraph(str(row["Mes"]), cell_style),
            Paragraph(str(row["Horas Mes"]), cell_style),
            Paragraph(f"{row['Viene Mes Ant.']:.2f}", cell_style),
            Paragraph(f"{row['Total Mes']:.2f}", cell_style),
            Paragraph(f"{row['Meta Mes']:.0f}", cell_style),
            Paragraph(f"{row['Diferencia']:+.2f}", cell_style),
            Paragraph(str(row["Horas Acum. Año"]), cell_style),
            Paragraph(str(row["Otras Labores"]), cell_style),
            Paragraph(str(row["Estudios"]), cell_style),
        ])

    col_widths = [2.3 * cm, 1.9 * cm, 1.8 * cm, 1.8 * cm, 1.4 * cm, 1.6 * cm, 2.4 * cm, 2.3 * cm, 1.7 * cm]
    tabla = Table(table_data, colWidths=col_widths, repeatRows=1)
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E3A8A')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
    ]))

    story.append(tabla)
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()

nombre_limpio = st.session_state.nombre_publicador.strip().replace(" ", "_") if st.session_state.nombre_publicador.strip() else "Publicador"
file_name_excel = f"Informe_Predicacion_{nombre_limpio}_{sy}_{sy+1}.xlsx"
file_name_pdf = f"Planilla_Impresion_{nombre_limpio}_{sy}_{sy+1}.pdf"

col_exp1, col_exp2 = st.columns(2)

with col_exp1:
    st.download_button(
        label="📥 Descargar Informe en Excel",
        data=to_excel(),
        file_name=file_name_excel,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )

with col_exp2:
    pdf_bytes = generar_pdf_planilla(st.session_state.nombre_publicador, df_resumen, tot_h_anual, tot_m_anual, sy)
    st.download_button(
        label="📄 Descargar Planilla PDF Listo para Imprimir",
        data=pdf_bytes,
        file_name=file_name_pdf,
        mime="application/pdf",
        use_container_width=True
    )
