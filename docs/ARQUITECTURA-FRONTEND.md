# Arquitectura del frontend — Risk-app

> Como se ve y como esta construida la aplicacion del navegador: el sistema de diseno, los
> componentes, el mapa de pantallas y las reglas que no se negocian.
>
> El **por que** del producto esta en [CONTEXTO.md](CONTEXTO.md). La arquitectura del
> sistema entero esta en [ARQUITECTURA.md](ARQUITECTURA.md). Los **contratos de codigo**
> (los 9) estan en [../SKILL.md](../SKILL.md), y la seccion 11 es la parte del frontend.

- **Estado:** vigente
- **Ultima actualizacion:** 2026-11-29

---

## 1. Que es este documento

Este documento fija **como se ve** la aplicacion y **como esta armada por dentro** en el
navegador. Hay dos razones por las que existe:

1. **La aplicacion ya tiene una forma, y esa forma no se improvisa.** Sin una referencia
   escrita, cada pantalla se diseña distinto y el resultado se ve como un monton de
   pantallas pegadas. Este documento es la referencia: el mismo panel, el mismo boton, la
   misma tabla, en todas partes.
2. **Hay restricciones que no son negociables** (seccion 3). Son el tipo de restriccion
   que, si no esta escrita, se pierde en la primera pantalla que se hace con prisa.

Lo que este documento **no** es:

- No es una guia de uso. Eso son las historias de usuario, en [HU/](HU/).
- No es el contrato de la API. Eso esta en [ARQUITECTURA.md](ARQUITECTURA.md) seccion 5.
- No es una lista de componentes de libreria. **No hay libreria de componentes.** Los
  componentes de este proyecto son propios y viven en `frontend/src/components/`.

> **Quien decide.** Este documento es la fuente de verdad del diseno. Si una pantalla
> necesita apartarse de el, se anota aqui como `[PROPUESTO]` con su motivo, o se cambia
> la regla en este documento. Lo que no se hace es saltarse la regla en el codigo sin
> dejar rastro.

---

## 2. Los principios

`[DECIDIDO]` Siete principios. Cuando dos reglas chocan, gana el primero de la lista.

1. **Solido antes que decorativo.** Un panel es un rectangulo con un borde. No es una
   tarjeta flotante con sombra difusa, ni un vidrio, ni un degradado. La profundidad se
   construye con **bordes de 1 pixel**, no con sombras.
2. **Densidad de aplicacion empresarial.** La pantalla se llena de informacion util. No
   hay una sola caja en medio de una pagina vacia. El usuario es administrativo: lee
   tablas, compara filas y filtra. El espacio en blanco se gana con margenes, no con
   tarjetas sueltas en un canvas vacio.
3. **Azul y blanco.** La paleta es de una sola familia, en dos modos: oscuro y claro. El
   color se usa para marcar estado y accion, no para decorar.
4. **Un solo lenguaje visual.** Una tabla en el listado de documentos y una tabla en el
   panel de usuarios son **el mismo componente**, no dos parecidas.
5. **El estado se ve.** Cada pantalla tiene un estado de carga, un estado vacio y un
   estado de error, y los tres estan disenados.
6. **Sin adornos que no aportan.** Si un elemento no comunica nada, no se dibuja.
7. **Accesible por construccion.** Contraste verificado, foco visible, navegable con
   teclado. No es una capa que se agrega al final.

---

## 3. Las restricciones

`[DECIDIDO]` Hay dos clases de restriccion, y no son la misma:

- **Prohibido** (3.1 y 3.3): no se usa, en ningun caso, sin excepcion.
- **Restringido** (3.2): se usa solo donde aporta algo, y en una cantidad concreta de
  lugares que este documento enumera.

### 3.1 Glassmorfismo: prohibido

No hay "casi", ni "solo en esta pantalla", ni "es que se ve mejor".

| Prohibido | Por que |
|---|---|
| `backdrop-filter: blur(...)` | El desenfoque es el corazon del efecto |
| Fondos semitransparentes (`bg-white/10`, `rgba(...)`) | La traslucidez es el efecto |
| Vidrio sobre foto, gradiente o color | Sin fondo debajo no hay vidrio |
| Bordes brillantes y reflejos en los bordes | Parte del mismo efecto |

La profundidad se hace con **bordes opacos**. Un panel es `background: var(--color-superficie)`
con `border: 1px solid var(--color-borde)`. Nada mas.

### 3.2 Bordes redondeados: restringidos

`[DECIDIDO]` **Aqui hay que leer con atencion, porque el error es facil.**

Los bordes redondeados **no estan prohibidos**. estan **restringidos a los casos donde
aportan algo**. El error a evitar es el contrario: redondear todo, que es lo que hace que
una aplicacion parezca una maqueta en lugar de un sistema.

La regla:

> **Todo lo que contiene informacion o delimita una region va con esquina recta.**
> **Solo se redondea lo que por su forma comunica algo distinto.**

Lo que **si** va redondeado, y **solo** esto:

| Elemento | Radio | Por que ese y no otro |
|---|---|---|
| Avatar de persona | Completo (circulo) | El circulo es la convencion universal de "esta es una persona". Un cuadrado con iniciales se lee como un documento |
| Perilla del interruptor | Completo (circulo) | Un interruptor con perilla cuadrada no se reconoce como interruptor |
| Punto de estado (6 px) | Completo (circulo) | Es un punto. Un punto cuadrado es un artefacto |
| Nodo de la linea de tiempo (8 px) | Completo (circulo) | Distingue cada evento de la linea vertical sin agregar un icono decorativo |
| Insignia de estado (badge) | 2 px | Distingue la etiqueta del resto de la celda. Sin radio, un badge se confunde con una celda mas de la tabla |
| Barra de progreso (extremos) | 2 px | Comunica "barra". Un extremo cortado en seco se lee como un bloque de color |

Lo que **nunca** va redondeado:

| Elemento | Por que |
|---|---|
| Paneles, tarjetas, secciones | Contienen informacion. El borde recto dice "esto es un limite" |
| Tablas y sus celdas | Una celda redondeada rompe la retícula de la tabla |
| Campos de formulario | El radio comunica "campo de formulario de consumo", no "campo de sistema" |
| Botones | Deben alinearse en rejilla con el resto de la fila |
| Dialogos y menues | Son regiones, no objetos |
| Tarjetas de KPIs | Se alinean en rejilla; el radio las separa de la alineacion |
| Pestanas | El subrayado de 2 px ya marca la pestana activa |

> **El enfasis de la regla:** un campo de formulario con las esquinas redondeadas y un
> boton redondeado, uno al lado del otro, es exactamente el patrón que este proyecto no
> quiere. La esquina recta es lo que separa "aplicacion empresarial" de "producto de
> consumo".

### 3.3 Los disenos tipicos de inteligencia artificial: prohibidos

`[DECIDIDO]` Estos patrones son el signo visible de una interfaz generada. No se usan.

| Prohibido | Como se ve |
|---|---|
| Degradados decorativos | Cualquier `linear-gradient` que no sea un encabezado de tabla. La paleta es solida |
| Morado e indigo | Es la paleta por defecto de las interfaces generadas. Aqui el unico color es el azul de la seccion 4 |
| "Tarjetas" flotantes con sombra grande | `shadow-lg`, `shadow-2xl` y `drop-shadow` para separar un bloque de otro. La separacion es con borde |
| Transpacidad y desenfoque | Ver 3.1 |
| Emoji como icono | Los iconos son SVG monocromos. Un emoji en una interfaz administrativa es un descuido |
| Iconos con degradado o multicolor | Un icono tiene un color: el del texto que acompaña |
| Animaciones de entrada en cascada | Los bloques no "aparecen" escalonados al cargar |
| Animaciones decorativas | Los elementos no flotan, no laten, no rebotan. La transicion solo comunica cambio de estado |
| Boton circular grande con icono flotante | El patron de "accion suspendida" que se ve en las maquetas |
| Asistente conversacional con bocadillos | No hay chat en la aplicacion. El motor es un proceso, no un interlocutor |
| Titulo gigante con subtitulo y boton centrado | Es el formato de una landing. Esto es una aplicacion: se empieza por la barra superior |
| Avatares con iniciales en circulo de color aleatorio | Los avatares son de una persona, con su foto si la hay, o con iniciales en un color **fijo** del tema |
| Barra de progreso flotante y redondeada sobre el contenido | El progreso va **dentro** del panel, en su sitio |

