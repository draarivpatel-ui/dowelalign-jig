#!/usr/bin/env python3
"""Parametric DowelAlign CAD generator using only the Python standard library."""

import json
import math
import os
import struct
import zipfile
from collections import Counter, defaultdict
from xml.sax.saxutils import escape

EPS = 1e-9

BODY_LENGTH_X = 110.0
BODY_WIDTH_Y = 56.0
BODY_BASE_THICKNESS = 10.0
BOARD_MIN_MM = 12.0
BOARD_MAX_MM = 38.0
BOARD_STEP_MM = 1.0
SIDE_FIT_CLEARANCE_MM = 0.15
STEP_VERTICAL_RISE_MM = 0.8
POCKET_FLOOR_Z_MM = 16.4
SOCKET_RADIUS_MM = 8.25
SOCKET_PATCH_HALF_WIDTH_MM = 13.0
SOCKET_SEGMENTS = 64

BUSHING_BARREL_RADIUS_MM = 8.0
BUSHING_FLANGE_RADIUS_MM = 11.0
BUSHING_END_CLEARANCE_MM = 0.4
BUSHING_BARREL_PROJECTION_MM = BODY_BASE_THICKNESS - BUSHING_END_CLEARANCE_MM
BUSHING_FLANGE_HEIGHT_MM = 6.0
BUSHING_TOTAL_HEIGHT_MM = BUSHING_FLANGE_HEIGHT_MM + BUSHING_BARREL_PROJECTION_MM
BUSHING_SEGMENTS = 96
BUSHING_KNURL_TEETH = 24
BUSHING_KNURL_AMPLITUDE_MM = 0.25

NOMINAL_DOWELS_MM = [6.0, 8.0, 10.0]
DRILL_CLEARANCE_MM = 0.20
BORE_DIAMETERS_MM = {
    "6mm": 6.20,
    "8mm": 8.20,
    "10mm": 10.20,
}

FIXED_ZIP_DATE = (2026, 12, 4, 0, 0, 0)


def key3(p):
    return tuple(int(round(c * 100000000.0)) for c in p)


