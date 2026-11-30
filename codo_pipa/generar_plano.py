"""
Genera el plano en AutoCAD (DXF) de un codo pipa (codo con orejas / drop-ear elbow)
CPVC 1/2" x 1/2"  -  ASTM D2846, SDR-11, con inserto roscado de laton 1/2" NPT.

Vistas: frontal, lateral derecha, trasera, inferior, corte A-A (a la mitad) e isometrico.

Flujo:
  1. Se modela la pieza en 3D (CadQuery / OpenCascade).
  2. Cada vista se obtiene por proyeccion con eliminacion de lineas ocultas (HLR).
  3. Se escribe un DXF (AutoCAD 2010) con capas, ejes, cotas, achurado y cuadro de datos.

Sistema de ejes del modelo (mm):
  X = derecha, Z = arriba, -Y = hacia el frente (sale de la pared).
  La salida roscada apunta a -Y, el socket (campana) apunta a -Z,
  la placa de orejas queda atras (contra la pared, +Y).

Las cotas son APROXIMADAS (norma + proporciones de fotografias). Para ajustar,
cambie los parametros de la seccion "DIMENSIONES" y vuelva a ejecutar:
    python3 generar_plano.py
"""

import math
import os

import cadquery as cq
import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import ConstructionArc
from OCP.BRepLib import BRepLib
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.TopAbs import TopAbs_REVERSED

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
NOMBRE = "codo_pipa_cpvc_1-2"

# ---------------------------------------------------------------------------
# DIMENSIONES (mm)
# ---------------------------------------------------------------------------
# Salida roscada (eje Y)
HUB_R = 15.0          # radio exterior del cuerpo roscado  (Ø30)
HUB_Y0, HUB_Y1 = -28.0, -8.0   # cara frontal / fin del cuerpo roscado
INS_R = 12.5          # radio exterior del inserto de laton (Ø25)
INS_Y1 = -12.0        # fondo del inserto
THR_MINOR_R = 9.3     # radio menor rosca 1/2" NPT (Ø18.6, cresta interna)
THR_MAJOR_R = 10.65   # radio mayor rosca 1/2" NPT (Ø21.3)
THR_LEN = 14.0        # longitud de rosca util
THR_PITCH = 25.4 / 14 # paso NPT 1/2" = 14 hilos por pulgada (1.814 mm)
THR_ANGLE = 60.0      # angulo del filete

# Cuerpo / codo
BODY_R = 10.5         # radio exterior de codo y socket (Ø21)
WATER_R = 6.0         # radio del paso de agua (Ø12)

# Socket (campana) para tubo CPVC 1/2" CTS (OD 15.9)
SOCK_Z1 = -30.0       # extremo del socket (desde el eje de la salida)
SOCK_R = 8.0          # radio interior del socket (Ø16)
SOCK_DEPTH = 14.0     # profundidad del socket

# Placa de orejas (contra la pared)
PLATE_Y0, PLATE_Y1 = 8.0, 12.0  # cara frontal / cara trasera (espesor 4)
EAR_R = 5.0           # radio de las orejas
HOLE_D = 4.5          # diametro de barrenos
EARS = [(-20.0, 0.0), (20.0, 0.0), (0.0, 20.0)]  # centros (X, Z)
LEG_TAPER = 12.0      # conicidad de cada pata (grados por lado); las 3 patas son iguales
FILLET_R = 3.0        # radio concavo entre la pata superior y las laterales

# ---------------------------------------------------------------------------
# MODELO 3D
# ---------------------------------------------------------------------------
V = cq.Vector


def cyl_y(r, y0, y1):
    return cq.Solid.makeCylinder(r, y1 - y0, V(0, y0, 0), V(0, 1, 0))


def cyl_z(r, z0, z1):
    return cq.Solid.makeCylinder(r, z1 - z0, V(0, 0, z0), V(0, 0, 1))


def sphere(r):
    return cq.Solid.makeSphere(r, V(0, 0, 0), V(0, 0, 1), -90, 90, 360)


