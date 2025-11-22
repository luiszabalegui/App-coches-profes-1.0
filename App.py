import streamlit as st
import pandas as pd
import json
import random

# --- CONFIGURACIÓN ---
st.set_page_config(page_title="Carpooling Profes V3", layout="wide")
st.title("🚗 Organizador de Viajes - V3 Estricta")
st.markdown("""
**Reglas de Asignación:**
1. Ida: No se puede llegar tarde. (Solo se admite llegar antes y esperar).
2. Vuelta: No se puede salir antes. (Solo se admite salir más tarde y esperar).
3. Prioridad: Ajuste exacto de hora > Flexibilidad válida > Llenar coches.
""")

# --- ESTRUCTURA DE DATOS ---
if 'usuarios' not in st.session_state:
    st.session_state.usuarios = []

dias_semana = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"]
# Mapeo para poder comparar horas matemáticamente (quién va antes, quién después)
mapa_horas = {
    "1a Hora": 1, "2a Hora": 2, "3a Hora": 3, 
    "4a Hora": 4, "5a Hora": 5, "6a Hora": 6, 
    "No viaja": 99
}
horas_posibles = list(mapa_horas.keys())

# --- FUNCIONES AUXILIARES ---
def serializar_datos():
    return json.dumps(st.session_state.usuarios, indent=2)

def cargar_datos(json_str):
    try:
        st.session_state.usuarios = json.loads(json_str)
        st.success("¡Datos cargados correctamente!")
    except:
        st.error("Error al cargar el archivo.")

def es_compatible_ida(hora_conductor_str, hora_pasajero_str):
    h_cond = mapa_horas[hora_conductor_str]
    h_pas = mapa_horas[hora_pasajero_str]
    # El conductor debe llegar IGUAL o ANTES (menor numero) que el pasajero
    return h_cond <= h_pas

def es_compatible_vuelta(hora_conductor_str, hora_pasajero_str):
    h_cond = mapa_horas[hora_conductor_str]
    h_pas = mapa_horas[hora_pasajero_str]
    # El conductor debe salir IGUAL o DESPUÉS (mayor numero) que el pasajero
    return h_cond >= h_pas

def hay_veto(usuario, lista_ocupantes):
    for ocupante in lista_ocupantes:
        if ocupante['nombre'] in usuario.get('vetos', []) or usuario['nombre'] in ocupante.get('vetos', []):
            return True
    return False

# --- BARRA LATERAL ---
with st.sidebar:
    st.header("💾 Gestión de Datos")
    datos_json = serializar_datos()
    st.download_button("⬇️ Descargar Copia", data=datos_json, file_name="datos_profes_v3.json", mime="application/json")
    
    archivo_subido = st.file_uploader("⬆️ Subir Copia", type=["json"])
    if archivo_subido is not None:
        cargar_datos(archivo_subido.getvalue().decode("utf-8"))

    st.divider()
    st.header("👥 Añadir Profe")
    nuevo_nombre = st.text_input("Nombre")
    if st.button("Crear Profe"):
        if nuevo_nombre and nuevo_nombre not in [u['nombre'] for u in st.session_state.usuarios]:
            st.session_state.usuarios.append({
                'nombre': nuevo_nombre,
                'horario': {dia: {'entrada': '1a Hora', 'salida': '6a Hora'} for dia in dias_semana},
                'dias_obligatorios': [],
                'vetos': [],
                'veces_conduce_asignadas': 0
            })
            st.success(f"{nuevo_nombre} añadido.")
    
    if st.button("⚠️ Borrar TODO"):
        st.session_state.usuarios = []
        st.rerun()

# --- PESTAÑAS PRINCIPALES ---
tab1, tab2, tab3 = st.tabs(["📝 Horarios", "⚙️ Restricciones", "🚀 Generar Rutas"])

