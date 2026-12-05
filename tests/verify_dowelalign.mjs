import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const cadDir = path.join(root, 'cad');
const dims = JSON.parse(fs.readFileSync(path.join(cadDir, 'dimensions.json'), 'utf8'));

const stlSpecs = [
  { key: 'dowelalign_body', file: 'dowelalign_body.stl', kind: 'body' },
  { key: 'dowelalign_bushing_6mm', file: 'dowelalign_bushing_6mm.stl', kind: 'bushing', nominal: 6, bore: 6.2 },
  { key: 'dowelalign_bushing_8mm', file: 'dowelalign_bushing_8mm.stl', kind: 'bushing', nominal: 8, bore: 8.2 },
  { key: 'dowelalign_bushing_10mm', file: 'dowelalign_bushing_10mm.stl', kind: 'bushing', nominal: 10, bore: 10.2 }
];
for (const spec of stlSpecs) {
  if (spec.kind === 'bushing') {
    spec.metadata = dims.parts.bushings.find((item) => item.file === spec.file);
    assert.ok(spec.metadata, 'missing bushing metadata for ' + spec.file);
  }
}

const meshCache = new Map();

function keyPoint(point) {
  return point.map((value) => {
    const rounded = Math.round(value * 100000) / 100000;
    return (Object.is(rounded, -0) ? 0 : rounded).toFixed(5);
  }).join(',');
}

function vecSub(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function vecCross(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0]
  ];
}

function vecDot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function vecLen(a) {
  return Math.sqrt(vecDot(a, a));
}

function readBinaryStl(file) {
  if (meshCache.has(file)) return meshCache.get(file);
  const fullPath = path.join(cadDir, file);
  const data = fs.readFileSync(fullPath);
  assert.ok(data.length >= 84, file + ': too short for binary STL');
  const count = data.readUInt32LE(80);
  assert.equal(data.length, 84 + count * 50, file + ': binary STL byte layout mismatch');
  const vertices = [];
  const lookup = new Map();
  const faces = [];
  const normals = [];
  const rawTriangles = [];
  let offset = 84;
  for (let i = 0; i < count; i += 1) {
    const normal = [data.readFloatLE(offset), data.readFloatLE(offset + 4), data.readFloatLE(offset + 8)];
    const raw = [];
    const face = [];
    for (let j = 0; j < 3; j += 1) {
      const base = offset + 12 + j * 12;
      const point = [data.readFloatLE(base), data.readFloatLE(base + 4), data.readFloatLE(base + 8)];
      raw.push(point);
      const key = keyPoint(point);
      if (!lookup.has(key)) {
        lookup.set(key, vertices.length);
        vertices.push(key.split(',').map(Number));
      }
      face.push(lookup.get(key));
    }
    assert.equal(data.readUInt16LE(offset + 48), 0, file + ': nonzero STL attribute byte count');
    normals.push(normal);
    rawTriangles.push(raw);
    faces.push(face);
    offset += 50;
  }
  const mesh = { file, bytes: data.length, declaredTriangles: count, vertices, faces, normals, rawTriangles };
  meshCache.set(file, mesh);
  return mesh;
}

function geometricNormal(mesh, face) {
  const a = mesh.vertices[face[0]];
  const b = mesh.vertices[face[1]];
  const c = mesh.vertices[face[2]];
  return vecCross(vecSub(b, a), vecSub(c, a));
}

function edgeKey(a, b) {
  return a < b ? a + '|' + b : b + '|' + a;
}

