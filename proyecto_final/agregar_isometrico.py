"""
Agrega la vista ISOMETRICA al archivo Proyecto_Final.dxf del usuario (codo pipa CPVC 1/2"
con 3 patas), usando las medidas tomadas de sus propias vistas (unidades: cm).

Orientacion igual a la foto: pieza apoyada sobre la placa, salida roscada hacia arriba,
socket hacia el frente-izquierda y una pata con barreno hacia el frente-derecha.

Uso:
    python3 agregar_isometrico.py  [entrada.dxf]  [salida.dxf]
"""

import math
import os
import sys

import cadquery as cq
import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import ConstructionArc
from OCP.BRepLib import BRepLib
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRADA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "Proyecto_Final_original.dxf")
SALIDA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "Proyecto_Final.dxf")

# ---------------------------------------------------------------------------
# MEDIDAS (cm) tomadas del dibujo del usuario
#   Ejes: X = derecha, Y = hacia el frente (boca del socket), Z = arriba.
#   Origen: eje de la salida roscada, sobre la cara inferior de la placa.
# ---------------------------------------------------------------------------
PLACA_E = 0.5                    # espesor de la placa (29.0 -> 29.5)
PATA_R = 0.5                     # radio de la punta de cada pata
PATAS = [(-2.1, 0.0), (2.1, 0.0), (0.0, -2.05)]          # centros de las puntas
BARRENOS = [(-2.105, 0.0), (2.105, 0.0), (0.0, -2.055)]   # centros de barrenos
BARRENO_D = 0.45
# contorno de la placa (vista inferior), mitad derecha; se refleja en X
P_FRENTE = (0.19, 1.047)         # vertice frontal (bajo el socket)
P_ESQ = (0.844, -0.863)          # esquina entre pata lateral y pata trasera

CUERPO_R = 1.0                   # codo y socket: diametro 2.0
EJE_SOCKET_Z = 1.0               # altura del eje del socket
SOCKET_Y = 2.9                   # boca del socket desde el eje de la salida
SOCKET_BOCA_R = 0.8              # chaflan de entrada (circulo R0.8 de la vista frontal)
PASO_R = 0.65                    # paso de agua (diametro 1.3)

SALIDA_R = 1.6                   # salida roscada: diametro 3.2
SALIDA_Z0, SALIDA_Z1 = 1.8, 3.8  # base y cara superior
CUELLO_Z = 1.6                   # cara inferior redondeada de la salida
INSERTO_R = 1.15                 # inserto de laton: diametro 2.3
ROSCA_R = 0.95                   # rosca: diametro 1.9
ROSCA_Z0 = 1.9                   # fondo de la rosca (profundidad 1.9)
ROSCA_PASO = 0.21                # paso dibujado en el corte C-C
ROSCA_Z_INI = 1.912              # primera linea de rosca del corte C-C (lado -Y de la pared)

# Tornilleria (mismas medidas que los bloques de Autodesk Symbols escalados en las vistas):
#   "0d25 Bolt Hexhead" (pulgadas) con escala 1.1 a lo largo y 1.6 en diametro -> M4 x 1.1 cm
#   "M4 Hex Nut" (pulgadas) con escala 2.54 -> tuerca M4 real
TORN_R = 0.2                     # vastago Ø0.40
TORN_LARGO = 1.1                 # desde el asiento de la cabeza
CABEZA_E = 0.188 * 1.1           # espesor de la cabeza
HEX_ENTRECARAS = 0.70            # cabeza y tuerca M4: 7 mm entre caras
TUERCA_E = 0.126 * 2.54          # espesor de la tuerca M4

ISO_S = math.sqrt(3.0 / 2.0)     # dibujo isometrico: medidas reales sobre los ejes
ISO_CENTRO_X = 55.4              # alineado con la VISTA LATERAL
ISO_BASE_Y = 37.4                # por encima del titulo
TITULO = ("ISOMETRICO", (55.4, 36.8))

V = cq.Vector


def cyl(r, p0, d, h):
    return cq.Solid.makeCylinder(r, h, V(*p0), V(*d))