with tab1:
    if st.session_state.usuarios:
        nombres = [u['nombre'] for u in st.session_state.usuarios]
        usuario_sel = st.selectbox("Editar horario de:", nombres)
        idx = nombres.index(usuario_sel)
        cols = st.columns(5)
        for i, dia in enumerate(dias_semana):
            with cols[i]:
                st.markdown(f"**{dia}**")
                val_ent = st.session_state.usuarios[idx]['horario'][dia]['entrada']
                val_sal = st.session_state.usuarios[idx]['horario'][dia]['salida']
                
                ent = st.selectbox("Entra", horas_posibles, key=f"e_{usuario_sel}_{dia}", index=horas_posibles.index(val_ent))
                sal = st.selectbox("Sale", horas_posibles, key=f"s_{usuario_sel}_{dia}", index=horas_posibles.index(val_sal))
                
                st.session_state.usuarios[idx]['horario'][dia]['entrada'] = ent
                st.session_state.usuarios[idx]['horario'][dia]['salida'] = sal

with tab2:
    if st.session_state.usuarios:
        nombres = [u['nombre'] for u in st.session_state.usuarios]
        u_rest = st.selectbox("Restricciones para:", nombres)
        idx_r = nombres.index(u_rest)
        
        dias_ob = st.multiselect("Días OBLIGATORIOS de coche:", dias_semana, default=st.session_state.usuarios[idx_r].get('dias_obligatorios', []))
        st.session_state.usuarios[idx_r]['dias_obligatorios'] = dias_ob
        
        otros = [n for n in nombres if n != u_rest]
        vetados = st.multiselect(f"Vetos de {u_rest}:", otros, default=st.session_state.usuarios[idx_r].get('vetos', []))
        st.session_state.usuarios[idx_r]['vetos'] = vetados