function inspectMesh(mesh) {
  const undirected = new Map();
  const directed = new Map();
  const duplicateTriangles = new Map();
  const adjacency = new Map();
  let degenerate = 0;
  let normalMisaligned = 0;
  let volume6 = 0;
  let area2 = 0;

  function bump(map, key, amount) {
    map.set(key, (map.get(key) || 0) + amount);
  }
  function link(a, b) {
    if (!adjacency.has(a)) adjacency.set(a, new Set());
    if (!adjacency.has(b)) adjacency.set(b, new Set());
    adjacency.get(a).add(b);
    adjacency.get(b).add(a);
  }

  for (let faceIndex = 0; faceIndex < mesh.faces.length; faceIndex += 1) {
    const face = mesh.faces[faceIndex];
    bump(duplicateTriangles, face.slice().sort((a, b) => a - b).join('|'), 1);
    if (new Set(face).size !== 3) degenerate += 1;
    const normal = geometricNormal(mesh, face);
    const normalLength = vecLen(normal);
    if (normalLength < 1e-8) degenerate += 1;
    const stored = mesh.normals[faceIndex];
    const storedLength = vecLen(stored);
    if (normalLength > 0 && storedLength > 0 && vecDot(stored, normal) / (storedLength * normalLength) < 0.999) {
      normalMisaligned += 1;
    }
    const a = mesh.vertices[face[0]];
    const b = mesh.vertices[face[1]];
    const c = mesh.vertices[face[2]];
    volume6 += vecDot(a, vecCross(b, c));
    area2 += vecLen(vecCross(vecSub(b, a), vecSub(c, a)));
    for (let edgeIndex = 0; edgeIndex < 3; edgeIndex += 1) {
      const start = face[edgeIndex];
      const end = face[(edgeIndex + 1) % 3];
      bump(undirected, edgeKey(start, end), 1);
      bump(directed, start + '>' + end, 1);
      link(start, end);
    }
  }

  let nonManifoldEdges = 0;
  let windingErrors = 0;
  for (const [edge, count] of undirected) {
    if (count !== 2) nonManifoldEdges += 1;
    const parts = edge.split('|');
    const forward = directed.get(parts[0] + '>' + parts[1]) || 0;
    const reverse = directed.get(parts[1] + '>' + parts[0]) || 0;
    if (forward !== 1 || reverse !== 1) windingErrors += 1;
  }

  const seen = new Set();
  let components = 0;
  for (const start of adjacency.keys()) {
    if (seen.has(start)) continue;
    components += 1;
    const stack = [start];
    seen.add(start);
    while (stack.length > 0) {
      const current = stack.pop();
      for (const next of adjacency.get(current) || []) {
        if (!seen.has(next)) {
          seen.add(next);
          stack.push(next);
        }
      }
    }
  }

  const duplicateCount = [...duplicateTriangles.values()].filter((count) => count !== 1).length;
  const mins = [0, 1, 2].map((axis) => Math.min(...mesh.vertices.map((v) => v[axis])));
  const maxs = [0, 1, 2].map((axis) => Math.max(...mesh.vertices.map((v) => v[axis])));
  return {
    nonManifoldEdges,
    windingErrors,
    degenerate,
    normalMisaligned,
    duplicateCount,
    components,
    volume: volume6 / 6,
    area: area2 / 2,
    mins,
    maxs
  };
}

function statsFor(key) {
  if (key === 'dowelalign_body') return dims.parts.dowelalign_body.mesh_statistics;
  const row = dims.parts.bushings.find((item) => item.file === key + '.stl');
  assert.ok(row, 'missing bushing statistics for ' + key);
  return row.mesh_statistics;
}

function nearly(actual, expected, tolerance, label) {
  assert.ok(Math.abs(actual - expected) <= tolerance, label + ': expected ' + expected + ', got ' + actual);
}

test('required artifacts, dimensions metadata, and honest build policy exist', () => {
  const license = fs.readFileSync(path.join(root, 'LICENSE'), 'utf8');
  assert.match(license, /^MIT License/);
  assert.ok(license.includes('Copyright (c) 2026 Aariv Patel'), 'MIT license copyright missing');
  for (const spec of stlSpecs) assert.ok(fs.existsSync(path.join(cadDir, spec.file)), spec.file + ' missing');
  assert.ok(fs.existsSync(path.join(cadDir, 'dowelalign_zero_support_plate.3mf')), 'flat plate 3MF missing');
  assert.equal(dims.units, 'mm');
  assert.equal(dims.ascii_only, true);
  assert.equal(dims.boolean_modeling_policy.boolean_union_overlap_count, 0);
  assert.equal(dims.boolean_modeling_policy.duplicate_or_intersecting_parts_in_print_plate, 0);
  assert.equal(dims.honesty.physical_print_claimed, false);
  assert.equal(dims.honesty.physical_fit_measured, false);
  assert.equal(dims.centering_system.passive_centering_play_mm, 0);
  assert.equal(dims.centering_system.centering_clearance_per_side_mm, 0);
  assert.equal(dims.guide_system.unguided_gap_at_workpiece_mm, 0);
  assert.deepEqual(dims.centering_system.board_thickness_range_mm, [12, 38]);
});

