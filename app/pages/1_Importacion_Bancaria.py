"""Página 1: Importación incremental de movimientos bancarios (vista previa -> confirmación)."""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import pandas as pd
import streamlit as st

from components.db_context import abrir_sesion
from components.ui_helpers import (
    asegurar_conexion_bd,
    etiqueta_estado_clasificacion,
    formatear_euros,
)
from obra_civil.db.models.enums import FormatoImportacion, OrigenAuditoria
from obra_civil.etl.readers import PerfilImportacion
from obra_civil.services.catalog_service import (
    crear_cuenta_bancaria,
    listar_cuentas,
    listar_lotes_recientes,
)
from obra_civil.services.import_service import (
    VistaPreviaImportacion,
    confirmar_importacion,
    previsualizar_importacion,
)


def _render_alta_cuenta_rapida() -> None:
    with st.expander("Dar de alta nueva cuenta bancaria"):
        with st.form("form_alta_cuenta_import"):
            col1, col2, col3 = st.columns(3)
            codigo = col1.text_input("Código*", placeholder="CTA_OBRA_01")
            nombre = col2.text_input("Nombre*", placeholder="Cuenta Operativa")
            entidad = col3.text_input("Entidad*", placeholder="BANCO_DEMO")
            iban = st.text_input("IBAN enmascarado (opcional)", placeholder="ES00 **** **** 0000")
            if st.form_submit_button("Guardar cuenta"):
                try:
                    with abrir_sesion() as session:
                        crear_cuenta_bancaria(
                            session,
                            codigo=codigo,
                            nombre=nombre,
                            entidad=entidad,
                            iban_enmascarado=iban or None,
                        )
                    st.success("Cuenta creada correctamente.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _render_vista_previa(vista: VistaPreviaImportacion) -> None:
    st.subheader(f"Vista previa: {vista.nombre_archivo}")

    if vista.archivo_ya_importado_antes:
        st.info("Este mismo archivo (mismo SHA-256) ya fue importado previamente en esta cuenta.")

    if vista.errores_estructura:
        for err in vista.errores_estructura:
            st.error(err)
        return

    assert vista.metricas is not None
    m = vista.metricas

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total filas", m.total_filas)
    c2.metric("Nuevos", m.nuevos)
    c3.metric("Ya existentes", m.existentes)
    c4.metric("Posibles duplicados", m.posibles_duplicados)
    c5.metric("Alertas discontinuidad", m.alertas_discontinuidad)
    c6.metric("Filas con error", m.filas_con_errores)

    if vista.alertas_discontinuidad:
        st.warning("Se detectaron discontinuidades de saldo o huecos temporales:")
        for alerta in vista.alertas_discontinuidad:
            st.write(f"- **[{alerta.tipo}]** {alerta.mensaje}")

    if vista.filas_invalidas:
        st.error(f"Se encontraron {len(vista.filas_invalidas)} fila(s) con errores de formato:")
        df_err = pd.DataFrame(
            [
                {
                    "Fila": r.fila_origen,
                    "Concepto": r.concepto_original,
                    "Errores": "; ".join(r.errores),
                }
                for r in vista.filas_invalidas
            ]
        )
        st.dataframe(df_err, use_container_width=True, hide_index=True)

    nuevos = [item for item in vista.movimientos if not item.ya_existe_en_bd]
    if nuevos:
        st.markdown("**Movimientos nuevos detectados (a insertar tras confirmar):**")
        df_nuevos = pd.DataFrame(
            [
                {
                    "Fila": item.registro.fila_origen,
                    "Fecha op.": item.registro.fecha_operacion,
                    "Concepto": item.registro.concepto_original,
                    "Importe": formatear_euros(item.registro.importe),
                    "Saldo": formatear_euros(item.registro.saldo),
                    "Clasificación propuesta": (
                        item.clasificacion.categoria_nombre
                        if item.clasificacion and item.clasificacion.categoria_nombre
                        else "—"
                    ),
                    "Estado": (
                        etiqueta_estado_clasificacion(item.clasificacion.estado)
                        if item.clasificacion
                        else "—"
                    ),
                    "Aviso duplicado": item.motivo_duplicado or "",
                }
                for item in nuevos
            ]
        )
        st.dataframe(df_nuevos, use_container_width=True, hide_index=True)
    else:
        st.info("No hay movimientos nuevos para importar (todos ya existen en la base de datos).")

    if vista.puede_confirmarse:
        permitir_parcial = False
        if vista.filas_invalidas:
            permitir_parcial = st.checkbox(
                "Autorizo importar únicamente las filas válidas omitiendo las filas con error."
            )
        observaciones = st.text_input("Observaciones del lote (opcional)", key="obs_lote_import")
        if st.button("Confirmar e importar en base de datos", type="primary"):
            try:
                with abrir_sesion() as session:
                    resultado = confirmar_importacion(
                        session,
                        vista,
                        origen=OrigenAuditoria.STREAMLIT,
                        permitir_con_errores_fila=permitir_parcial,
                        observaciones=observaciones or None,
                    )
                st.session_state.pop("vista_previa_importacion", None)
                st.success(
                    f"Lote #{resultado.lote_id} confirmado: {resultado.insertados} movimientos "
                    f"insertados, {resultado.omitidos_existentes} existentes omitidos."
                )
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def main() -> None:
    st.set_page_config(page_title="Importación Bancaria — V2", layout="wide")
    st.title("1 · Importación Incremental de Movimientos Bancarios")

    if not asegurar_conexion_bd():
        return

    with abrir_sesion() as session:
        cuentas = listar_cuentas(session, solo_activas=True)

    _render_alta_cuenta_rapida()

    if not cuentas:
        st.warning("Cree al menos una cuenta bancaria activa antes de importar extractos.")
        return

    mapa_cuentas = {f"{c.codigo} — {c.nombre} ({c.entidad})": c.id for c in cuentas}
    etiqueta_cuenta = st.selectbox("Cuenta bancaria destino", list(mapa_cuentas.keys()))
    cuenta_id = mapa_cuentas[etiqueta_cuenta]

    archivo = st.file_uploader(
        "Seleccione un extracto bancario (CSV o Excel)",
        type=["csv", "xlsx"],
        help="En desarrollo utilice exclusivamente extractos sintéticos (p. ej. data/synthetic/).",
    )

    col_fmt, col_hdr, col_sep = st.columns(3)
    formato_str = col_fmt.selectbox("Formato", ["AUTO", "CSV", "XLSX"])
    fila_cabecera = col_hdr.number_input(
        "Fila de cabecera (0 = primera fila; 3 = formato Excel V1)",
        min_value=0,
        max_value=20,
        value=0 if (archivo is None or archivo.name.lower().endswith(".csv")) else 3,
        step=1,
    )
    separador_opt = col_sep.selectbox("Separador CSV", ["AUTO", ";", ","])

    if archivo is not None and st.button("Analizar archivo (vista previa)"):
        formato = (
            FormatoImportacion.XLSX
            if (
                formato_str == "XLSX"
                or (formato_str == "AUTO" and archivo.name.lower().endswith(".xlsx"))
            )
            else FormatoImportacion.CSV
        )
        perfil = PerfilImportacion(
            formato=formato,
            separador=None if separador_opt == "AUTO" else separador_opt,
            fila_cabecera=int(fila_cabecera),
        )
        try:
            with abrir_sesion() as session:
                vista = previsualizar_importacion(
                    session,
                    cuenta_id=cuenta_id,
                    fuente=archivo.getvalue(),
                    nombre_archivo=archivo.name,
                    perfil=perfil,
                )
            st.session_state["vista_previa_importacion"] = vista
        except Exception as exc:
            st.error(f"Error al analizar el archivo: {exc}")

    vista_actual: VistaPreviaImportacion | None = st.session_state.get("vista_previa_importacion")
    if vista_actual is not None and vista_actual.cuenta_id == cuenta_id:
        st.divider()
        _render_vista_previa(vista_actual)

    st.divider()
    st.subheader("Histórico reciente de lotes importados")
    with abrir_sesion() as session:
        lotes = listar_lotes_recientes(session, cuenta_id=cuenta_id, limite=15)

    if lotes:
        df_lotes = pd.DataFrame(
            [
                {
                    "Lote": lote.id,
                    "Fecha": lote.created_at,
                    "Archivo": lote.nombre_archivo,
                    "Formato": lote.formato.value,
                    "Estado": lote.estado.value,
                    "Nuevos": lote.filas_nuevas,
                    "Duplicados": lote.filas_duplicadas,
                    "Alertas": lote.alertas_discontinuidad,
                    "Rango fechas": (
                        f"{lote.fecha_min_movimiento} → {lote.fecha_max_movimiento}"
                        if lote.fecha_min_movimiento
                        else "—"
                    ),
                }
                for lote in lotes
            ]
        )
        st.dataframe(df_lotes, use_container_width=True, hide_index=True)
    else:
        st.info("Todavía no hay lotes importados para esta cuenta.")


if __name__ == "__main__":
    main()
