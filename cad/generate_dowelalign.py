#!/usr/bin/env python3
"""Parametric DowelAlign CAD generator.

The positive-stop tapered body is modeled with manifold3d CSG. The drill
inserts are generated directly as closed revolved annular meshes.
"""

import json
import math
import os
import struct
import zipfile
from collections import Counter

import numpy as np
from manifold3d import Error as ManifoldError
from manifold3d import Manifold, Mesh as ManifoldMesh
from xml.sax.saxutils import escape

EPS = 1e-9

BODY_LENGTH_X_MM = 110.0
BODY_WIDTH_Y_MM = 56.0
BODY_HEIGHT_Z_MM = 30.0
BODY_BASE_THICKNESS_MM = 12.0
THROAT_HALF_LENGTH_X_MM = 40.0
THROAT_BOTTOM_HALF_GAP_MM = 5.0
TAPER_HALF_GAP_RATE_MM_PER_MM = 1.0
BOARD_MIN_MM = 12.0
BOARD_MAX_MM = 38.0

SOCKET_RADIUS_MM = 8.12
SOCKET_SEGMENTS = 96
BUSHING_BARREL_RADIUS_MM = 8.0
BUSHING_FLANGE_RADIUS_MM = 11.0
BUSHING_FLANGE_HEIGHT_MM = 5.0
BUSHING_BARREL_PROJECTION_MM = 29.0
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
    return tuple(int(round(c * 100000.0)) for c in p)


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


def signed_area_2d(poly):
    area = 0.0
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        area += p[0] * q[1] - q[0] * p[1]
    return 0.5 * area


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


def throat_half_gap_at_z(z):
    return THROAT_BOTTOM_HALF_GAP_MM + TAPER_HALF_GAP_RATE_MM_PER_MM * (z - BODY_BASE_THICKNESS_MM)


def board_edge_z(board_thickness):
    return BODY_BASE_THICKNESS_MM + (board_thickness * 0.5 - THROAT_BOTTOM_HALF_GAP_MM) / TAPER_HALF_GAP_RATE_MM_PER_MM


def taper_angle_degrees():
    return math.degrees(math.atan(TAPER_HALF_GAP_RATE_MM_PER_MM))


def convex_polyhedron_manifold(name, vertices, face_quads):
    raw_mesh = Mesh(name)
    centroid = tuple(sum(v[i] for v in vertices) / len(vertices) for i in range(3))
    for quad in face_quads:
        quad = list(quad)
        a = vertices[quad[0]]
        b = vertices[quad[1]]
        c = vertices[quad[2]]
        normal = cross3(sub(b, a), sub(c, a))
        face_center = tuple(sum(vertices[idx][i] for idx in quad) / len(quad) for i in range(3))
        outward = sub(face_center, centroid)
        if dot3(normal, outward) < 0.0:
            quad.reverse()
        for k in range(1, len(quad) - 1):
            raw_mesh.add_face(vertices[quad[0]], vertices[quad[k]], vertices[quad[k + 1]])
    raw_mesh.finish()
    vert_properties = np.array(raw_mesh.vertices, dtype=np.float32)
    tri_verts = np.array(raw_mesh.faces, dtype=np.uint32)
    solid = Manifold(ManifoldMesh(vert_properties=vert_properties, tri_verts=tri_verts))
    require_manifold(solid, name)
    return solid


def require_manifold(solid, name):
    if solid.status() != ManifoldError.NoError:
        raise ValueError(name + ": manifold3d status " + str(solid.status()))
    if solid.is_empty():
        raise ValueError(name + ": boolean result is empty")
    return solid


def manifold_to_mesh(solid, name):
    require_manifold(solid, name)
    source = solid.to_mesh()
    props = np.asarray(source.vert_properties)
    tris = np.asarray(source.tri_verts)
    mesh = Mesh(name)
    for tri in tris:
        a = props[int(tri[0])][:3]
        b = props[int(tri[1])][:3]
        c = props[int(tri[2])][:3]
        mesh.add_face((float(a[0]), float(a[1]), float(a[2])), (float(b[0]), float(b[1]), float(b[2])), (float(c[0]), float(c[1]), float(c[2])))
    return mesh.finish()


def build_throat_cutter():
    z0 = BODY_BASE_THICKNESS_MM
    z1 = BODY_HEIGHT_Z_MM + 0.2
    half_x = THROAT_HALF_LENGTH_X_MM
    gap0 = throat_half_gap_at_z(z0)
    gap1 = throat_half_gap_at_z(z1)
    vertices = []
    for x in (-half_x, half_x):
        vertices.extend([
            (x, -gap0, z0),
            (x, gap0, z0),
            (x, -gap1, z1),
            (x, gap1, z1),
        ])
    faces = [
        [0, 1, 5, 4],
        [2, 6, 7, 3],
        [0, 4, 6, 2],
        [1, 3, 7, 5],
        [0, 2, 3, 1],
        [4, 5, 7, 6],
    ]
    return convex_polyhedron_manifold("tapered throat cutter", vertices, faces)


