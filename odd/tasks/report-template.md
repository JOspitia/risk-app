# Report template — Freshservice-style analytics canvas

> A generic, reusable report template: a modular grid of widgets, swappable
> chart types, visual customization per widget and per report, and analytic
> interaction (filters, drill-down, underlying data).

**Spec source:** the request of the customer on 2026-12-07, quoted in `## Specs`.

---

## Specs

S1
: "implemente fresh service pero quiero decirle a la ia que me implemente una
plantilla de graficos generica"

S2
: "1. Estructura de Reporte y Widgets:
- Un lienzo principal con modo "Ver" y "Editar" (o botón de personalizar/ajustes).
- Widgets modulares dentro de una cuadrícula flexible (grid) que soporten redimensionar, reordenar/apilar y agregar/eliminar widgets desde una galería o plantilla base.
- Cada widget debe aceptar una configuración de datos genérica (métrica/agregación, campo "group by", filtros y orden) para poder conectarlo a cualquier módulo o dataset sin acoplarlo a un dominio fijo."

S3
: "2. Tipos de visualización intercambiables por widget:
- Tarjeta KPI (número principal + subtítulo/contexto).
- Gráfico de barras (vertical, horizontal, agrupado y apilado).
- Gráfico circular / de dona y de líneas / área.
- Mapa de calor (heatmap) y tabla resumen / datos subyacentes.
- Selector para cambiar el tipo de gráfico del widget conservando su configuración base."

S4
: "3. Personalización visual ("Customise a report's look"):
- Panel o modal de estilo para personalizar a nivel de reporte/página y a nivel de widget individual: color de fondo (hex/RGB), opacidad, borde (color, grosor, radio de esquinas y lados visibles), título (texto, color, mostrar/ocultar) y opción de "restablecer al estilo general del reporte".
- Soporte de paletas de colores (unicolor para barras/KPIs, paleta personalizada para categorías/series y paleta secuencial para heatmaps)."

S5
: "4. Interacción y datos:
- Filtros aplicables a nivel de widget y/o de reporte.
- Interacción de clic en segmentos/barras (drill-down o filtrado cruzado) y opción para alternar hacia "ver datos subyacentes" en formato tabular."

S6
: "Entrega el código limpio, tipado y modular, listo para integrar en mi proyecto y alimentar con datos mock o reales."

S7
: "Si ya tienes el stack definido (por ejemplo React, Angular, Vue, Tailwind, Chart.js, ECharts o Recharts), añade al inicio del prompt qué librería de UI y gráficos quieras usar para evitar que elija otra por defecto."

S8
: "Si quieres integrarlo a una vista existente (como tu panel de vulnerabilidades/riesgos o administración), indícale que envuelva la plantilla en un componente <ReportBuilder/> o <AnalyticsTemplate/> que reciba widgetsConfig y dataSource por props."

S10
: "Rediseña por completo la experiencia de personalización de indicadores ("Customize indicators"). Reemplaza el modal actual de formularios apilados ("Widget 1", "Move up/down") por un editor visual interactivo estilo Power BI / Looker Studio con edición directa en el lienzo (WYSIWYG)."

S11
: "1. Lienzo interactivo (Canvas WYSIWYG):
- Elimina el modal bloqueante. Al activar "Edit / Customize", el dashboard entra en modo estudio con una cuadrícula (grid) visible de fondo.
- Cada widget debe poder seleccionarse con un clic (mostrando un borde activo y controles de redimensionado en esquinas/bordes), arrastrarse para reordenar (drag-and-drop) y duplicarse o eliminarse desde un menú flotante en su esquina.
- Todos los cambios de datos o estilo deben reflejarse en vivo (tiempo real) sobre el gráfico seleccionado."

S12
: "2. Panel lateral derecho tipo Power BI (Inspector contextual):
- Al seleccionar un widget, muestra un panel lateral fijo a la derecha organizado en 3 pestañas con iconos:
  a) "Visualizaciones": cuadrícula de iconos para cambiar con un clic entre Tarjeta KPI, Barras horizontales, Barras verticales, Barras apiladas, Dona/Pastel, Líneas/Área y Tabla.
  b) "Datos" (Data Wells): bloques claros para asignar Métrica (Values), Agrupar por (Axis), Desglose (Legend) y Filtros (Scope, Period, Target date, Service), con opción de arrastrar campos desde un panel de "Campos disponibles" o elegirlos rápidamente.
  c) "Formato" (estilo Freshservice Analytics): acordeones desplegables para Título, Fondo y Opacidad, Borde y Radio de esquinas, Paleta de colores del gráfico y Etiquetas de datos."

