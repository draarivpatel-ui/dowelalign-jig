# MakerWorld upload pack - draft copy

This file is upload preparation copy only. It is not a submission, not a registration, and not proof of a physical print. Edit the first-person bullets so they sound like you before posting.

Contest context. 5th and Final MakerWorld Jigs Contest, prize listed as Bambu Lab H2S + `$1,990`, closes Jan 11, 2027.

## Title

DowelAlign 6/8/10 - Positive-Stop Dowel-Joint Drilling Jig

## Suggested category and tags

- Category. Jigs
- Tags. woodworking, doweling jig, dowel, drilling jig, workshop, cabinetmaking, joinery, positive stop, 3d printing, parametric

## Short description

A zero-support positive-stop dowel-joint drilling jig for 12-38 mm board edges, with symmetric tapered centering cheeks and sliding follower bushings sized 6.20 mm, 8.20 mm, and 10.20 mm for real drill-bit clearance.

## First-person prompt bullets

- I designed this because edge doweling is hard to repeat when the hole is marked from only one face of the board.
- The body uses mirrored 45 degree tapered cheeks rather than fixed-width passive steps.
- When the board is pressed into the taper, both faces wedge about the same center plane. The CAD model has no T-plus-clearance centering gap.
- The throat covers a continuous nominal board-thickness envelope from 12 mm through 38 mm.
- The drill bushings are replaceable because drill bits can eventually scar printed guide bores.
- Each bushing is a long sliding follower. Its flat tip is intended to rest against the board-edge surface so the drill remains guided right up to the workpiece instead of crossing a large air gap.
- The three bushings share one outside diameter, so the same socket accepts the 6 mm, 8 mm, or 10 mm insert.
- The bores are 6.20 mm, 8.20 mm, and 10.20 mm, which is a deliberate +0.20 mm clearance on diameter for the matching drill bits.
- The bushing barrel is 8.00 mm in radius and the socket is 8.12 mm in radius, leaving 0.12 mm radial sliding allowance.
- I oriented the body and all inserts so the complete plate prints without support material.
- The CAD is parametric Python, so the dimensions and tolerances can be inspected and regenerated instead of being hidden in a binary design file.

## Included files to mention in the post

- `dowelalign_body.stl` - 110 x 56 x 30 mm positive-stop alignment body.
- `dowelalign_bushing_6mm.stl` - sliding follower bushing with exact 6.20 mm bore.
- `dowelalign_bushing_8mm.stl` - sliding follower bushing with exact 8.20 mm bore.
- `dowelalign_bushing_10mm.stl` - sliding follower bushing with exact 10.20 mm bore.
- `dowelalign_zero_support_plate.3mf` - flat plate with all four pieces separated and oriented for zero-support printing.
- `dimensions.json` - exact generated dimensions, mesh statistics, tolerances, and print settings.

## Print settings copy

- Material. PETG preferred; PLA+ is acceptable for light shop use.
- Nozzle. 0.4 mm.
- Body. 0.20 mm layer height, 4 walls, 5 top/bottom layers, 35% gyroid infill.
- Bushings. 0.12 mm layer height, 5 walls, 6 top/bottom layers, 50% gyroid infill.
- Orientation. Print the body flat as modeled with the tapered throat upward; print each bushing vertically with the flat flange on the build plate.
- Supports. None.
- Brim. 4 mm for the body and 3 mm for the bushings if bed adhesion needs help.

## Use copy

- Flip the body over from its print orientation before use.
- Slide the selected bushing into the central socket.
- Press the board edge into the tapered throat until both side faces wedge evenly.
- Keep the follower tip seated against the board-edge surface while starting the hole.
- Clamp and control the board independently before drilling.
- Use a drill stop, especially on thin boards.
- Make a test hole in scrap before using the jig on final parts.
- Replace a bushing if the bore becomes worn, chipped, or drilled oversize.

## Required real-photo placeholders

Do not replace these with renders, screenshots, generated images, or borrowed photos.

[INSERT REAL PRINTED PHOTO 1]

Suggested caption. Printed DowelAlign body flipped into use orientation on a scrap board edge, showing both tapered centering cheeks.

[INSERT REAL PRINTED PHOTO 2]

Suggested caption. Close view of one knurled sliding follower bushing beside a matching drill bit, with calipers showing the printed bore measurement.

[INSERT REAL PRINTED PHOTO 3]

Suggested caption. All three printed bushings next to the body and a drilled test piece with the dowel hole centered on the board thickness.

## Verification notes for the description

- Every STL is binary, watertight, outward wound, positive volume, and one connected manifold component.
- The automated verifier checks exact binary STL length, zero degenerate triangles, manifold edge pairing, winding consistency, stored-normal alignment, dimensions, bore diameters, socket clearance, positive-stop taper geometry, follower travel, print orientation, 3MF structure, plate separation, and honest photo placeholders.
- Current generated triangle counts are 424 for the body and 1,344 for each bushing.
- The bushing bores measure 6.20 mm, 8.20 mm, and 10.20 mm in the generated geometry.
- The body socket radius is 8.12 mm and the bushing barrel radius is 8.00 mm, giving exactly 0.12 mm radial sliding allowance.
- The follower barrel projection is 29 mm. Nominal board-edge planes span 13 mm to 26 mm, so the deepest position retains 3 mm of travel reserve.
- The flat 3MF plate keeps all four objects separated with every object touching z = 0.

## Honesty and safety notes

- This project does not claim a completed physical print test yet.
- Do not post it as print-tested until the parts have actually been printed, assembled, measured, and used.
- The sliding insert is not a positive axial lock. Keep it seated while starting the hole.
- Check the printed bore, barrel, and socket with calipers before relying on the fit.
- A printed jig is an alignment aid, not safety-critical machinery or a substitute for secure clamping.
- Keep hands, drill bits, and workpieces under control at all times.

## Suggested license line

Recommended license if you want remixed shop jigs to stay open. Creative Commons Attribution-ShareAlike. Choose the license yourself before posting.