def key2(p):
    return (int(round(p[0] * 100000000.0)), int(round(p[1] * 100000000.0)))


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross3(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm3(a):
    return math.sqrt(dot3(a, a))


def cross2(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def signed_area_2d(poly):
    area = 0.0
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        area += p[0] * q[1] - q[0] * p[1]
    return 0.5 * area


def ensure_ccw(poly):
    out = list(poly)
    if signed_area_2d(out) < 0.0:
        out.reverse()
    return out


def point_in_triangle_2d(p, a, b, c):
    d1 = cross2(a, b, p)
    d2 = cross2(b, c, p)
    d3 = cross2(c, a, p)
    has_neg = d1 < -EPS or d2 < -EPS or d3 < -EPS
    has_pos = d1 > EPS or d2 > EPS or d3 > EPS
    return not (has_neg and has_pos)


def clean_polygon(poly):
    pts = [tuple(map(float, p)) for p in poly]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    changed = True
    while changed and len(pts) > 3:
        changed = False
        out = []
        n = len(pts)
        for i, p in enumerate(pts):
            prev = pts[(i - 1) % n]
            nxt = pts[(i + 1) % n]
            if abs(cross2(prev, p, nxt)) < 1e-10:
                changed = True
                continue
            out.append(p)
        if len(out) >= 3:
            pts = out
        else:
            break
    return pts


class Mesh(object):
    def __init__(self, name):
        self.name = name
        self.vertices = []
        self.vertex_lookup = {}
        self.faces = []

    def vertex(self, p):
        p = tuple(float(c) for c in p)
        k = key3(p)
        idx = self.vertex_lookup.get(k)
        if idx is None:
            idx = len(self.vertices)
            self.vertex_lookup[k] = idx
            self.vertices.append(p)
        return idx

    def add_face(self, a, b, c):
        ia = self.vertex(a)
        ib = self.vertex(b)
        ic = self.vertex(c)
        if len(set((ia, ib, ic))) != 3:
            raise ValueError("degenerate repeated vertex in " + self.name)
        v0 = self.vertices[ia]
        v1 = self.vertices[ib]
        v2 = self.vertices[ic]
        if norm3(cross3(sub(v1, v0), sub(v2, v0))) < 1e-8:
            raise ValueError("degenerate zero-area triangle in " + self.name)
        self.faces.append((ia, ib, ic))

    def signed_volume(self):
        vol = 0.0
        for ia, ib, ic in self.faces:
            a = self.vertices[ia]
            b = self.vertices[ib]
            c = self.vertices[ic]
            vol += dot3(a, cross3(b, c)) / 6.0
        return vol

    def surface_area(self):
        area = 0.0
        for ia, ib, ic in self.faces:
            a = self.vertices[ia]
            b = self.vertices[ib]
            c = self.vertices[ic]
            area += 0.5 * norm3(cross3(sub(b, a), sub(c, a)))
        return area

    def bbox(self):
        mins = [min(v[i] for v in self.vertices) for i in range(3)]
        maxs = [max(v[i] for v in self.vertices) for i in range(3)]
        return mins, maxs

    def finish(self):
        validate_oriented_manifold(self)
        if self.signed_volume() < 0.0:
            self.faces = [(ia, ic, ib) for ia, ib, ic in self.faces]
        validate_oriented_manifold(self)
        if self.signed_volume() <= 0.0:
            raise ValueError(self.name + ": signed volume is not positive")
        return self


def validate_oriented_manifold(mesh):
    edge_count = Counter()
    oriented = Counter()
    for face in mesh.faces:
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            edge_count[tuple(sorted((a, b)))] += 1
            oriented[(a, b)] += 1
    bad_edges = [e for e, n in edge_count.items() if n != 2]
    if bad_edges:
        raise ValueError("%s: %d edges are not shared by exactly 2 triangles" % (mesh.name, len(bad_edges)))
    bad_orientation = []
    for edge, n in edge_count.items():
        if oriented[(edge[0], edge[1])] != 1 or oriented[(edge[1], edge[0])] != 1:
            bad_orientation.append(edge)
    if bad_orientation:
        raise ValueError("%s: %d edges have inconsistent triangle orientation" % (mesh.name, len(bad_orientation)))


def add_planar_cell(mesh, poly, z, flip=False):
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    center = (cx, cy, z)
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        a = (p[0], p[1], z)
        b = (q[0], q[1], z)
        if flip:
            mesh.add_face(center, b, a)
        else:
            mesh.add_face(center, a, b)


def subdivide_planar_cells(cells):
    point_lookup = {}
    for poly, _height in cells:
        for p in poly:
            point_lookup.setdefault(key2(p), (float(p[0]), float(p[1])))
    all_points = list(point_lookup.values())

    def on_segment(r, p, q):
        vx = q[0] - p[0]
        vy = q[1] - p[1]
        wx = r[0] - p[0]
        wy = r[1] - p[1]
        length2 = vx * vx + vy * vy
        if length2 < EPS:
            return None
        cross = vx * wy - vy * wx
        if abs(cross) > 1e-7 * max(1.0, math.sqrt(length2)):
            return None
        along = vx * wx + vy * wy
        if along < -1e-8 or along - length2 > 1e-8:
            return None
        return along / length2

    subdivided = []
    for poly, height in cells:
        new_poly = []
        for i, p in enumerate(poly):
            q = poly[(i + 1) % len(poly)]
            new_poly.append(p)
            hits = []
            for r in all_points:
                if key2(r) == key2(p) or key2(r) == key2(q):
                    continue
                t = on_segment(r, p, q)
                if t is not None and 1e-8 < t < 1.0 - 1e-8:
                    hits.append((t, r))
            hits.sort(key=lambda item: item[0])
            last_key = key2(p)
            for _t, r in hits:
                if key2(r) != last_key and key2(r) != key2(q):
                    new_poly.append(r)
                    last_key = key2(r)
        subdivided.append((new_poly, height))
    return subdivided


def vertical_z_levels():
    count = len(reference_half_gaps())
    levels = [0.0]
    for idx in range(count + 1):
        z = BODY_BASE_THICKNESS + idx * STEP_VERTICAL_RISE_MM
        if z not in levels:
            levels.append(z)
    return levels


def add_vertical_wall(mesh, p0, p1, z0, z1):
    if z1 <= z0:
        raise ValueError("wall heights out of order")
    levels = vertical_z_levels()
    cuts = [z0]
    for z in levels:
        if z0 + 1e-9 < z < z1 - 1e-9:
            cuts.append(z)
    cuts.append(z1)
    for iz in range(len(cuts) - 1):
        za = cuts[iz]
        zb = cuts[iz + 1]
        if zb - za < 1e-9:
            continue
        a = (p0[0], p0[1], za)
        b = (p1[0], p1[1], za)
        c = (p1[0], p1[1], zb)
        d = (p0[0], p0[1], zb)
        mesh.add_face(a, b, c)
        mesh.add_face(a, c, d)


def build_heightfield_mesh(name, cells):
    mesh = Mesh(name)
    cells = subdivide_planar_cells(cells)
    normalized = []
    edge_map = defaultdict(list)
    for poly, height in cells:
        poly = ensure_ccw(poly)
        idx = len(normalized)
        normalized.append((poly, float(height)))
        for i, p in enumerate(poly):
            q = poly[(i + 1) % len(poly)]
            edge_map[tuple(sorted((key2(p), key2(q))))].append((idx, p, q))

    for poly, height in normalized:
        add_planar_cell(mesh, poly, height, flip=False)
        add_planar_cell(mesh, poly, 0.0, flip=True)

    for incidences in edge_map.values():
        if len(incidences) == 1:
            ci, p, q = incidences[0]
            add_vertical_wall(mesh, p, q, 0.0, normalized[ci][1])
        elif len(incidences) == 2:
            c0, p0, q0 = incidences[0]
            c1, p1, q1 = incidences[1]
            h0 = normalized[c0][1]
            h1 = normalized[c1][1]
            if abs(h0 - h1) < EPS:
                continue
            if h0 > h1:
                add_vertical_wall(mesh, p0, q0, h1, h0)
            else:
                add_vertical_wall(mesh, p1, q1, h0, h1)
        else:
            raise ValueError("%s: non-conforming planar cell edge" % name)
    return mesh.finish()


def unique_sorted(values):
    out = sorted(set(round(v, 6) for v in values))
    return [float(v) for v in out]


def nominal_board_thicknesses():
    count = int(round((BOARD_MAX_MM - BOARD_MIN_MM) / BOARD_STEP_MM)) + 1
    return [BOARD_MIN_MM + i * BOARD_STEP_MM for i in range(count)]


def reference_half_gaps():
    return [round(t * 0.5 + SIDE_FIT_CLEARANCE_MM, 6) for t in nominal_board_thicknesses()]


def body_top_height():
    return BODY_BASE_THICKNESS + len(reference_half_gaps()) * STEP_VERTICAL_RISE_MM


def cheek_height_at(x, y):
    gaps = reference_half_gaps()
    ay = abs(y)
    ax = abs(x)
    if ay <= gaps[0]:
        height = BODY_BASE_THICKNESS
    elif ay >= gaps[-1]:
        height = body_top_height()
    else:
        height = body_top_height()
        for idx in range(1, len(gaps)):
            if ay < gaps[idx]:
                height = BODY_BASE_THICKNESS + idx * STEP_VERTICAL_RISE_MM
                break
    in_pocket_x = 18.0 <= ax <= 46.0
    in_pocket_y = 21.2 <= ay <= 26.0
    if in_pocket_x and in_pocket_y and height > POCKET_FLOOR_Z_MM:
        height = POCKET_FLOOR_Z_MM
    return height


def circular_point(cx, cy, radius, angle):
    c = math.cos(angle)
    s = math.sin(angle)
    if abs(c) < 1e-14:
        c = 0.0
    if abs(s) < 1e-14:
        s = 0.0
    return (cx + radius * c, cy + radius * s)


def square_point(cx, cy, half_width, angle):
    c = math.cos(angle)
    s = math.sin(angle)
    if abs(c) < 1e-14:
        c = 0.0
    if abs(s) < 1e-14:
        s = 0.0
    tx = half_width / abs(c) if c != 0.0 else float("inf")
    ty = half_width / abs(s) if s != 0.0 else float("inf")
    if abs(tx - ty) < 1e-9:
        return (
            cx + (half_width if c >= 0.0 else -half_width),
            cy + (half_width if s >= 0.0 else -half_width),
        )
    if tx < ty:
        return (cx + (half_width if c >= 0.0 else -half_width), cy + tx * s)
    return (cx + ty * c, cy + (half_width if s >= 0.0 else -half_width))


def socket_ring_cells(cx, cy, half_width, socket_radius, height, segments):
    if segments % 8 != 0:
        raise ValueError("socket segment count must be a multiple of 8")
    cells = []
    for seg in range(segments):
        a0 = 2.0 * math.pi * seg / segments
        a1 = 2.0 * math.pi * (seg + 1) / segments
        ring = [
            circular_point(cx, cy, socket_radius, a0),
            circular_point(cx, cy, socket_radius, a1),
            square_point(cx, cy, half_width, a1),
            square_point(cx, cy, half_width, a0),
        ]
        cells.append((ring, height))
    return cells


def build_body():
    half_x = BODY_LENGTH_X * 0.5
    half_y = BODY_WIDTH_Y * 0.5
    gaps = reference_half_gaps()
    x_breaks = unique_sorted([
        -half_x, -46.0, -18.0, -SOCKET_PATCH_HALF_WIDTH_MM,
        SOCKET_PATCH_HALF_WIDTH_MM, 18.0, 46.0, half_x,
    ])
    positive_y = [0.0] + gaps + [SOCKET_PATCH_HALF_WIDTH_MM, 21.2, 26.0, half_y]
    y_breaks = unique_sorted([-v for v in positive_y] + positive_y)

    cells = []
    patch = SOCKET_PATCH_HALF_WIDTH_MM
    for ix in range(len(x_breaks) - 1):
        x0, x1 = x_breaks[ix], x_breaks[ix + 1]
        for iy in range(len(y_breaks) - 1):
            y0, y1 = y_breaks[iy], y_breaks[iy + 1]
            inside_patch = x0 >= -patch and x1 <= patch and y0 >= -patch and y1 <= patch
            if inside_patch:
                continue
            cx = 0.5 * (x0 + x1)
            cy = 0.5 * (y0 + y1)
            height = cheek_height_at(cx, cy)
            cells.append(([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], height))

    cells.extend(socket_ring_cells(0.0, 0.0, patch, SOCKET_RADIUS_MM, BODY_BASE_THICKNESS, SOCKET_SEGMENTS))
    return build_heightfield_mesh("dowelalign_body", cells)


def triangular_knurl(theta):
    return math.cos(BUSHING_KNURL_TEETH * theta)


def effective_bushing_radius(radius, z, theta):
    if abs(radius - BUSHING_FLANGE_RADIUS_MM) < 1e-8 and 0.0 <= z <= BUSHING_FLANGE_HEIGHT_MM:
        return radius + BUSHING_KNURL_AMPLITUDE_MM * triangular_knurl(theta)
    return radius


def add_revolved_profile(mesh, profile_rz, center_x, center_y, segments, modulate_radius=False):
    def pt(r, z, theta):
        rr = effective_bushing_radius(r, z, theta) if modulate_radius else r
        return (
            center_x + rr * math.cos(theta),
            center_y + rr * math.sin(theta),
            z,
        )

    for edge_i in range(len(profile_rz)):
        r0, z0 = profile_rz[edge_i]
        r1, z1 = profile_rz[(edge_i + 1) % len(profile_rz)]
        if r0 <= 0.0 or r1 <= 0.0:
            raise ValueError("annular profile radius must remain positive")
        if abs(r0 - r1) < EPS and abs(z0 - z1) < EPS:
            raise ValueError("repeated profile point")
        for seg in range(segments):
            t0 = 2.0 * math.pi * seg / segments
            t1 = 2.0 * math.pi * (seg + 1) / segments
            a = pt(r0, z0, t0)
            b = pt(r0, z0, t1)
            c = pt(r1, z1, t1)
            d = pt(r1, z1, t0)
            mesh.add_face(a, b, c)
            mesh.add_face(a, c, d)


def bushing_profile(inner_radius):
    barrel = BUSHING_BARREL_RADIUS_MM
    flange = BUSHING_FLANGE_RADIUS_MM
    flange_height = BUSHING_FLANGE_HEIGHT_MM
    total_height = BUSHING_TOTAL_HEIGHT_MM
    tip_chamfer = 0.5
    return [
        (inner_radius, 0.0),
        (flange, 0.0),
        (flange, flange_height),
        (barrel, flange_height),
        (barrel, total_height - tip_chamfer),
        (barrel - tip_chamfer, total_height),
        (inner_radius, total_height),
        (inner_radius, flange_height),
    ]


def build_bushing(label):
    bore_diameter = BORE_DIAMETERS_MM[label]
    mesh = Mesh("dowelalign_bushing_" + label)
    profile = bushing_profile(bore_diameter * 0.5)
    if signed_area_2d(profile) < 0.0:
        profile.reverse()
    add_revolved_profile(mesh, profile, 0.0, 0.0, BUSHING_SEGMENTS, modulate_radius=True)
    return mesh.finish()


def write_binary_stl(mesh, path):
    header_text = ("DowelAlign " + mesh.name).encode("ascii")[:80]
    header = header_text.ljust(80, b"\0")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(mesh.faces)))
        for ia, ib, ic in mesh.faces:
            a = mesh.vertices[ia]
            b = mesh.vertices[ib]
            c = mesh.vertices[ic]
            n = cross3(sub(b, a), sub(c, a))
            ln = norm3(n)
            n = (n[0] / ln, n[1] / ln, n[2] / ln)
            f.write(struct.pack("<12fH", n[0], n[1], n[2], a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2], 0))


