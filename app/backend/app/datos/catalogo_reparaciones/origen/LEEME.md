# Listados de origen del catálogo de reparaciones

Acá van los listados tal como se reciben (TXT con una denominación por línea, CSV o XLSX). No se editan: el script los lee y propone equivalencias en `../equivalencias_origen.csv`, que se revisan y aprueban a mano.

| Archivo | Qué es | Estado |
|---|---|---|
| `ejemplos_modulos_multimarca.txt` | Los cinco ejemplos de módulos Multimarca citados en los pedidos del 27/11/2026. **No es el catálogo completo** | Procesado con `proponer` |
| `modulos_multimarca.*` | El listado completo de módulos Multimarca (Samsung, Motorola, Xiaomi, LG): Cambio de módulo · Multimarca | **Falta: no está en el repositorio** |

Para procesar el listado completo, desde `app/backend`:

```powershell
.venv\Scripts\python -m scripts.catalogo_reparaciones proponer app\datos\catalogo_reparaciones\origen\modulos_multimarca.xlsx --tipo CR-002 --variante MULTIMARCA --repuesto Módulo [--columna NOMBRE_COLUMNA] --escribir
.venv\Scripts\python -m scripts.catalogo_reparaciones generar
.venv\Scripts\python -m scripts.catalogo_reparaciones validar
```

Este listado es solo de Cambio de módulo · Multimarca: no se usa para baterías ni para otras reparaciones.