for (const spec of stlSpecs) {
  test(spec.file + ' is watertight, outward wound, positive volume, and single component', () => {
    const mesh = readBinaryStl(spec.file);
    const report = inspectMesh(mesh);
    const expected = statsFor(spec.key);
    assert.equal(mesh.bytes, expected.binary_stl_bytes, 'byte count differs from dimensions.json');
    assert.equal(mesh.declaredTriangles, mesh.faces.length, 'declared triangle count mismatch');
    assert.equal(mesh.declaredTriangles, expected.triangles, 'triangle count differs from dimensions.json');
    assert.equal(mesh.vertices.length, expected.vertices, 'welded vertex count differs from dimensions.json');
    assert.equal(report.degenerate, 0, 'degenerate triangles found');
    assert.equal(report.nonManifoldEdges, 0, 'non-manifold edge incidences found');
    assert.equal(report.windingErrors, 0, 'inconsistent shared-edge winding found');
    assert.equal(report.normalMisaligned, 0, 'stored normals do not agree with outward winding');
    assert.equal(report.duplicateCount, 0, 'duplicate overlapping triangles found');
    assert.equal(report.components, 1, 'part is not one connected manifold component');
    assert.ok(report.volume > 0, 'signed volume is not positive');
    nearly(report.volume, expected.volume_mm3, Math.max(0.02, expected.volume_mm3 * 0.00002), 'volume');
    nearly(report.area, expected.surface_area_mm2, Math.max(0.02, expected.surface_area_mm2 * 0.00002), 'surface area');
    for (let axis = 0; axis < 3; axis += 1) {
      nearly(report.mins[axis], expected.bbox_min_mm[axis], 0.002, 'bbox minimum axis ' + axis);
      nearly(report.maxs[axis], expected.bbox_max_mm[axis], 0.002, 'bbox maximum axis ' + axis);
    }
  });
}

