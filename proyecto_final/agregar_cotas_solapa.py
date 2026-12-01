"""
Agrega al Proyecto_Final.dxf (ya con el isometrico):
  1. Cotas en AZUL en las vistas del usuario (estilo "Cotas" del propio usuario,
     capa "G - Cotas", unidades del dibujo: cm).
  2. Solapa (cuadro de datos) en la esquina inferior derecha, dentro de un panel de
     21.6 x 27.9 cm para que, al doblar el pliego de 90 x 60 cm a tamano carta,
     la solapa quede al frente. Incluye marcas de doblez en las orillas del pliego.

Flujo completo:
    python3 agregar_isometrico.py          # original -> Proyecto_Final.dxf (+ isometrico)
    python3 agregar_cotas_solapa.py        # Proyecto_Final.dxf (+ cotas + solapa)
Se puede volver a ejecutar: borra primero lo que este script agrego antes.
"""

import math
import os
import sys

import ezdxf
from ezdxf.enums import TextEntityAlignment

HERE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "Proyecto_Final.dxf")

CAPA_COTAS = "G - Cotas"
CAPA_SOLAPA = "G - Solapa Datos"
CAPA_TORN = "M - Tornilleria"

# Bloques de Autodesk Symbols (dibujados en pulgadas; el dibujo esta en cm)
BLOQUES_DIR = os.path.join(HERE, "..", "bloques", "dxf")
TORN_PV, TORN_SV = "0d25 Bolt Hexhead Pv", "0d25 Bolt Hexhead Sv"
TUERCA_PV, TUERCA_SV = "M4 Hex Nut Pv", "M4 Hex Nut Sv"
ESC_TORN_D = 1.6      # 1/4" -> vastago Ø0.40 cm y cabeza de 0.70 entre caras (M4)
ESC_TORN_L = 1.1      # largo 1.1 cm desde el asiento de la cabeza
ESC_TUERCA = 2.54     # pulgadas -> cm: tuerca M4 a tamano real
AZUL = 5
TXT_COTA = 0.15          # 1.5 mm impresos a 1:1 (proporcional a la pieza de ~5 cm)
ESTILO_TXT = "ARIAL"

# Pliego y doblez
PLIEGO_W, PLIEGO_H = 90.0, 60.0
CARTA_W, CARTA_H = 21.6, 27.9
MARCO = (2.0, 2.0, 88.0, 58.0)        # marco del usuario (capa "G - Solapa")

MC = TextEntityAlignment.MIDDLE_CENTER
ML = TextEntityAlignment.MIDDLE_LEFT
MR = TextEntityAlignment.MIDDLE_RIGHT


def preparar(doc):
    for nombre, color, lw in ((CAPA_COTAS, AZUL, 18), (CAPA_SOLAPA, 7, 25), (CAPA_TORN, 7, 25)):
        if nombre not in doc.layers:
            doc.layers.add(nombre, color=color, linetype="Continuous", lineweight=lw)
    msp = doc.modelspace()
    for e in list(msp.query(f'*[layer=="{CAPA_COTAS}" | layer=="{CAPA_SOLAPA}" | layer=="{CAPA_TORN}"]')):
        msp.delete_entity(e)
    # estilos de cotas del usuario ("Cotas" y "Cotas Isométrico"), con tamanos legibles
    # (azul, precision 0.00 lineal y angular, cm). DIMRND=0 hacia redondear a entero: se elimina.
    for nombre in ("Cotas", "Cotas Isométrico"):
        st = doc.dimstyles.get(nombre) if nombre in doc.dimstyles else doc.dimstyles.new(nombre)
        configurar_estilo(st)
    return msp


def configurar_estilo(st):
    st.dxf.discard("dimrnd")
    st.dxf.dimtxt = TXT_COTA
    st.dxf.dimasz = 0.10
    st.dxf.dimexe = 0.06
    st.dxf.dimexo = 0.04
    st.dxf.dimgap = 0.04
    st.dxf.dimdec = 2          # precision 0.00 en cotas lineales
    st.dxf.dimadec = 2         # precision 0.00 en cotas angulares
    st.dxf.dimzin = 0          # siempre 2 decimales (3.80, 2.00)
    st.dxf.dimazin = 0
    st.dxf.dimtad = 1
    st.dxf.dimtih = 0
    st.dxf.dimtoh = 0
    st.dxf.dimclrd = AZUL
    st.dxf.dimclre = AZUL
    st.dxf.dimclrt = AZUL
    st.dxf.dimdsep = ord(".")
    st.dxf.dimtxsty = "Standard"
    st.dxf.dimblk = ""
    st.dxf.dimtofl = 1
    st.dxf.dimatfit = 3
    st.dxf.dimtmove = 0
    st.dxf.dimcen = 0