def mesh_statistics(mesh, path):
    mins, maxs = mesh.bbox()
    return {
        "triangles": len(mesh.faces),
        "vertices": len(mesh.vertices),
        "volume_mm3": round(mesh.signed_volume(), 6),
        "surface_area_mm2": round(mesh.surface_area(), 6),
        "bbox_min_mm": [round(v, 6) for v in mins],
        "bbox_max_mm": [round(v, 6) for v in maxs],
        "overall_dimensions_mm": [round(maxs[i] - mins[i], 6) for i in range(3)],
        "binary_stl_bytes": os.path.getsize(path),
    }


def transformed_copy(mesh, translate):
    out = Mesh(mesh.name)
    out.vertices = [(v[0] + translate[0], v[1] + translate[1], v[2] + translate[2]) for v in mesh.vertices]
    out.vertex_lookup = {key3(v): i for i, v in enumerate(out.vertices)}
    out.faces = list(mesh.faces)
    return out


def xml_number(value):
    text = "%.6f" % value
    text = text.rstrip("0").rstrip(".")
    return text if text else "0"


def object_xml(object_id, mesh):
    lines = []
    lines.append('    <object id="%d" type="model" name="%s">' % (object_id, escape(mesh.name)))
    lines.append('      <mesh>')
    lines.append('        <vertices>')
    for v in mesh.vertices:
        lines.append(
            '          <vertex x="%s" y="%s" z="%s"/>' % (
                xml_number(v[0]), xml_number(v[1]), xml_number(v[2])
            )
        )
    lines.append('        </vertices>')
    lines.append('        <triangles>')
    for face in mesh.faces:
        lines.append('          <triangle v1="%d" v2="%d" v3="%d"/>' % face)
    lines.append('        </triangles>')
    lines.append('      </mesh>')
    lines.append('    </object>')
    return lines