def modelo():
    # placa con 3 patas
    m = lambda p: (-p[0], p[1])
    (lx, ly), (rx, ry), (bx, by) = PATAS

    def tang(c, ang):
        return (c[0] + PATA_R * math.cos(math.radians(ang)), c[1] + PATA_R * math.sin(math.radians(ang)))

    r_sup, r_inf = tang((rx, ry), 64.158), tang((rx, ry), -64.158)
    b_der, b_izq = tang((bx, by), -25.842), tang((bx, by), 205.842)
    wp = (cq.Workplane("XY").moveTo(*P_FRENTE)
          .lineTo(*m(P_FRENTE)).lineTo(*m(r_sup))
          .threePointArc(m(tang((rx, ry), 0)), m(r_inf))
          .lineTo(*m(P_ESQ)).lineTo(*b_izq)
          .threePointArc(tang((bx, by), -90), b_der)
          .lineTo(*P_ESQ).lineTo(*r_inf)
          .threePointArc(tang((rx, ry), 0), r_sup)
          .close())
    placa = wp.extrude(PLACA_E).val()

    # salida roscada con base redondeada (perfil revolucionado)
    perfil = (cq.Workplane("XZ").moveTo(0, CUELLO_Z).lineTo(1.301, CUELLO_Z)
              .threePointArc((1.474, 1.659), (1.598, 1.795)).lineTo(SALIDA_R, SALIDA_Z0)
              .lineTo(SALIDA_R, SALIDA_Z1).lineTo(0, SALIDA_Z1).close()
              .revolve(360, (0, 0, 0), (0, 1, 0)).val())

    c = (0, 0, EJE_SOCKET_Z)
    cuerpo = (placa
              .fuse(perfil)
              .fuse(cyl(CUERPO_R, c, (0, 0, 1), CUELLO_Z - EJE_SOCKET_Z + 0.05))
              .fuse(cq.Solid.makeSphere(CUERPO_R, V(*c), V(0, 0, 1), -90, 90, 360))
              .fuse(cyl(CUERPO_R, c, (0, 1, 0), SOCKET_Y)))
    cortes = [
        cyl(INSERTO_R, (0, 0, ROSCA_Z0), (0, 0, 1), 3),                 # alojamiento del inserto
        cyl(PASO_R, c, (0, 0, 1), ROSCA_Z0 - EJE_SOCKET_Z + 0.01),       # paso vertical
        cq.Solid.makeSphere(PASO_R, V(*c), V(0, 0, 1), -90, 90, 360),
        cyl(PASO_R, c, (0, 1, 0), SOCKET_Y + 1),                         # paso horizontal
        cq.Solid.makeCone(PASO_R, SOCKET_BOCA_R, 0.15, V(0, SOCKET_Y - 0.15, EJE_SOCKET_Z), V(0, 1, 0)),
    ]
    for (x, y) in BARRENOS:
        cortes.append(cyl(BARRENO_D / 2, (x, y, -1), (0, 0, 1), 3))
    for k in cortes:
        cuerpo = cuerpo.cut(k)
    cuerpo = cuerpo.clean()

    # inserto de laton (anillo Ø2.3 / Ø1.9); la rosca se dibuja aparte como en el corte C-C
    inserto = cyl(INSERTO_R, (0, 0, ROSCA_Z0), (0, 0, 1), SALIDA_Z1 - ROSCA_Z0)
    inserto = inserto.cut(cyl(ROSCA_R, (0, 0, ROSCA_Z0 - 0.1), (0, 0, 1), 3))
    return cuerpo, inserto.clean()


def hexagono(z0, alto, x, y):
    """Prisma hexagonal con esquinas hacia +/-Y (como el bloque en vista de planta)."""
    rc = HEX_ENTRECARAS / math.sqrt(3)            # radio a las esquinas
    pts = [(x + rc * math.cos(math.radians(90 + 60 * k)), y + rc * math.sin(math.radians(90 + 60 * k)))
           for k in range(6)]
    return cq.Workplane("XY", origin=(0, 0, z0)).polyline(pts).close().extrude(alto).val()