# ---------------------------------------------------------------------------
# helpers de cotas
# ---------------------------------------------------------------------------
def lineal(msp, p1, p2, base, angulo, texto="<>", **ov):
    d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angulo, dimstyle="Cotas", text=texto,
                           override=ov or None, dxfattribs={"layer": CAPA_COTAS})
    d.render()


def diametro(msp, centro, r, angulo, texto="<>", **ov):  # la cota de diametro ya antepone Ø
    d = msp.add_diameter_dim(center=centro, radius=r, angle=angulo, dimstyle="Cotas", text=texto,
                             override=ov or None, dxfattribs={"layer": CAPA_COTAS})
    d.render()


def radio(msp, centro, r, angulo, texto="<>", **ov):
    d = msp.add_radius_dim(center=centro, radius=r, angle=angulo, dimstyle="Cotas", text=texto,
                           override=ov or None, dxfattribs={"layer": CAPA_COTAS})
    d.render()


def texto(msp, s, pos, h, capa, align=MC, color=None):
    attr = {"layer": capa, "style": ESTILO_TXT}
    if color is not None:
        attr["color"] = color
    t = msp.add_text(s, height=h, dxfattribs=attr)
    t.set_placement(pos, align=align)
    return t


def referencia(msp, pts, s, align=ML):
    """Linea de referencia (flecha en pts[0]) con texto al final, en azul."""
    for a, b in zip(pts, pts[1:]):
        msp.add_line(a, b, dxfattribs={"layer": CAPA_COTAS})
    (x0, y0), (x1, y1) = pts[0], pts[1]
    ang = math.atan2(y1 - y0, x1 - x0)
    L, w = 0.10, 0.03
    bx, by = x0 + L * math.cos(ang), y0 + L * math.sin(ang)
    nx, ny = -math.sin(ang) * w, math.cos(ang) * w
    msp.add_solid([(x0, y0), (bx + nx, by + ny), (bx - nx, by - ny)], dxfattribs={"layer": CAPA_COTAS})
    ex, ey = pts[-1]
    dx = 0.05 if align == ML else -0.05
    texto(msp, s, (ex + dx, ey), TXT_COTA, CAPA_COTAS, align)


def punto_circ(c, r, grados):
    a = math.radians(grados)
    return (c[0] + r * math.cos(a), c[1] + r * math.sin(a))