> **El criterio general:** si un elemento podria ponerse en cualquier otra aplicacion
> sin que se note, probablemente sobra. La aplicacion se ve como el sistema que es: un
> formulario de datos denso, con bordes, con tablas y con poco aire de mas.

---

## 4. Sistema de color

`[DECIDIDO]` Una sola familia: **azul y blanco**. El color no decora: marca estado y marca
accion.

`[DECIDIDO]` **La aplicacion tiene los dos modos: claro y oscuro.** El oscuro es el
predeterminado; el claro se elige a mano. Los dos se disenan **a la vez y en el mismo
documento**, para que un componente no se haga dos veces ni quede a medio camino en uno de
los dos.

**Por que los dos desde el principio.** `[DECIDIDO]` Un modo claro anadido despues es un
mode claro a medias: hay componentes con el color viejo, hay tokens que no existen en el
otro modo, y cada pantalla nueva vuelve a plantear la misma pregunta. Diseñar los dos a la
vez cuesta el doble **una sola vez** y evita el trabajo de verdad, que es el de rehacer.

**Por que el modo es manual y no sigue al sistema.** `[DECIDIDO]` La eleccion no depende de
`prefers-color-scheme`. Es una decision del proyecto, no una preferencia del equipo: la
misma pantalla se ve igual para todo el mundo, y quien quiera el claro lo pide de forma
explicita. El motivo es que la aplicacion se usa durante horas, en la misma sesion, y un
tema que cambia solo cuando cambia el sistema obliga a releer la pantalla.

> **El modo por defecto es el oscuro.** Es el que pide el producto: azul oscuro y blanco.

### 4.1 Los tokens

Se definen en `frontend/src/styles.css`, dentro de un bloque `@theme` de Tailwind 4
(seccion 15). A partir de ahi existen como utilidades de Tailwind: `bg-superficie`,
`text-texto-3`, `border-borde-control`.

**El mecanismo de los dos modos.** `[DECIDIDO]` Los tokens de color se declaran **una vez**
como variables de CSS, y el valor de cada una lo decide el modo:

```css
@theme {
  /* La identidad del producto: el azul de marca. Es el mismo en los dos
     modos, porque es identidad y no legibilidad. */
  --color-primario-oscuro: #2a6fd4;

  /* Los tokens que dependen del modo. */
  --color-fondo: var(--modo-fondo);
  --color-texto-2: var(--modo-texto-2);
}

:root {
  --modo-fondo: #0d1626;
  --modo-texto-2: #c2d0e2;
  /* ... los demas del modo oscuro */
}

[data-tema='claro'] {
  --modo-fondo: #f4f6f9;
  --modo-texto-2: #2a3a52;
  /* ... los demas del modo claro */
}
```

El atributo `data-tema` va en el elemento `<html>`, y la preferencia se guarda en
`localStorage`. El valor por defecto (sin preferencia guardada) es `data-tema="oscuro"`.

> **Los tokens no dependen del modo, los tokens de legibilidad si.** El azul de marca, el
> rojo de error y el verde de exito son los mismos en los dos modos: son identidad. Lo que
> cambia con el modo es el **fondo** y lo que se apoya en el: los cuatro niveles de texto,
> las cuatro superficies, los bordes y los fondos tenues.

### 4.2 El azul de marca, y por que necesita dos tokens

`[DECIDIDO]` Verificado el 2026-11-28 con el calculo de contraste de WCAG: **ningun color
azul cumple a la vez los cuatro umbrales** (4.5:1 como texto sobre el fondo oscuro, 4.5:1
como texto sobre el fondo claro, 4.5:1 con blanco encima y 4.5:1 con negro encima). Se
busco sobre el espacio de azules y no hay ninguno.

La consecuencia no es un problema: es la forma correcta de modelar el color.

| Token | Modo oscuro | Modo claro | Que es |
|---|---|---|---|
| `--color-primario` | `#2A6FD4` | `#1D5FBF` | **Fondo** del boton principal. Con texto blanco encima: 4.85:1 y 6.10:1 |
| `--color-primario-texto` | `#8AB4F0` | `#174C99` | **Texto** azul: enlaces, texto de insignia, el azul como contenido |
| `--color-primario-tenue` | `#16294A` | `#E3ECFA` | Fondo de fila seleccionada, fondo de pestana activa |
| `--color-primario-borde` | `#2A6FD4` | `#1D5FBF` | Borde del anillo de foco |

> **El error que esto evita.** Con un solo token de azul, el enlace de una pantalla clara
> sobre fondo oscuro daria 2.97:1 y el boton de una pantalla oscura con texto blanco solo
> llegaria a 4.85:1. Con dos tokens, cada uso toma el que le corresponde en su modo.

### 4.3 Los tokens

**Superficies** (de la mas profunda a la mas elevada):

| Token | Modo oscuro | Modo claro | Uso |
|---|---|---|---|
| `--color-fondo` | `#0D1626` | `#F4F6F9` | Fondo de la aplicacion |
| `--color-fondo-hondo` | `#080E1A` | `#E4E8EF` | Fondo del overlay de un dialogo |
| `--color-superficie` | `#15223A` | `#FFFFFF` | Paneles, tablas, cuerpos de menu |
| `--color-superficie-2` | `#1B2B47` | `#EEF1F6` | Encabezado de tabla, fila en hover, barra superior |
| `--color-superficie-3` | `#23354F` | `#E2E7EF` | Elemento activo, elemento seleccionado, pista de la barra de progreso |

**Bordes:**

| Token | Modo oscuro | Modo claro | Uso |
|---|---|---|---|
| `--color-borde` | `#26364F` | `#D3DAE4` | Separador interno, borde decorativo |
| `--color-borde-control` | `#5A7299` | `#728599` | Borde de campo, boton, tabla. 3.26:1 y 3.51:1 sobre el fondo (WCAG 1.4.11) |

**Texto:**

La columna de contraste da el valor **sobre la superficie mas clara de cada modo**, que
es el caso peor: `--color-superficie-3` (`#23354F`) en el oscuro, `--color-superficie`
(`#FFFFFF`) en el claro. Todos los niveles pasan 4.5:1 en esa superficie.

| Token | Modo oscuro | Modo claro | Uso | Contraste (oscuro / claro) |
|---|---|---|---|---|
| `--color-texto` | `#F4F8FD` | `#0D1626` | Titulos, texto de enfasis | 11.6:1 / 18.1:1 |
| `--color-texto-2` | `#C2D0E2` | `#2A3A52` | Texto normal | 7.9:1 / 11.5:1 |
| `--color-texto-3` | `#92A5BE` | `#4D5F78` | Texto secundario, ayuda, metadatos | 4.9:1 / 6.5:1 |
| `--color-texto-4` | `#A3A3A3` | `#4D4D4D` | El gris mas apagado: titulo de seccion, pie, texto que no es de leer | 4.9:1 / 8.5:1 |

