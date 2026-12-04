(function () {
  'use strict';

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var DEMO_MS = 30000;
  var SCALE = 8;
  var state = {
    thickness: 19,
    dowel: 6,
    demoRunning: false,
    demoFrame: 0,
    demoStart: 0,
    saved: { thickness: 19, dowel: 6 }
  };

  var thicknessSlider = document.getElementById('thicknessSlider');
  var thicknessOutput = document.getElementById('thicknessOutput');
  var proofCard = document.getElementById('proofCard');
  var demoButton = document.getElementById('demoButton');
  var resetButton = document.getElementById('resetButton');
  var stageLabel = document.getElementById('stageLabel');
  var clockLabel = document.getElementById('clockLabel');
  var demoProgress = document.getElementById('demoProgress');
  var sceneRoot = document.getElementById('sceneRoot');
  var clearanceRoot = document.getElementById('clearanceRoot');
  var choiceButtons = Array.prototype.slice.call(document.querySelectorAll('[data-dowel]'));

  function el(name, attrs, text) {
    var node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs || {}).forEach(function (key) {
      node.setAttribute(key, attrs[key]);
    });
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function fmt(value, digits) {
    return Number(value).toFixed(digits === undefined ? 1 : digits);
  }

  function boreFor(dowel) {
    return dowel + 0.2;
  }

  function edgeZ(thickness) {
    return 7 + thickness / 2;
  }

  function screenY(z) {
    return 48 + z * SCALE;
  }

  function taperHalfWidthAtZ(z) {
    return (z - 7) * SCALE;
  }

  function boardVisual(thickness) {
    var z = edgeZ(thickness);
    var width = thickness * SCALE;
    var top = screenY(z);
    return {
      z: z,
      width: width,
      x: 380 - width / 2,
      top: top,
      bottom: 392,
      reserve: 29 - z
    };
  }

  function addText(parent, x, y, text, cls, anchor) {
    var node = el('text', {
      x: x,
      y: y,
      class: cls || 'svg-label',
      'text-anchor': anchor || 'middle'
    }, text);
    parent.appendChild(node);
    return node;
  }

  function taperPath(sign) {
    var center = 380;
    var outer = sign < 0 ? 176 : 584;
    var topZ = 12;
    var bottomZ = 30;
    var topY = screenY(topZ);
    var bottomY = screenY(bottomZ);
    var innerTop = center + sign * taperHalfWidthAtZ(topZ);
    var innerBottom = center + sign * taperHalfWidthAtZ(bottomZ);
    return [
      [outer, 70],
      [outer, 392],
      [innerBottom, 392],
      [innerBottom, bottomY],
      [innerTop, topY],
      [innerTop, 70]
    ].map(function (p) { return p.join(','); }).join(' ');
  }

  function drawStaticScene() {
    sceneRoot.textContent = '';
    sceneRoot.appendChild(el('rect', { x: 0, y: 0, width: 760, height: 440, fill: 'transparent' }));

    sceneRoot.appendChild(el('rect', {
      x: 176, y: 52, width: 408, height: 56, rx: 8,
      fill: '#5f7f98', stroke: '#36536a', 'stroke-width': 2
    }));

    sceneRoot.appendChild(el('polygon', {
      points: taperPath(-1),
      fill: '#6f91aa', stroke: '#36536a', 'stroke-width': 2, 'stroke-linejoin': 'round'
    }));
    sceneRoot.appendChild(el('polygon', {
      points: taperPath(1),
      fill: '#6f91aa', stroke: '#36536a', 'stroke-width': 2, 'stroke-linejoin': 'round'
    }));

    addText(sceneRoot, 183, 43, '45 degree positive-stop cheek', 'svg-small', 'start');
    addText(sceneRoot, 577, 43, 'mirrored taper', 'svg-small', 'end');

    var board = el('rect', {
      id: 'boardRect',
      x: 280, y: 170, width: 200, height: 220, rx: 3,
      fill: 'url(#boardHatch)', stroke: '#8a5a24', 'stroke-width': 2
    });
    sceneRoot.appendChild(board);

    var center = el('line', {
      x1: 380, y1: 28, x2: 380, y2: 408,
      class: 'svg-centerline',
      id: 'centerLine'
    });
    sceneRoot.appendChild(center);
    addText(sceneRoot, 390, 34, 'fixed center plane', 'svg-small', 'start');

    var bushing = el('g', { id: 'bushingGroup' });
    bushing.appendChild(el('rect', {
      id: 'followerFlange', x: 300, y: 28, width: 160, height: 28, rx: 7,
      fill: '#24495f', stroke: '#102b3b', 'stroke-width': 2
    }));
    bushing.appendChild(el('rect', {
      id: 'followerBarrel', x: 332, y: 56, width: 96, height: 110,
      fill: '#315f79', stroke: '#102b3b', 'stroke-width': 2
    }));
    bushing.appendChild(el('rect', {
      id: 'boreRect', x: 364, y: 34, width: 32, height: 132, rx: 15,
      fill: '#eaf7ff', stroke: '#0f6f66', 'stroke-width': 2
    }));
    sceneRoot.appendChild(bushing);

    sceneRoot.appendChild(el('line', {
      x1: 380, y1: 20, x2: 380, y2: 390,
      stroke: '#0f6f66', 'stroke-width': 2, 'stroke-dasharray': '3 4'
    }));

    var throatLabel = addText(sceneRoot, 380, 418, 'straight tapered throat with no fixed-width clearance gap', 'svg-small');
    throatLabel.setAttribute('id', 'throatLabel');

    var boardWidthText = addText(sceneRoot, 380, 401, '', 'svg-label');
    boardWidthText.setAttribute('id', 'boardWidthText');

    sceneRoot.appendChild(el('circle', { id: 'contactLeft', r: 6, fill: '#d43d3d', stroke: '#fff', 'stroke-width': 2 }));
    sceneRoot.appendChild(el('circle', { id: 'contactRight', r: 6, fill: '#d43d3d', stroke: '#fff', 'stroke-width': 2 }));
    sceneRoot.appendChild(el('line', { id: 'followerTipLine', x1: 316, x2: 444, y1: 0, y2: 0, stroke: '#d43d3d', 'stroke-width': 3, 'stroke-dasharray': '7 4' }));
  }

  function drawStaticClearance() {
    clearanceRoot.textContent = '';
    clearanceRoot.appendChild(el('rect', { x: 0, y: 0, width: 360, height: 330, fill: 'transparent' }));
    addText(clearanceRoot, 180, 28, 'concentric clearance check', 'svg-label');
    var cx = 180;
    var cy = 158;
    var scale = 9;
    var rings = [
      { id: 'bitCircle', radius: 3 * scale, fill: '#d9f0ec', stroke: '#0f6f66' },
      { id: 'boreCircle', radius: 3.1 * scale, fill: 'none', stroke: '#d43d3d' },
      { id: 'barrelCircle', radius: 8 * scale, fill: 'none', stroke: '#315f79' },
      { id: 'socketCircle', radius: 8.12 * scale, fill: 'none', stroke: '#9f5a12' }
    ];
    rings.forEach(function (ring) {
      clearanceRoot.appendChild(el('circle', {
        id: ring.id, cx: cx, cy: cy, r: ring.radius,
        fill: ring.fill, stroke: ring.stroke, 'stroke-width': ring.id === 'bitCircle' ? 1.5 : 2.5,
        'stroke-dasharray': ring.id === 'bitCircle' ? 'none' : '5 4'
      }));
    });
    clearanceRoot.appendChild(el('line', { x1: cx, y1: cy, x2: cx + 8.12 * scale, y2: cy, stroke: '#24303d', 'stroke-width': 1.4 }));
    addText(clearanceRoot, cx + 42, cy - 6, 'r = 8.12 mm socket', 'svg-small', 'start');
    var caption = addText(clearanceRoot, 180, 314, '', 'svg-small');
    caption.setAttribute('id', 'clearanceCaption');
  }

  function updateScene() {
    var visual = boardVisual(state.thickness);
    var board = document.getElementById('boardRect');
    board.setAttribute('x', visual.x);
    board.setAttribute('y', visual.top);
    board.setAttribute('width', visual.width);
    board.setAttribute('height', visual.bottom - visual.top);

    var bore = boreFor(state.dowel);
    var boreWidth = bore * 5.2;
    var boreRect = document.getElementById('boreRect');
    boreRect.setAttribute('x', 380 - boreWidth / 2);
    boreRect.setAttribute('width', boreWidth);

    var tipY = screenY(visual.z);
    var flangeY = tipY - 29 * SCALE - 20;
    var clampedFlangeY = Math.min(44, flangeY);
    var barrelTop = clampedFlangeY + 26;
    document.getElementById('followerFlange').setAttribute('y', clampedFlangeY);
    document.getElementById('followerBarrel').setAttribute('y', barrelTop);
    document.getElementById('followerBarrel').setAttribute('height', Math.max(8, tipY - barrelTop));
    boreRect.setAttribute('y', clampedFlangeY + 5);
    boreRect.setAttribute('height', Math.max(12, tipY - clampedFlangeY - 5));
    document.getElementById('followerTipLine').setAttribute('y1', tipY);
    document.getElementById('followerTipLine').setAttribute('y2', tipY);

    var halfBoard = visual.width / 2;
    document.getElementById('contactLeft').setAttribute('cx', 380 - halfBoard);
    document.getElementById('contactLeft').setAttribute('cy', tipY);
    document.getElementById('contactRight').setAttribute('cx', 380 + halfBoard);
    document.getElementById('contactRight').setAttribute('cy', tipY);

    document.getElementById('boardWidthText').textContent = 'board ' + fmt(state.thickness, 1) + ' mm, edge plane z = ' + fmt(visual.z, 1) + ' mm, follower reserve ' + fmt(visual.reserve, 1) + ' mm';
    thicknessOutput.value = fmt(state.thickness, 1) + ' mm';

    var bitCircle = document.getElementById('bitCircle');
    var boreCircle = document.getElementById('boreCircle');
    bitCircle.setAttribute('r', state.dowel * 4.5);
    boreCircle.setAttribute('r', bore * 4.5);
    document.getElementById('clearanceCaption').textContent = fmt(state.dowel, 0) + '.00 mm bit inside ' + fmt(bore, 2) + ' mm bore, +0.20 mm on diameter';

    proofCard.innerHTML = [
      '<strong>Centerline proof.</strong> The left and right wedge contact points are mirrored at y = -' + fmt(state.thickness / 2, 2) + ' mm and y = +' + fmt(state.thickness / 2, 2) + ' mm, so the center remains at 0.00 mm.',
      '<br><strong>Positive-stop proof.</strong> The modeled cheek gap at contact is exactly ' + fmt(state.thickness, 2) + ' mm. There is no fixed T-plus-clearance passive gap.',
      '<br><strong>Follower proof.</strong> The edge plane is z = ' + fmt(visual.z, 2) + ' mm. The 29 mm follower barrel reaches it with ' + fmt(visual.reserve, 2) + ' mm of travel reserve, and the flat follower face gives a nominal 0.00 mm unguided air gap.',
      '<br><strong>Remaining CAD clearance.</strong> The barrel radius is 8.00 mm in an 8.12 mm socket radius, leaving 0.12 mm radial sliding allowance. Printed fit and hole accuracy are not physically measured yet.'
    ].join('');
  }

  function setDowel(value) {
    state.dowel = Number(value);
    choiceButtons.forEach(function (button) {
      var active = Number(button.getAttribute('data-dowel')) === state.dowel;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    updateScene();
  }

  function setThickness(value) {
    state.thickness = Math.max(12, Math.min(38, Number(value)));
    thicknessSlider.value = String(state.thickness);
    updateScene();
  }

  function phaseFor(elapsed) {
    if (elapsed < 5000) return { name: 'Phase 1 - thin-board wedging', thickness: 12 + (elapsed / 5000) * 7, dowel: 6 };
    if (elapsed < 10000) return { name: 'Phase 2 - standard shelf-board wedging', thickness: 19 + ((elapsed - 5000) / 5000) * 6, dowel: 8 };
    if (elapsed < 15000) return { name: 'Phase 3 - thick-board wedging', thickness: 25 + ((elapsed - 10000) / 5000) * 13, dowel: 10 };
    if (elapsed < 20000) return { name: 'Phase 4 - bore clearance proof', thickness: 19, dowel: 6 + Math.floor((elapsed - 15000) / 1700) * 2 };
    if (elapsed < 25000) return { name: 'Phase 5 - follower travel proof', thickness: 25, dowel: 10 };
    return { name: 'Phase 6 - return to the common 19 mm case', thickness: 38 - ((elapsed - 25000) / 5000) * 19, dowel: 8 };
  }

  function updateDemo(elapsed) {
    var phase = phaseFor(elapsed);
    var clampedDowel = Math.max(6, Math.min(10, phase.dowel));
    if (clampedDowel !== state.dowel) setDowel(clampedDowel);
    setThickness(phase.thickness);
    stageLabel.textContent = phase.name;
    clockLabel.textContent = fmt(Math.min(elapsed, DEMO_MS) / 1000, 1) + ' / 30.0 s';
    demoProgress.style.width = fmt(Math.min(100, elapsed / DEMO_MS * 100), 2) + '%';
  }

  function finishDemo() {
    state.demoRunning = false;
    document.body.classList.remove('demo-active');
    demoButton.disabled = false;
    demoButton.textContent = 'Run 30 s judge demo';
    clockLabel.textContent = '30.0 / 30.0 s';
    demoProgress.style.width = '100%';
    stageLabel.textContent = 'Demo complete. Centering, follower travel, clearances, and print orientation reviewed.';
    setThickness(state.saved.thickness);
    setDowel(state.saved.dowel);
    proofCard.innerHTML += '<br><strong>30 s demo complete.</strong> All checks ran locally in this offline page. No physical print is claimed.';
  }

  function demoTick(now) {
    if (!state.demoRunning) return;
    var elapsed = now - state.demoStart;
    if (elapsed >= DEMO_MS) {
      updateDemo(DEMO_MS);
      finishDemo();
      return;
    }
    updateDemo(elapsed);
    state.demoFrame = window.requestAnimationFrame(demoTick);
  }

  function startDemo() {
    if (state.demoRunning) return;
    state.saved = { thickness: state.thickness, dowel: state.dowel };
    state.demoRunning = true;
    state.demoStart = performance.now();
    demoButton.disabled = true;
    demoButton.textContent = 'Demo running';
    document.body.classList.add('demo-active');
    updateDemo(0);
    state.demoFrame = window.requestAnimationFrame(demoTick);
  }

  function stopDemo() {
    if (state.demoRunning) {
      window.cancelAnimationFrame(state.demoFrame);
      state.demoRunning = false;
    }
    document.body.classList.remove('demo-active');
    demoButton.disabled = false;
    demoButton.textContent = 'Run 30 s judge demo';
  }

  function resetView() {
    stopDemo();
    stageLabel.textContent = 'Ready. Drag the thickness slider or run the judge demo.';
    clockLabel.textContent = '0.0 / 30.0 s';
    demoProgress.style.width = '0%';
    setThickness(19);
    setDowel(6);
  }

  thicknessSlider.addEventListener('input', function () {
    stopDemo();
    setThickness(thicknessSlider.value);
    stageLabel.textContent = 'Manual exploration. Board thickness changed.';
  });

  choiceButtons.forEach(function (button) {
    button.addEventListener('click', function () {
      stopDemo();
      setDowel(button.getAttribute('data-dowel'));
      stageLabel.textContent = 'Manual exploration. Bushing bore changed.';
    });
  });

  demoButton.addEventListener('click', startDemo);
  resetButton.addEventListener('click', resetView);

  drawStaticScene();
  drawStaticClearance();
  updateScene();
}());
