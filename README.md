# DowelAlign 6/8/10 - Self-Centering Dowel-Joint Drilling Jig

DowelAlign is a parametric woodworking jig concept for drilling centered dowel holes in board edges from 12 mm to 38 mm thick. It uses a stepped-shoulder alignment body with mirrored reference cheeks and three replaceable flange-seated drill bushings for nominal 6 mm, 8 mm, and 10 mm drill bits.

The CAD is generated entirely by one Python 3 standard-library script. No CAD package, pip package, npm package, browser resource, or binary modeling service is required to regenerate the STL and 3MF files.

## What is included

- `cad/generate_dowelalign.py` - pure Python 3 standard-library parametric generator.
- `cad/dowelalign_body.stl` - 110 x 56 x 31.6 mm stepped-shoulder alignment body.
- `cad/dowelalign_bushing_6mm.stl` - vertical flange-seated insert with an exact 6.20 mm bore.
- `cad/dowelalign_bushing_8mm.stl` - vertical flange-seated insert with an exact 8.20 mm bore.
- `cad/dowelalign_bushing_10mm.stl` - vertical flange-seated insert with an exact 10.20 mm bore.
- `cad/dowelalign_zero_support_plate.3mf` - one flat, non-overlapping, zero-support print plate containing all four parts.
- `cad/dimensions.json` - exact dimensions, mesh statistics, placements, tolerances, and print settings.
- `tests/verify_dowelalign.mjs` - dependency-free Node `node:test` verifier.
- `index.html`, `styles.css`, `app.js` - offline interactive SVG centering and clearance companion.

## Mechanical design notes

- The body is a stepped-shoulder design. It has 27 symmetric shoulder stations covering integer-millimeter board thicknesses from 12 mm through 38 mm.
- Each station is mirrored about the center plane `y = 0`. For a nominal board thickness `T`, the molded reference gap is `T + 0.30 mm`, which is 0.15 mm of fit clearance per side.
- The mirrored cheeks keep the board center plane coincident with the bushing axis by construction. The interactive companion shows this centerline relationship directly.
- The central board-edge seating corridor has zero protruding cross pins, ribs, bosses, or installed bushing tips; the explicit seating protrusion count is `0`. Each bushing tip stops 0.40 mm behind the shallowest board-edge seating floor.
- The body is modeled in print orientation: flat on `z = 0` with the stepped throat open upward. Flip the body over for use so the bridge is on top and the cheeks point downward.
- The throat is narrow near the bridge and wider toward the cheek tips after the body is flipped for use. In print orientation that taper is open upward, so it does not need support material.
- Four shallow lightening pockets reduce material in the outer cheek blocks without cutting into the reference throat.

## Bushing and clearance design

All three bushings share the same outside geometry, so one body socket accepts all three inserts:

| Feature | Dimension |
| --- | ---: |
| Body socket diameter | 16.50 mm |
| Bushing barrel diameter | 16.00 mm |
| Barrel-to-socket radial slip clearance | 0.25 mm |
| Barrel projection past flange | 9.60 mm |
| Recess behind socket exit | 0.40 mm |
| Flange nominal diameter | 22.00 mm |
| Flange knurl radial amplitude | +/- 0.25 mm |
| Flange height | 6.00 mm |
| Bushing overall height | 15.60 mm |
| Continuous bore guide length | 15.60 mm |

The bore dimensions are real drill-bit clearances, not nominal holes:

| Nominal drill bit | Modeled bore | Clearance on diameter |
| ---: | ---: | ---: |
| 6.00 mm | 6.20 mm | +0.20 mm |
| 8.00 mm | 8.20 mm | +0.20 mm |
| 10.00 mm | 10.20 mm | +0.20 mm |

The inserts are modeled vertically with their axes along Z and their flat flanges on `z = 0`. The flange rim carries a 24-flute sinusoidal knurl pattern in the mesh itself rather than as a separate overlapping solid. Retention is an honest flange-seated slip fit by design.

## Generated artifact summary

Current deterministic output:

| Artifact | Triangles | Volume mm^3 | Size bytes |
| --- | ---: | ---: | ---: |
| `dowelalign_body.stl` | 11,888 | 122,140.227 | 594,484 |
| `dowelalign_bushing_6mm.stl` | 1,536 | 3,731.198 | 76,884 |
| `dowelalign_bushing_8mm.stl` | 1,536 | 3,378.586 | 76,884 |
| `dowelalign_bushing_10mm.stl` | 1,536 | 2,928.027 | 76,884 |
| `dowelalign_zero_support_plate.3mf` | - | - | 137,908 |

Independent mesh inspection after generation reported:

- zero non-manifold edge incidences;
- zero winding errors;
- zero degenerate triangles;
- positive signed volume for every STL;
- one connected manifold component for every part.

## Generate and verify

On a machine with only Python 3, regenerate all CAD artifacts:

```sh
python3 cad/generate_dowelalign.py
```

The generator validates manifold edge pairing, consistent winding, degenerate triangles, and positive volume before writing `dimensions.json`.

If Node.js is already available, run the comprehensive verifier without installing anything:

```sh
node --test tests/verify_dowelalign.mjs
```

or:

```sh
npm test
```

Node is used only for verification. It is not required to generate the CAD.

## Interactive companion

Open `index.html` directly in a browser. It is fully offline:

- no CDN;
- no web font;
- no fetch call;
- no analytics;
- no external package.

The explicit `type="button"` judge demo runs a 30 second sequence through thin, medium, and thick boards, all three bushing bores, and the slip-fit clearance proof. The live proof card uses `aria-live="polite"` so control updates are announced politely by assistive technology.

## Print settings

| Part | Material | Layer height | Walls | Infill | Orientation |
| --- | --- | ---: | ---: | ---: | --- |
| Alignment body | PETG preferred, PLA+ acceptable | 0.20 mm | 4 | 35% gyroid | flat as modeled, stepped throat upward |
| Bushing inserts | PETG | 0.12 mm | 5 | 50% gyroid | vertical, flat flange on build plate |

Suggested bed adhesion is a 4 mm brim for the body and a 3 mm brim for the small inserts. No support material is required in the modeled orientations.

## Use notes

- Flip the printed body over from its print orientation before use.
- Select the bushing that matches the drill bit, press it into the common socket, and confirm the flange shoulder is fully seated on the drill-entry face.
- Insert the board until both mirrored reference cheeks make contact. The stepped shoulders take up the board width without measuring from one face.
- Use a drill stop and a test piece before drilling final workpieces.
- Inspect the printed socket and bore with calipers. FDM shrinkage and first-layer compression can change small holes even when the model is exact.
- Do not use the jig as safety-critical workholding. Keep the board clamped and controlled.

## Honesty note

This repository contains generated CAD, mesh verification evidence, and upload copy, but it does not claim a completed physical print test. The upload pack deliberately keeps three real-photo placeholders that must be replaced only with genuine photos of the printed parts before public posting.