> **El cuarto nivel de la escala es un gris neutro, no un azul mas apagado.** La razon
> esta calculada, no elegida por gusto. Un azul de la familia que aun cumpla 4.5:1
> sobre `--color-superficie-3` cae **dentro del rango perceptual** de
> `--color-texto-3`: los dos niveles se leen igual. Un gris neutro (tinte cero) se
> distingue de un azul apagado, y por eso si se lee como el ultimo escalon.
>
> Nota: `--color-texto-3` y `--color-texto-4` dan casi el mismo contraste en el modo
> oscuro (4.93:1 y 4.92:1). Es lo esperado: tienen la misma luminancia y lo que los
> distingue es el tinte, no el brillo. Por eso la progresion de la escala se
> comprueba por tinte (seccion 16.2) y no por razon de contraste.

**Azul de accion:** ver 4.2. Los cuatro tokens son los de ahi.

**Semanticos** (sobrios, nunca neon). El fondo y el texto pasan de un modo al otro; el
significado no cambia:

| Token | Uso | Modo oscuro | Modo claro |
|---|---|---|---|
| `--color-exito` | Fondo del boton de exito | `#2E7D52` | `#1F6B45` |
| `--color-exito-texto` | Texto de exito | `#8FD3AE` | `#12502F` |
| `--color-exito-tenue` | Fondo tenue de exito | `#14301F` | `#DCF0E4` |
| `--color-alerta` | Fondo del boton de alerta | `#8A6413` | `#8A6413` |
| `--color-alerta-texto` | Texto de alerta | `#E3BC63` | `#6B4C0C` |
| `--color-alerta-tenue` | Fondo tenue de alerta | `#332611` | `#F8EED6` |
| `--color-error` | Fondo del boton de peligro | `#A83232` | `#A83232` |
| `--color-error-texto` | Texto de error | `#EE8F8B` | `#8F2626` |
| `--color-error-tenue` | Fondo tenue de error | `#3A1A1A` | `#F8E2E2` |
| `--color-info-texto` | Texto de informacion | `#8AB4F0` | `#174C99` |

> **El rojo de error y el ambar de alerta no cambian.** Un rojo de error mas oscuro en un
> fondo claro y mas claro en un fondo oscuro serian dos colores distintos con el mismo
> significado. Solo cambia el texto que va **encima** de ellos, que es el que necesita
> contraste.

### 4.4 Reglas de uso

- **El azul de marca no se usa nunca como texto sin su token.** El texto azul es
  `--color-primario-texto`. El azul de `--color-primario` es el fondo del boton.
- **Un color semantico por estado, no por decoracion.** Verde es "completado", no "un boton
  que me gusta".
- **El azul de accion es el unico azul saturado de la pantalla.** Si hay dos azules
  brillantes, no se sabe cual es el que se pulsa.
- **El semantico de fondo lleva texto blanco; el semantico de texto lleva el color
  sobre fondo tenue.** Un fondo rojo con texto rojo no se lee.
- **La tabla de estados de los documentos** (en proceso, completado, error) usa
  `--color-*-tenue` con `--color-*-texto`, no los fondos completos: en una fila densa, un
  bloque de color saturado pesa demasiado.
- **`--color-texto-4` es un gris neutro y cambia con el modo.** Es el cuarto nivel de la
  escala, y su funcion es estar *presente* sin competir con el texto que se lee. Cambia
  de valor entre modos (mas claro en el oscuro, mas oscuro en el claro) porque el gris
  tiene que seguir siendo legible sobre el fondo de ese modo.
- **El gris no es un color de estado.** Si algo esta deshabilitado, eso lo dice el
  atributo `disabled` y el `opacity`, no un gris especial. Un control deshabilitado es
  una excepcion de WCAG 1.4.3; el resto de los usos de `--color-texto-4` **no** lo son.

### 4.5 El cambio de modo

`[DECIDIDO]`

- Vive en un atributo `data-tema` del elemento `<html>`: `oscuro` o `claro`.
- La preferencia se guarda en `localStorage` y **se aplica antes de pintar**, para que no
  haya un destello del modo contrario al cargar.
- El control para cambiarlo esta en la **barra superior**, al lado del nombre del usuario.
  Es un interruptor con etiqueta, no un boton de icono.
- **Cambiar de modo no cambia el layout.** Las medidas, las alturas de control y el ancho de
  la tabla son los mismos en los dos modos. Lo unico que cambia es el color. Si un cambio
  de modo obliga a mover algo, hay un token mal puesto.
- El modo por defecto, sin preferencia guardada, es el **oscuro**.

---

## 5. Tipografia

`[DECIDIDO]` Fuentes del sistema. **No se carga ninguna fuente por red**: una aplicacion
administrativa que espera a que Google Fonts conteste es una aplicacion lenta, y ademas
quien no tiene internet no ve la interfaz.

```
--font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
--font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
```

Van dentro del bloque `@theme` (seccion 15), asi que quedan disponibles como `font-sans` y
`font-mono`.

### 5.1 Escala

Densa a proposito. La base es **14 px**, no 16: una tabla de documentos con 16 px de
texto se come la pantalla y obliga a desplazar para ver cinco filas.

| Token | Tamano | Interlineado | Uso |
|---|---|---|---|
| `--text-xs` | 12 px | 16 px | Ayuda del campo, pie de tabla, metadatos, insignia |
| `--text-sm` | 13 px | 18 px | **Celda de tabla**, contenido de menu |
| `--text-base` | 14 px | 20 px | Cuerpo, formulario, boton |
| `--text-lg` | 16 px | 24 px | Titulo de seccion, titulo de panel |
| `--text-xl` | 20 px | 28 px | Titulo de pagina |
| `--text-2xl` | 24 px | 32 px | Cifra destacada de un KPI. Nada mas |

### 5.2 Reglas

- **Los datos de una celda van en `--text-sm` y en `--font-mono` cuando son un
  identificador**: hash del documento, id de sesion, version de plantilla. Un hash se
  lee mejor en monoespaciada y se distingue de un nombre.
- **Los titulos van en 600 (semibold). Nunca en 700.** El peso 700 en 14 px sobre fondo
  oscuro vibra.
- **El texto en mayuscula es solo para etiquetas de columna y de seccion.** Y con
  `letter-spacing` un poco mayor, nunca con `font-weight` mayor.
- **Los numeros de una columna se alinean a la derecha y con cifras tabulares**
  (`font-variant-numeric: tabular-nums`). En una columna de numeros, las cifras deben
  alinearse en vertical.
- **No se centra texto que no sea un titulo.** La lista, la tabla y el texto corrido van a
  la izquierda.

---

## 6. Espaciado y densidad

`[DECIDIDO]` Base de 4 px (la de Tailwind). Se usan los escalones 1, 2, 3, 4, 5, 6, 8 y 12.
Por encima de 12 no se sube: el espacio se pone en el **padding del panel**, no en el
margen del bloque.

| Medida | Valor | Donde |
|---|---|---|
| Alto de control (campo, boton, selector) | 32 px | Formularios y barras de herramientas |
| Alto de fila de tabla | 32 px | Todas las tablas |
| Alto de la barra superior | 48 px | Shell |
| Ancho de la barra lateral | 232 px | Shell |
| Padding de panel | 16 px | Paneles |
| Padding de area de contenido | 20 px | Shell |
| Padding de celda | 8 px horizontal, 6 px vertical | Tablas |
| Separacion entre grupos de formulario | 16 px | Formularios |
| Separacion entre secciones de la pagina | 24 px | Paginas |

**La altura de control de 32 px es una decision, no una manía.** 40 px es el control
"tactil" de un producto de consumo. En una aplicacion donde se leen tablas de 20 filas y
se filtran con cuatro campos, 40 px por fila de filtro desperdicia la mitad de la
pantalla.

---

## 7. Bordes y profundidad

