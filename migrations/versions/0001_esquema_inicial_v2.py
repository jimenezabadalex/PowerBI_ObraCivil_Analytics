"""Esquema relacional inicial de la V2 (15 tablas).

Revision ID: 0001_esquema_inicial_v2
Revises:
Create Date: 2026-12-16 23:15:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0001_esquema_inicial_v2"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _id_col() -> sa.types.TypeEngine:
    return (
        sa.BigInteger()
        .with_variant(mysql.BIGINT(unsigned=True), "mysql")
        .with_variant(sa.Integer(), "sqlite")
    )


def _uint_col() -> sa.types.TypeEngine:
    return sa.Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")


MYSQL_KWARGS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}


def upgrade() -> None:
    # 1. cuentas_bancarias
    op.create_table(
        "cuentas_bancarias",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("codigo", sa.String(length=32), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("entidad", sa.String(length=120), nullable=False),
        sa.Column("iban_enmascarado", sa.String(length=34), nullable=True),
        sa.Column("moneda", sa.CHAR(length=3), nullable=False, server_default="EUR"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("codigo", name="uq_cuentas_bancarias_codigo"),
        **MYSQL_KWARGS,
    )

    # 2. categorias
    op.create_table(
        "categorias",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("codigo", sa.String(length=64), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column(
            "naturaleza",
            sa.Enum(
                "OPERATIVO",
                "FISCAL",
                "FINANCIERO",
                "ADMINISTRATIVO",
                "NO_OPERATIVO",
                name="naturalezacategoria",
            ),
            nullable=False,
        ),
        sa.Column(
            "direccion_esperada",
            sa.Enum("INGRESO", "GASTO", "AMBOS", name="direccionmovimiento"),
            nullable=False,
        ),
        sa.Column("es_ingreso_operativo", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("codigo", name="uq_categorias_codigo"),
        sa.UniqueConstraint("nombre", name="uq_categorias_nombre"),
        **MYSQL_KWARGS,
    )

    # 3. contrapartes
    op.create_table(
        "contrapartes",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("nombre", sa.String(length=180), nullable=False),
        sa.Column("nombre_normalizado", sa.String(length=180), nullable=False),
        sa.Column(
            "tipo_contraparte",
            sa.Enum(
                "CLIENTE",
                "PROVEEDOR",
                "MIXTO",
                "ORGANISMO_PUBLICO",
                "ENTIDAD_FINANCIERA",
                "OTRO",
                name="tipocontraparte",
            ),
            nullable=False,
        ),
        sa.Column("nif_cif", sa.String(length=32), nullable=True),
        sa.Column("alias_anonimo", sa.String(length=64), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("nombre_normalizado", name="uq_contrapartes_nombre_normalizado"),
        sa.UniqueConstraint("nif_cif", name="uq_contrapartes_nif_cif"),
        **MYSQL_KWARGS,
    )

    # 4. lotes_importacion
    op.create_table(
        "lotes_importacion",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("cuenta_id", _id_col(), nullable=False),
        sa.Column("nombre_archivo", sa.String(length=255), nullable=False),
        sa.Column("hash_archivo", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "formato",
            sa.Enum("CSV", "XLSX", name="formatoimportacion"),
            nullable=False,
        ),
        sa.Column(
            "estado",
            sa.Enum("BORRADOR", "CONFIRMADO", "CANCELADO", "ERROR", name="estadoloteimportacion"),
            nullable=False,
        ),
        sa.Column("filas_totales", _uint_col(), nullable=False, server_default="0"),
        sa.Column("filas_nuevas", _uint_col(), nullable=False, server_default="0"),
        sa.Column("filas_duplicadas", _uint_col(), nullable=False, server_default="0"),
        sa.Column("alertas_discontinuidad", _uint_col(), nullable=False, server_default="0"),
        sa.Column("fecha_min_movimiento", sa.Date(), nullable=True),
        sa.Column("fecha_max_movimiento", sa.Date(), nullable=True),
        sa.Column("observaciones", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas_bancarias.id"],
            name="fk_lotes_importacion_cuenta_id_cuentas_bancarias",
            ondelete="RESTRICT",
        ),
        **MYSQL_KWARGS,
    )
    op.create_index("ix_lotes_importacion_cuenta_fecha", "lotes_importacion", ["cuenta_id", "created_at"])

    # 5. reglas_clasificacion
    op.create_table(
        "reglas_clasificacion",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("categoria_id", _id_col(), nullable=False),
        sa.Column("patron", sa.String(length=255), nullable=False),
        sa.Column("patron_normalizado", sa.String(length=255), nullable=False),
        sa.Column(
            "tipo_coincidencia",
            sa.Enum("CONTIENE", "EMPIEZA_POR", "EXACTA", "REGEX", name="tipocoincidenciaregla"),
            nullable=False,
        ),
        sa.Column(
            "direccion_movimiento",
            sa.Enum("INGRESO", "GASTO", "AMBOS", name="direccionmovimiento"),
            nullable=False,
        ),
        sa.Column("prioridad", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["categoria_id"],
            ["categorias.id"],
            name="fk_reglas_clasificacion_categoria_id_categorias",
            ondelete="RESTRICT",
        ),
        **MYSQL_KWARGS,
    )
    op.create_index(
        "ix_reglas_clasificacion_activa_prioridad",
        "reglas_clasificacion",
        ["activa", "prioridad"],
    )

    # 6. movimientos_bancarios
    op.create_table(
        "movimientos_bancarios",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("cuenta_id", _id_col(), nullable=False),
        sa.Column("lote_id", _id_col(), nullable=False),
        sa.Column("fecha_operacion", sa.Date(), nullable=False),
        sa.Column("fecha_valor", sa.Date(), nullable=False),
        sa.Column("nro_apunte", sa.String(length=64), nullable=True),
        sa.Column("concepto_original", sa.String(length=500), nullable=False),
        sa.Column("concepto_normalizado", sa.String(length=500), nullable=False),
        sa.Column("contraparte_extraida", sa.String(length=255), nullable=True),
        sa.Column("importe", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("saldo", sa.DECIMAL(14, 2), nullable=True),
        sa.Column(
            "tipo_flujo",
            sa.Enum("INGRESO", "GASTO", "NEUTRO", name="tipoflujo"),
            nullable=False,
        ),
        sa.Column("hash_deduplicacion", sa.CHAR(length=64), nullable=False),
        sa.Column("categoria_id", _id_col(), nullable=True),
        sa.Column("regla_aplicada_id", _id_col(), nullable=True),
        sa.Column("contraparte_id", _id_col(), nullable=True),
        sa.Column(
            "estado_clasificacion",
            sa.Enum("AUTO", "AMBIGUO", "SIN_CLASIFICAR", "REVISADO_MANUAL", name="estadoclasificacion"),
            nullable=False,
        ),
        sa.Column("revisado_manual", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("revisado_at", sa.DateTime(), nullable=True),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas_bancarias.id"],
            name="fk_movimientos_bancarios_cuenta_id_cuentas_bancarias",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes_importacion.id"],
            name="fk_movimientos_bancarios_lote_id_lotes_importacion",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["categoria_id"],
            ["categorias.id"],
            name="fk_movimientos_bancarios_categoria_id_categorias",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["regla_aplicada_id"],
            ["reglas_clasificacion.id"],
            name="fk_movimientos_bancarios_regla_aplicada_id_reglas_clasificacion",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["contraparte_id"],
            ["contrapartes.id"],
            name="fk_movimientos_bancarios_contraparte_id_contrapartes",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("hash_deduplicacion", name="uq_movimientos_bancarios_hash_deduplicacion"),
        **MYSQL_KWARGS,
    )
    op.create_index("ix_movimientos_cuenta_fecha", "movimientos_bancarios", ["cuenta_id", "fecha_operacion"])
    op.create_index("ix_movimientos_estado_clasificacion", "movimientos_bancarios", ["estado_clasificacion"])

    # 7. facturas_emitidas
    op.create_table(
        "facturas_emitidas",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("numero_factura", sa.String(length=64), nullable=False),
        sa.Column("contraparte_id", _id_col(), nullable=False),
        sa.Column("fecha_emision", sa.Date(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column(
            "linea_negocio",
            sa.Enum("OBRA_CIVIL", "AGRICOLA", "OTROS", name="lineanegocio"),
            nullable=False,
        ),
        sa.Column("base_imponible", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("iva_porcentaje", sa.DECIMAL(5, 2), nullable=False, server_default="0.00"),
        sa.Column("iva_importe", sa.DECIMAL(14, 2), nullable=False, server_default="0.00"),
        sa.Column("retencion_porcentaje", sa.DECIMAL(5, 2), nullable=False, server_default="0.00"),
        sa.Column("retencion_importe", sa.DECIMAL(14, 2), nullable=False, server_default="0.00"),
        sa.Column("total_factura", sa.DECIMAL(14, 2), nullable=False),
        sa.Column(
            "estado",
            sa.Enum("EMITIDA", "PARCIALMENTE_COBRADA", "COBRADA", "ANULADA", name="estadofactura"),
            nullable=False,
        ),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["contraparte_id"],
            ["contrapartes.id"],
            name="fk_facturas_emitidas_contraparte_id_contrapartes",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("numero_factura", name="uq_facturas_emitidas_numero_factura"),
        sa.CheckConstraint("base_imponible >= 0", name="base_imponible_no_negativa"),
        sa.CheckConstraint("total_factura >= 0", name="total_factura_no_negativo"),
        **MYSQL_KWARGS,
    )
    op.create_index("ix_facturas_emitidas_cliente_fecha", "facturas_emitidas", ["contraparte_id", "fecha_emision"])

    # 8. conciliaciones_facturas
    op.create_table(
        "conciliaciones_facturas",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("factura_id", _id_col(), nullable=False),
        sa.Column("movimiento_id", _id_col(), nullable=False),
        sa.Column("importe_aplicado", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("fecha_conciliacion", sa.Date(), nullable=False),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["factura_id"],
            ["facturas_emitidas.id"],
            name="fk_conciliaciones_facturas_factura_id_facturas_emitidas",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_id"],
            ["movimientos_bancarios.id"],
            name="fk_conciliaciones_facturas_movimiento_id_movimientos_bancarios",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("factura_id", "movimiento_id", name="uq_conciliacion_factura_movimiento"),
        sa.CheckConstraint("importe_aplicado > 0", name="importe_aplicado_positivo"),
        **MYSQL_KWARGS,
    )

    # 9. prestamos
    op.create_table(
        "prestamos",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("codigo", sa.String(length=64), nullable=False),
        sa.Column("nombre", sa.String(length=180), nullable=False),
        sa.Column("contraparte_id", _id_col(), nullable=False),
        sa.Column("activo_financiado", sa.String(length=180), nullable=True),
        sa.Column("fecha_inicio", sa.Date(), nullable=False),
        sa.Column("fecha_fin", sa.Date(), nullable=True),
        sa.Column("capital_inicial", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("tipo_interes_anual", sa.DECIMAL(6, 4), nullable=False, server_default="0.0000"),
        sa.Column("num_cuotas", sa.Integer(), nullable=False),
        sa.Column(
            "estado",
            sa.Enum("ACTIVO", "AMORTIZADO", "CANCELADO", name="estadoprestamo"),
            nullable=False,
        ),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["contraparte_id"],
            ["contrapartes.id"],
            name="fk_prestamos_contraparte_id_contrapartes",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("codigo", name="uq_prestamos_codigo"),
        sa.CheckConstraint("capital_inicial > 0", name="capital_inicial_positivo"),
        sa.CheckConstraint("num_cuotas > 0", name="num_cuotas_positivo"),
        **MYSQL_KWARGS,
    )

    # 10. prestamo_cuotas
    op.create_table(
        "prestamo_cuotas",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("prestamo_id", _id_col(), nullable=False),
        sa.Column("numero_cuota", sa.Integer(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=False),
        sa.Column("cuota_total", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("capital_amortizado", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("intereses", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("comisiones", sa.DECIMAL(14, 2), nullable=False, server_default="0.00"),
        sa.Column("capital_pendiente_tras_cuota", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("movimiento_id", _id_col(), nullable=True),
        sa.Column(
            "estado",
            sa.Enum("PENDIENTE", "PAGADA", "CONCILIADA", name="estadocuotaprestamo"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["prestamo_id"],
            ["prestamos.id"],
            name="fk_prestamo_cuotas_prestamo_id_prestamos",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_id"],
            ["movimientos_bancarios.id"],
            name="fk_prestamo_cuotas_movimiento_id_movimientos_bancarios",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("prestamo_id", "numero_cuota", name="uq_prestamo_numero_cuota"),
        sa.UniqueConstraint("movimiento_id", name="uq_prestamo_cuotas_movimiento_id"),
        sa.CheckConstraint("numero_cuota > 0", name="numero_cuota_positivo"),
        sa.CheckConstraint("cuota_total > 0", name="cuota_total_positiva"),
        sa.CheckConstraint("capital_amortizado >= 0", name="capital_amortizado_no_negativo"),
        sa.CheckConstraint("intereses >= 0", name="intereses_no_negativos"),
        sa.CheckConstraint("comisiones >= 0", name="comisiones_no_negativas"),
        sa.CheckConstraint(
            "ROUND(cuota_total, 2) = ROUND(capital_amortizado + intereses + comisiones, 2)",
            name="cuota_igual_desglose",
        ),
        **MYSQL_KWARGS,
    )

    # 11. subvenciones
    op.create_table(
        "subvenciones",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("codigo", sa.String(length=64), nullable=False),
        sa.Column("nombre", sa.String(length=180), nullable=False),
        sa.Column("contraparte_id", _id_col(), nullable=False),
        sa.Column("fecha_solicitud", sa.Date(), nullable=True),
        sa.Column("fecha_concesion", sa.Date(), nullable=True),
        sa.Column("importe_solicitado", sa.DECIMAL(14, 2), nullable=True),
        sa.Column("importe_concedido", sa.DECIMAL(14, 2), nullable=True),
        sa.Column(
            "estado",
            sa.Enum(
                "SOLICITADA",
                "CONCEDIDA",
                "PARCIALMENTE_COBRADA",
                "COBRADA",
                "DENEGADA",
                "RENUNCIADA",
                name="estadosubvencion",
            ),
            nullable=False,
        ),
        sa.Column("condiciones", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["contraparte_id"],
            ["contrapartes.id"],
            name="fk_subvenciones_contraparte_id_contrapartes",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("codigo", name="uq_subvenciones_codigo"),
        sa.CheckConstraint(
            "importe_solicitado IS NULL OR importe_solicitado >= 0",
            name="importe_solicitado_no_negativo",
        ),
        sa.CheckConstraint(
            "importe_concedido IS NULL OR importe_concedido >= 0",
            name="importe_concedido_no_negativo",
        ),
        **MYSQL_KWARGS,
    )

    # 12. subvencion_cobros
    op.create_table(
        "subvencion_cobros",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("subvencion_id", _id_col(), nullable=False),
        sa.Column("movimiento_id", _id_col(), nullable=False),
        sa.Column("importe_cobrado", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("fecha_cobro", sa.Date(), nullable=False),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["subvencion_id"],
            ["subvenciones.id"],
            name="fk_subvencion_cobros_subvencion_id_subvenciones",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_id"],
            ["movimientos_bancarios.id"],
            name="fk_subvencion_cobros_movimiento_id_movimientos_bancarios",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("movimiento_id", name="uq_subvencion_cobros_movimiento_id"),
        sa.CheckConstraint("importe_cobrado > 0", name="importe_cobrado_positivo"),
        **MYSQL_KWARGS,
    )

    # 13. estimaciones_fiscales
    op.create_table(
        "estimaciones_fiscales",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("ejercicio", sa.SmallInteger(), nullable=False),
        sa.Column(
            "periodo",
            sa.Enum("T1", "T2", "T3", "T4", "ANUAL", name="periodofiscal"),
            nullable=False,
        ),
        sa.Column("modelo_fiscal", sa.String(length=32), nullable=False),
        sa.Column("es_estimacion", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("base_calculo_estimada", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("cuota_estimada", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("supuestos_calculo", sa.Text(), nullable=False),
        sa.Column(
            "estado",
            sa.Enum(
                "ESTIMACION_BORRADOR",
                "ESTIMACION_VALIDADA",
                "CONTRASTADA_ASESORIA",
                name="estadoestimacionfiscal",
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("es_estimacion = 1", name="siempre_es_estimacion"),
        sa.CheckConstraint("ejercicio >= 2000 AND ejercicio <= 2100", name="ejercicio_valido"),
        **MYSQL_KWARGS,
    )
    op.create_index(
        "ix_estimaciones_fiscales_ejercicio_periodo",
        "estimaciones_fiscales",
        ["ejercicio", "periodo", "modelo_fiscal"],
    )

    # 14. estimacion_fiscal_movimientos
    op.create_table(
        "estimacion_fiscal_movimientos",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("estimacion_id", _id_col(), nullable=False),
        sa.Column("movimiento_id", _id_col(), nullable=False),
        sa.Column("importe_asignado", sa.DECIMAL(14, 2), nullable=False),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(
            ["estimacion_id"],
            ["estimaciones_fiscales.id"],
            name="fk_estimacion_fiscal_movimientos_estimacion_id_estimaciones_fiscales",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_id"],
            ["movimientos_bancarios.id"],
            name="fk_estimacion_fiscal_movimientos_movimiento_id_movimientos_bancarios",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("estimacion_id", "movimiento_id", name="uq_estimacion_movimiento"),
        **MYSQL_KWARGS,
    )

    # 15. auditoria_eventos
    op.create_table(
        "auditoria_eventos",
        sa.Column("id", _id_col(), primary_key=True, autoincrement=True),
        sa.Column("entidad", sa.String(length=64), nullable=False),
        sa.Column("entidad_id", _id_col(), nullable=True),
        sa.Column("accion", sa.String(length=64), nullable=False),
        sa.Column("detalle_json", sa.Text(), nullable=True),
        sa.Column(
            "origen",
            sa.Enum("STREAMLIT", "ETL", "CLI", name="origenauditoria"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        **MYSQL_KWARGS,
    )
    op.create_index("ix_auditoria_entidad_fecha", "auditoria_eventos", ["entidad", "entidad_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_auditoria_entidad_fecha", table_name="auditoria_eventos")
    op.drop_table("auditoria_eventos")

    op.drop_table("estimacion_fiscal_movimientos")
    op.drop_index("ix_estimaciones_fiscales_ejercicio_periodo", table_name="estimaciones_fiscales")
    op.drop_table("estimaciones_fiscales")

    op.drop_table("subvencion_cobros")
    op.drop_table("subvenciones")

    op.drop_table("prestamo_cuotas")
    op.drop_table("prestamos")

    op.drop_table("conciliaciones_facturas")
    op.drop_index("ix_facturas_emitidas_cliente_fecha", table_name="facturas_emitidas")
    op.drop_table("facturas_emitidas")

    op.drop_index("ix_movimientos_estado_clasificacion", table_name="movimientos_bancarios")
    op.drop_index("ix_movimientos_cuenta_fecha", table_name="movimientos_bancarios")
    op.drop_table("movimientos_bancarios")

    op.drop_index("ix_reglas_clasificacion_activa_prioridad", table_name="reglas_clasificacion")
    op.drop_table("reglas_clasificacion")

    op.drop_index("ix_lotes_importacion_cuenta_fecha", table_name="lotes_importacion")
    op.drop_table("lotes_importacion")

    op.drop_table("contrapartes")
    op.drop_table("categorias")
    op.drop_table("cuentas_bancarias")