def zip_writestr(zf, name, data):
    info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    zf.writestr(info, data.encode("utf-8"))


def write_3mf(path, placed_meshes):
    model_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        '  <metadata name="Title">DowelAlign 6/8/10 zero-support flat plate</metadata>',
        '  <metadata name="Designer">Parametric Python standard-library generator</metadata>',
        '  <resources>',
    ]
    for object_id, mesh in enumerate(placed_meshes, start=1):
        model_lines.extend(object_xml(object_id, mesh))
    model_lines.append('  </resources>')
    model_lines.append('  <build>')
    for object_id in range(1, len(placed_meshes) + 1):
        model_lines.append('    <item objectid="%d"/>' % object_id)
    model_lines.append('  </build>')
    model_lines.append('</model>')
    model_xml = "\n".join(model_lines) + "\n"

    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>
"""
    relationships = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>
"""
    with zipfile.ZipFile(path, "w") as zf:
        zip_writestr(zf, "[Content_Types].xml", content_types)
        zip_writestr(zf, "_rels/.rels", relationships)
        zip_writestr(zf, "3D/3dmodel.model", model_xml)


def plate_layout(meshes):
    layout = {
        "body_translation_mm": [65.0, 38.0, 0.0],
        "bushing_translations_mm": {
            "dowelalign_bushing_6mm": [30.0, 88.0, 0.0],
            "dowelalign_bushing_8mm": [60.0, 88.0, 0.0],
            "dowelalign_bushing_10mm": [90.0, 88.0, 0.0],
        },
    }
    placed = []
    placements = {}
    for mesh in meshes:
        if mesh.name == "dowelalign_body":
            translate = layout["body_translation_mm"]
        else:
            translate = layout["bushing_translations_mm"][mesh.name]
        placed_mesh = transformed_copy(mesh, translate)
        placed_mesh.name = mesh.name + "_plate"
        placed.append(placed_mesh)
        mins, maxs = placed_mesh.bbox()
        placements[mesh.name] = {
            "translation_mm": translate,
            "bbox_min_mm": [round(v, 6) for v in mins],
            "bbox_max_mm": [round(v, 6) for v in maxs],
        }
    return placed, placements, layout