`[DECIDIDO]` La profundidad se construye **exclusivamente** con bordes de 1 pixel.

| Nivel | Fondo | Borde | Para que |
|---|---|---|---|
| 0 | Transparente | Ninguno | Nada. El fondo de la pagina |
| 1 | `--color-fondo` | Ninguno | La pagina |
| 2 | `--color-superficie` | `--color-borde` | Panel, tabla, dialogo |
| 3 | `--color-superficie-2` | `--color-borde` | Encabezado de tabla, barra superior, hover de fila |
| 4 | `--color-superficie-3` | `--color-borde-control` | Elemento seleccionado, campo con foco |

**Sombras: no.** Ninguna. Ni `shadow-sm`, ni `shadow-lg`, ni `drop-shadow`.

Hay una excepcion, y es una: el **overlay de un dialogo** usa `--color-fondo-hondo` al
70 % de opacidad. No es translucidez decorativa ni vidrio: es un velo opaco que separa el
dialogo del fondo. Los dialogos son los unicos elementos que flotan sobre el
contenido, porque son modales por definicion.

---

## 8. Iconografia

`[DECIDIDO]`

- **SVG en linea**, monocromos, 16 px por defecto (20 px en la barra superior, 24 px en
  un estado vacio).
- **Trazo de 1.5 px**, esquinas rectas. Un icono redondeado en una barra lateral de esquinas
  rectas se nota, y los iconos no son uno de los casos con radio permitido (3.2).
- **Un solo color**: `currentColor`. El icono toma el color del texto al que acompaña.
- **Sin emoji.** Sin icono de color.
- **Sin libreria de iconos.** Los iconos que el proyecto necesite se dibujan a mano en
  `frontend/src/components/iconos/`. Son pocos: agregar, documento, carpeta, filtro,
  descarga, usuario, engranaje, alerta, chevron, cerrar, buscar, icono de estado.
- **El icono nunca es la unica informacion.** Un boton con solo icono necesita
  `aria-label`; en la barra de herramientas, la accion tiene texto.

---

## 9. El shell de la aplicacion

`[DECIDIDO]` La aplicacion tiene **un solo shell**, y todas las pantallas autenticadas
viven dentro de el. Las pantallas publicas (acceso, cambio de credencial) se muestran sin
shell.

```
┌────────────────────────────────────────────────────────────┐
│ Barra superior  48 px                                     │
│ marca · organizacion · usuario · cerrar sesion            │
├──────────────┬─────────────────────────────────────────────┤
│ Lateral      │ Area de contenido                           │
│ 232 px       │ titulo de pagina + acciones                │
│              │ panel / tabla                               │
│ Inicio       │                                             │
│ Documentos   │                                             │
│ Plantillas   │                                             │
│ Motor        │                                             │
│ Usuarios     │                                             │
└──────────────┴─────────────────────────────────────────────┘
```

### 9.1 Barra superior

- Fondo `--color-superficie-2`, borde inferior de 1 px `--color-borde`.
- **A la izquierda:** la marca (texto, en `--color-texto`, 600) y el nombre de la
  organizacion activa en `--color-texto-3`.
- **A la derecha:** el interruptor de modo (`InterruptorTema`), el nombre del usuario, su
  rol en `--color-texto-3`, y el boton de cerrar sesion.
- **Sin busqueda global.** No hay busqueda global en la v1 y no se pone un campo
  decorativo en la barra. La busqueda va dentro de cada pantalla, sobre la tabla.

> **El interruptor de modo va en la barra superior, no en la pantalla de acceso.** El
> cambio de modo es una preferencia de la persona, no de la pantalla: tiene que estar
> disponible en cualquier parte. En la pantalla de acceso, que es publica, aparece
> tambien para que se pueda probar antes de entrar.

### 9.2 Barra lateral

- Fondo `--color-superficie`, borde derecho de 1 px `--color-borde`.
- Secciones con un titulo en `--text-xs` mayuscula y `--color-texto-4`.
- Elemento de navegacion: icono de 16 px + texto de 13 px, alto de 32 px.
- **Elemento activo:** fondo `--color-superficie-3` y **borde izquierdo de 2 px** en
  `--color-primario`. No un fondo azul, no un pill redondeado: un borde.
- **Elemento sin permiso: no se muestra.** No se muestra deshabilitado. Oculto y punto.

### 9.3 Area de contenido

- **Sin ancho maximo.** Se ocupa de todo el espacio disponible. Una aplicacion
  administrativa no mide el contenido: aprovecha la pantalla.
- Encabezado de pagina: titulo en `--text-xl` (600) a la izquierda, acciones a la
  derecha. Separados por una linea de 1 px, como el resto.
- Padding de 20 px.

> **El `main` y el padding son del shell, no de la pantalla.** El `AppShell` ya aporta el
> `<main>` con su padding de 20 px. Una pantalla autenticada **no** vuelve a declarar
> `<main class="p-5">`: lo unico que hace es poner su contenido en un `<div>`.
>
> El error no es visible: el contenido se ve bien, pero con 40 px de padding en lugar de
> 20, y las pantallas que lo hacen se ven mas aireadas que las que no. La diferencia
> entre dos pantallas contiguas es la que delata el error.
>
> Las pantallas publicas (acceso, cambio de credencial) **si** declaran su `<main>`: no
> viven dentro del shell y no tienen padding heredado.
>
> En rutas autenticadas, el shell queda fijado al viewport y el `<main>` es el unico
> contenedor de desplazamiento vertical. El documento no debe crecer cuando una vista
> interna expande contenido.

---

## 10. Inventario de componentes

`[DECIDIDO]` **No hay libreria de componentes.** Los componentes viven en
`frontend/src/components/` y se crean a medida. Un componente que se necesita dos veces se
extrae; tres veces, se vuelve parte del sistema.

| Componente | Que es | Notas de estilo |
|---|---|---|
| `AppShell` | Marco de la aplicacion | Barra superior, lateral y contenido |
| `Panel` | Contenedor de contenido | Borde 1 px, padding 16 px, titulo opcional con borde inferior |
| `PanelTitulo` | Encabezado de panel | `--text-lg` 600, borde inferior, acciones a la derecha |
| `TablaDatos` | Tabla con cabecera, filas, orden y estado vacio | Cabecera fija al desplazar, fila seleccionable |
| `TablaColumna` | Columna de la tabla | Alineacion, ancho, formato (texto, numero, fecha, insignia) |
| `CampoTexto` | Campo de formulario con etiqueta, ayuda y error | Ver 10.1 |
| `CampoSeleccion` | Lista desplegable | Mismo esqueleto que `CampoTexto` |
| `CampoAreaTexto` | Campo de varias lineas | Para el esquema de una plantilla |
| `Boton` | Boton en sus variantes | Ver 10.2 |
| `EnlaceBoton` | Enlace de navegacion con aspecto de boton; mantiene la semantica de enlace | Comparte variantes visuales con `Boton` |
| `BarraHerramientas` | Fila de filtros y acciones sobre una tabla | Encabezado de la tabla o barra superior de la tabla |
| `Paginacion` | Controles anterior/siguiente y total de paginas | Controles cuadrados de 32 px |
| `InsigniaEstado` | Etiqueta de estado con punto | **Radio 2 px.** Es el unico elemento con radio pequeno |
| `BarraProgreso` | Barra de avance | 6 px de alto, radio 2 px en los extremos |
| `EstadoVacio` | Sin datos todavia | Icono 24 px en `--color-texto-4`, titulo, texto, accion |
| `AvisoEnLinea` | Mensaje de error o exito dentro del contenido | Borde **izquierdo** de 3 px del color semantico, fondo `--color-superficie-2` |
| `Dialogo` | Ventana modal | Fondo `--color-superficie`, borde `--color-borde-control`, overlay opaco |
| `MenuDesplegable` | Menu de acciones de una fila | Fondo `--color-superficie`, borde, sin sombra |
| `Pestanas` | Navegacion por pestanas | Subrayado de 2 px en la activa. Sin fondo, sin radio |
| `Avatar` | Identidad de una persona | **Circulo.** Foto si la hay, si no iniciales en `--color-superficie-3` |
| `Interruptor` | Booleano con etiqueta | Carril de 36x20, **perilla circular** |
| `InterruptorTema` | El interruptor de modo oscuro/claro | Carril de 36x20, perilla circular, etiquetas "Claro" y "Oscuro" a los lados |
| `Notificacion` | Aviso temporal | Esquina inferior derecha, borde semantico de 1 px |
| `MigasDePan` | Ruta de navegacion | 12 px en `--color-texto-3`, separador `/` |
| `Cargando` | Estado de carga de un bloque | Texto "Cargando..." en `--color-texto-3` + barra de 2 px. **Sin esqueleto animado** |
| `ConsolaAnalisis` | Progreso del analisis en vivo | Lista de actividades, barra de progreso, marcas de tiempo (HU-08) |
| `PanelAcceso` | Panel informativo de la pantalla de acceso | Fondo `--color-superficie`, borde derecho 1 px, esquinas rectas. Ver 11.2 |
| `Icono` | Los SVG del proyecto | `currentColor`, 1.5 px de trazo |