test('tapered positive-stop body geometry eliminates passive centering clearance', () => {
  const mesh = readBinaryStl('dowelalign_body.stl');
  const body = dims.parts.dowelalign_body;
  const centering = dims.centering_system;
  const guide = dims.guide_system;
  assert.equal(body.socket_radius_mm, 8.12);
  assert.equal(guide.bushing_barrel_radius_mm, 8.0);
  nearly(guide.radial_sliding_clearance_mm, 0.12, 1e-9, 'bushing radial sliding clearance metadata');
  assert.equal(centering.reference_half_gaps_mm, undefined, 'old fixed T-plus-clearance cheek table is still present');
  assert.equal(centering.steps, undefined, 'old stepped passive centering stations are still present');
  assert.equal(centering.continuous_thickness_envelope, true);
  nearly(centering.taper_half_gap_rate_mm_per_mm, 1.0, 1e-9, 'taper half-gap rate');
  nearly(centering.taper_angle_from_vertical_degrees, 45.0, 1e-9, 'taper angle');
  nearly(centering.throat_bottom_z_mm, 12.0, 1e-9, 'throat bottom z');
  nearly(centering.throat_bottom_half_gap_mm, 5.0, 1e-9, 'throat bottom half gap');
  assert.deepEqual(centering.board_edge_plane_range_mm, [13, 26]);
  assert.equal(centering.probe_points.length, 7);
  for (const probe of centering.probe_points) {
    nearly(probe.reference_half_gap_at_contact_mm, probe.nominal_board_thickness_mm / 2, 1e-9, 'contact half gap equals half thickness');
    nearly(probe.board_edge_plane_z_mm, 7 + probe.nominal_board_thickness_mm / 2, 1e-9, 'positive-stop edge plane');
    nearly(probe.centering_clearance_per_side_mm, 0, 1e-9, 'centering clearance');
    assert.ok(probe.idealized_contact_length_per_cheek_mm > 68, 'idealized cheek contact length too small');
  }

  const socketVertices = mesh.vertices.filter((v) => Math.abs(Math.hypot(v[0], v[1]) - 8.12) < 0.0001);
  assert.ok(socketVertices.length >= 180, 'socket relief ring vertices missing');
  assert.ok(socketVertices.filter((v) => Math.abs(v[2]) < 0.001).length >= 90, 'socket opening ring at z = 0 missing');

  let positiveSlopeCount = 0;
  let negativeSlopeCount = 0;
  let positiveSlopeArea = 0;
  let negativeSlopeArea = 0;
  for (const face of mesh.faces) {
    const normal = geometricNormal(mesh, face);
    const length = vecLen(normal);
    const nx = normal[0] / length;
    const ny = normal[1] / length;
    const nz = normal[2] / length;
    if (Math.abs(nx) < 0.001 && Math.abs(Math.abs(ny) - Math.SQRT1_2) < 0.002 && Math.abs(nz - Math.SQRT1_2) < 0.002) {
      if (ny > 0) {
        positiveSlopeCount += 1;
        positiveSlopeArea += length / 2;
      } else {
        negativeSlopeCount += 1;
        negativeSlopeArea += length / 2;
      }
    }
  }
  assert.ok(positiveSlopeCount >= 20, 'positive tapered cheek triangles missing');
  assert.ok(negativeSlopeCount >= 20, 'negative tapered cheek triangles missing');
  assert.ok(positiveSlopeArea > 1500, 'positive tapered cheek area too small');
  assert.ok(negativeSlopeArea > 1500, 'negative tapered cheek area too small');
  nearly(positiveSlopeArea, negativeSlopeArea, positiveSlopeArea * 0.001, 'mirrored tapered cheek areas');

  const taperPlaneVertices = mesh.vertices.filter((v) => Math.abs((Math.abs(v[1]) - v[2]) + 7) < 0.0001 && v[2] >= 11.999 && v[2] <= 30.001);
  assert.ok(taperPlaneVertices.length >= 60, 'exact tapered positive-stop plane vertices missing');
  assert.ok(Math.min(...taperPlaneVertices.map((v) => v[0])) <= -39.999, 'tapered cheeks do not span the negative x end');
  assert.ok(Math.max(...taperPlaneVertices.map((v) => v[0])) >= 39.999, 'tapered cheeks do not span the positive x end');
  assert.ok(taperPlaneVertices.some((v) => Math.abs(v[2] - 12) < 0.001 && Math.abs(Math.abs(v[1]) - 5) < 0.001), 'narrow positive-stop throat bottom missing');
  assert.ok(taperPlaneVertices.some((v) => Math.abs(v[2] - 30) < 0.001 && Math.abs(Math.abs(v[1]) - 23) < 0.001), 'wide positive-stop throat opening missing');
});