def tangent(a, ra, b, rb):
    """Tangente exterior entre circulos A->B con el interior a la izquierda."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    d = (dx / L, dy / L)
    right = (d[1], -d[0])
    al = (ra - rb) / L
    be = math.sqrt(1 - al * al)
    n = (al * d[0] + be * right[0], al * d[1] + be * right[1])
    return (a[0] + ra * n[0], a[1] + ra * n[1]), (b[0] + rb * n[0], b[1] + rb * n[1])


def tangent_from_point(c, o, r, pick):
    """Punto de tangencia desde el punto c al circulo (o, r); pick elige entre los dos."""
    vx, vy = o[0] - c[0], o[1] - c[1]
    L = math.hypot(vx, vy)
    a = math.asin(r / L)
    t = math.sqrt(L * L - r * r)
    base = math.atan2(vy, vx)
    cands = [(c[0] + t * math.cos(base + s), c[1] + t * math.sin(base + s)) for s in (a, -a)]
    return pick(cands)


def concave_fillet(c, u1, u2, r):
    """Empalme concavo en la esquina c entre las semirrectas de direccion u1 y u2.
    Devuelve (tangente sobre u1, punto medio del arco, tangente sobre u2)."""
    th = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1])))
    d = r / math.tan(th / 2)
    bx, by = u1[0] + u2[0], u1[1] + u2[1]
    bl = math.hypot(bx, by)
    bx, by = bx / bl, by / bl
    h = r / math.sin(th / 2)
    ctr = (c[0] + bx * h, c[1] + by * h)
    t1 = (c[0] + u1[0] * d, c[1] + u1[1] * d)
    t2 = (c[0] + u2[0] * d, c[1] + u2[1] * d)
    mid = (ctr[0] - bx * r, ctr[1] - by * r)
    return t1, mid, t2


def _leg_edges(center, axis_deg):
    """Bordes de una pata: rectas tangentes a la punta (R=EAR_R) con conicidad LEG_TAPER.
    Devuelve [(punto tangente, direccion hacia el centro)] para los lados +1 / -1."""
    ax = math.radians(axis_deg)
    out = []
    for side in (1, -1):
        a = ax + math.pi - side * math.radians(LEG_TAPER)        # direccion hacia el centro
        u = (math.cos(a), math.sin(a))
        n = (side * u[1], -side * u[0])                          # normal hacia afuera
        if n[0] * math.cos(ax + side * math.pi / 2) + n[1] * math.sin(ax + side * math.pi / 2) < 0:
            n = (-n[0], -n[1])
        out.append(((center[0] + EAR_R * n[0], center[1] + EAR_R * n[1]), u))
    return out


def _intersect(p, u, q, v):
    det = u[0] * (-v[1]) - u[1] * (-v[0])
    t = ((q[0] - p[0]) * (-v[1]) - (q[1] - p[1]) * (-v[0])) / det
    return (p[0] + u[0] * t, p[1] + u[1] * t)


def plate_outline():
    """Contorno de la placa con tres patas IGUALES (superior, izquierda, derecha), antihorario.
    Se construye la mitad izquierda y se refleja."""
    (lx, lz), _, (tx, tz) = EARS
    r = EAR_R
    # pata superior (eje 90 grados): borde izquierdo;  pata izquierda (eje 180): bordes sup./inf.
    (t_l, t_u), = [e for e in _leg_edges((tx, tz), 90) if e[0][0] < tx]
    edges_l = _leg_edges((lx, lz), 180)
    (a_l, a_u), = [e for e in edges_l if e[0][1] > lz]
    (b_l, b_u), = [e for e in edges_l if e[0][1] < lz]
    corner = _intersect(t_l, t_u, a_l, a_u)
    vpt = _intersect(b_l, b_u, (0.0, 0.0), (0.0, 1.0))           # vertice inferior en V

    def unit(p, q):
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        return ((q[0] - p[0]) / L, (q[1] - p[1]) / L)

    f1, fm, f2 = concave_fillet(corner, unit(corner, t_l), unit(corner, a_l), FILLET_R)

    def ear_arc_mid(center, p0, p1):  # punto medio del arco antihorario p0 -> p1
        a0 = math.atan2(p0[1] - center[1], p0[0] - center[0])
        a1 = math.atan2(p1[1] - center[1], p1[0] - center[0])
        while a1 <= a0:
            a1 += 2 * math.pi
        am = 0.5 * (a0 + a1)
        return (center[0] + r * math.cos(am), center[1] + r * math.sin(am))

    m = lambda p: (-p[0], p[1])
    t_r = m(t_l)
    prims = [
        ("arc", t_r, ear_arc_mid((tx, tz), t_r, t_l), t_l),            # punta pata superior
        ("line", t_l, f1),
        ("arc", f1, fm, f2),                                            # empalme concavo izq.
        ("line", f2, a_l),
        ("arc", a_l, ear_arc_mid((lx, lz), a_l, b_l), b_l),             # punta pata izquierda
        ("line", b_l, vpt),
        ("line", vpt, m(b_l)),
        ("arc", m(b_l), ear_arc_mid((-lx, lz), m(b_l), m(a_l)), m(a_l)),  # punta pata derecha
        ("line", m(a_l), m(f2)),
        ("arc", m(f2), m(fm), m(f1)),                                   # empalme concavo der.
        ("line", m(f1), t_r),
    ]
    return prims


def plate_v_z():
    return [p for p in plate_outline() if p[0] == "line"][2][2][1]


def build_model():
    # placa
    plane = cq.Plane(origin=(0, PLATE_Y1, 0), xDir=(1, 0, 0), normal=(0, -1, 0))
    prims = plate_outline()
    wp = cq.Workplane(plane).moveTo(*prims[0][1])
    for p in prims:
        if p[0] == "arc":
            wp = wp.threePointArc(p[2], p[3])
        else:
            wp = wp.lineTo(*p[2])
    plate = wp.close().extrude(PLATE_Y1 - PLATE_Y0).val()

    body = (
        cyl_y(HUB_R, HUB_Y0, HUB_Y1)
        .fuse(cyl_y(BODY_R, HUB_Y1 - 1, PLATE_Y0 + 1))
        .fuse(sphere(BODY_R))
        .fuse(cyl_z(BODY_R, SOCK_Z1, 0))
        .fuse(plate)
    )
    cuts = [
        cyl_y(INS_R, HUB_Y0 - 1, INS_Y1),                    # alojamiento inserto
        cyl_y(WATER_R, INS_Y1 - 0.5, 0),                      # paso de agua horizontal
        sphere(WATER_R),
        cyl_z(WATER_R, SOCK_Z1 + SOCK_DEPTH - 0.5, 0),        # paso de agua vertical
        cyl_z(SOCK_R, SOCK_Z1 - 1, SOCK_Z1 + SOCK_DEPTH),     # socket
    ]
    for (x, z) in EARS:
        cuts.append(cq.Solid.makeCylinder(HOLE_D / 2, 10, V(x, PLATE_Y0 - 3, z), V(0, 1, 0)))
    for c in cuts:
        body = body.cut(c)
    body = body.clean()

    insert = cyl_y(INS_R, HUB_Y0, INS_Y1).cut(cyl_y(THR_MINOR_R, HUB_Y0 - 1, INS_Y1 + 1)).clean()
    return body, insert


# ---------------------------------------------------------------------------
# PROYECCION (HLR)
# ---------------------------------------------------------------------------
VIEWS = {
    # nombre: (direccion hacia el observador, eje X del dibujo)
    "frontal": ((0, -1, 0), (1, 0, 0)),
    "lateral": ((1, 0, 0), (0, 1, 0)),
    "inferior": ((0, 0, -1), (1, 0, 0)),
    "trasera": ((0, 1, 0), (-1, 0, 0)),
    "iso": ((1, -1, 1), (1, 1, 0)),
}


def hlr(shape, n, xdir):
    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*n), gp_Dir(*xdir))))
    algo.Update()
    algo.Hide()
    h = HLRBRep_HLRToShape(algo)

    def edges(s):
        if s is None or s.IsNull():
            return []
        BRepLib.BuildCurves3d_s(s)
        return cq.Shape.cast(s).Edges()

    vis = edges(h.VCompound()) + edges(h.OutLineVCompound())
    hid = edges(h.HCompound()) + edges(h.OutLineHCompound())
    return vis, hid


def to2d(p, n, xdir):
    n = V(*n).normalized()
    x = V(*xdir).normalized()
    y = n.cross(x)
    p = V(*p) if not isinstance(p, cq.Vector) else p
    return (p.dot(x), p.dot(y))


# ---------------------------------------------------------------------------
# DXF
# ---------------------------------------------------------------------------
DXF_VER = os.environ.get("DXF_VER", "R2010")   # R2010 (AutoCAD 2010+) o R2000 (AutoCAD 2000+)
doc = ezdxf.new(DXF_VER, setup=True, units=ezdxf.units.MM)
doc.header["$MEASUREMENT"] = 1
doc.header["$LTSCALE"] = 0.7 / 3.0  # rayas de ~4 mm impresas a 3:1
doc.header["$PSLTSCALE"] = 0
doc.header["$LWDISPLAY"] = 1
msp = doc.modelspace()
if "HIDDEN" not in doc.linetypes:  # patron de acadiso.lin
    doc.linetypes.add("HIDDEN", pattern=[9.525, 6.35, -3.175], description="Hidden __ __ __ __")

LAYERS = {
    # nombre: (color, tipo de linea, grosor 1/100 mm)
    "VISIBLE": (7, "CONTINUOUS", 50),
    "OCULTAS": (8, "HIDDEN", 25),
    "EJES": (1, "CENTER", 18),
    "ROSCA": (7, "CONTINUOUS", 18),
    "CORTE": (1, "CENTER", 50),
    "ACHURADO": (8, "CONTINUOUS", 18),
    "COTAS": (3, "CONTINUOUS", 18),
    "TEXTO": (7, "CONTINUOUS", 25),
    "MARCO": (7, "CONTINUOUS", 70),
    "MARCO_FINO": (7, "CONTINUOUS", 25),
}
for name, (color, lt, lw) in LAYERS.items():
    doc.layers.add(name, color=color, linetype=lt, lineweight=lw)

doc.styles.add("ARIAL", font="arial.ttf")

ESC = 3.0               # escala de impresion 3:1 (geometria a 1:1 en modelo)
TXT = 5.0 / ESC         # textos de 5 mm impresos
TXT_DIM = 3.5 / ESC     # cotas de 3.5 mm impresas

dim = doc.dimstyles.duplicate_entry("EZDXF", "COTAS") if "EZDXF" in doc.dimstyles else doc.dimstyles.new("COTAS")
dim.dxf.dimtxt = TXT_DIM
dim.dxf.dimasz = 2.5 / ESC
dim.dxf.dimexe = 1.5 / ESC
dim.dxf.dimexo = 1.0 / ESC
dim.dxf.dimgap = 0.8 / ESC
dim.dxf.dimdec = 1
dim.dxf.dimzin = 8
dim.dxf.dimtad = 1
dim.dxf.dimtih = 0
dim.dxf.dimtoh = 0
dim.dxf.dimtxsty = "ARIAL"
dim.dxf.dimlfac = 1.0
dim.dxf.dimdsep = ord(".")
dim.dxf.dimclrd = 3
dim.dxf.dimclre = 3
dim.dxf.dimclrt = 3
dim.dxf.dimtmove = 0
dim.dxf.dimtofl = 1
dim.dxf.dimcen = 0
dim.dxf.dimblk = ""


def P(t, off, s=1.0):
    return (off[0] + s * t[0], off[1] + s * t[1])


def add_edge(e, n, xdir, off, layer, s=1.0):
    """Convierte una arista proyectada (HLR) en entidad DXF."""
    T = lambda v: P((v.x, v.y), off, s)  # HLR entrega coordenadas 2D locales
    gt = e.geomType()
    a, b = e.startPoint(), e.endPoint()
    if e.Length() < 1e-4:
        return
    attr = {"layer": layer}
    if gt == "LINE":
        msp.add_line(T(a), T(b), dxfattribs=attr)
    elif gt == "CIRCLE":
        c = e.arcCenter()
        r = e.radius() * s
        if (a - b).Length < 1e-6:
            msp.add_circle(T(c), r, dxfattribs=attr)
        else:
            arc = arc_3p(T(a), T(b), T(e.positionAt(0.5)))
            arc.add_to_layout(msp, dxfattribs=attr)
    elif gt == "ELLIPSE":
        add_ellipse(e, T, s, attr)
    else:
        # HLR entrega muchas rectas/arcos como B-spline: se reconocen para dejar entidades limpias
        k = 32
        pts = [T(e.positionAt(i / k)) for i in range(k + 1)]
        if fits_line(pts):
            msp.add_line(pts[0], pts[-1], dxfattribs=attr)
            return
        arc = fit_arc(pts)
        if arc is not None:
            arc.add_to_layout(msp, dxfattribs=attr)
            return
        msp.add_spline(fit_points=pts, dxfattribs=attr)


def fits_line(pts, tol=2e-3):
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    L = math.hypot(x1 - x0, y1 - y0)
    if L < 1e-9:
        return False
    return all(abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / L < tol for x, y in pts)


def arc_3p(a, b, m):
    """Arco de a a b pasando por m, con el sentido correcto (DXF dibuja antihorario)."""
    cross = (b[0] - a[0]) * (m[1] - a[1]) - (b[1] - a[1]) * (m[0] - a[0])
    return ConstructionArc.from_3p(a, b, m, ccw=cross < 0)


def fit_arc(pts, tol=2e-3):
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6:
        return None
    try:
        arc = arc_3p(pts[0], pts[-1], pts[len(pts) // 2])
    except Exception:
        return None
    if arc.radius > 1e3:
        return None
    c = arc.center
    if all(abs(math.hypot(x - c.x, y - c.y) - arc.radius) < tol for x, y in pts):
        return arc
    return None


def add_ellipse(e, T, s, attr):
    el = e._geomAdaptor().Ellipse()
    c = el.Location()
    xd = el.XAxis().Direction()
    nz = el.Axis().Direction().Z()
    a = el.MajorRadius() * s
    ratio = el.MinorRadius() / el.MajorRadius()
    t0, t1 = e._geomAdaptor().FirstParameter(), e._geomAdaptor().LastParameter()
    if nz < 0:
        t0, t1 = -t1, -t0
    center = T(cq.Vector(c.X(), c.Y(), 0))
    ent = msp.add_ellipse(center, major_axis=(a * xd.X(), a * xd.Y(), 0), ratio=ratio,
                          start_param=t0, end_param=t1, dxfattribs=attr)
    # comprobacion: el inicio/fin debe coincidir con la arista; si no, se usa spline
    sp = ent.construction_tool().start_point
    ends = [T(e.startPoint()), T(e.endPoint())]
    if min(math.hypot(sp.x - p[0], sp.y - p[1]) for p in ends) > 1e-3:
        msp.delete_entity(ent)
        k = 48
        msp.add_spline(fit_points=[T(e.positionAt(i / k)) for i in range(k + 1)], dxfattribs=attr)


def draw_view(shape, view, off, hidden=True, s=1.0, center=False):
    n, xdir = VIEWS[view]
    vis, hid = hlr(shape, n, xdir)
    if center:  # coloca el centro del contorno en 'off'
        bb = cq.Compound.makeCompound(vis).BoundingBox()
        off = (off[0] - s * bb.center.x, off[1] - s * bb.center.y)
    for e in vis:
        add_edge(e, n, xdir, off, "VISIBLE", s)
    if hidden:
        for e in hid:
            add_edge(e, n, xdir, off, "OCULTAS", s)


def line(p1, p2, layer, off=(0, 0)):
    msp.add_line(P(p1, off), P(p2, off), dxfattribs={"layer": layer})


def text(s, pos, h=TXT, layer="TEXTO", align=TextEntityAlignment.MIDDLE_CENTER, rot=0):
    t = msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer, "style": "ARIAL"})
    t.set_placement(pos, align=align)
    return t


def center_cross(c, r, off):
    e = 1.5
    line((c[0] - r - e, c[1]), (c[0] + r + e, c[1]), "EJES", off)
    line((c[0], c[1] - r - e), (c[0], c[1] + r + e), "EJES", off)


def lin_dim(p1, p2, base, angle, off, txt="<>"):
    d = msp.add_linear_dim(
        base=P(base, off), p1=P(p1, off), p2=P(p2, off), angle=angle,
        dimstyle="COTAS", text=txt, dxfattribs={"layer": "COTAS"},
    )
    d.render()


def leader(pts, label, off, h=TXT_DIM, align=TextEntityAlignment.MIDDLE_LEFT):
    """Linea de referencia con flecha en pts[0] y texto en el ultimo punto."""
    q = [P(p, off) for p in pts]
    for a, b in zip(q, q[1:]):
        msp.add_line(a, b, dxfattribs={"layer": "COTAS"})
    (x0, y0), (x1, y1) = q[0], q[1]
    ang = math.atan2(y1 - y0, x1 - x0)
    L, w = 2.5 / ESC, 0.45 / ESC
    bx, by = x0 + L * math.cos(ang), y0 + L * math.sin(ang)
    nx, ny = -math.sin(ang) * w, math.cos(ang) * w
    msp.add_solid([(x0, y0), (bx + nx, by + ny), (bx - nx, by - ny)], dxfattribs={"layer": "COTAS"})
    end = q[-1]
    dx = 0.8 / ESC if align == TextEntityAlignment.MIDDLE_LEFT else -0.8 / ESC
    t = text(label, (end[0] + dx, end[1]), h=h, layer="COTAS", align=align)
    return t


def arrow(tip, ang_deg, layer="CORTE"):
    a = math.radians(ang_deg)
    L, w = 3.5 / ESC, 1.0 / ESC
    bx, by = tip[0] - L * math.cos(a), tip[1] - L * math.sin(a)
    nx, ny = -math.sin(a) * w, math.cos(a) * w
    msp.add_solid([tip, (bx + nx, by + ny), (bx - nx, by - ny)], dxfattribs={"layer": layer})


def hatch_section(solid, off, pattern, scale, angle, color):
    """Achura las caras del solido cortado que estan en el plano X=0."""
    n, xdir = VIEWS["lateral"]
    for f in solid.Faces():
        if f.geomType() != "PLANE":
            continue
        if abs(f.normalAt().x) < 0.999 or abs(f.Center().x) > 1e-6:
            continue
        h = msp.add_hatch(color=color, dxfattribs={"layer": "ACHURADO"})
        h.set_pattern_fill(pattern, scale=scale, angle=angle)
        wires = [(f.outerWire(), 1)] + [(w, 0) for w in f.innerWires()]
        for w, flag in wires:
            pts = []
            exp = BRepTools_WireExplorer(w.wrapped, f.wrapped)
            while exp.More():
                e = cq.Edge(exp.Current())
                k = 1 if e.geomType() == "LINE" else 24
                ps = [e.positionAt(i / k) for i in range(k + 1)]
                if exp.Current().Orientation() == TopAbs_REVERSED:
                    ps.reverse()
                for p in ps[:-1]:
                    pts.append(P(to2d(p, n, xdir), off))
                exp.Next()
            h.paths.add_polyline_path(pts, is_closed=True, flags=flag)


def thread_profile(y0, y1, phase):
    """Perfil del filete (Y, r) desde y0 hasta y1: crestas en el diametro menor,
    raices en el mayor, flancos a 60 grados. 'phase' desplaza el inicio (helice)."""
    p = THR_PITCH
    d = THR_MAJOR_R - THR_MINOR_R
    w = d * math.tan(math.radians(THR_ANGLE / 2))  # avance de cada flanco
    flat = max((p - 2 * w) / 2, 0.0)                # cresta y raiz truncadas
    pattern = [(0.0, THR_MINOR_R), (flat, THR_MINOR_R), (flat + w, THR_MAJOR_R),
               (2 * flat + w, THR_MAJOR_R), (p, THR_MINOR_R)]

    def r_at(y):
        u = (y - y0 - phase) % p
        for (ua, ra), (ub, rb) in zip(pattern, pattern[1:]):
            if ua <= u <= ub:
                return ra if ub == ua else ra + (rb - ra) * (u - ua) / (ub - ua)
        return THR_MINOR_R

    ys = {y0, y1}
    k = -1
    while True:
        base = y0 + phase + k * p
        if base > y1:
            break
        for u, _ in pattern:
            if y0 < base + u < y1:
                ys.add(base + u)
        k += 1
    pts = [(y, r_at(y)) for y in sorted(ys)]
    if pts[-1][1] > THR_MINOR_R + 1e-9:          # fin de rosca: baja al diametro menor
        pts.append((y1, THR_MINOR_R))
    return pts


def draw_threaded_insert(off):
    """Inserto de laton en el corte A-A con los dientes de la rosca dibujados."""
    y_thr = HUB_Y0 + THR_LEN
    half = THR_PITCH / 2
    for sign, phase in ((1, 0.0), (-1, half)):
        prof = thread_profile(HUB_Y0, y_thr, phase)
        poly = [(HUB_Y0, INS_R), (INS_Y1, INS_R), (INS_Y1, THR_MINOR_R), (y_thr, THR_MINOR_R)]
        poly += list(reversed(prof))
        pts = [P((y, sign * r), off) for (y, r) in poly]
        # quitar puntos repetidos consecutivos
        clean = [pts[0]]
        for q in pts[1:]:
            if math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) > 1e-6:
                clean.append(q)
        msp.add_lwpolyline(clean, close=True, dxfattribs={"layer": "VISIBLE"})
        h = msp.add_hatch(color=2, dxfattribs={"layer": "ACHURADO"})
        h.set_pattern_fill("ANSI31", scale=0.25, angle=90)
        h.paths.add_polyline_path(clean, is_closed=True, flags=1)

    # filetes del lado opuesto (al fondo del barreno): lineas inclinadas de cresta a cresta
    d = THR_MAJOR_R - THR_MINOR_R
    w = d * math.tan(math.radians(THR_ANGLE / 2))
    flat = max((THR_PITCH - 2 * w) / 2, 0.0)
    for prof_phase, layer, r in ((flat / 2, "VISIBLE", THR_MINOR_R), (flat * 1.5 + w, "ROSCA", THR_MINOR_R)):
        k = 0
        while True:
            yt = HUB_Y0 + prof_phase + k * THR_PITCH
            yb = yt + half
            if yb > y_thr - 0.3:
                break
            line((yt, r), (yb, -r), layer, off)
            k += 1
    # borde de la boca de la rosca
    line((HUB_Y0, THR_MINOR_R), (HUB_Y0, -THR_MINOR_R), "VISIBLE", off)


# ---------------------------------------------------------------------------
# HOJA: 90 x 60 cm horizontal (900 x 600 mm) impresa a escala 3:1  ->  300 x 200 en modelo
# ---------------------------------------------------------------------------
SW, SH = 900 / ESC, 600 / ESC
BL, BM = 20 / ESC, 10 / ESC   # margen izquierdo (encuadernado) y demas margenes

O_FRONT = (55.0, 148.0)
O_SIDE = (127.0, 148.0)
O_REAR = (190.0, 148.0)
O_SECT = (258.0, 148.0)
O_BOTTOM = (55.0, 62.0)
O_ISO = (148.0, 66.0)
ISO_S = math.sqrt(3.0 / 2.0)  # dibujo isometrico (misma escala 2:1)


def main():
    body, insert = build_model()
    part = cq.Compound.makeCompound([body, insert])

    # ---------------- VISTA FRONTAL ----------------
    draw_view(part, "frontal", O_FRONT)
    o = O_FRONT
    center_cross((0, 0), HUB_R, o)
    for (x, z) in EARS:
        center_cross((x, z), HOLE_D / 2, o)
    line((0, SOCK_Z1 - 2), (0, -HUB_R), "EJES", o)
    # rosca: diametro mayor a 3/4 de circunferencia (linea fina)
    msp.add_arc(P((0, 0), o), THR_MAJOR_R, 100, 10, dxfattribs={"layer": "ROSCA"})
    # linea de corte A-A
    ytop, ybot = 25 + 4, SOCK_Z1 - 4
    line((0, ytop), (0, ytop - 3), "VISIBLE", o)
    line((0, ybot), (0, ybot + 3), "VISIBLE", o)
    for yy in (ytop, ybot):
        line((0, yy), (-5, yy), "VISIBLE", o)
        arrow(P((-5, yy), o), 180, "VISIBLE")
        text("A", P((-7.2, yy), o), h=TXT)
    # cotas
    lin_dim((-20, 0), (20, 0), (0, 34), 0, o)
    lin_dim((-25, 0), (25, 0), (0, 40), 0, o)
    lin_dim((0, 0), (0, 20), (-29, 0), 90, o)
    lin_dim((0, SOCK_Z1), (0, 25), (-35, 0), 90, o)
    a = math.radians(45)
    leader([(HOLE_D / 2 * math.cos(a), 20 + HOLE_D / 2 * math.sin(a)), (7, 29), (9, 29)],
           "3X %%c4.5 PASANTE", o)
    a = math.radians(225)
    leader([(THR_MAJOR_R * math.cos(a), THR_MAJOR_R * math.sin(a)), (-16, -15), (-18, -15)],
           '1/2"-14 NPT', o, align=TextEntityAlignment.MIDDLE_RIGHT)
    text("VISTA FRONTAL", P((0, SOCK_Z1 - 9), o), h=TXT)

    # ---------------- VISTA LATERAL DERECHA ----------------
    draw_view(part, "lateral", O_SIDE)
    o = O_SIDE
    line((HUB_Y0 - 2, 0), (PLATE_Y1 + 2, 0), "EJES", o)
    line((0, SOCK_Z1 - 2), (0, 0), "EJES", o)
    line((PLATE_Y0 - 2, 20), (PLATE_Y1 + 2, 20), "EJES", o)
    # rosca oculta: diametro mayor
    for zz in (THR_MAJOR_R, -THR_MAJOR_R):
        line((HUB_Y0, zz), (HUB_Y0 + THR_LEN, zz), "OCULTAS", o)
    lin_dim((HUB_Y0, HUB_R), (HUB_Y0, -HUB_R), (HUB_Y0 - 6, 0), 90, o, "%%c<>")
    lin_dim((HUB_Y0, HUB_R), (HUB_Y1, HUB_R), (0, 29), 0, o)
    lin_dim((PLATE_Y0, 25), (PLATE_Y1, 25), (0, 29), 0, o)
    lin_dim((HUB_Y0, HUB_R), (0, 0), (0, 35), 0, o)
    lin_dim((HUB_Y0, 0), (PLATE_Y1, 25), (0, 41), 0, o)
    lin_dim((-BODY_R, SOCK_Z1), (BODY_R, SOCK_Z1), (0, SOCK_Z1 - 5), 0, o, "%%c<>")
    lin_dim((PLATE_Y1, 0), (BODY_R, SOCK_Z1), (PLATE_Y1 + 6, 0), 90, o)
    text("VISTA LATERAL DERECHA", P((-8, SOCK_Z1 - 9), o), h=TXT)

    # ---------------- VISTA TRASERA ----------------
    draw_view(part, "trasera", O_REAR)
    o = O_REAR
    rv = lambda p: (-p[0], p[1])          # (X, Z) del modelo -> coordenadas de la vista trasera
    for (x, z) in EARS:
        center_cross(rv((x, z)), HOLE_D / 2, o)
    line((0, SOCK_Z1 - 2), (0, 2), "EJES", o)
    line((-27, 0), (27, 0), "EJES", o)
    tx_, tz_ = EARS[2]
    lin_dim(rv(EARS[0]), rv((0.0, plate_v_z())), (31, 0), 90, o)
    d = msp.add_radius_dim(center=P(rv(EARS[1]), o), radius=EAR_R, angle=-35, dimstyle="COTAS",
                           text="3X <>", dxfattribs={"layer": "COTAS"})
    d.render()
    fil = [p for p in plate_outline() if p[0] == "arc"][1]      # empalme concavo izquierdo
    fa = ConstructionArc.from_3p(fil[1], fil[3], fil[2])
    d = msp.add_radius_dim(center=P(rv((fa.center.x, fa.center.y)), o), radius=FILLET_R, angle=60,
                           dimstyle="COTAS", text="2X <>", dxfattribs={"layer": "COTAS"})
    d.render()
    text("VISTA TRASERA", P((0, SOCK_Z1 - 9), o), h=TXT)

    # ---------------- CORTE A-A ----------------
    cutbox = cq.Solid.makeBox(100, 100, 100, V(-100, -50, -50))
    body_h = body.intersect(cutbox).clean()
    ins_h = insert.intersect(cutbox).clean()
    draw_view(body_h, "lateral", O_SECT, hidden=False)
    o = O_SECT
    hatch_section(body_h, o, "ANSI31", 0.25, 0, 8)
    draw_threaded_insert(o)
    line((HUB_Y0 - 2, 0), (PLATE_Y1 + 2, 0), "EJES", o)
    line((0, SOCK_Z1 - 2), (0, 2), "EJES", o)
    lin_dim((-SOCK_R, SOCK_Z1), (SOCK_R, SOCK_Z1), (0, SOCK_Z1 - 5), 0, o, "%%c<>")
    lin_dim((SOCK_R, SOCK_Z1), (SOCK_R, SOCK_Z1 + SOCK_DEPTH), (BODY_R + 4, 0), 90, o)
    lin_dim((HUB_Y0, INS_R), (HUB_Y0, -INS_R), (HUB_Y0 - 5, 0), 90, o, "%%c<>")
    lin_dim((HUB_Y0, THR_MINOR_R), (INS_Y1, INS_R), (0, HUB_R + 5), 0, o)
    lin_dim((HUB_Y0, THR_MINOR_R), (HUB_Y0 + THR_LEN, THR_MINOR_R), (0, HUB_R + 10), 0, o)
    lin_dim((-8, WATER_R), (-8, -WATER_R), (-8, 0), 90, o, "%%c<>")
    leader([(-24, -13.5), (-30, -27)], "LATON", o, align=TextEntityAlignment.MIDDLE_RIGHT)
    leader([(5, -24), (14, -36)], "CPVC", o)
    text("CORTE A-A", P((-8, SOCK_Z1 - 9), o), h=TXT)

    # ---------------- VISTA INFERIOR ----------------
    draw_view(part, "inferior", O_BOTTOM)
    o = O_BOTTOM
    center_cross((0, 0), BODY_R, o)
    line((0, -HUB_Y0 + 2), (0, BODY_R + 1.5), "EJES", o)
    for (x, _z) in EARS[:2]:
        line((x, -PLATE_Y1 - 2), (x, -PLATE_Y0 + 2), "EJES", o)
    text("VISTA INFERIOR", P((0, -PLATE_Y1 - 7), o), h=TXT)

    # ---------------- ISOMETRICO ----------------
    draw_view(part, "iso", O_ISO, hidden=False, s=ISO_S, center=True)
    text("ISOMETRICO", (O_ISO[0], 20.0), h=TXT)

    # ---------------- MARCO Y CUADRO DE DATOS ----------------
    msp.add_lwpolyline([(0, 0), (SW, 0), (SW, SH), (0, SH)], close=True, dxfattribs={"layer": "MARCO_FINO"})
    x0, y0, x1, y1 = BL, BM, SW - BM, SH - BM
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "MARCO"})

    tw, th = 72.0, 30.0
    tx0, ty0 = x1 - tw, y0
    msp.add_lwpolyline([(tx0, ty0), (x1, ty0), (x1, ty0 + th), (tx0, ty0 + th)], close=True,
                       dxfattribs={"layer": "MARCO"})
    for r in (6, 12, 18, 24):
        line((tx0, ty0 + r), (x1, ty0 + r), "MARCO_FINO")
    cx = tx0 + 40
    line((cx, ty0), (cx, ty0 + 18), "MARCO_FINO")
    L = TextEntityAlignment.MIDDLE_LEFT
    text('CODO PIPA 1/2" x 1/2" CON OREJAS', (tx0 + 1.5, ty0 + 27), h=TXT, align=L)
    text('CPVC ASTM D2846 SDR-11 / ROSCA HEMBRA 1/2"-14 NPT', (tx0 + 1.5, ty0 + 21), h=TXT_DIM, align=L)
    text("MATERIAL: CPVC + INSERTO LATON", (tx0 + 1.5, ty0 + 15), h=TXT_DIM, align=L)
    text(f"ESCALA: {ESC:g}:1", (cx + 1.5, ty0 + 15), h=TXT_DIM, align=L)
    text("UNIDADES: mm", (tx0 + 1.5, ty0 + 9), h=TXT_DIM, align=L)
    text("HOJA: 90x60 cm  LAM. 1/1", (cx + 1.5, ty0 + 9), h=TXT_DIM, align=L)
    text("DIBUJO: ______________", (tx0 + 1.5, ty0 + 3), h=TXT_DIM, align=L)
    text("FECHA: 30/11/2026", (cx + 1.5, ty0 + 3), h=TXT_DIM, align=L)

    # simbolo de proyeccion (tercer angulo / sistema americano)
    sx, sy = x1 - 16, ty0 + th + 7
    msp.add_lwpolyline([(sx, sy - 1.5), (sx + 4, sy - 2.5), (sx + 4, sy + 2.5), (sx, sy + 1.5)], close=True,
                       dxfattribs={"layer": "VISIBLE"})
    line((sx - 1, sy), (sx + 5, sy), "EJES")
    msp.add_circle((sx + 9.5, sy), 2.5, dxfattribs={"layer": "VISIBLE"})
    msp.add_circle((sx + 9.5, sy), 1.5, dxfattribs={"layer": "VISIBLE"})
    line((sx + 6.2, sy), (sx + 12.8, sy), "EJES")
    line((sx + 9.5, sy - 3.3), (sx + 9.5, sy + 3.3), "EJES")
    text("3er ANGULO", (sx + 6, sy - 4.8), h=TXT_DIM * 0.8)

    notas = [
        "NOTAS:",
        "1. COTAS EN mm.",
        '2. SOCKET PARA TUBO CPVC 1/2" CTS (OD 15.9)',
        '3. INSERTO DE LATON CON ROSCA 1/2"-14 NPT',
        "4. 3 PATAS IGUALES (R5, CONICIDAD 12%%d), BARRENO %%c4.5",
        "5. MEDIDAS APROXIMADAS: VERIFICAR",
        "   CON VERNIER ANTES DE FABRICAR",
    ]
    for i, t in enumerate(notas):
        text(t, (tx0, ty0 + th + 20 - i * 2.7), h=TXT_DIM, align=L)

    suf = "" if DXF_VER == "R2010" else "_" + DXF_VER
    path = os.path.join(OUT_DIR, NOMBRE + suf + ".dxf")
    doc.saveas(path)
    if suf:  # copia de compatibilidad: solo el DXF
        print("DXF:", path)
        return path
    cq.exporters.export(cq.Workplane().add(part), os.path.join(OUT_DIR, NOMBRE + ".step"))
    print("DXF:", path)
    try:
        from ezdxf.addons.drawing import matplotlib as dm
        from ezdxf.addons.drawing.config import Configuration
        dm.qsave(msp, os.path.join(OUT_DIR, NOMBRE + ".pdf"), bg="#FFFFFF", dpi=300,
                 config=Configuration(lineweight_scaling=0.6), size_inches=(900 / 25.4, 600 / 25.4))
        dm.qsave(msp, os.path.join(OUT_DIR, NOMBRE + ".png"), bg="#FFFFFF", dpi=100,
                 config=Configuration(lineweight_scaling=0.6), size_inches=(900 / 25.4, 600 / 25.4))
    except Exception as exc:  # la vista previa es opcional
        print("Sin vista previa:", exc)
    return path


if __name__ == "__main__":
    main()
