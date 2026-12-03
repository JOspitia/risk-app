/**
 * Verificador del sistema de diseno del frontend.
 *
 * Comprueba, contra el codigo real, las reglas de
 * `docs/FRONTEND-ARCHITECTURE.md`. No es una guia: es lo que decide si un
 * componente cumple o no.
 *
 * Uso:
 *
 *     npm run verificar:diseno
 *
 * Falla (codigo de salida 1) cuando encuentra una violacion o cuando falta
 * implementar una regla que es obligatoria. Por eso hoy falla: el bloque
 * `@theme` con la escala de radio en cero todavia no esta en `styles.css`.
 */

import { readFileSync, readdirSync, statSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { compile } from 'tailwindcss'

const RAIZ = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SRC = join(RAIZ, 'src')
const ESTILOS = join(SRC, 'styles.css')

const problemas = []

function problema(regla, archivo, detalle) {
  problemas.push({ regla, archivo, detalle })
}

// ---------------------------------------------------------------------------
// 1. Recorrer los archivos del codigo
// ---------------------------------------------------------------------------

/** Los archivos donde puede haber codigo de interfaz. */
const EXTENSIONES = new Set(['.vue', '.ts', '.css'])

function archivosCodigo(directorio) {
  const encontrados = []
  for (const entrada of readdirSync(directorio)) {
    const ruta = join(directorio, entrada)
    if (statSync(ruta).isDirectory()) {
      encontrados.push(...archivosCodigo(ruta))
      continue
    }
    const punto = ruta.lastIndexOf('.')
    if (punto > -1 && EXTENSIONES.has(ruta.slice(punto))) {
      encontrados.push(ruta)
    }
  }
  return encontrados
}

const ARCHIVOS = archivosCodigo(SRC)

/** Numero de linea de la primera coincidencia. */
function lineaDe(texto, indice) {
  return texto.slice(0, indice).split('\n').length
}

/**
 * Quita los comentarios antes de buscar.
 *
 * Sin esto, el verificador encuentra las reglas **dentro de los comentarios
 * que las explican**: el nombre de una clase prohibida escrito en un
 * comentario seria una violacion. Los comentarios no son codigo.
 */
function sinComentarios(texto, extension) {
  let limpio = texto.replace(/\/\*[\s\S]*?\*\//g, (bloque) => bloque.replace(/[^\n]/g, ' '))
  if (extension === '.css') {
    return limpio
  }
  // Comentario de una linea. El `(?![:/])` evita cortar un `https://`.
  limpio = limpio.replace(/\/\/(?![:/])[^\n]*/g, (linea) => linea.replace(/[^\n]/g, ' '))
  if (extension === '.vue') {
    limpio = limpio.replace(/<!--[\s\S]*?-->/g, (bloque) => bloque.replace(/[^\n]/g, ' '))
  }
  return limpio
}

// ---------------------------------------------------------------------------
// 2. Reglas que se comprueban buscando en el codigo
// ---------------------------------------------------------------------------

/**
 * Cada regla es un nombre, la expresion regular que busca la violacion y el
 * motivo. Las tres primeras son las de la seccion 3 del documento; la cuarta
 * y la quinta, las de la seccion 3.3.
 */
const REGLAS_DE_CODIGO = [
  {
    nombre: 'Sin glassmorfismo (3.1)',
    motivo: 'El desenfoque y la traslucidez son el efecto. La profundidad va con borders.',
    patron: /\bbackdrop-(blur|filter|brightness|contrast|saturate|opacity)\b/,
  },
  {
    nombre: 'Sin fondo semitransparente (3.1)',
    motivo: 'Un color con alfa es traslucidez. Solo el overlay del dialogo puede tenerla.',
    patron: /\b(?:bg|text|border|from|via|to|ring|outline|divide|fill|stroke|shadow|accent|caret|decoration|placeholder)-[a-zA-Z0-9#()[\]._-]+\/\d{1,3}\b/,
    excepcion: /overlay/,
  },
  {
    nombre: 'Sin sombra (7)',
    motivo: 'La profundidad se construye con borders de 1 pixel, no con sombras.',
    patron: /\b(?:shadow|drop-shadow)-[a-zA-Z0-9-]+\b/,
  },
  {
    nombre: 'Sin degradado (3.3)',
    motivo: 'La paleta es solida. Un degradado decorativo es marca de interfaz generada.',
    patron: /\b(?:bg|from|via|to)-gradient-[a-zA-Z0-9-]+\b|\blinear-gradient\b|\bradial-gradient\b|\bconic-gradient\b/,
  },
  {
    nombre: 'Sin emoji (3.3, 14)',
    motivo: 'Los iconos son SVG monocromos. Un emoji en una interfaz administrativa es un descuido.',
    patron: /\p{Extended_Pictographic}/u,
  },
]

for (const archivo of ARCHIVOS) {
  const bruto = readFileSync(archivo, 'utf8')
  const punto = archivo.lastIndexOf('.')
  const texto = sinComentarios(bruto, archivo.slice(punto))
  const nombre = relative(RAIZ, archivo)

  for (const regla of REGLAS_DE_CODIGO) {
    // `matchAll` exige un patron global.
    const patron = new RegExp(regla.patron.source, `${regla.patron.flags}g`)
    for (const coincidencia of texto.matchAll(patron)) {
      if (regla.excepcion && regla.excepcion.test(coincidencia[0])) {
        continue
      }
      problema(
        regla.nombre,
        `${nombre}:${lineaDe(texto, coincidencia.index)}`,
        `${coincidencia[0]} -- ${regla.motivo}`,
      )
    }
  }
}

// ---------------------------------------------------------------------------
// 3. El radio: por construccion, no por convencion (15.1)
// ---------------------------------------------------------------------------

const css = readFileSync(ESTILOS, 'utf8')

/** Extrae el bloque `@theme { ... }` del archivo de estilos. */
function bloqueTheme(texto) {
  const inicio = texto.indexOf('@theme')
  if (inicio === -1) {
    return null
  }
  const desde = texto.indexOf('{', inicio)
  if (desde === -1) {
    return null
  }
  let nivel = 0
  for (let i = desde; i < texto.length; i += 1) {
    if (texto[i] === '{') nivel += 1
    if (texto[i] === '}') {
      nivel -= 1
      if (nivel === 0) {
        return texto.slice(desde + 1, i)
      }
    }
  }
  return null
}

const theme = bloqueTheme(css)

if (theme === null) {
  problema(
    'La escala de radio en cero (15.1)',
    'src/styles.css',
    'No hay bloque `@theme`. Sin el, los tokens de color y la escala de radio no existen.',
  )
} else {
  // La escala por defecto de Tailwind, de `--radius` a `--radius-4xl`.
  const ESCALA = [
    'radius',
    'radius-xs',
    'radius-sm',
    'radius-md',
    'radius-lg',
    'radius-xl',
    'radius-2xl',
    'radius-3xl',
    'radius-4xl',
  ]
  for (const nombre of ESCALA) {
    const encontrado = theme.match(new RegExp(`--${nombre}:\\s*([^;]+);`))
    if (!encontrado) {
      problema(
        'La escala de radio en cero (15.1)',
        'src/styles.css',
        `Falta \`--${nombre}\` en el bloque \`@theme\`.`,
      )
      continue
    }
    if (encontrado[1].trim() !== '0px') {
      problema(
        'La escala de radio en cero (15.1)',
        'src/styles.css',
        `\`--${nombre}\` vale \`${encontrado[1].trim()}\`, debe ser \`0px\`.`,
      )
    }
  }

  // Verificacion de compilacion: las utilidades de la escala dan esquina
  // recta, y los tokens propios y `rounded-full` conservan su radio.
  try {
    const compiler = await compile(`@theme {${theme}}\n@tailwind utilities;`)
    const salida = compiler.build([
      'rounded',
      'rounded-lg',
      'rounded-4xl',
      'rounded-none',
      'rounded-full',
      'rounded-badge',
      'rounded-bar',
    ])
    const variables = Object.fromEntries(
      [...salida.matchAll(/(--radius[\w-]*):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]),
    )
    const esperado = {
      rounded: '0px',
      'rounded-lg': '0px',
      'rounded-4xl': '0px',
      'rounded-none': '0',
      'rounded-full': 'calc(infinity * 1px)',
      'rounded-badge': '2px',
      'rounded-bar': '2px',
    }
    for (const [utilidad, valor] of Object.entries(esperado)) {
      const regla = [...salida.matchAll(/\.rounded[\w-]*\s*\{[^}]*\}/g)]
        .map((m) => m[0])
        .find((r) => r.startsWith(`.${utilidad} `) || r.startsWith(`.${utilidad}{`) || r.startsWith(`.${utilidad}\n`))
      if (!regla) {
        problema(
          'El radio permitido (15.1)',
          'src/styles.css',
          `La utilidad \`${utilidad}\` no se genera: falta su token en \`@theme\`.`,
        )
        continue
      }
      const bruto = (regla.match(/border-radius:\s*([^;]+);/) ?? [])[1]?.trim()
      const resuelto = bruto
        ? bruto.replace(/var\((--[\w-]+)\)/g, (_, v) => variables[v] ?? `var(${v})`)
        : undefined
      if (resuelto !== valor) {
        problema(
          'El radio permitido (15.1)',
          'src/styles.css',
          `\`${utilidad}\` produce \`${resuelto}\`, se esperaba \`${valor}\`.`,
        )
      }
    }
  } catch (error) {
    problema(
      'La escala de radio en cero (15.1)',
      'src/styles.css',
      `Tailwind no compilo el bloque \`@theme\`: ${error.message}`,
    )
  }
}

// ---------------------------------------------------------------------------
// 4. El contraste de los dos modos (4.3)
// ---------------------------------------------------------------------------

/**
 * Calcula la razon de contraste de dos colores, con la formula de WCAG 2.x.
 *
 * @param {string} uno color `#rrggbb`
 * @param {string} dos color `#rrggbb`
 * @returns {number} la razon de contraste
 */
function contraste(uno, dos) {
  const luminancia = (color) => {
    const valor = color.replace('#', '')
    const canales = [0, 2, 4].map((i) => parseInt(valor.slice(i, i + 2), 16) / 255)
    const lineal = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    const [r, g, b] = canales.map(lineal)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const a = luminancia(uno)
  const b = luminancia(dos)
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
}

/** El color que declara una variable del archivo de estilos. */
function valorDe(css, variable) {
  const encontrado = css.match(new RegExp(`${variable}:\\s*(#[0-9a-fA-F]{6})`))
  return encontrado ? encontrado[1].toLowerCase() : null
}

/**
 * El tinte de un color: la diferencia entre el canal azul y el rojo.
 *
 * Un gris neutro tiene tinte 0. Un azul tiene tinte positivo. Es lo que
 * distingue al cuarto nivel de la escala de texto del tercero.
 */
function tinteDe(color) {
  const valor = color.replace('#', '')
  const rojo = parseInt(valor.slice(0, 2), 16)
  const azul = parseInt(valor.slice(4, 6), 16)
  return azul - rojo
}

/**
 * Las comprobaciones de contraste, por token.
 *
 * Cada entrada dice que color va sobre que, y el minimo que tiene que dar.
 */
const COMPARACIONES = [
  { sobre: '--modo-text', con: '--modo-background', minimo: 4.5, que: 'texto de enfasis' },
  { sobre: '--modo-text-2', con: '--modo-background', minimo: 4.5, que: 'texto normal' },
  { sobre: '--modo-text-3', con: '--modo-background', minimo: 4.5, que: 'texto secundario' },
  { sobre: '--modo-text-2', con: '--modo-surface', minimo: 4.5, que: 'texto normal sobre panel' },
  { sobre: '--modo-text-3', con: '--modo-surface', minimo: 4.5, que: 'texto secundario sobre panel' },
  { sobre: '--modo-text-3', con: '--modo-surface-2', minimo: 4.5, que: 'texto secundario sobre encabezado' },
  { sobre: '--modo-text-3', con: '--modo-surface-3', minimo: 4.5, que: 'texto secundario sobre elemento elegido' },
  { sobre: '--modo-text-4', con: '--modo-background', minimo: 4.5, que: 'texto apagado' },
  { sobre: '--modo-text-4', con: '--modo-surface', minimo: 4.5, que: 'texto apagado sobre panel' },
  { sobre: '--modo-text-4', con: '--modo-surface-2', minimo: 4.5, que: 'texto apagado sobre encabezado' },
  { sobre: '--modo-text-4', con: '--modo-surface-3', minimo: 4.5, que: 'texto apagado sobre elemento elegido' },
  { sobre: '--modo-primary-text', con: '--modo-background', minimo: 4.5, que: 'texto azul' },
  { sobre: '--modo-primary-text', con: '--modo-surface', minimo: 4.5, que: 'texto azul sobre panel' },
  { sobre: '--modo-primary-text', con: '--modo-surface-2', minimo: 4.5, que: 'texto azul sobre encabezado' },
  { sobre: '--modo-control-border', con: '--modo-background', minimo: 3, que: 'border de control' },
  { sobre: '--modo-control-border', con: '--modo-surface', minimo: 3, que: 'border de control sobre panel' },
  { sobre: '--modo-success-text', con: '--modo-success-subtle', minimo: 4.5, que: 'texto de success' },
  { sobre: '--modo-warning-text', con: '--modo-warning-subtle', minimo: 4.5, que: 'texto de warning' },
  { sobre: '--modo-error-text', con: '--modo-error-subtle', minimo: 4.5, que: 'texto de error' },
  { sobre: '--modo-primary-text', con: '--modo-primary-subtle', minimo: 4.5, que: 'texto azul sobre azul subtle' },
]

/** Los dos modos, con el bloque de CSS que los define. */
const MODOS = [
  { nombre: 'dark', bloque: /:root,\s*\n\[data-theme='dark'\]\s*\{([\s\S]*?)\n\}/ },
  { nombre: 'light', bloque: /\[data-theme='light'\]\s*\{([\s\S]*?)\n\}/ },
]

for (const modo of MODOS) {
  const encontrado = css.match(modo.bloque)
  if (!encontrado) {
    problema(
      'Los dos modos (4.5)',
      'src/styles.css',
      `No se encuentra el bloque del modo \`${modo.nombre}\`.`,
    )
    continue
  }

  const bloque = encontrado[1]
  const colores = {}
  for (const nombre of [...COMPARACIONES.flatMap((c) => [c.sobre, c.con])]) {
    const valor = valorDe(bloque, nombre)
    if (valor === null) {
      problema(
        'Los dos modos (4.5)',
        'src/styles.css',
        `Falta \`${nombre}\` en el modo \`${modo.nombre}\`.`,
      )
    }
    colores[nombre] = valor
  }

  for (const comparacion of COMPARACIONES) {
    const uno = colores[comparacion.sobre]
    const dos = colores[comparacion.con]
    if (!uno || !dos) {
      continue
    }
    const valor = contraste(uno, dos)
    if (valor < comparacion.minimo) {
      problema(
        'Los dos modos (4.5)',
        'src/styles.css',
        `Modo \`${modo.nombre}\`: ${comparacion.que} (${comparacion.sobre} sobre ${comparacion.con}) da ${valor.toFixed(2)}:1, minimo ${comparacion.minimo}:1`,
      )
    }
  }

  // El texto blanco sobre el boton principal, en los dos modos.
  const primary = valorDe(bloque, '--modo-primary')
  if (primary !== null) {
    const valor = contraste('#ffffff', primary)
    if (valor < 4.5) {
      problema(
        'Los dos modos (4.5)',
        'src/styles.css',
        `Modo \`${modo.nombre}\`: blanco sobre el boton principal da ${valor.toFixed(2)}:1, minimo 4.5:1`,
      )
    }
  }

  // La escala de texto tiene que seguir siendo una escala.
  //
  // El contraste garantiza que `text-4` se lea. No garantiza que se lea
  // **distinto** de `text-3`: si los dos colores coinciden, hay contraste
  // pero no jerarquia, y el cuarto nivel de la escala deja de existir.
  //
  // La progresion NO se mide con la razon de contraste. `text-3` es un azul
  // y `text-4` es un gris neutro: tienen casi la misma luminancia (por eso
  // la razon da ~1.00:1), y lo que los distingue es el **tinte**. Por eso
  // la comprobacion mide la diferencia entre canales: el tinte de
  // `text-4` tiene que ser menor que el de `text-3`.
  const texto3 = valorDe(bloque, '--modo-text-3')
  const texto4 = valorDe(bloque, '--modo-text-4')
  if (texto3 !== null && texto4 !== null) {
    const tinte3 = tinteDe(texto3)
    const tinte4 = tinteDe(texto4)
    if (tinte4 >= tinte3) {
      problema(
        'La escala de texto (4.1)',
        'src/styles.css',
        `Modo \`${modo.nombre}\`: \`--modo-text-4\` (${texto4}) tiene un tinte de ${tinte4} y \`--modo-text-3\` (${texto3}) uno de ${tinte3}. El cuarto nivel tiene que ser mas neutro que el tercero, o los dos se leen igual.`,
      )
    }
  }
}

// ---------------------------------------------------------------------------
// 5. El radio permitido solo donde toca (3.2)
// ---------------------------------------------------------------------------

/** Componentes que pueden usar `rounded-full`. */
const CON_CIRCULO = ['Avatar', 'ThemeToggle']

for (const archivo of ARCHIVOS) {
  const bruto = readFileSync(archivo, 'utf8')
  const punto = archivo.lastIndexOf('.')
  const texto = sinComentarios(bruto, archivo.slice(punto))
  const nombre = relative(RAIZ, archivo)

  for (const coincidencia of texto.matchAll(/\brounded-full\b/g)) {
    if (!CON_CIRCULO.some((c) => nombre.includes(c))) {
      problema(
        'El radio solo donde toca (3.2)',
        `${nombre}:${lineaDe(texto, coincidencia.index)}`,
        `\`rounded-full\` solo puede usarse en ${CON_CIRCULO.join(' y ')}.`,
      )
    }
  }
}

// ---------------------------------------------------------------------------
// 5. Informe
// ---------------------------------------------------------------------------

console.log(`Archivos revisados: ${ARCHIVOS.length}`)

if (problemas.length === 0) {
  console.log('Sin violaciones: el codigo cumple el sistema de diseno.')
  process.exit(0)
}

console.log(`\nProblemas: ${problemas.length}\n`)
for (const p of problemas) {
  console.log(`  [${p.regla}]`)
  console.log(`      ${p.archivo}`)
  console.log(`      ${p.detalle}\n`)
}
process.exit(1)