for (const spec of stlSpecs.filter((item) => item.kind === 'bushing')) {
  test(spec.file + ' has exact +0.20 mm drill clearance and follower geometry', () => {
    const mesh = readBinaryStl(spec.file);
    const expectedRadius = spec.bore / 2;
    const radii = mesh.vertices.map((v) => Math.hypot(v[0], v[1]));
    const minRadius = Math.min(...radii);
    nearly(minRadius * 2, spec.bore, 0.002, 'measured bore diameter');
    nearly(spec.bore - spec.nominal, 0.2, 1e-9, 'drill-bit clearance on diameter');
    assert.ok(spec.metadata.barrel_wall_at_bore_mm >= 1.5, 'bushing bore wall is below 1.5 mm');
    const boreRingVertices = mesh.vertices.filter((v) => Math.abs(Math.hypot(v[0], v[1]) - expectedRadius) < 0.0001);
    assert.ok(boreRingVertices.length >= 192, 'insufficient exact bore ring vertices');
    const flatFlangeTriangles = mesh.rawTriangles.filter((tri) => tri.every((p) => Math.abs(p[2]) < 0.0001));
    assert.ok(flatFlangeTriangles.length >= 180, 'flat flange triangles at z = 0 missing');
    const flatTipTriangles = mesh.rawTriangles.filter((tri) => tri.every((p) => Math.abs(p[2] - spec.metadata.total_height_mm) < 0.0001));
    assert.ok(flatTipTriangles.length >= 180, 'flat follower tip triangles missing');
    const barrelVertices = mesh.vertices.filter((v) => Math.abs(Math.hypot(v[0], v[1]) - 8.0) < 0.0001);
    assert.ok(barrelVertices.length >= 192, 'exact 8.00 mm barrel radius ring missing');
    const flangeHeight = spec.metadata.flange_height_mm;
    const flangeGripRadii = mesh.vertices
      .filter((v) => v[2] >= -0.0001 && v[2] <= flangeHeight + 0.0001)
      .map((v) => Math.hypot(v[0], v[1]))
      .filter((radius) => radius > 10.5);
    assert.ok(Math.max(...flangeGripRadii) > 11.20, 'knurl crest radius missing');
    assert.ok(Math.min(...flangeGripRadii) < 10.80, 'knurl trough radius missing');
    const aboveFlangeRadii = mesh.vertices
      .filter((v) => v[2] > flangeHeight + 0.0001)
      .map((v) => Math.hypot(v[0], v[1]));
    assert.ok(Math.max(...aboveFlangeRadii) <= 8.0001, 'snap ridge or other oversized barrel feature is present');
    const report = inspectMesh(mesh);
    nearly(report.mins[2], 0, 0.0001, 'minimum z');
    nearly(report.maxs[2], spec.metadata.total_height_mm, 0.0001, 'maximum z');
  });
}

test('sliding follower guide covers every tapered seating depth with zero nominal unguided gap', () => {
  const guide = dims.guide_system;
  assert.equal(guide.unguided_gap_at_workpiece_mm, 0);
  assert.equal(guide.required_tip_travel_mm, 13);
  assert.equal(guide.barrel_projection_past_flange_mm, 29);
  assert.equal(guide.travel_reserve_beyond_deepest_edge_mm, 3);
  assert.equal(guide.socket_guided_length_mm, 12);
  assert.ok(guide.radial_sliding_clearance_mm < 0.15, 'radial bushing play was not reduced below 0.15 mm');
  assert.ok(guide.radial_sliding_clearance_mm >= 0.05, 'sliding clearance is implausibly tight for an unmeasured FDM prototype');
  nearly(guide.residual_bushing_center_shift_allowance_mm, guide.radial_sliding_clearance_mm, 1e-9, 'residual center shift allowance');
  for (const probe of dims.centering_system.probe_points) {
    assert.ok(guide.barrel_projection_past_flange_mm - probe.board_edge_plane_z_mm >= 3, 'follower lacks 3 mm travel reserve for a ' + probe.nominal_board_thickness_mm + ' mm board');
  }
  for (const spec of stlSpecs.filter((item) => item.kind === 'bushing')) {
    const mesh = readBinaryStl(spec.file);
    const flangeHeight = spec.metadata.flange_height_mm;
    const maxInsertionDepth = Math.max(...mesh.vertices.map((v) => v[2] - flangeHeight));
    nearly(maxInsertionDepth, spec.metadata.barrel_projection_past_flange_mm, 0.0001, spec.file + ' barrel projection');
    assert.ok(spec.metadata.continuous_bore_guide_length_mm >= 30.0, spec.file + ' continuous bore guide length is too short');
    const boreRadius = spec.bore / 2;
    for (const z of [0, flangeHeight, spec.metadata.total_height_mm]) {
      const ringCount = mesh.vertices.filter((v) => Math.abs(v[2] - z) < 0.0001 && Math.abs(Math.hypot(v[0], v[1]) - boreRadius) < 0.0001).length;
      assert.ok(ringCount >= 90, spec.file + ' bore is interrupted at z = ' + z);
    }
  }
});