# ---------------------------------------------------------------------------
# COTAS (coordenadas tomadas de las vistas del usuario, cm)
# ---------------------------------------------------------------------------
def cotas(msp):
    # --- VISTA FRONTAL: eje del socket (45, 30); placa y 29.0-29.5; salida 43.4-46.6 / 30.8-32.8
    lineal(msp, (43.4, 32.8), (42.4, 29.0), (41.7, 30.9), 90)               # altura total 3.8
    lineal(msp, (46.6, 30.8), (46.6, 32.8), (48.25, 31.8), 90)              # altura salida 2.0
    lineal(msp, (47.6, 29.0), (47.6, 29.5), (48.25, 29.25), 90)             # espesor placa 0.5
    lineal(msp, (43.4, 32.8), (46.6, 32.8), (45.0, 33.6), 0, "%%c<>")       # salida Ø3.2

    # --- VISTA LATERAL: eje 55.4; boca del socket 52.5; placa atras 57.95
    lineal(msp, (52.5, 31.0), (55.4, 32.8), (54.0, 33.5), 0)                # socket 2.9
    lineal(msp, (55.4, 32.8), (57.95, 29.5), (56.7, 33.5), 0)               # pata trasera 2.55
    lineal(msp, (52.5, 31.0), (57.95, 29.5), (55.2, 34.1), 0)               # largo total 5.45
    lineal(msp, (52.5, 29.0), (52.5, 30.0), (51.85, 29.5), 90)              # altura eje socket 1.0
    lineal(msp, (52.5, 29.0), (52.5, 31.0), (51.25, 30.0), 90, "%%c<>")     # socket Ø2.0
    lineal(msp, (57.95, 29.0), (57.0, 30.8), (58.6, 29.9), 90)              # base de la salida 1.8

    # --- VISTA SUPERIOR: eje (45, 40.7)
    lineal(msp, (42.895, 40.7), (47.105, 40.7), (45.0, 44.75), 0)           # entre barrenos 4.21
    lineal(msp, (42.4, 40.7), (47.6, 40.7), (45.0, 45.35), 0)               # ancho total 5.2
    lineal(msp, (47.105, 40.7), (45.0, 42.755), (48.35, 41.7), 90)          # barreno trasero 2.055
    referencia(msp, [punto_circ((47.105, 40.7), 0.225, -45), (48.0, 39.35), (48.2, 39.35)],
               "3X %%c0.45")                                                # barrenos Ø0.45
    referencia(msp, [punto_circ((42.9, 40.7), 0.5, 150), (41.75, 41.9), (41.55, 41.9)],
               "3X R0.50", align=MR)                                        # puntas R0.5
    referencia(msp, [punto_circ((45.0, 40.7), 0.95, 135), (42.6, 43.2), (42.3, 43.2)],
               'ROSCA 1/2" NPT', align=MR)

    # --- CORTE C-C: eje 34.6; salida 33.0-36.2; rosca 33.65-35.55 / 30.9-32.8
    lineal(msp, (33.65, 30.9), (33.65, 32.8), (32.45, 31.85), 90)           # profundidad rosca 1.9
    lineal(msp, (33.65, 32.8), (35.55, 32.8), (34.6, 33.45), 0, "%%c<>")    # rosca Ø1.9
    lineal(msp, (33.0, 32.8), (36.2, 32.8), (34.6, 34.05), 0, "%%c<>")      # salida Ø3.2
    lineal(msp, (37.5, 29.35), (37.5, 30.65), (38.15, 30.0), 90, "%%c<>")   # paso de agua Ø1.3

    # --- VISTA INFERIOR: eje (45, 21.1)
    lineal(msp, (47.105, 21.1), (45.0, 19.045), (48.35, 20.1), 90)          # barreno trasero 2.055
    lineal(msp, (42.895, 21.1), (47.105, 21.1), (45.0, 18.15), 0)           # entre barrenos 4.21

    # --- DETALLE D (dibujado a escala 2:1 -> DIMLFAC 0.5 para mostrar la medida real)
    radio(msp, (34.595, 40.69), 1.0, 60, "<>", dimlfac=0.5)                 # R0.5
    diametro(msp, (34.595, 40.7), 0.45, -60, "<>", dimlfac=0.5)          # Ø0.45