def tornilleria():
    """Tornillo (cabeza arriba de la pata) y tuerca (bajo la placa) en cada barreno."""
    piezas = []
    for (x, y) in BARRENOS:
        cabeza = hexagono(PLACA_E, CABEZA_E, x, y)
        vastago = cyl(TORN_R, (x, y, PLACA_E - TORN_LARGO), (0, 0, 1), TORN_LARGO)
        tuerca = hexagono(-TUERCA_E, TUERCA_E, x, y).cut(cyl(TORN_R, (x, y, -1), (0, 0, 1), 2))
        piezas += [cabeza.fuse(vastago).clean(), tuerca]
    return piezas


def lineas_rosca():
    """Rosca como la dibujo el usuario en el corte C-C: helice sobre la pared del barreno
    (Ø1.9) con paso 0.21, que sube hacia el socket (+Y) en la pared vista en el corte.
    Devuelve los tramos 3D visibles desde el punto de vista isometrico (a traves de la boca)."""
    n = V(*N_VISTA).normalized()
    dxy = (n.x / n.z, n.y / n.z)            # desplazamiento horizontal por unidad de altura
    # en la pared X<0 (phi entre 90 y 270 grados) z sube al ir hacia +Y (phi decreciente)
    z_de = lambda phi: ROSCA_Z_INI + (1.5 * math.pi - phi) / (2 * math.pi) * ROSCA_PASO
    phi_fin = 1.5 * math.pi - (SALIDA_Z1 - ROSCA_Z_INI) / ROSCA_PASO * 2 * math.pi
    pasos = int((1.5 * math.pi - phi_fin) / math.radians(3)) + 1
    tramos, actual = [], []
    for i in range(pasos + 1):
        phi = 1.5 * math.pi - (1.5 * math.pi - phi_fin) * i / pasos
        z = z_de(phi)
        x, y = ROSCA_R * math.cos(phi), ROSCA_R * math.sin(phi)
        h = SALIDA_Z1 - z
        visible = h >= 0 and math.hypot(x + h * dxy[0], y + h * dxy[1]) <= ROSCA_R + 1e-9
        if visible:
            actual.append(V(x, y, z))
        elif actual:
            tramos.append(actual)
            actual = []
    if actual:
        tramos.append(actual)
    return [t for t in tramos if len(t) >= 2]


# ---------------------------------------------------------------------------
# PROYECCION ISOMETRICA (eliminacion de lineas ocultas)
#   Observador al frente-izquierda-arriba: el socket apunta abajo-izquierda en el
#   dibujo y la pata lateral visible abajo-derecha, como en la fotografia.
# ---------------------------------------------------------------------------
N_VISTA = (-1, 1, 1)
X_DIBUJO = (-1, -1, 0)


def aristas_visibles(shape):
    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*N_VISTA), gp_Dir(*X_DIBUJO))))
    algo.Update()
    algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    out = []
    for s in (h.VCompound(), h.OutLineVCompound()):
        if s is not None and not s.IsNull():
            BRepLib.BuildCurves3d_s(s)
            out += cq.Shape.cast(s).Edges()
    return out


def recta(pts, tol=2e-4):
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    L = math.hypot(x1 - x0, y1 - y0)
    return L > 1e-9 and all(abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / L < tol for x, y in pts)


def arco_3p(a, b, m):
    cross = (b[0] - a[0]) * (m[1] - a[1]) - (b[1] - a[1]) * (m[0] - a[0])
    return ConstructionArc.from_3p(a, b, m, ccw=cross < 0)