test('all parts preserve support-free flat printing and nominal walls of at least 1.5 mm', () => {
  const body = dims.parts.dowelalign_body;
  assert.ok(body.minimum_nominal_wall_mm >= 1.5, 'body minimum wall below 1.5 mm');
  nearly(body.minimum_outer_side_wall_at_top_mm, 5.0, 1e-9, 'body top side wall');
  for (const spec of stlSpecs) {
    if (spec.kind === 'bushing') assert.ok(spec.metadata.barrel_wall_at_bore_mm >= 1.5, spec.file + ' bore wall below 1.5 mm');
    const mesh = readBinaryStl(spec.file);
    let downFacingCount = 0;
    let downFacingArea = 0;
    for (const face of mesh.faces) {
      const normal = geometricNormal(mesh, face);
      const length = vecLen(normal);
      const points = face.map((index) => mesh.vertices[index]);
      const zAverage = (points[0][2] + points[1][2] + points[2][2]) / 3;
      if (normal[2] / length < -0.999999 && zAverage > 0.01) {
        downFacingCount += 1;
        downFacingArea += length / 2;
      }
    }
    assert.equal(downFacingCount, 0, spec.file + ' has horizontal down-facing triangles above the bed, area ' + downFacingArea);
    const report = inspectMesh(mesh);
    nearly(report.mins[2], 0, 0.0001, spec.file + ' minimum z');
  }
});

function readZipEntries(filePath) {
  const data = fs.readFileSync(filePath);
  let eocd = -1;
  for (let i = data.length - 22; i >= 0; i -= 1) {
    if (data.readUInt32LE(i) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  assert.notEqual(eocd, -1, 'ZIP end of central directory not found');
  const count = data.readUInt16LE(eocd + 10);
  let offset = data.readUInt32LE(eocd + 16);
  const central = new Map();
  for (let i = 0; i < count; i += 1) {
    assert.equal(data.readUInt32LE(offset), 0x02014b50, 'bad central directory signature');
    const method = data.readUInt16LE(offset + 10);
    const compressedSize = data.readUInt32LE(offset + 20);
    const uncompressedSize = data.readUInt32LE(offset + 24);
    const nameLength = data.readUInt16LE(offset + 28);
    const extraLength = data.readUInt16LE(offset + 30);
    const commentLength = data.readUInt16LE(offset + 32);
    const localOffset = data.readUInt32LE(offset + 42);
    const name = data.subarray(offset + 46, offset + 46 + nameLength).toString('utf8');
    central.set(name, { method, compressedSize, uncompressedSize, localOffset });
    offset += 46 + nameLength + extraLength + commentLength;
  }
  const entries = new Map();
  for (const [name, meta] of central) {
    const local = meta.localOffset;
    assert.equal(data.readUInt32LE(local), 0x04034b50, 'bad local file signature for ' + name);
    const localNameLength = data.readUInt16LE(local + 26);
    const localExtraLength = data.readUInt16LE(local + 28);
    const start = local + 30 + localNameLength + localExtraLength;
    const compressed = data.subarray(start, start + meta.compressedSize);
    let payload;
    if (meta.method === 8) payload = zlib.inflateRawSync(compressed);
    else if (meta.method === 0) payload = Buffer.from(compressed);
    else throw new Error('unsupported ZIP compression method ' + meta.method);
    assert.equal(payload.length, meta.uncompressedSize, 'uncompressed length mismatch for ' + name);
    entries.set(name, payload);
  }
  return entries;
}

function assertXmlTagBalance(xml) {
  const stack = [];
  const tagPattern = /<[^!?][^>]*>/g;
  const tags = xml.match(tagPattern) || [];
  for (const tag of tags) {
    if (tag.startsWith('</')) {
      const name = tag.slice(2, tag.indexOf('>')).trim().split(/\s+/)[0];
      assert.equal(stack.pop(), name, 'XML closing tag mismatch for ' + name);
    } else if (!tag.endsWith('/>')) {
      const name = tag.slice(1, tag.indexOf('>')).trim().split(/\s+/)[0];
      stack.push(name);
    }
  }
  assert.deepEqual(stack, [], 'XML has unclosed tags');
}

function parse3mfObjects(xml) {
  const objects = [];
  const objectPattern = /<object\s+([^>]*)>([\s\S]*?)<\/object>/g;
  for (const match of xml.matchAll(objectPattern)) {
    const attrs = match[1];
    const body = match[2];
    const nameMatch = attrs.match(/name="([^"]+)"/);
    const vertices = [];
    const vertexPattern = /<vertex\s+x="([^"]+)"\s+y="([^"]+)"\s+z="([^"]+)"\s*\/>/g;
    for (const vm of body.matchAll(vertexPattern)) vertices.push([Number(vm[1]), Number(vm[2]), Number(vm[3])]);
    const triangleCount = (body.match(/<triangle\s/g) || []).length;
    objects.push({ name: nameMatch ? nameMatch[1] : '', vertices, triangleCount });
  }
  return objects;
}