# ---------------------------------------------------------------------------
# SOLAPA (cuadro de datos) + marcas de doblez
# ---------------------------------------------------------------------------
def solapa(msp):
    cap = CAPA_SOLAPA
    L = lambda a, b: msp.add_line(a, b, dxfattribs={"layer": cap})
    x1, y0 = MARCO[2], MARCO[1]
    x0 = PLIEGO_W - CARTA_W + 0.6          # 69.0: dentro del panel que queda al frente
    W = x1 - x0                            # 19.0 cm

    filas = [  # (alto, [(fraccion de ancho, etiqueta, valor), ...])
        (1.6, [(1.0, "INSTITUCIÓN:", "")]),
        (1.4, [(1.0, "CARRERA / MATERIA:", "")]),
        (2.4, [(1.0, "TÍTULO:", 'CODO PIPA 1/2" x 1/2" CPVC CON 3 PATAS')]),
        (1.4, [(0.5, "PRÁCTICA No.:", ""), (0.5, "NOMBRE DE LA PRÁCTICA:", "PROYECTO FINAL")]),
        (1.4, [(1.0, "ALUMNO(A):", "")]),
        (1.4, [(0.65, "PROFESOR(A):", ""), (0.35, "GRUPO:", "")]),
        (1.4, [(0.5, "FECHA:", "01/12/2026"), (0.5, "CALIFICACIÓN:", "")]),
        (1.4, [(0.35, "ESCALA:", "1:1 (DET. D 2:1)"), (0.3, "ACOTACIÓN:", "cm"),
               (0.35, "HOJA:", "90 x 60 cm")]),
        (1.4, [(0.5, "REVISÓ:", ""), (0.5, "FIRMA:", "")]),
    ]
    alto = sum(h for h, _ in filas)
    y1 = y0 + alto
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                       dxfattribs={"layer": cap, "lineweight": 50})
    y = y1
    h_et, h_val = 0.22, 0.32
    for h, celdas in filas:
        y -= h
        if y > y0 + 1e-6:
            L((x0, y), (x1, y))
        x = x0
        for frac, etq, val in celdas:
            w = W * frac
            if x > x0 + 1e-6:
                L((x, y), (x, y + h))
            texto(msp, etq, (x + 0.2, y + h - 0.3), h_et, cap, ML)
            if etq == "TÍTULO:":
                texto(msp, val, (x + W * frac / 2, y + h / 2 - 0.25), 0.55, cap, MC)
            elif val:
                texto(msp, val, (x + 0.2, y + 0.45), h_val, cap, ML)
            x += w

    # tabla de bloques utilizados, encima de la solapa (dentro del panel carta)
    y1 = tabla_bloques(msp, x0, x1, y1)

    # notas sobre la solapa
    notas = [
        "NOTAS:",
        "1. ACOTACIONES EN cm, PRECISIÓN 0.00.",
        '2. ROSCA INTERIOR 1/2" NPT EN INSERTO DE LATÓN.',
        "3. 3 PATAS CON BARRENO %%c0.45, TORNILLO Y TUERCA M4.",
        "4. DOBLAR EL PLIEGO A TAMAÑO CARTA (21.6 x 27.9 cm)",
        "   SEGÚN LAS MARCAS; LA SOLAPA QUEDA AL FRENTE.",
    ]
    for i, n in enumerate(notas):
        texto(msp, n, (x0, y1 + 0.5 + (len(notas) - 1 - i) * 0.45), 0.25, cap, ML)

    # marcas de doblez (90 x 60 -> carta): pliegues en acordeon de 21.6 cm desde la derecha
    # y pliegues horizontales de 27.9 cm desde abajo
    xs = [PLIEGO_W - CARTA_W * k for k in (1, 2, 3)]
    ys = [CARTA_H * k for k in (1, 2)]
    for x in xs:
        L((x, 0.0), (x, MARCO[1] - 0.6))
        L((x, PLIEGO_H), (x, MARCO[3] + 0.6))
    for yy in ys:
        L((0.0, yy), (MARCO[0] - 0.6, yy))
        L((PLIEGO_W, yy), (MARCO[2] + 0.6, yy))
    return (x0, y0, x1, y1)


# ---------------------------------------------------------------------------
# TORNILLOS Y TUERCAS (bloques de Autodesk Symbols) en los barrenos de cada vista
# ---------------------------------------------------------------------------
def importar_bloques(doc):
    from ezdxf.addons import Importer
    for archivo, nombres in (("BOLTS_HEX_HEAD.dxf", (TORN_PV, TORN_SV)),
                             ("METRIC_NUTS_HEX.dxf", (TUERCA_PV, TUERCA_SV))):
        faltan = [n for n in nombres if n not in doc.blocks]
        if not faltan:
            continue
        origen = ezdxf.readfile(os.path.join(BLOQUES_DIR, archivo))
        imp = Importer(origen, doc)
        for n in faltan:
            imp.import_block(n)
        imp.finalize()


def bloque(msp, nombre, pos, rot=0.0, sx=1.0, sy=None, capa=CAPA_TORN):
    msp.add_blockref(nombre, pos, dxfattribs={"layer": capa, "rotation": rot, "xscale": sx,
                                              "yscale": sx if sy is None else sy})


def tornillo_lado(msp, x, y_cara_sup, y_cara_inf):
    """Tornillo (cabeza sobre la pata, vastago hacia abajo) y tuerca bajo la placa, de perfil."""
    bloque(msp, TORN_SV, (x, y_cara_sup), 270, ESC_TORN_L, ESC_TORN_D)
    bloque(msp, TUERCA_SV, (x, y_cara_inf), 90, ESC_TUERCA)