def arco(pts, tol=2e-4):
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6:
        return None
    try:
        a = arco_3p(pts[0], pts[-1], pts[len(pts) // 2])
    except Exception:
        return None
    if a.radius > 100:
        return None
    return a if all(abs(math.hypot(x - a.center.x, y - a.center.y) - a.radius) < tol for x, y in pts) else None


def a_dxf(msp, e, T, s, attr):
    if e.Length() < 1e-5:
        return
    gt = e.geomType()
    a, b = e.startPoint(), e.endPoint()
    if gt == "LINE":
        msp.add_line(T(a), T(b), dxfattribs=attr)
        return
    if gt == "CIRCLE":
        if (a - b).Length < 1e-7:
            msp.add_circle(T(e.arcCenter()), e.radius() * s, dxfattribs=attr)
        else:
            arco_3p(T(a), T(b), T(e.positionAt(0.5))).add_to_layout(msp, dxfattribs=attr)
        return
    if gt == "ELLIPSE":
        ad = e._geomAdaptor()
        el = ad.Ellipse()
        c, xd = el.Location(), el.XAxis().Direction()
        t0, t1 = ad.FirstParameter(), ad.LastParameter()
        if el.Axis().Direction().Z() < 0:
            t0, t1 = -t1, -t0
        mayor = el.MajorRadius() * s
        ent = msp.add_ellipse(T(V(c.X(), c.Y(), 0)), major_axis=(mayor * xd.X(), mayor * xd.Y(), 0),
                              ratio=el.MinorRadius() / el.MajorRadius(),
                              start_param=t0, end_param=t1, dxfattribs=attr)
        sp = ent.construction_tool().start_point
        if min(math.hypot(sp.x - p[0], sp.y - p[1]) for p in (T(a), T(b))) < 1e-4:
            return
        msp.delete_entity(ent)
    k = 32
    pts = [T(e.positionAt(i / k)) for i in range(k + 1)]
    if recta(pts):
        msp.add_line(pts[0], pts[-1], dxfattribs=attr)
        return
    ar = arco(pts)
    if ar is not None:
        ar.add_to_layout(msp, dxfattribs=attr)
        return
    msp.add_spline(fit_points=pts, dxfattribs=attr)


def main():
    doc = ezdxf.readfile(ENTRADA)
    msp = doc.modelspace()
    capa = "M - Vista Isometrica"
    if capa not in doc.layers:
        doc.layers.add(capa, color=7, linetype="Continuous")
    # quitar un isometrico anterior generado por este script (permite volver a ejecutarlo)
    for e in list(msp.query(f'*[layer=="{capa}"]')):
        msp.delete_entity(e)
    for e in list(msp.query('TEXT[layer=="G - Textos"]')):
        if e.dxf.text == TITULO[0]:
            msp.delete_entity(e)

    cuerpo, inserto = modelo()
    aristas = aristas_visibles(cq.Compound.makeCompound([cuerpo, inserto] + tornilleria()))
    bb = cq.Compound.makeCompound(aristas).BoundingBox()
    off = (ISO_CENTRO_X - ISO_S * bb.center.x, ISO_BASE_Y - ISO_S * bb.ymin)
    T = lambda v: (off[0] + ISO_S * v.x, off[1] + ISO_S * v.y)
    attr = {"layer": capa}
    for e in aristas:
        a_dxf(msp, e, T, ISO_S, attr)

    # rosca (helice del corte C-C) proyectada con el mismo sistema de la vista
    n = V(*N_VISTA).normalized()
    xd = V(*X_DIBUJO).normalized()
    yd = n.cross(xd)
    for tramo in lineas_rosca():
        pts = [T(V(p.dot(xd), p.dot(yd), 0)) for p in tramo]
        msp.add_spline(fit_points=pts, dxfattribs=attr)

    t = msp.add_text(TITULO[0], height=0.3603764918340949,
                     dxfattribs={"layer": "G - Textos", "style": "ARIAL"})
    t.set_placement(TITULO[1], align=TextEntityAlignment.MIDDLE_CENTER)

    doc.saveas(SALIDA)
    ancho, alto = ISO_S * (bb.xmax - bb.xmin), ISO_S * (bb.ymax - bb.ymin)
    print(f"Isometrico agregado en capa '{capa}': {len(aristas)} aristas, "
          f"{ancho:.2f} x {alto:.2f} cm -> {SALIDA}")


if __name__ == "__main__":
    main()