function bbox2(vertices) {
  return {
    minX: Math.min(...vertices.map((v) => v[0])),
    maxX: Math.max(...vertices.map((v) => v[0])),
    minY: Math.min(...vertices.map((v) => v[1])),
    maxY: Math.max(...vertices.map((v) => v[1])),
    minZ: Math.min(...vertices.map((v) => v[2]))
  };
}

function overlaps2d(a, b) {
  return a.minX < b.maxX && a.maxX > b.minX && a.minY < b.maxY && a.maxY > b.minY;
}

test('zero-support flat plate is a valid non-overlapping 3MF package', () => {
  const platePath = path.join(cadDir, 'dowelalign_zero_support_plate.3mf');
  assert.equal(fs.statSync(platePath).size, dims.zero_support_flat_plate.bytes, '3MF byte count differs from dimensions.json');
  const entries = readZipEntries(platePath);
  assert.ok(entries.has('[Content_Types].xml'), '3MF content types missing');
  assert.ok(entries.has('_rels/.rels'), '3MF relationships missing');
  assert.ok(entries.has('3D/3dmodel.model'), '3MF model payload missing');
  const contentTypes = entries.get('[Content_Types].xml').toString('utf8');
  const rels = entries.get('_rels/.rels').toString('utf8');
  const model = entries.get('3D/3dmodel.model').toString('utf8');
  assert.match(contentTypes, /3dmanufacturing-3dmodel\+xml/);
  assert.match(rels, /\/3D\/3dmodel\.model/);
  assert.match(model, /<model\s+unit="millimeter"/);
  assertXmlTagBalance(model);
  assert.equal((model.match(/<item\s+objectid=/g) || []).length, 4, 'expected four build items');

  const objects = parse3mfObjects(model);
  assert.equal(objects.length, 4, 'expected four model objects');
  const expectedCounts = new Map([
    ['dowelalign_body_plate', dims.parts.dowelalign_body.mesh_statistics.triangles],
    ['dowelalign_bushing_6mm_plate', dims.parts.bushings.find((item) => item.file === 'dowelalign_bushing_6mm.stl').mesh_statistics.triangles],
    ['dowelalign_bushing_8mm_plate', dims.parts.bushings.find((item) => item.file === 'dowelalign_bushing_8mm.stl').mesh_statistics.triangles],
    ['dowelalign_bushing_10mm_plate', dims.parts.bushings.find((item) => item.file === 'dowelalign_bushing_10mm.stl').mesh_statistics.triangles]
  ]);
  const boxes = [];
  for (const object of objects) {
    assert.equal(object.triangleCount, expectedCounts.get(object.name), '3MF triangle count mismatch for ' + object.name);
    assert.ok(object.vertices.length > 0, 'no vertices in ' + object.name);
    const box = bbox2(object.vertices);
    nearly(box.minZ, 0, 1e-9, object.name + ' minimum z');
    boxes.push({ name: object.name, box });
  }
  for (let i = 0; i < boxes.length; i += 1) {
    for (let j = i + 1; j < boxes.length; j += 1) {
      assert.equal(overlaps2d(boxes[i].box, boxes[j].box), false, boxes[i].name + ' overlaps ' + boxes[j].name + ' in the print plate');
    }
  }
});