### 10.1 Campos de formulario

- **Etiqueta arriba**, en `--text-sm` 600, en `--color-texto-2`.
- Campo de 32 px de alto, fondo `--color-fondo`, borde 1 px `--color-borde-control`,
  padding 0 8 px.
- **Esquina recta.** Ver seccion 3.2.
- Texto del campo en `--color-texto`, marcador de posicion en `--color-texto-4`.
- **Foco:** `outline: 2px solid var(--color-primario-borde)` con `outline-offset: -1px`
  para que no se mueva el layout. El foco no cambia el radio ni el borde del campo: solo
  se añade el anillo.
- **Error:** borde en `--color-error` y mensaje en `--color-error-texto` en `--text-xs`,
  debajo del campo. El mensaje esta **siempre visible cuando hay error**: no solo al
  perder el foco.
- **Ayuda:** en `--text-xs` en `--color-texto-3`, debajo del campo, antes del error.
- Etiqueta y campo se conectan con `for` e `id`. Siempre.

### 10.2 Botones

| Variante | Fondo | Texto | Borde | Uso |
|---|---|---|---|---|
| Primario | `--color-primario` | Blanco | Ninguno | Una sola accion principal por pantalla |
| Secundario | `--color-superficie-2` | `--color-texto` | `--color-borde-control` | Acciones secundarias |
| Fantasma | Transparente | `--color-enlace` | Ninguno | Acciones terciarias, acciones de tabla |
| Peligro | `--color-error` | Blanco | Ninguno | Eliminar, revocar |

- Alto 32 px, padding 0 12 px, **esquina recta**, `--text-base` 500.
- Estados: `hover`, `active` (mas oscuro), `focus` (anillo de 2 px), `disabled`
  (opacidad 60 %, sin `hover`).
- **Un solo boton primario por pantalla.** Si hay dos, uno de los dos no es prioritario.
- El boton de una accion destructiva pide confirmacion en un dialogo, no un `confirm()`
  del navegador.

---

### 10.3 Deslizador

Un valor numerico dentro de un rango. No es un `input[type=range]`: el del
navegador no se puede estilar con los tokens, y el sistema de diseno es la
norma.

| Elemento | Valor |
|---|---|
| Riel | `--color-superficie-2`, 4 px de alto, **extremo redondeado** (`--radius-barra`) |
| Relleno | `--color-primario`, del origen al control |
| Control | `--color-primario-texto`, 16 px de diametro, con anillo de foco de 2 px |
| Valor | `--text-base` 500, alineado a la derecha del riel |

- Alto 32 px, **esquina recta** en el riel; el extremo redondeado es el del
  `--radius-barra`, no el radio general.
- Estados: `hover`, `active` (mas oscuro), `focus` (anillo de 2 px), `disabled`
  (opacidad 60 %).
- El valor **siempre** se muestra a la vista: un deslizador sin su numero es un
  control que no se puede usar.
- El rango lo fija el caso de uso, no el componente: el componente no sabe que
  es una temperatura ni una ventana de contexto.

---

## 11. Mapa de pantallas

`[DECIDIDO]` Las rutas que tendra la aplicacion. Las que ya estan en el router se marcan
como hechas.

| Ruta | Pantalla | HU | Permiso | Estado |
|---|---|---|---|---|
| `/login` | Acceso | HU-01 | -- | Hecha |
| `/cambiar-contrasena` | Cambio de credencial | HU-01 | -- | Hecha |
| `/` | Inicio | -- | Autenticado | Hecha |
| `/documentos` | Historial agrupado de servicios, versiones y reportes | HU-09 / HU-13 | `documentos.ver` | Agrupa reportes por servicio/version; `View PDF` abre una vista previa en un dialogo sin iniciar la descarga |
| `/documentos/:id` | Detalle y resultado del analisis | HU-09 | `documentos.ver` | Esqueleto |
| `/documentos/nuevo` | Modal de pentest/reporte, carga PDF y extraccion local | HU-06 / HU-13 | `documentos.analizar` | Hecha: captura metadatos/owner y clona a una nueva version sin copiar hallazgos |
| `/documentos/:id/analisis` | Seguimiento del analisis en vivo | HU-08 | `documentos.analizar` | Hecha: ejecución, reporte y avance secuencial de la cola local |
| `/trabajos` | Bandeja y actividades de los analisis | HU-08 | `documentos.ver` | Hecha: consulta reciente, actividades y reintento limitado |
| `/plantillas` | Listado de plantillas | HU-11 | `plantillas.ver` | Hecha |
| `/plantillas/:id` | Editor de plantilla | HU-11 | `plantillas.editar` | Hecha |
| `/motor` | Configuracion del motor | HU-04 | `configuracion.ver` | Hecha |
| `/usuarios` | Administracion de usuarios | HU-03 | `usuarios.gestionar` | Hecha |
| `/organizacion` | Roles, permisos y miembros | HU-02 | `organizacion.gestionar` | Hecha |
| `/resumen` | Indicadores, bandeja de atencion y desglose de portafolio | HU-13 | `documentos.ver` | Desglose visible primero, indicadores despues y bandeja accionable al final; pentests agrupados por servicio/version, sin disclosure adicional. Cada hallazgo abre su reporte y detalle directamente; sin exportaciones en el resumen (ADR-72) |
| `/riesgos` | Pentests y vulnerabilidades | HU-13 | `documentos.ver` | Pentests agrupados por servicio/version; cada reporte expande sus hallazgos en linea por fecha objetivo. Se conserva el acceso a gestion completa y los enlaces directos al detalle (ADR-72) |
| `/seguimientos` | Seguimientos por pentest y respuestas | HU-13 | `documentos.ver` | Pentests pendientes e historial visibles; gestión de vulnerabilidades en `/riesgos` para evitar una tabla duplicada (ADR-69) |
| `/aceptaciones` | Aceptaciones y sus vencimientos | HU-13 | `documentos.ver` | Tabla compacta con estado, responsable, vencimiento y botones para consultar o cargar archivos PDF asociados (ADR-69) |
| `/reportes` | Exportacion general o detallada de vulnerabilidades | HU-13 | `documentos.ver` | Seccion dedicada para elegir alcance y formato y descargar informes (ADR-72) |

