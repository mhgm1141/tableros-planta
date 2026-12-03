# Planta demo · tableros de planta en vivo

> Español · [English version](README.md)

![HTML CSS JS](https://img.shields.io/badge/HTML_·_CSS_·_JS-sin_librerías-F7DF1E)
![Python](https://img.shields.io/badge/Simulación-Python-blue)
[![Demo en vivo](https://img.shields.io/badge/Demo_en_vivo-GitHub_Pages-222)](https://mhgm1141.github.io/tableros-planta/)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

**Tres tableros en vivo sobre una fábrica de galletas simulada** — la planta avanza con tu reloj: las
máquinas paran y arrancan, los lotes empiezan y terminan, y el almacén cumple o se atrasa. Todos los datos los
inventa el simulador de eventos discretos de este repositorio.

**Demo en vivo → [mhgm1141.github.io/tableros-planta](https://mhgm1141.github.io/tableros-planta/)** · Botón ES / EN en cada página

---

## Problema de negocio

Una planta necesita tres respuestas de un vistazo, cada una en su pantalla:

| Tablero | La pregunta que responde | Demo |
|---|---|---|
| **Estado de planta** | ¿Está produciendo cada máquina ahora mismo? Y si no, ¿por qué y desde hace cuánto? | [plant-status](https://mhgm1141.github.io/tableros-planta/plant-status/) |
| **Programación** | ¿Qué le toca después a cada máquina, y ya le envió el almacén su material? | [production-queue](https://mhgm1141.github.io/tableros-planta/production-queue/) |
| **Control de almacén** | ¿Cumple el almacén a tiempo con las líneas y con los clientes? ¿Dónde está el stock? | [warehouse-service](https://mhgm1141.github.io/tableros-planta/warehouse-service/) |

![Estado de planta](docs/img/plant-status.png)
![Programación](docs/img/production-queue.png)
![Nivel de servicio del almacén](docs/img/warehouse-service.png)
![Mapa del almacén](docs/img/warehouse-map.png)

*Las capturas están en inglés; cada página cambia a español con su botón ES / EN.*

---

## La semana simulada en cifras

| Cifra | Valor |
|---|---|
| Planta | 3 líneas, 16 máquinas en 4 etapas |
| Lotes | 77 por semana |
| Paradas no planificadas | unas 680 por semana; envasado pierde el 5,4 % de su tiempo por ellas, horneado el 2,5 % |
| Nivel de servicio del almacén | 76 % → 91 % de la semana más antigua a la última completa |
| OTIF de despacho | 67 % → 92 % (unas 100 entregas por semana: una semana puede quedar unos puntos fuera de la tendencia) |

---

## Cómo funciona

```
simulator/plant_demo.py ──► data/events.json ──► shared/plant.js ──► páginas de los tableros
(una semana simulada)       (~310 KB)             reproduce la semana según tu reloj
```

No hay servidor ni base de datos. El simulador escribe una semana de la planta, minuto a minuto, y cada página
convierte la hora actual en un minuto de esa semana. Nada es aleatorio en el navegador: dos visitantes en el
mismo momento ven la misma planta, y al recargar sigue donde estaba.

---

## Metodología

`simulator/plant_demo.py` es una simulación de eventos discretos con semilla fija: escribe siempre el mismo archivo.

1. **Planta** — 3 líneas de producción y 16 máquinas en 4 etapas: mezclado, moldeado, horneado y envasado
   (dos envasadoras por línea). Un horno está fuera de servicio toda la semana.
2. **Lotes** — cada línea corre una secuencia de lotes con duraciones lognormales (mediana 5 h). El programador
   agrupa los alérgenos, porque quitar un alérgeno obliga a una limpieza completa.
3. **Paradas no planificadas** — un proceso de Poisson por área mientras la máquina produce, con duraciones
   lognormales:

   | Área | Paradas por hora de marcha | Parada mediana | Causas típicas |
   |---|:---:|:---:|---|
   | Mezclado | 0,06 | 18 min | sobrecarga del motor, falta de ingrediente |
   | Moldeado | 0,10 | 10 min | masa pegada, atasco del cortador |
   | Horneado | 0,03 | 35 min | falla del quemador, temperatura fuera de rango |
   | Envasado | 0,80 | 4 min | atasco de film, temperatura de sellado, marca de impresión |

4. **Cambios** — lognormales: unos 30 min por cambio de producto y 90 min por limpieza de alérgeno.
5. **Limpieza sanitaria semanal** — de domingo 22:00 a lunes 06:00. La semana cierra con todas las máquinas
   paradas, así no hay costura cuando se repite.
6. **Almacén** — cada lote necesita piezas en cada etapa: pallets de ingredientes para las mezcladoras, sacos de
   cobertura para las moldeadoras, bidones de aceite de rociado para los hornos y bobinas de film para las
   envasadoras. Cada pieza tiene cuatro momentos (reservada, despachada, recibida, consumida). Un despacho es a
   tiempo si la primera pieza llega 30 min antes del inicio programado y cada siguiente dentro de los 20 min de
   montar la anterior. Los proveedores entregan a las 07:00 de lunes a sábado y reponen cada artículo hasta unos
   días de cobertura.
7. **Historial** — 25 semanas anteriores, simuladas con otras semillas y guardadas como totales diarios. El
   cumplimiento mejora unos 0,6 puntos por semana, así las tendencias muestran seis meses de mejora.

---

## Decisiones de diseño

- **Una pregunta por pantalla.** El color es estado, y un cuarto color neutro evita que "aún no toca" se lea
  como alarma. En la programación un lote va en verde cuando el almacén envió el 90 % o más de su material
  reservado, en ámbar desde el 50 % y en rojo por debajo.
- **Un encabezado para los tres.** Tema, idioma y reloj salen de `shared/`, y lo que elige el visitante se
  mantiene de una página a otra.
- **Accesibilidad.** Todo texto se escapa antes de llegar a la página y se respeta la reducción de movimiento.
  Cada página tiene tema claro y nocturno; los dos tableros de máquinas suman una paleta para daltonismo (azul,
  naranja, magenta) con un símbolo en cada conteo de material.
- **Lectura en planta.** Códigos de orden grandes, tarjetas de igual altura y nombres largos que se deslizan al
  pasar el mouse. Las actualizaciones no mueven la pantalla: solo se animan los clics y las máquinas que cambian
  de estado.

---

## Estructura del proyecto

```
tableros-planta/
├── index.html               # Página de inicio
├── plant-status/            # Tablero 1
├── production-queue/        # Tablero 2
├── warehouse-service/       # Tablero 3
├── shared/
│   ├── plant.js             # Reproduce la semana simulada según el reloj
│   ├── materials.js         # Lotes, piezas, colas y stock de racks en un minuto dado
│   ├── header.css, .js      # Encabezado, tema y reloj comunes a los tableros
│   └── i18n.js              # Botón ES / EN
├── simulator/plant_demo.py  # La simulación
├── data/events.json         # Su salida
├── docs/img/                # Capturas
└── serve.py                 # Servidor local en 127.0.0.1
```

---

## Cómo ejecutarlo

```bash
python serve.py                    # http://127.0.0.1:8770/  (Python 3.10+, solo biblioteca estándar)
python simulator/plant_demo.py     # regenera data/events.json
```

Las páginas leen `data/events.json`, que los navegadores bloquean desde `file://`; por eso existe el servidor local.

---

## Tecnologías

**HTML, CSS y JavaScript** sin librerías · **Python** (simulación de eventos discretos, biblioteca estándar) ·
GitHub Pages.

---

## Próximos pasos

- OEE por máquina (disponibilidad × rendimiento × calidad) en el estado de planta.
- Totales diarios exportados en CSV para un reporte en Power BI.
- Vista por turno: las mismas tres pantallas filtradas al turno en curso.

---

## 👤 Autor

**Manuel Humberto Gutierrez Moreno** — Ingeniero Industrial · Control de Gestión y Analítica de Datos
[LinkedIn](https://linkedin.com/in/gutierrezmh/) · [GitHub](https://github.com/mhgm1141)