def build_body():
    outer = Manifold.cube([BODY_LENGTH_X_MM, BODY_WIDTH_Y_MM, BODY_HEIGHT_Z_MM], center=True).translate([
        0.0, 0.0, BODY_HEIGHT_Z_MM * 0.5,
    ])
    throat = build_throat_cutter()
    socket = Manifold.cylinder(
        BODY_HEIGHT_Z_MM + 0.4,
        SOCKET_RADIUS_MM,
        circular_segments=SOCKET_SEGMENTS,
        center=True,
    ).translate([0.0, 0.0, BODY_HEIGHT_Z_MM * 0.5])
    body = outer - throat - socket
    return manifold_to_mesh(body, "dowelalign_body")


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
    return [
        (inner_radius, 0.0),
        (flange, 0.0),
        (flange, flange_height),
        (barrel, flange_height),
        (barrel, total_height),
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
        '  <metadata name="Title">DowelAlign 6/8/10 positive-stop zero-support flat plate</metadata>',
        '  <metadata name="Designer">Parametric Python generator using manifold3d CSG</metadata>',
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


def nominal_contact_length_per_cheek(board_thickness):
    half_thickness = board_thickness * 0.5
    full_length = 2.0 * THROAT_HALF_LENGTH_X_MM
    if half_thickness >= SOCKET_RADIUS_MM:
        return full_length
    blocked_half_length = math.sqrt(SOCKET_RADIUS_MM * SOCKET_RADIUS_MM - half_thickness * half_thickness)
    return full_length - 2.0 * blocked_half_length


def probe_rows():
    rows = []
    thicknesses = [12.0, 15.0, 18.0, 19.0, 25.0, 32.0, 38.0]
    for thickness in thicknesses:
        edge_z = board_edge_z(thickness)
        rows.append({
            "nominal_board_thickness_mm": thickness,
            "reference_half_gap_at_contact_mm": thickness * 0.5,
            "board_edge_plane_z_mm": round(edge_z, 6),
            "taper_half_gap_formula_mm": "half_gap(z) = 5.0 + (z - 12.0)",
            "centering_clearance_per_side_mm": 0.0,
            "idealized_contact_length_per_cheek_mm": round(nominal_contact_length_per_cheek(thickness), 6),
        })
    return rows


def write_dimensions(stats, placements, plate_bytes):
    edge_min = board_edge_z(BOARD_MIN_MM)
    edge_max = board_edge_z(BOARD_MAX_MM)
    travel_required = edge_max - edge_min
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
            "barrel_wall_at_bore_mm": round(BUSHING_BARREL_RADIUS_MM - bore * 0.5, 6),
            "flange_nominal_radius_mm": BUSHING_FLANGE_RADIUS_MM,
            "flange_knurl_amplitude_mm": BUSHING_KNURL_AMPLITUDE_MM,
            "flange_height_mm": BUSHING_FLANGE_HEIGHT_MM,
            "total_height_mm": round(BUSHING_TOTAL_HEIGHT_MM, 6),
            "barrel_projection_past_flange_mm": round(BUSHING_BARREL_PROJECTION_MM, 6),
            "continuous_bore_guide_length_mm": round(BUSHING_TOTAL_HEIGHT_MM, 6),
            "retention_type": "sliding follower insert captured by its flange at maximum extension",
            "axis": "+Z in print orientation",
            "flat_flange_on_z0": True,
            "flat_follower_tip_at_z_max": True,
            "mesh_statistics": stats["dowelalign_bushing_" + label],
        })

    data = {
        "project": "DowelAlign 6/8/10 positive-stop dowel-joint drilling jig",
        "units": "mm",
        "ascii_only": True,
        "coordinate_system": "right-handed, Z up in print orientation, dimensions in millimeters",
        "generator": "cad/generate_dowelalign.py",
        "generator_version": "2.0.0",
        "generator_dependencies": {
            "python": "3.9 or newer",
            "manifold3d": "installed in the local Python environment",
            "numpy": "installed in the local Python environment"
        },
        "boolean_modeling_policy": {
            "boolean_union_overlap_count": 0,
            "construction_method": "single manifold3d subtraction for the body plus closed revolved annular profiles for the inserts",
            "duplicate_or_intersecting_parts_in_print_plate": 0
        },
        "centering_system": {
            "type": "symmetric tapered positive-stop throat",
            "positive_locking_type": "self-centering wedge stop; no passive fixed-width cheek clearance",
            "board_thickness_range_mm": [BOARD_MIN_MM, BOARD_MAX_MM],
            "continuous_thickness_envelope": True,
            "symmetry_plane": "y = 0",
            "centerline_error_by_construction_mm": 0.0,
            "passive_centering_play_mm": 0.0,
            "centering_clearance_per_side_mm": 0.0,
            "taper_half_gap_rate_mm_per_mm": TAPER_HALF_GAP_RATE_MM_PER_MM,
            "taper_angle_from_vertical_degrees": round(taper_angle_degrees(), 6),
            "positive_interference_per_mm_overtravel_per_side_mm": TAPER_HALF_GAP_RATE_MM_PER_MM,
            "throat_bottom_z_mm": BODY_BASE_THICKNESS_MM,
            "throat_bottom_half_gap_mm": THROAT_BOTTOM_HALF_GAP_MM,
            "edge_plane_formula_mm": "z = 7.0 + board_thickness / 2",
            "board_edge_plane_range_mm": [round(edge_min, 6), round(edge_max, 6)],
            "socket_relief_radius_mm": SOCKET_RADIUS_MM,
            "minimum_idealized_contact_length_per_cheek_mm": round(nominal_contact_length_per_cheek(BOARD_MIN_MM), 6),
            "probe_points": probe_rows(),
            "note": "The mirrored 45 degree cheeks close at one millimeter per side for each millimeter of insertion. A board is pressed until both faces wedge at once, so there is no T-plus-clearance passive gap. Printed surface roughness and wood variation remain unmeasured."
        },
        "guide_system": {
            "type": "axially sliding follower bushings",
            "follower_contact": "flat annular bushing tip is intended to bear directly on the board-edge surface in use",
            "unguided_gap_at_workpiece_mm": 0.0,
            "board_edge_plane_range_mm": [round(edge_min, 6), round(edge_max, 6)],
            "required_tip_travel_mm": round(travel_required, 6),
            "barrel_projection_past_flange_mm": BUSHING_BARREL_PROJECTION_MM,
            "travel_reserve_beyond_deepest_edge_mm": round(BUSHING_BARREL_PROJECTION_MM - edge_max, 6),
            "socket_guided_length_mm": BODY_BASE_THICKNESS_MM,
            "socket_radius_mm": SOCKET_RADIUS_MM,
            "bushing_barrel_radius_mm": BUSHING_BARREL_RADIUS_MM,
            "radial_sliding_clearance_mm": round(SOCKET_RADIUS_MM - BUSHING_BARREL_RADIUS_MM, 6),
            "residual_bushing_center_shift_allowance_mm": round(SOCKET_RADIUS_MM - BUSHING_BARREL_RADIUS_MM, 6),
            "capture": "the flange is larger than the socket and captures the insert at maximum extension when the flipped jig is in use",
            "note": "The follower architecture adjusts continuously to the tapered seating depth. The nominal unguided air gap is zero because the follower face is set against the workpiece; this remains CAD intent, not physical print evidence."
        },
        "parts": {
            "dowelalign_body": {
                "file": "dowelalign_body.stl",
                "overall_dimensions_mm": [BODY_LENGTH_X_MM, BODY_WIDTH_Y_MM, BODY_HEIGHT_Z_MM],
                "base_thickness_mm": BODY_BASE_THICKNESS_MM,
                "footprint_xy_mm": [[-BODY_LENGTH_X_MM * 0.5, BODY_LENGTH_X_MM * 0.5], [-BODY_WIDTH_Y_MM * 0.5, BODY_WIDTH_Y_MM * 0.5]],
                "socket_center_xy_mm": [0.0, 0.0],
                "socket_radius_mm": SOCKET_RADIUS_MM,
                "socket_diameter_mm": 2.0 * SOCKET_RADIUS_MM,
                "socket_segments": SOCKET_SEGMENTS,
                "throat_half_length_x_mm": THROAT_HALF_LENGTH_X_MM,
                "top_opening_half_gap_mm": round(throat_half_gap_at_z(BODY_HEIGHT_Z_MM), 6),
                "minimum_outer_side_wall_at_top_mm": round(BODY_WIDTH_Y_MM * 0.5 - throat_half_gap_at_z(BODY_HEIGHT_Z_MM), 6),
                "minimum_nominal_wall_mm": round(BODY_WIDTH_Y_MM * 0.5 - throat_half_gap_at_z(BODY_HEIGHT_Z_MM), 6),
                "print_orientation": "flat on z = 0 with the tapered throat open upward; flip the body over for use",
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
            "dowelalign_body": {"material": "PETG preferred, PLA+ acceptable", "nozzle_mm": 0.4, "layer_height_mm": 0.2, "perimeters": 4, "top_bottom_layers": 5, "infill_percent": 35, "infill_pattern": "gyroid", "orientation": "flat as modeled, tapered throat upward", "brim_mm": 4},
            "dowelalign_bushings": {"material": "PETG", "nozzle_mm": 0.4, "layer_height_mm": 0.12, "perimeters": 5, "top_bottom_layers": 6, "infill_percent": 50, "infill_pattern": "gyroid", "orientation": "vertical, flat flange on z = 0", "brim_mm": 3}
        },
        "honesty": {
            "physical_print_claimed": False,
            "physical_fit_measured": False,
            "required_photo_placeholders": [
                "[INSERT REAL PRINTED PHOTO 1]",
                "[INSERT REAL PRINTED PHOTO 2]",
                "[INSERT REAL PRINTED PHOTO 3]"
            ],
            "note": "No physical print, wedge force, sliding fit, hole-center accuracy, or drilling result has been measured yet."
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