def write_dimensions(stats, placements, plate_bytes):
    gaps = reference_half_gaps()
    thicknesses = nominal_board_thicknesses()
    step_data = []
    for i, nominal in enumerate(thicknesses):
        z0 = BODY_BASE_THICKNESS + i * STEP_VERTICAL_RISE_MM
        step_data.append({
            "nominal_board_thickness_mm": nominal,
            "reference_half_gap_mm": gaps[i],
            "reference_gap_total_mm": round(2.0 * gaps[i], 6),
            "fit_clearance_per_side_mm": SIDE_FIT_CLEARANCE_MM,
            "vertical_reference_band_mm": [round(z0, 6), round(z0 + STEP_VERTICAL_RISE_MM, 6)],
            "left_reference_y_mm": round(-gaps[i], 6),
            "right_reference_y_mm": round(gaps[i], 6),
        })

    bushing_rows = []
    for label in ("6mm", "8mm", "10mm"):
        nominal = float(label.replace("mm", ""))
        bore = BORE_DIAMETERS_MM[label]
        bushing_rows.append({
            "file": "dowelalign_bushing_" + label + ".stl",
            "nominal_drill_mm": nominal,
            "finished_bore_diameter_mm": bore,
            "finished_bore_radius_mm": bore * 0.5,
            "drill_bit_clearance_on_diameter_mm": round(bore - nominal, 6),
            "barrel_radius_mm": BUSHING_BARREL_RADIUS_MM,
            "flange_nominal_radius_mm": BUSHING_FLANGE_RADIUS_MM,
            "flange_knurl_amplitude_mm": BUSHING_KNURL_AMPLITUDE_MM,
            "flange_height_mm": BUSHING_FLANGE_HEIGHT_MM,
            "total_height_mm": round(BUSHING_TOTAL_HEIGHT_MM, 6),
            "barrel_projection_past_flange_mm": round(BUSHING_BARREL_PROJECTION_MM, 6),
            "socket_end_clearance_mm": round(BUSHING_END_CLEARANCE_MM, 6),
            "continuous_bore_guide_length_mm": round(BUSHING_TOTAL_HEIGHT_MM, 6),
            "retention_type": "flange-seated slip fit with no snap ridge",
            "axis": "+Z in print orientation",
            "flat_flange_on_z0": True,
            "mesh_statistics": stats["dowelalign_bushing_" + label],
        })

    data = {
        "project": "DowelAlign 6/8/10 self-centering dowel-joint drilling jig",
        "units": "mm",
        "ascii_only": True,
        "coordinate_system": "right-handed, Z up in print orientation, dimensions in millimeters",
        "generator": "cad/generate_dowelalign.py (Python standard library only)",
        "generator_version": "1.1.0",
        "boolean_modeling_policy": {
            "boolean_union_overlap_count": 0,
            "construction_method": "conforming heightfield cells and closed revolved annular profiles; no overlapping positive solids are unioned",
            "duplicate_or_intersecting_parts_in_print_plate": 0
        },
        "centering_system": {
            "type": "stepped-shoulder symmetric reference cheeks",
            "board_thickness_range_mm": [BOARD_MIN_MM, BOARD_MAX_MM],
            "nominal_step_increment_mm": BOARD_STEP_MM,
            "fit_clearance_per_side_mm": SIDE_FIT_CLEARANCE_MM,
            "reference_half_gaps_mm": gaps,
            "symmetry_plane": "y = 0",
            "centerline_error_by_construction_mm": 0.0,
            "edge_seating_protrusion_count": 0,
            "edge_seating_note": "The central seating corridor is clear; each installed bushing tip remains recessed inside the socket behind the shallowest board-edge seating floor.",
            "vertical_step_rise_mm": STEP_VERTICAL_RISE_MM,
            "steps": step_data
        },
        "parts": {
            "dowelalign_body": {
                "file": "dowelalign_body.stl",
                "overall_dimensions_mm": [BODY_LENGTH_X, BODY_WIDTH_Y, round(body_top_height(), 6)],
                "base_thickness_mm": BODY_BASE_THICKNESS,
                "footprint_xy_mm": [[-BODY_LENGTH_X * 0.5, BODY_LENGTH_X * 0.5], [-BODY_WIDTH_Y * 0.5, BODY_WIDTH_Y * 0.5]],
                "socket_center_xy_mm": [0.0, 0.0],
                "socket_radius_mm": SOCKET_RADIUS_MM,
                "socket_diameter_mm": 2.0 * SOCKET_RADIUS_MM,
                "socket_segments": SOCKET_SEGMENTS,
                "bushing_barrel_radius_mm": BUSHING_BARREL_RADIUS_MM,
                "bushing_to_body_radial_slip_clearance_mm": round(SOCKET_RADIUS_MM - BUSHING_BARREL_RADIUS_MM, 6),
                "installed_bushing_end_clearance_mm": round(BUSHING_END_CLEARANCE_MM, 6),
                "lightening_pockets": [
                    {"x_range_mm": [-46.0, -18.0], "y_range_mm": [21.2, 26.0], "floor_z_mm": POCKET_FLOOR_Z_MM},
                    {"x_range_mm": [18.0, 46.0], "y_range_mm": [21.2, 26.0], "floor_z_mm": POCKET_FLOOR_Z_MM},
                    {"x_range_mm": [-46.0, -18.0], "y_range_mm": [-26.0, -21.2], "floor_z_mm": POCKET_FLOOR_Z_MM},
                    {"x_range_mm": [18.0, 46.0], "y_range_mm": [-26.0, -21.2], "floor_z_mm": POCKET_FLOOR_Z_MM}
                ],
                "print_orientation": "flat on z = 0 with the stepped throat open upward; flip the body over for use",
                "mesh_statistics": stats["dowelalign_body"]
            },
            "bushings": bushing_rows
        },
        "zero_support_flat_plate": {
            "file": "dowelalign_zero_support_plate.3mf",
            "bytes": plate_bytes,
            "format": "3MF core package with one model object per part",
            "all_parts_z_min_mm": 0.0,
            "support_material_required": False,
            "placements": placements
        },
        "print_settings": {
            "dowelalign_body": {"material": "PETG preferred, PLA+ acceptable", "nozzle_mm": 0.4, "layer_height_mm": 0.2, "perimeters": 4, "top_bottom_layers": 5, "infill_percent": 35, "infill_pattern": "gyroid", "orientation": "flat as modeled, stepped throat upward", "brim_mm": 4},
            "dowelalign_bushings": {"material": "PETG", "nozzle_mm": 0.4, "layer_height_mm": 0.12, "perimeters": 5, "top_bottom_layers": 6, "infill_percent": 50, "infill_pattern": "gyroid", "orientation": "vertical, flat flange on z = 0", "brim_mm": 3}
        },
        "honesty": {
            "physical_print_claimed": False,
            "required_photo_placeholders": [
                "[INSERT REAL PRINTED PHOTO 1]",
                "[INSERT REAL PRINTED PHOTO 2]",
                "[INSERT REAL PRINTED PHOTO 3]"
            ]
        }
    }
    return data