test('CAD renders and social preview exist with required dimensions and nonzero content', () => {
  function pngSize(file) {
    const data = fs.readFileSync(path.join(root, file));
    assert.ok(data.length > 20000, file + ' is implausibly small');
    assert.equal(data.readUInt32BE(0), 0x89504e47, file + ' is not a PNG');
    return { width: data.readUInt32BE(16), height: data.readUInt32BE(20), bytes: data.length };
  }
  for (const file of ['docs/render_hero_cad.png', 'docs/render_plate_cad.png']) {
    const render = pngSize(file);
    assert.equal(render.width, 1400, file + ' width');
    assert.equal(render.height, 900, file + ' height');
  }
  const social = pngSize('docs/og-preview.png');
  assert.equal(social.width, 1200);
  assert.equal(social.height, 630);
});

test('offline companion has explicit buttons, a 30 second demo, and a polite live proof card', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const js = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  const buttonTags = html.match(/<button\b[^>]*>/g) || [];
  assert.ok(buttonTags.length >= 5, 'expected interactive buttons');
  for (const tag of buttonTags) assert.match(tag, /type="button"/, 'button without explicit type: ' + tag);
  assert.match(html, /id="demoButton"[^>]*data-duration-ms="30000"/);
  assert.match(html, /aria-live="polite"/);
  assert.match(js, /DEMO_MS\s*=\s*30000/);
  const canonical = '<link rel="canonical" href="https://aariv.xyz/dowelalign-jig/" />';
  assert.equal(html.split(canonical).length - 1, 1, 'exact canonical link missing or duplicated');
  const networkHtml = html.replace(canonical, '');
  assert.doesNotMatch(networkHtml, /(?:src|href)="https?:\/\//, 'external network dependency in index.html');
});

test('upload copy keeps exactly three honest real-photo placeholders', () => {
  const upload = fs.readFileSync(path.join(root, 'MAKERWORLD_UPLOAD_PACK.md'), 'utf8');
  for (let i = 1; i <= 3; i += 1) {
    assert.ok(upload.includes('[INSERT REAL PRINTED PHOTO ' + i + ']'), 'missing photo placeholder ' + i);
  }
  const placeholders = upload.match(/\[INSERT REAL PRINTED PHOTO [123]\]/g) || [];
  assert.equal(placeholders.length, 3, 'expected exactly three numbered real-photo placeholders');
  assert.match(upload, /does not claim a completed physical print/i);
  assert.match(upload, /`\$1,990`/);
});

test('text deliverables are ASCII-only and use no em or en dashes', () => {
  const files = [
    'cad/generate_dowelalign.py',
    'cad/render_cad.py',
    'cad/annotate_cad_renders.py',
    'cad/render_social_preview.py',
    'cad/requirements.txt',
    'cad/dimensions.json',
    'LICENSE',
    'index.html',
    'styles.css',
    'app.js',
    'README.md',
    'MAKERWORLD_UPLOAD_PACK.md',
    'package.json',
    'tests/verify_dowelalign.mjs'
  ];
  for (const file of files) {
    const data = fs.readFileSync(path.join(root, file), 'utf8');
    for (let i = 0; i < data.length; i += 1) {
      assert.ok(data.charCodeAt(i) < 128, file + ': non-ASCII character at offset ' + i);
    }
    assert.ok(!data.includes('\u2013') && !data.includes('\u2014'), file + ': contains en or em dash');
  }
});