def tornillos(msp):
    # VISTA FRONTAL (x = 45 + X, y = 29 + Z): barrenos laterales. El trasero queda detras
    # del socket y sobre el eje de corte C-C, igual que en el dibujo original (no se muestra).
    for x in (42.895, 47.105):
        tornillo_lado(msp, x, 29.5, 29.0)
    # VISTA LATERAL (x = 55.4 - Y): barrenos laterales (en el eje) y barreno trasero
    for x in (55.4, 57.455):
        tornillo_lado(msp, x, 29.5, 29.0)
    # CORTE C-C (x = 34.6 + Y): barreno trasero, en el plano de corte (la tornilleria no se achura)
    tornillo_lado(msp, 32.545, 29.5, 29.0)
    # VISTA SUPERIOR: cabeza hexagonal de cada tornillo
    for c in ((42.895, 40.7), (47.105, 40.7), (45.0, 42.755)):
        bloque(msp, TORN_PV, c, 0, ESC_TORN_D)
    # VISTA INFERIOR: tuerca de cada tornillo
    for c in ((42.895, 21.1), (47.105, 21.1), (45.0, 19.045)):
        bloque(msp, TUERCA_PV, c, 0, ESC_TUERCA)
    # DETALLE D (escala 2:1): cabeza del tornillo trasero
    bloque(msp, TORN_PV, (34.595, 40.7), 0, 2 * ESC_TORN_D)


def tabla_bloques(msp, x0, x1, y_base):
    """Tabla BLOQUES UTILIZADOS con vista previa, nombre, archivo, escala y cantidad."""
    cap = CAPA_SOLAPA
    L = lambda a, b: msp.add_line(a, b, dxfattribs={"layer": cap})
    W = x1 - x0
    cols = [(0.28, "VISTA PREVIA (x1.5)"), (0.34, "BLOQUE"), (0.20, "ARCHIVO (.DWG)"),
            (0.11, "ESCALA"), (0.07, "CANT.")]
    filas = [
        ("TORNILLO CABEZA HEXAGONAL", f"{TORN_PV} / Sv", "BOLTS HEX HEAD",
         f"{ESC_TORN_D:g} x {ESC_TORN_L:g}", "3", "torn"),
        ("TUERCA HEXAGONAL M4", f"{TUERCA_PV} / Sv", "METRIC NUTS HEX", f"{ESC_TUERCA:g}", "3", "tuerca"),
    ]
    h_tit, h_enc, h_fila = 0.8, 0.6, 1.8
    alto = h_tit + h_enc + h_fila * len(filas)
    y_top = y_base + alto
    msp.add_lwpolyline([(x0, y_base), (x1, y_base), (x1, y_top), (x0, y_top)], close=True,
                       dxfattribs={"layer": cap, "lineweight": 50})
    y = y_top - h_tit
    L((x0, y), (x1, y))
    texto(msp, "BLOQUES UTILIZADOS (AUTODESK SYMBOLS / MECHANICAL / FASTENERS)",
          (x0 + W / 2, y + h_tit / 2), 0.28, cap, MC)
    # encabezados
    xs = [x0]
    for frac, _ in cols:
        xs.append(xs[-1] + W * frac)
    for (frac, nombre), xa, xb in zip(cols, xs, xs[1:]):
        texto(msp, nombre, ((xa + xb) / 2, y - h_enc / 2), 0.2, cap, MC)
    y -= h_enc
    L((x0, y), (x1, y))
    for desc, nombre, archivo, esc, cant, tipo in filas:
        ym = y - h_fila / 2
        texto(msp, desc, (xs[1] + 0.15, ym + 0.3), 0.22, cap, ML)
        texto(msp, nombre, (xs[1] + 0.15, ym - 0.3), 0.2, cap, ML)
        texto(msp, archivo, (xs[2] + 0.15, ym), 0.2, cap, ML)
        texto(msp, esc, ((xs[3] + xs[4]) / 2, ym), 0.22, cap, MC)
        texto(msp, cant, ((xs[4] + xs[5]) / 2, ym), 0.22, cap, MC)
        # vista previa: vista lateral (Sv) y vista de planta (Pv) del bloque
        k = 1.5  # vista previa ampliada
        if tipo == "torn":
            bloque(msp, TORN_SV, (xs[0] + 0.75, ym + 0.1), 0, k * ESC_TORN_L, k * ESC_TORN_D, capa=cap)
            bloque(msp, TORN_PV, (xs[0] + 3.9, ym + 0.1), 0, k * ESC_TORN_D, capa=cap)
        else:
            bloque(msp, TUERCA_SV, (xs[0] + 1.6, ym + 0.1), 0, k * ESC_TUERCA, capa=cap)
            bloque(msp, TUERCA_PV, (xs[0] + 3.9, ym + 0.1), 0, k * ESC_TUERCA, capa=cap)
        texto(msp, "Sv", (xs[0] + 1.4, ym - 0.72), 0.15, cap, MC)
        texto(msp, "Pv", (xs[0] + 3.9, ym - 0.72), 0.15, cap, MC)
        y -= h_fila
        if y > y_base + 1e-6:
            L((x0, y), (x1, y))
    for xa in xs[1:-1]:
        L((xa, y_base), (xa, y_top - h_tit))
    return y_top