def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    builders = [
        ("dowelalign_body", build_body),
        ("dowelalign_bushing_6mm", lambda: build_bushing("6mm")),
        ("dowelalign_bushing_8mm", lambda: build_bushing("8mm")),
        ("dowelalign_bushing_10mm", lambda: build_bushing("10mm")),
    ]
    meshes = []
    stats = {}
    for name, builder in builders:
        mesh = builder()
        path = os.path.join(out_dir, name + ".stl")
        write_binary_stl(mesh, path)
        stats[name] = mesh_statistics(mesh, path)
        meshes.append(mesh)

    placed, placements, _layout = plate_layout(meshes)
    plate_path = os.path.join(out_dir, "dowelalign_zero_support_plate.3mf")
    write_3mf(plate_path, placed)
    plate_bytes = os.path.getsize(plate_path)

    data = write_dimensions(stats, placements, plate_bytes)
    json_path = os.path.join(out_dir, "dimensions.json")
    with open(json_path, "w", encoding="ascii", newline="\n") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")

    for name in sorted(stats):
        s = stats[name]
        print("%s: %d triangles, %.3f mm3, %d bytes" % (name, s["triangles"], s["volume_mm3"], s["binary_stl_bytes"]))
    print("dowelalign_zero_support_plate.3mf: %d bytes" % plate_bytes)
    print("dimensions.json written")


if __name__ == "__main__":
    main()