with tab3:
    if st.button("🎲 GENERAR ORGANIZACIÓN ESTRICTA"):
        # Reset contadores
        for u in st.session_state.usuarios:
            u['veces_conduce_asignadas'] = 0
        
        log_errores = []

        for dia in dias_semana:
            st.markdown(f"### 📅 {dia}")
            
            # 1. Identificar viajeros
            viajeros = [u for u in st.session_state.usuarios if u['horario'][dia]['entrada'] != "No viaja"]
            if not viajeros:
                st.write("Sin viajes.")
                continue

            # 2. Selección de Conductores (Estrategia: Cubrir demanda mínima)
            conductores = []
            pasajeros_por_asignar = viajeros.copy()
            
            # Prioridad A: Obligatorios
            for v in viajeros:
                if dia in v.get('dias_obligatorios', []):
                    if v not in conductores:
                        conductores.append(v)
                        v['veces_conduce_asignadas'] += 1
                        if v in pasajeros_por_asignar: pasajeros_por_asignar.remove(v)

            # Prioridad B: Gente que necesita sumar viajes para llegar a 2
            # Calculamos cuántos coches FALTAN aproximadamente
            coches_necesarios = (len(viajeros) + 3) // 4
            
            candidatos = sorted(pasajeros_por_asignar, key=lambda x: x['veces_conduce_asignadas'])
            
            while len(conductores) < coches_necesarios and candidatos:
                nuevo = candidatos.pop(0)
                conductores.append(nuevo)
                nuevo['veces_conduce_asignadas'] += 1
                if nuevo in pasajeros_por_asignar: pasajeros_por_asignar.remove(nuevo)

            # Crear objetos coche
            coches = []
            for cond in conductores:
                coches.append({
                    'conductor': cond,
                    'pasajeros_ida': [],
                    'pasajeros_vuelta': [],
                    'h_ida': cond['horario'][dia]['entrada'],
                    'h_vuelta': cond['horario'][dia]['salida']
                })

            # 3. ASIGNACIÓN IDA (Estricta)
            # Ordenamos pasajeros: Primero los que entran más temprano, es más difícil colocarlos
            p_ida_ordenados = sorted(pasajeros_por_asignar, key=lambda x: mapa_horas[x['horario'][dia]['entrada']])
            
            for p in p_ida_ordenados:
                asignado = False
                hora_p = p['horario'][dia]['entrada']
                
                # Ronda 1: Buscar coincidencia EXACTA
                best_coche = None
                for c in coches:
                    if len(c['pasajeros_ida']) < 3 and not hay_veto(p, [c['conductor']] + c['pasajeros_ida']):
                        if c['h_ida'] == hora_p:
                            best_coche = c
                            break 
                
                # Ronda 2: Si no hay exacta, buscar COMPATIBLE (Conductor llega antes)
                if not best_coche:
                    for c in coches:
                        if len(c['pasajeros_ida']) < 3 and not hay_veto(p, [c['conductor']] + c['pasajeros_ida']):
                            if es_compatible_ida(c['h_ida'], hora_p):
                                best_coche = c # Nos vale cualquiera compatible, pero idealmente el más cercano
                                break
                
                if best_coche:
                    best_coche['pasajeros_ida'].append(p)
                    asignado = True
                else:
                    log_errores.append(f"{dia} (IDA): {p['nombre']} (Entra {hora_p}) no tiene conductor compatible.")

            # 4. ASIGNACIÓN VUELTA (Estricta)
            # Los pasajeros pueden cambiar de coche a la vuelta.
            # Ordenamos: Primero los que salen más tarde, es más difícil colocarlos (necesitan conductor tardío)
            p_vuelta_ordenados = sorted(pasajeros_por_asignar, key=lambda x: mapa_horas[x['horario'][dia]['salida']], reverse=True)

            for p in p_vuelta_ordenados:
                asignado = False
                hora_p = p['horario'][dia]['salida']
                
                # Ronda 1: Exacta
                best_coche = None
                for c in coches:
                    if len(c['pasajeros_vuelta']) < 3 and not hay_veto(p, [c['conductor']] + c['pasajeros_vuelta']):
                        if c['h_vuelta'] == hora_p:
                            best_coche = c
                            break
                
                # Ronda 2: Compatible (Conductor sale después)
                if not best_coche:
                    for c in coches:
                        if len(c['pasajeros_vuelta']) < 3 and not hay_veto(p, [c['conductor']] + c['pasajeros_vuelta']):
                            if es_compatible_vuelta(c['h_vuelta'], hora_p):
                                best_coche = c
                                break
                
                if best_coche:
                    best_coche['pasajeros_vuelta'].append(p)
                    asignado = True
                else:
                    log_errores.append(f"{dia} (VUELTA): {p['nombre']} (Sale {hora_p}) no tiene conductor compatible.")

            # VISUALIZACIÓN
            col_visual = st.columns(len(coches) if len(coches) > 0 else 1)
            for i, c in enumerate(coches):
                with col_visual[i]:
                    st.success(f"🚘 **{c['conductor']['nombre']}**")
                    
                    # Info Ida
                    txt_ida = f"**Ida ({c['h_ida']})**"
                    for p in c['pasajeros_ida']:
                        hp = p['horario'][dia]['entrada']
                        if hp != c['h_ida']:
                            txt_ida += f"\n- {p['nombre']} (Entra {hp} - Espera)"
                        else:
                            txt_ida += f"\n- {p['nombre']}"
                    st.markdown(txt_ida)
                    
                    st.markdown("---")
                    
                    # Info Vuelta
                    txt_vuelta = f"**Vuelta ({c['h_vuelta']})**"
                    for p in c['pasajeros_vuelta']:
                        hp = p['horario'][dia]['salida']
                        if hp != c['h_vuelta']:
                            txt_vuelta += f"\n- {p['nombre']} (Sale {hp} - Espera)"
                        else:
                            txt_vuelta += f"\n- {p['nombre']}"
                    st.markdown(txt_vuelta)

        if log_errores:
            st.error("⚠️ Problemas de horario imposibles de resolver:")
            for err in log_errores:
                st.text(err)
        
        st.divider()
        st.subheader("📊 Control de 2 Viajes")
        df = pd.DataFrame([{
            "Nombre": u['nombre'], 
            "Veces Conducido": u['veces_conduce_asignadas'],
            "Estado": "✅" if u['veces_conduce_asignadas'] == 2 else "⚠️ Revisar"
        } for u in st.session_state.usuarios])
        st.table(df)