Las rutas de consulta de HU-13 son pestañas internas de un solo módulo: la barra lateral muestra
un único enlace **Vulnerabilidades** que abre `/resumen` y permanece activo en `/resumen`, `/riesgos`,
`/seguimientos`, `/aceptaciones` y `/reportes`. Las acciones de gestión se hacen desde el detalle del
hallazgo; guardar la gestión actualiza sus campos y un seguimiento añade una entrada fechada
asociada al reporte y a una o varias vulnerabilidades. El historial es una linea de tiempo
informativa e inmutable: los cambios de estado muestran estado anterior → nuevo, nombre del
actor y fecha. El puntaje y la severidad se muestran cuando existen, pero no priorizan el
resumen mientras no haya una rubrica aprobada. En “Needs attention”, el color comunica
vencimiento (rojo para vencido/hoy/proximos 7 dias; ambar hasta 30 dias), junto con fecha y
cuenta regresiva; los elementos sin fecha quedan al final. La exportacion vive en una ruta
independiente `/reportes`, fuera del resumen y de la bandeja de atencion.

En `/resumen`, el orden de lectura es desglose del portafolio, indicadores rapidos y luego
la bandeja accionable. En `/riesgos`, cada pentest puede expandirse en linea y presenta sus
vulnerabilidades por vencimiento; el acceso al detalle conserva `documento_id` y `riesgo_id`.
En `/seguimientos`, el historial usa una linea de tiempo: cada entrada separa fecha y estado
del correo, vulnerabilidades seleccionadas y nota guardada, manteniendo la accion de crear un
nuevo seguimiento desde el registro original.

El historial del detalle de riesgo permanece vertical para conservar el orden de lectura en
pantallas angostas y con muchas entradas. Los cambios de gestion del mismo guardado se
agrupan visualmente usando actor, instante y nota existentes; filtros por tipo y un limite
inicial de cinco grupos evitan que el historial domine el dialogo. No se muestran diffs de
asignacion o decision porque esos valores anterior/nuevo no forman parte del registro actual.

**Presentacion para gerencia (ADR-69).** La simplificacion es visual, no por rol: primero se
muestran indicadores, pendientes, estado, responsable y vencimientos. Los procesos principales
(cambio de estado, registro de seguimientos y carga/consulta de PDFs) no deben quedar detras de
disclosures; el detalle completo de cada vulnerabilidad sigue en su dialogo. Solo exportaciones,
desgloses y filtros secundarios pueden plegarse. No se elimina informacion ni se usa
score/severidad como prioridad.

La interfaz de HU-13 se presenta en inglés por requerimiento del cliente. La internacionalización
con selector de idioma queda para una HU posterior; hasta entonces, esta sección mantiene sus
textos en inglés sin agregar un catálogo multidioma.

**Todas las pantallas autenticadas van dentro del shell.** Las dos publicas, no.

El nombre de la ruta y el del componente son los mismos en minusculas y con guiones, y el
archivo de la vista lleva `View` de sufijo: `DocumentosView.vue` -> `/documentos`. Esa
convencion ya se sigue en el router actual y no se cambia.

> **Un esqueleto se ve como una pantalla, no como un hueco.** Una pantalla pendiente ya
> lleva el encabezado de pagina del sistema (titulo, subtitulo, linea de separacion) y los
> tokens que le tocan. Un esqueleto sin encabezado se distingue de golpe de una pantalla
> terminada, y el conjunto se ve descuidado. El contenido es lo que falta; la forma no.

### 11.1 La pantalla de inicio

No es una pantalla de bienvenida con un "Hola". Es la **bandeja de trabajo**: los
documentos en proceso que tiene la persona, los que fallaron y lo que requiere su
atencion. Tres bloques, en tablas. Si no hay nada, un estado vacio que dice que no hay
trabajo pendiente.

### 11.2 La pantalla de acceso

`[DECIDIDO]` La pantalla de acceso es la unica que ve **quien todavia no entro**, y es la
que tiene que decir **en que se esta metiendo** esa persona. Un formulario de dos campos
en el centro de una pantalla vacia dice "esto es un formulario generico"; no dice que el
documento no sale del equipo de la persona.

La pantalla esta partida en **dos columnas**:

| Parte | Que va | Medida |
|---|---|---|
| Panel informativo (izquierda) | Que pasa con el documento: tres propiedades | 46 % del ancho, hasta 640 px |
| Acceso (derecha) | Marca, interruptor de modo, formulario | El resto |

- El panel informativo va con `--color-superficie` y **borde derecho de 1 px**. No es
  una tarjeta flotante: es una region con un limite, y se separa con un borde (seccion 7).
- La columna de acceso lleva una **barra superior** con la marca a la izquierda y el
  interruptor de modo a la derecha, con borde inferior de 1 px. Es el mismo lenguaje del
  shell, para que la pantalla publica se vea como parte de la misma aplicacion.
- El formulario **no crece**: 384 px de ancho maximo, como antes. Un formulario de acceso
  mas ancho no aporta nada; lo que faltaba no era ancho de formulario, era que no habia
  nada mas que mirar.
- El formulario se **alinea al borde izquierdo** de su columna, no al centro. Centrado
  dentro de una columna de 780 px deja un hueco grande a su derecha.
- **En pantalla angosta el panel informativo desaparece** (`hidden lg:flex`). No hay
  ancho para las dos columnas, y un bloque que se apila sin querer empuja el formulario
  fuera de la vista. El aviso de privacidad del pie del formulario **se mantiene**: es la
  misma informacion, en el punto donde la persona decide si entra.

> **El contenido del panel son hechos verificados del proyecto, no copy de marketing.**
> Son los tres puntos de `docs/CONTEXTO.md` seccion 3 (requisito critico de privacidad):
> el analisis ocurre en el navegador, no hay envio a APIs de terceros, y el archivo se
> archiva en almacenamiento privado. **No hay cifras, ni promesas, ni adjetivos**: lo que
> dice es lo que el sistema hace. Si el comportamiento cambia, el panel cambia con el;
> un panel de acceso que promete algo que el sistema no cumple es peor que un panel en
> blanco.

---

## 12. Estados de la interfaz

`[DECIDIDO]` Toda pantalla que pida datos tiene **tres** estados disenados, y los tres
existen en el componente, no se improvisan en la pantalla.

| Estado | Como se ve |
|---|---|
| **Cargando** | Texto "Cargando..." en `--color-texto-3` y una barra de 2 px. **No hay esqueleto animado**: en una tabla de 20 filas, un esqueleto que parpadea es ruido |
| **Vacio** | `EstadoVacio`: icono, que no hay datos, y que hacer a continuacion |
| **Error** | `AvisoEnLinea` con el color semantico, el mensaje de la API y, si aplica, el boton de reintentar |

**El error nunca se muestra solo como un toast.** Un toast se cierra solo y se pierde. Un
error de la API se queda en la pantalla hasta que se resuelve o hasta que se navega.

Los errores de formulario van **en el campo**, no arriba.

---

## 13. Accesibilidad

`[DECIDIDO]` No es una capa que se agrega al final.

- **Contraste:** todo el texto pasa 4.5:1 contra su fondo (seccion 4.1). Los bordes de
  control pasan 3:1 (WCAG 1.4.11).
- **Foco visible y cuadrado:** anillo de 2 px en `--color-primario-borde`, con
  `outline-offset: -1px`. El anillo **no** cambia el radio del elemento.
- **Teclado:** todo lo accionable se alcanza con `Tab` y se opera con `Enter` y
  `Espacio`. El menu desplegable se cierra con `Escape` y devuelve el foco al disparador.
- **Estructura:** un `h1` por pagina, y los titulos de seccion en orden sin saltarse
  niveles. Las tablas tienen `<caption>` o un `aria-label`.
- **Anuncios:** el resultado de una accion (analisis terminado, error) se anuncia con
  `role="status"` o `role="alert"`.
