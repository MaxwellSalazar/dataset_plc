# Datos de rendimiento de una red Powerline (PLC)

El proyecto compara la tasa de enlace que muestra la utilidad de TP-Link con las velocidades de subida y bajada a Internet medidas mediante Speedtest. El [CSV principal](plc_data.csv) contiene **3.600 filas** distribuidas en cuatro series, nueve posiciones del adaptador móvil y 100 registros por combinación.

## Datos y procedimiento

| Archivo | Contenido |
| --- | --- |
| [Datos en CSV](plc_data.csv) | Fuente del análisis. Usa UTF-8 con BOM, coma como separador y punto decimal. |
| [Libro consolidado](Consolidado_TPLink_Powerline_100Pruebas.xlsx) | La hoja `Datos` contiene las mismas ocho columnas y 3.600 filas que el CSV. Incluye hojas por serie y un resumen. |
| [Procedimiento experimental](Procedimiento%20experimental%20corregido.docx) | Montaje, equipos y método de adquisición descrito por el equipo. |
| [Auditoría de procedencia](Auditoria_PLC.xlsx) | Cotejo del consolidado con 246 registros transcritos de otras fuentes. La hoja `Pendientes` documenta discrepancias. La copia pública omite las direcciones IP y MAC. |
| [Gráficas de Wireshark](Evidencia_PLC/5_graficas_wireshark/) | Tres gráficas de tráfico disponibles como contexto del montaje. |

## Cómo interpretar las columnas

| Campo | Significado |
| --- | --- |
| `Prueba N°` | Índice de 1 a 100 dentro de cada combinación de serie y posición. |
| `Carga` | Etiqueta de serie. `Foco` corresponde a una lámpara de 15 W y `Capacitor` a un condensador de 45 µF. Según el procedimiento, `Motor` y `Carga inductiva` corresponden al mismo motor de 185 W. |
| `Distancia [m]` | Posición del adaptador móvil desde el inicio del cable, de 20 a 100 m en pasos de 10 m. El adaptador fijo está en el metro 10. |
| `Paquetes perdidos` | Pérdidas consignadas en la prueba de eco UDP. Todas las filas registran cero. |
| `Subida [Mbps]` y `Bajada [Mbps]` | Velocidades de acceso a Internet. El servidor de Speedtest podía variar entre pruebas. |
| `Tasa powerline [Mbps]` | Tasa de enlace indicada por la utilidad de TP-Link. El rendimiento útil de una transferencia local requiere una medición aparte. |
| `Archivo origen` | Nombre de archivo consignado durante la consolidación. |

La separación nominal entre adaptadores se obtiene restando 10 m a la posición registrada. Al aumentar la separación, también disminuye el tramo libre hasta el final del cable de 100 m. El diseño impide aislar ambos efectos. El CSV carece de una serie sin carga.

**Alcance de los datos.** La documentación del montaje y el libro de auditoría difieren sobre el número de ejecuciones originales. Faltan marcas de tiempo, identificadores individuales de Speedtest y registros UDP vinculados a cada fila. Las 3.600 filas permiten describir el consolidado. Su independencia y su correspondencia individual con ejecuciones originales siguen sin verificarse. Las 246 transcripciones de la auditoría se mantienen separadas del análisis.

## Reproducir el análisis

Desde la raíz del repositorio, en un entorno de Python 3.12, ejecute

```sh
python -m pip install -r requirements.txt
python plc_analysis.py
```

El [script](plc_analysis.py) comprueba las columnas, las etiquetas y el tamaño de los 36 grupos. Lee únicamente `plc_data.csv` y regenera los archivos de [resultados](plc_results/).

| Resultado | Contenido |
| --- | --- |
| [Resumen](plc_results/summary.json) | Recuentos, rangos, medianas y sensibilidad a valores atípicos. |
| [Estadísticos por grupo](plc_results/cell_stats.csv) | Media, dispersión y extremos de la tasa de enlace. |
| [Regresiones por serie](plc_results/regression_by_series.csv) | Pendientes y comparación de modelos según la separación nominal. |
| [Asociación con la posición](plc_results/position_association.csv) | Razón de correlación al cuadrado y coeficiente de Spearman para cada métrica. |
| [ANOVA de la tasa](plc_results/anova_rate.csv) y [ANOVA de los rangos](plc_results/anova_rank_rate.csv) | Análisis exploratorios por posición, serie e interacción. |

## Herramientas para nuevas mediciones

El directorio [plcbench](Evidencia_PLC/2_codigo/plcbench/) contiene un protocolo posterior para medir tráfico TCP y UDP local y conservar registros por sesión. `servidor.py` se ejecuta en la Raspberry Pi y `campana.py` en el cliente. `plc_comun.py` reúne las funciones compartidas y `auditar.py` revisa la estructura de un CSV. Los datos de futuras campañas deben mantenerse separados del consolidado de este repositorio.