# ---------------------------------------------------------------------------
# COTAS DEL ISOMETRICO (alineadas a los ejes isometricos, lineas de extension oblicuas)
# ---------------------------------------------------------------------------
def proyeccion_iso():
    """Misma proyeccion que usa agregar_isometrico.py (3D en cm -> punto del dibujo)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("iso", os.path.join(HERE, "agregar_isometrico.py"))
    iso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(iso)
    cuerpo, inserto = iso.modelo()
    aristas = iso.aristas_visibles(iso.cq.Compound.makeCompound([cuerpo, inserto] + iso.tornilleria()))
    bb = iso.cq.Compound.makeCompound(aristas).BoundingBox()
    S = iso.ISO_S
    off = (iso.ISO_CENTRO_X - S * bb.center.x, iso.ISO_BASE_Y - S * bb.ymin)
    n = iso.V(*iso.N_VISTA).normalized()
    xd = iso.V(*iso.X_DIBUJO).normalized()
    yd = n.cross(xd)

    def P(x, y, z):
        v = iso.V(x, y, z)
        return (off[0] + S * v.dot(xd), off[1] + S * v.dot(yd))
    return P


def ang(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def cotas_iso(msp):
    P = proyeccion_iso()
    eje_x = ang(P(0, 0, 0), P(1, 0, 0))       # direccion del eje X en el dibujo (150 grados)
    menos_x = (eje_x + 180) % 360              # hacia la pata visible (abajo-derecha)
    eje_y = ang(P(0, 0, 0), P(0, 1, 0))        # direccion del socket (210 grados)

    def iso_dim(p1, p2, base, angulo, oblicuo, texto="<>"):
        d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angulo, dimstyle="Cotas Isométrico",
                               text=texto, dxfattribs={"layer": CAPA_COTAS, "oblique_angle": oblicuo})
        d.render()

    # altura total 3.8: de la base de la placa a la cara superior, sobre la pata visible
    iso_dim(P(-1.6, 0, 0), P(-1.6, 0, 3.8), P(-3.4, 0, 1.9), 90, menos_x)
    # largo total 5.45: de la punta de la pata trasera a la boca del socket
    iso_dim(P(0, 2.9, 0), P(0, -2.55, 0), P(-3.6, 0, 0), (eje_y + 180) % 360, menos_x)
    # referencias (diametros vistos como elipses)
    a = math.radians(45)
    p = P(1.6 * math.cos(a), 1.6 * math.sin(a), 3.8)
    referencia(msp, [p, (p[0] - 1.0, p[1] + 0.9), (p[0] - 1.4, p[1] + 0.9)], "%%c3.20", align=MR)
    a = math.radians(-100)
    p = P(0.95 * math.cos(a), 0.95 * math.sin(a), 3.8)
    referencia(msp, [p, (p[0] + 1.6, p[1] + 1.9), (p[0] + 2.0, p[1] + 1.9)], 'ROSCA 1/2" NPT')
    p = P(0.75, 2.9, 1.0 - 0.66)
    referencia(msp, [p, (p[0] - 1.0, p[1] - 0.9), (p[0] - 1.4, p[1] - 0.9)], "%%c2.00", align=MR)


def main():
    doc = ezdxf.readfile(ARCHIVO)
    doc.header["$LUPREC"] = 2      # precision de unidades lineales del dibujo
    doc.header["$AUPREC"] = 2      # precision de unidades angulares del dibujo
    msp = preparar(doc)
    importar_bloques(doc)
    tornillos(msp)
    cotas(msp)
    cotas_iso(msp)
    caja = solapa(msp)
    doc.saveas(ARCHIVO)
    print("Cotas y solapa agregadas ->", ARCHIVO, "| solapa:", tuple(round(v, 2) for v in caja))


if __name__ == "__main__":
    main()