- **`prefers-reduced-motion`:** si la persona lo pide, las transiciones duran 0 ms. Las
  transiciones duran 120 ms y solo hay transicion de `background-color`, `color` y
  `border-color`: **nunca** de `width`, `height`, `transform` ni `opacity` en un bloque
  de contenido.

---

## 14. Estados vacios, mensajes y textos

`[DECIDIDO]` Los textos visibles de la interfaz estan en **ingles (EN)**, por requerimiento
del cliente, sin tildes en los identificadores y con tildes en la prosa visible. Esto **no**
cambia el resto: el codigo, los comentarios, los identificadores y la documentacion siguen en
espanol (ver `AGENTS.md` 2.4).

- **Los mensajes de error son especificos y accionables.** "The document could not be loaded"
  no dice que hacer. "The file exceeds the 50 MB limit" si.
- **El mensaje de credenciales invalidas es el mismo** para correo inexistente y para
  contrasena incorrecta: ya esta implementado en `stores/sesion.ts` y no se cambia.
- **Los textos de la interfaz no usan "tu" ni "tu usuario".** Se dirigen a la persona de
  forma neutra: "Sign in", "Log out", "The document is being analyzed".
- **Sin emojis en los textos.**

---

## 15. Como se implementa en Tailwind

`[DECIDIDO]` Tailwind 4 se configura por CSS: **no hay `tailwind.config.js`**. Todos los
tokens viven en `frontend/src/styles.css`, dentro de un bloque `@theme`.

```css
@import 'tailwindcss';

/*
 * Los tokens de color se declaran UNA vez, y su valor lo decide el modo.
 * Los tokens que dependen del modo apuntan a una variable `--modo-*`, que
 * cambia con `data-tema` en el elemento `<html>`.
 */
@theme {
  /* Superficies: dependen del modo (seccion 4.3) */
  --color-fondo: var(--modo-fondo);
  --color-fondo-hondo: var(--modo-fondo-hondo);
  --color-superficie: var(--modo-superficie);
  --color-superficie-2: var(--modo-superficie-2);
  --color-superficie-3: var(--modo-superficie-3);
  --color-borde: var(--modo-borde);
  --color-borde-control: var(--modo-borde-control);

  /* Texto: dependen del modo */
  --color-texto: var(--modo-texto);
  --color-texto-2: var(--modo-texto-2);
  --color-texto-3: var(--modo-texto-3);
  --color-texto-4: #6b7f9b;               /* el mismo en los dos modos */

  /* Azul de accion: identidad. Cambia de tono con el modo (seccion 4.2) */
  --color-primario: var(--modo-primario);
  --color-primario-hover: var(--modo-primario-hover);
  --color-primario-activo: var(--modo-primario-activo);
  --color-primario-texto: var(--modo-primario-texto);
  --color-primario-tenue: var(--modo-primario-tenue);
  --color-primario-borde: var(--modo-primario);
  --color-enlace: var(--modo-primario-texto);

  /* Semanticos: el fondo y el tenue cambian, el significado no */
  --color-exito: var(--modo-exito);
  --color-exito-texto: var(--modo-exito-texto);
  --color-exito-tenue: var(--modo-exito-tenue);
  --color-alerta: #8a6413;
  --color-alerta-texto: var(--modo-alerta-texto);
  --color-alerta-tenue: var(--modo-alerta-tenue);
  --color-error: #a83232;
  --color-error-texto: var(--modo-error-texto);
  --color-error-tenue: var(--modo-error-tenue);
  --color-info-texto: var(--modo-primario-texto);

  /* Tipografia: seccion 5 */
  --font-sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace;
  --text-xs: 12px;
  --text-xs--line-height: 16px;
  --text-sm: 13px;
  --text-sm--line-height: 18px;
  --text-base: 14px;
  --text-base--line-height: 20px;
  --text-lg: 16px;
  --text-lg--line-height: 24px;
  --text-xl: 20px;
  --text-xl--line-height: 28px;
  --text-2xl: 24px;
  --text-2xl--line-height: 32px;

  /* Radio: la escala de Tailwind se deja en cero (seccion 3.2) */
  --radius: 0px;
  --radius-xs: 0px;
  --radius-sm: 0px;
  --radius-md: 0px;
  --radius-lg: 0px;
  --radius-xl: 0px;
  --radius-2xl: 0px;
  --radius-3xl: 0px;
  --radius-4xl: 0px;

  /* Radio permitido, con nombre propio */
  --radius-insignia: 2px;
  --radius-barra: 2px;
}

/* El modo por defecto: el oscuro */
:root,
[data-tema='oscuro'] {
  color-scheme: dark;

  --modo-fondo: #0d1626;
  --modo-fondo-hondo: #080e1a;
  --modo-superficie: #15223a;
  --modo-superficie-2: #1b2b47;
  --modo-superficie-3: #23354f;
  --modo-borde: #26364f;
  --modo-borde-control: #5a7299;
  --modo-texto: #f4f8fd;
  --modo-texto-2: #c2d0e2;
  --modo-texto-3: #92a5be;
  --modo-primario: #2a6fd4;
  --modo-primario-hover: #2159b0;
  --modo-primario-activo: #1b4a93;
  --modo-primario-texto: #8ab4f0;
  --modo-primario-tenue: #16294a;
  --modo-exito: #2e7d52;
  --modo-exito-texto: #8fd3ae;
  --modo-exito-tenue: #14301f;
  --modo-alerta-texto: #e3bc63;
  --modo-alerta-tenue: #332611;
  --modo-error-texto: #ee8f8b;
  --modo-error-tenue: #3a1a1a;
}

/* El modo claro */
[data-tema='claro'] {
  color-scheme: light;

  --modo-fondo: #f4f6f9;
  --modo-fondo-hondo: #e4e8ef;
  --modo-superficie: #ffffff;
  --modo-superficie-2: #eef1f6;
  --modo-superficie-3: #e2e7ef;
  --modo-borde: #d3dae4;
  --modo-borde-control: #728599;
  --modo-texto: #0d1626;
  --modo-texto-2: #2a3a52;
  --modo-texto-3: #4d5f78;
  --modo-primario: #1d5fbf;
  --modo-primario-hover: #174c99;
  --modo-primario-activo: #123d7d;
  --modo-primario-texto: #174c99;
  --modo-primario-tenue: #e3ecfa;
  --modo-exito: #1f6b45;
  --modo-exito-texto: #12502f;
  --modo-exito-tenue: #dcf0e4;
  --modo-alerta-texto: #6b4c0c;
  --modo-alerta-tenue: #f8eed6;
  --modo-error-texto: #8f2626;
  --modo-error-tenue: #f8e2e2;
}
```

### 15.1 Por que la escala de radio se pone en cero

`[DECIDIDO]` En Tailwind 4, `rounded` resuelve a `var(--radius)` y `rounded-sm` a
`var(--radius-sm)`, hasta `rounded-4xl`. **Poner la escala en cero hace que cualquier
utilidad de radio de la escala por defecto produzca una esquina recta**, sin importar lo
que se escriba.

Eso convierte la regla de la seccion 3.2 en una regla **por construccion**, no por
convencion: un `rounded-lg` escrito por error o copiado de otro proyecto produce un
cuadrado, no un error de diseno.

Los tres casos en los que si hay radio usan **tokens propios**, que no dependen de la
escala:

| Token | Aplicacion | Uso |
|---|---|---|
| `rounded-insignia` | `border-radius: 2px` | La insignia de estado |
| `rounded-barra` | `border-radius: 2px` | La barra de progreso |
| `rounded-full` | `border-radius: calc(infinity * 1px)` | El avatar y la perilla del interruptor. **Es un valor estatico de Tailwind, no de la escala**, asi que poner la escala en cero no lo afecta |