S13
: "3. Barra superior de herramientas (Editor Toolbar):
- Incluye acciones rápidas: "+ Agregar gráfico", "+ Agregar KPI", selector de tema/paleta global, botón de "Restablecer diseño", "Deshacer" y botón principal "Listo / Guardar vista"."

S14
: "Mantén la coherencia con el tema claro/oscuro actual de la aplicación y haz que la arquitectura sea genérica para reutilizar este constructor de reportes en otras vistas."

S9
: Project constraints that the delivery inherits: Vue 3.5.46 + TypeScript 6 + Tailwind 4 +
Chart.js 4.6.3 (S7); the design system of `docs/FRONTEND-ARCHITECTURE.md` (square corners,
no chart animation, the palette of the mode, every value published as text); the hexagonal
backend and its English contract; the OpenAPI snapshot; ADR-88 and ADR-89.

---

## Tasks

| ID | Task | Specs | Route | Commit |
|---|---|---|---|---|
| T1 | ADR-90 and the pending decisions: the model of the widget configuration (the visual, the filters, the sort), and the record of the customer decisions that stay open | S1, S4, S9 | parent | `docs(adr)` |
| T2 | The domain rules of the report widget: the chart types, the palettes, the style attributes, the filters, and the validation of the payload the API persists | S2, S3, S4 | parent | `feat(dashboard)` |
| T3 | The aggregate with the filters of the widget, and the bounded endpoint of the underlying data | S5 | parent | `feat(dashboard)` |
| T4 | The generic engine `AnalyticsTemplate`: the canvas, the studio mode with the visible grid, the selection, the drag and drop, the resize handles, the corner menu and the duplicate | S2, S10, S11, S8 | parent | `feat(report)` |
| T5 | The catalog of chart types and the palettes over Chart.js | S3, S4 | parent | `feat(report)` |
| T6 | The inspector: the three tabs — the type grid, the data wells, the format accordions — and the toolbar with the undo, the reset and the save | S4, S12, S13 | parent | `feat(report)` |
| T7 | The filters, the drill-down, and the underlying data table | S5 | parent | `feat(report)` |
| T8 | The home consumes the template through the risks data source; the documentation and the tests | S6, S8, S9, S14 | parent | `feat(home)` |

Each unit travels with its tests and with the documentation it changes. The delivery is one
pull request for the branch, as the previous ones.

---

## Log

L1
: 2026-12-07 — "implemente fresh service pero quiero decirle a la ia que me implemente una
plantilla de graficos generica pero no sabria como decirle que quiero algo asi
https://support.freshworks.com/support/solutions/articles/50000002368-customise-a-report-s-look",
with the four requirement blocks quoted in S2 to S5, the delivery clauses of S6 to S8, and
the two Freshworks references.

L2
: 2026-12-07 — Decision taken while writing the tasks: the template is **generic**, not
coupled to the risk domain. `AnalyticsTemplate` receives the widget configuration and the
data source by props (S8); the risks metrics are one consumer of it, not the template
itself. The stack is already fixed (S7): Vue 3.5.46, Tailwind 4 and Chart.js 4.6.3, so
no other library is added.

L3
: 2026-12-07 — Decision taken while writing the tasks: the resizing of a widget is done
with the width and the height of the grid, edited with controls, not with a drag handle.
The design system keeps the controls at 40 px and the keyboard operable, and a drag
handle is a gesture the project does not use elsewhere.

L5
: 2026-12-07 — The customer sent a second, sharper specification of the same feature: the
modal is **replaced** by a WYSIWYG studio on the canvas itself (S10 to S14). The modal of
stacked forms is therefore removed, not extended: the studio is a mode of the template, the
inspector is a side panel with three tabs, and the toolbar is a top bar. The changes are
live, and the layout is only persisted when the session is closed with "Done".

L6
: 2026-12-07 — Decision taken while writing the tasks: the drag and the resize use the
pointer, and every action that the pointer offers also has a **keyboard** equivalent (the
menu of the corner offers move up, move down, duplicate and delete, and the size of a widget
is also changed with two controls). A gesture that only the mouse has is a gesture that
some users cannot reach.

L4
: 2026-12-07 — Decision taken while writing the tasks: the customization of the look
(background, opacity, border, title) is stored with the layout and validated by the
domain, but the values that the design system owns (the palette, the radius of the
corners) keep their token when the widget does not override them. The style panel is
therefore an override, not a second design system.