`rounded-full` queda, entonces, como la unica forma de circulo en el proyecto, y se usa
solo en los dos componentes de la tabla de la seccion 3.2.

### 15.2 Lo que ya esta aplicado

`[DECIDIDO]` Los tokens de la seccion 15 **ya estan en `frontend/src/styles.css`**, con la
escala de radio en cero, `color-scheme: dark` y el anillo de foco global. El tema
aplicado es el de la seccion 4.

Del codigo que existia:

- Las clases `rounded` de `LoginView.vue` y `CambiarContrasenaView.vue` **se quitaron** al
  migrar las dos pantallas a los tokens.
- El `CampoTexto` y el `Boton` de la pantalla de acceso **salieron de la vista** y ahora
  viven en `frontend/src/components/`. Son la base de todas las pantallas: el siguiente
  componente que los necesite los importa, no los reescribe.

Lo que **queda** por hacer es el resto del inventario de la seccion 10. Cada componente se
crea cuando la HU que lo necesita se implemente, no antes: un componente que todavia no
se usa es codigo que hay que mantener y ningun producto que ver.

El `CampoTexto` y el `Boton` se crean **ya**, porque la pantalla de acceso es la primera
que existe y es la que mas se repite.

---

## 16. Verificacion

`[DECIDIDO]` Las reglas de este documento se comprueban, no se suponen.

### 16.1 El verificador

Hay un comando que las comprueba:

```bash
cd frontend
npm run verificar:diseno
```

Vive en `frontend/scripts/verificar-diseno.mjs` y **corre tambien dentro de
`npm run build`**: un build que no incluye las pruebas del diseno reporta exito con el
diseno roto, que es el mismo error que el repo ya evita en el backend.

El verificador hace tres cosas:

1. **Busca en el codigo** las violaciones de las reglas que se pueden violar por
   descuido: desenfoque, fondos semitransparentes, sombras, degradados y emoji. Los
   comentarios se ignoran: el nombre de una clase prohibida escrito en un comentario que
   explica la regla no es una violacion.
2. **Compila Tailwind** con el bloque `@theme` real de `styles.css` y comprueba que la
   escala de radio produce esquinas rectas y que los tres casos permitidos conservan su
   radio. No mira el texto: mira el CSS que sale.
3. **Calcula el contraste** de los pares de tokens de los dos modos, y comprueba que la
   escala de texto siga siendo una escala.

Verificado el 2026-11-28 con Tailwind 4.3.5: las doce utilidades de radio se
comportan como dice la seccion 15.1 (`rounded`, `rounded-sm` a `rounded-4xl` dan
esquina recta; `rounded-full` conserva `calc(infinity * 1px)`; `rounded-insignia` y
`rounded-barra` dan 2 px).

### 16.2 Que comprueba cada regla

| Regla | Como se comprueba |
|---|---|
| Sin glassmorfismo | Ninguna clase `backdrop-blur`, `backdrop-filter` ni fondo semitransparente en `frontend/src` |
| Escala de radio en cero | El bloque `@theme` de `styles.css` pone `--radius*` en `0px`, y la compilacion confirma que `rounded`, `rounded-lg` y `rounded-4xl` dan esquina recta |
| Radio solo donde toca | `rounded-full` solo en `Avatar` y `Interruptor`; `rounded-insignia` y `rounded-barra` solo en sus componentes |
| Sin sombra | Ninguna clase `shadow-*` ni `drop-shadow*` en `frontend/src` |
| Sin degradado | Ningun `bg-gradient-*` ni `linear-gradient` en `frontend/src` |
| Sin emoji | Ningun emoji en el codigo ni en los textos de la interfaz |
| Contraste | El calculo de WCAG sobre los pares de tokens: 4.5:1 para el texto y 3:1 para los bordes de control, sobre **las cuatro superficies** de cada modo, no solo sobre el fondo |
| La escala de texto | El tinte (canal azul menos canal rojo) de `--color-texto-4` tiene que ser **menor** que el de `--color-texto-3` |
| Tipografia del sistema | No hay ninguna fuente cargada por red: ni `@font-face`, ni `<link>` a un CDN de fuentes |
| El tema es propio | `color-scheme: dark` en `styles.css`, no `light dark` |

> **La progresion de la escala de texto se mide por matiz, no por contraste.** Es la
> unica comprobacion que no se resuelve con la razon de contraste, y conviene entender
> por que: `--color-texto-3` es un azul y `--color-texto-4` es un gris neutro. Casi
> tienen la misma luminancia, asi que la razon de contraste entre los dos da ~1.00:1
> siempre. Lo que los distingue es el tinte, y eso es lo que se comprueba. Una razon
> de contraste de 1.00 entre dos niveles **no** es un problema de accesibilidad: es un
> problema de jerarquia visual, y se mide de otra forma.

El `color-scheme` se comprueba a mano: es un valor, no una regla que se pueda violar por
descuido.

> **Un componente que incumpla una de estas reglas no se mergea.** Si de verdad hace
> falta una excepcion, se escribe en la seccion 3 de este documento, con su motivo, y
> no en el codigo.

---

## 17. Relación con los demás documentos

| Documento | Que aporta |
|---|---|
| [CONTEXTO.md](CONTEXTO.md) | El producto: que hace y para quien. Los RF que dan origen a las pantallas |
| [ARQUITECTURA.md](ARQUITECTURA.md) | La arquitectura del sistema. La seccion 1.3 es el stack del frontend |
| [../SKILL.md](../SKILL.md) | Los 9 contratos de codigo. La seccion 11 es la convencion del frontend: reglas de estructura, el cliente HTTP y el modo navegador |
| [HU/](HU/INDICE.md) | El comportamiento de cada pantalla: caminos felices, caminos de error y criterios de aceptacion |
| [CONTRATO-RESULTADO-ANALISIS.md](CONTRATO-RESULTADO-ANALISIS.md) | La forma de un riesgo. Es lo que se muestra en la pantalla de resultado |
| [../CHECKLIST.md](../CHECKLIST.md) | Los gates. El gate 7 es el del frontend |

### 17.1 Lo que este documento hereda

- **De la seccion 11 de `SKILL.md`:** `<script setup>` con Composition API, TypeScript
  estricto, el cliente HTTP centraliza el token, el estado global en Pinia, nada de
  `any`, los componentes no llaman a la API si hay una tienda que lo hace.
- **Del ADR-06 y del ADR-19:** el ETL y el LLM corren en el navegador, en un Web Worker.
  El progreso se reporta al servidor y el servidor lo decide. **La interfaz de este
  proyecto tiene que mostrar un proceso largo**: la `ConsolaAnalisis` y el dialogo de
  descarga del modelo son parte del diseno, no adornos.

### 17.2 Lo que este documento deja abierto

| Pregunta | Donde se anota |
|---|---|
| Cuantos datos por pagina y si la tabla virtualiza | Depende de HU-09. La tabla se disenara con paginacion del servidor |
| Si el menu lateral se puede colapsar | Depende del ancho minimo que se declare. Con 232 px fijos y 1024 px de ancho minimo, no hace falta |
| La densidad exacta de la pantalla de resultado | Depende de CUANTO se muestre de un riesgo (PP-13) |

Lo que **no** queda abierto, y por que no:

| Tema | Decision |
|---|---|
| Modo claro | **Si, hay dos modos.** Ver 4 y 4.5 |
| Libreria de componentes | No hay. Los componentes son propios. Ver seccion 10 |
| Tema de los controles nativos | Se estilan con las variables del tema, no se dejan al sistema. Ver 4.5 |
| Radio de las esquinas | Decidido por componente. Ver 3.2 y 15.1 |
