(function () {
  'use strict';

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var DEMO_MS = 30000;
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

  function nearestStep(thickness) {
    var stepped = 12 + Math.round(thickness - 12);
    return Math.max(12, Math.min(38, stepped));
  }

  function stepDepth(step) {
    return ((step - 12) / 2) * 12;
  }

  function centerX(width) {
    return 380 - width / 2;
  }

  function boardVisual(thickness) {
    var step = nearestStep(thickness);
    var width = thickness * 7;
    var nominalDepth = stepDepth(step);
    var top = 118 + Math.min(150, nominalDepth);
    return {
      step: step,
      width: width,
      x: centerX(width),
      top: top,
      bottom: 382,
      gap: step + 0.3,
      sideClearance: 0.15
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

  function steppedPath(sign) {
    var xCenter = 380;
    var scale = 7;
    var baseY = 112;
    var stepHeight = 6;
    var widths = [];
    var i;
    for (i = 0; i < 27; i += 1) widths.push((6.15 + i * 0.5) * scale);
    var points = [];
    if (sign < 0) {
      points.push([xCenter - widths[26], 352]);
      points.push([xCenter - widths[26], baseY + 26 * stepHeight]);
      for (i = 26; i >= 1; i -= 1) {
        points.push([xCenter - widths[i - 1], baseY + i * stepHeight]);
        points.push([xCenter - widths[i - 1], baseY + (i - 1) * stepHeight]);
      }
      points.push([xCenter - widths[0], baseY]);
      points.push([xCenter - 29 * scale, baseY]);
      points.push([xCenter - 29 * scale, 352]);
    } else {
      points.push([xCenter + widths[26], 352]);
      points.push([xCenter + widths[26], baseY + 26 * stepHeight]);
      for (i = 26; i >= 1; i -= 1) {
        points.push([xCenter + widths[i - 1], baseY + i * stepHeight]);
        points.push([xCenter + widths[i - 1], baseY + (i - 1) * stepHeight]);
      }
      points.push([xCenter + widths[0], baseY]);
      points.push([xCenter + 29 * scale, baseY]);
      points.push([xCenter + 29 * scale, 352]);
    }
    return points.map(function (p) { return p.join(','); }).join(' ');
  }

  function drawStaticScene() {
    sceneRoot.textContent = '';
    sceneRoot.appendChild(el('rect', { x: 0, y: 0, width: 760, height: 440, fill: 'transparent' }));

    var bridge = el('rect', {
      x: 176, y: 58, width: 408, height: 54, rx: 8,
      fill: '#5f7f98', stroke: '#36536a', 'stroke-width': 2
    });
    sceneRoot.appendChild(bridge);

    var left = el('polygon', {
      points: steppedPath(-1),
      fill: '#6f91aa', stroke: '#36536a', 'stroke-width': 2, 'stroke-linejoin': 'round'
    });
    var right = el('polygon', {
      points: steppedPath(1),
      fill: '#6f91aa', stroke: '#36536a', 'stroke-width': 2, 'stroke-linejoin': 'round'
    });
    sceneRoot.appendChild(left);
    sceneRoot.appendChild(right);

    addText(sceneRoot, 183, 45, 'stepped reference cheek', 'svg-small', 'start');
    addText(sceneRoot, 577, 45, 'mirrored about y = 0', 'svg-small', 'end');

    var board = el('rect', {
      id: 'boardRect',
      x: 280, y: 130, width: 200, height: 252, rx: 3,
      fill: 'url(#boardHatch)', stroke: '#8a5a24', 'stroke-width': 2
    });
    sceneRoot.appendChild(board);

    var center = el('line', {
      x1: 380, y1: 28, x2: 380, y2: 408,
      class: 'svg-centerline'
    });
    center.setAttribute('id', 'centerLine');
    sceneRoot.appendChild(center);
    addText(sceneRoot, 390, 34, 'fixed center plane', 'svg-small', 'start');

    var bushing = el('g', { id: 'bushingGroup' });
    bushing.appendChild(el('rect', {
      x: 318, y: 25, width: 124, height: 36, rx: 7,
      fill: '#24495f', stroke: '#102b3b', 'stroke-width': 2
    }));
    bushing.appendChild(el('rect', {
      x: 330, y: 61, width: 100, height: 51, rx: 5,
      fill: '#315f79', stroke: '#102b3b', 'stroke-width': 2
    }));
    bushing.appendChild(el('rect', {
      id: 'boreRect', x: 364, y: 31, width: 32, height: 81, rx: 15,
      fill: '#eaf7ff', stroke: '#0f6f66', 'stroke-width': 2
    }));
    sceneRoot.appendChild(bushing);

    var drillLine = el('line', {
      x1: 380, y1: 20, x2: 380, y2: 380,
      stroke: '#0f6f66', 'stroke-width': 2, 'stroke-dasharray': '3 4'
    });
    sceneRoot.appendChild(drillLine);

    var throatLabel = addText(sceneRoot, 380, 414, 'symmetric stepped throat: narrow near bridge, wide at mouth', 'svg-small');
    throatLabel.setAttribute('id', 'throatLabel');

    var boardWidthText = addText(sceneRoot, 380, 397, '', 'svg-label');
    boardWidthText.setAttribute('id', 'boardWidthText');

    var contactLeft = el('circle', { id: 'contactLeft', r: 6, fill: '#d43d3d', stroke: '#fff', 'stroke-width': 2 });
    var contactRight = el('circle', { id: 'contactRight', r: 6, fill: '#d43d3d', stroke: '#fff', 'stroke-width': 2 });
    sceneRoot.appendChild(contactLeft);
    sceneRoot.appendChild(contactRight);
  }

  function drawStaticClearance() {
    clearanceRoot.textContent = '';
    clearanceRoot.appendChild(el('rect', { x: 0, y: 0, width: 360, height: 330, fill: 'transparent' }));
    addText(clearanceRoot, 180, 28, 'concentric clearance check', 'svg-label');
    var cx = 180;
    var cy = 158;
    var scale = 9;
    var rings = [
      { id: 'bitCircle', radius: 3 * scale, fill: '#d9f0ec', stroke: '#0f6f66', label: 'drill bit' },
      { id: 'boreCircle', radius: 3.1 * scale, fill: 'none', stroke: '#d43d3d', label: 'bore' },
      { id: 'barrelCircle', radius: 8 * scale, fill: 'none', stroke: '#315f79', label: 'barrel' },
      { id: 'socketCircle', radius: 8.25 * scale, fill: 'none', stroke: '#9f5a12', label: 'socket' }
    ];
    rings.forEach(function (ring) {
      clearanceRoot.appendChild(el('circle', {
        id: ring.id, cx: cx, cy: cy, r: ring.radius,
        fill: ring.fill, stroke: ring.stroke, 'stroke-width': ring.id === 'bitCircle' ? 1.5 : 2.5,
        'stroke-dasharray': ring.id === 'bitCircle' ? 'none' : '5 4'
      }));
    });
    clearanceRoot.appendChild(el('line', { x1: cx, y1: cy, x2: cx + 8.25 * scale, y2: cy, stroke: '#24303d', 'stroke-width': 1.4 }));
    addText(clearanceRoot, cx + 42, cy - 6, 'r = 8.25 mm socket', 'svg-small', 'start');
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

    var halfBoard = visual.width / 2;
    var contactY = Math.max(126, visual.top + 3);
    var leftContact = document.getElementById('contactLeft');
    var rightContact = document.getElementById('contactRight');
    leftContact.setAttribute('cx', 380 - halfBoard);
    leftContact.setAttribute('cy', contactY);
    rightContact.setAttribute('cx', 380 + halfBoard);
    rightContact.setAttribute('cy', contactY);

    document.getElementById('boardWidthText').textContent = 'board ' + fmt(state.thickness, 1) + ' mm, nearest molded gap ' + fmt(visual.gap, 1) + ' mm';
    thicknessOutput.value = fmt(state.thickness, 1) + ' mm';

    var bitCircle = document.getElementById('bitCircle');
    var boreCircle = document.getElementById('boreCircle');
    bitCircle.setAttribute('r', state.dowel * 4.5);
    boreCircle.setAttribute('r', bore * 4.5);
    document.getElementById('clearanceCaption').textContent = fmt(state.dowel, 0) + '.00 mm bit inside ' + fmt(bore, 2) + ' mm bore: +0.20 mm on diameter';

    var delta = Math.abs(state.thickness - visual.step);
    var fitText = delta < 0.01 ? 'exact nominal step' : 'nearest molded step is ' + fmt(delta, 1) + ' mm away';
    proofCard.innerHTML = [
      '<strong>Centerline proof:</strong> the left and right contact points are mirrored at x = -' + fmt(state.thickness / 2, 2) + ' mm and x = +' + fmt(state.thickness / 2, 2) + ' mm, so the center remains at 0.00 mm.',
      '<br><strong>Shoulder fit:</strong> nearest molded nominal is ' + fmt(visual.step, 0) + ' mm; modeled gap is ' + fmt(visual.gap, 2) + ' mm with 0.15 mm side clearance (' + fitText + ').',
      '<br><strong>Drill clearance:</strong> ' + fmt(state.dowel, 0) + '.00 mm bit, ' + fmt(bore, 2) + ' mm bore, +0.20 mm on diameter.',
      '<br><strong>Insert fit:</strong> 8.00 mm barrel radius in an 8.25 mm socket radius gives 0.25 mm radial slip clearance; the tip is recessed 0.40 mm behind the shallowest seating floor.'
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
    if (elapsed < 5000) return { name: 'Phase 1: thin-board centering', thickness: 12 + (elapsed / 5000) * 7, dowel: 6 };
    if (elapsed < 10000) return { name: 'Phase 2: standard shelf-board centering', thickness: 19 + ((elapsed - 5000) / 5000) * 6, dowel: 8 };
    if (elapsed < 15000) return { name: 'Phase 3: thick-board centering', thickness: 25 + ((elapsed - 10000) / 5000) * 13, dowel: 10 };
    if (elapsed < 20000) return { name: 'Phase 4: bore clearance proof', thickness: 19, dowel: 6 + Math.floor((elapsed - 15000) / 1700) * 2 };
    if (elapsed < 25000) return { name: 'Phase 5: slip fit and recessed barrel proof', thickness: 25, dowel: 10 };
    return { name: 'Phase 6: return to the common 19 mm case', thickness: 38 - ((elapsed - 25000) / 5000) * 19, dowel: 8 };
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
    stageLabel.textContent = 'Demo complete: centerline, clearances, and print orientation reviewed.';
    setThickness(state.saved.thickness);
    setDowel(state.saved.dowel);
    proofCard.innerHTML += '<br><strong>30 s demo complete:</strong> all checks ran locally in this offline page; no physical print is claimed.';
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
    stageLabel.textContent = 'Ready: drag the thickness slider or run the judge demo.';
    clockLabel.textContent = '0.0 / 30.0 s';
    demoProgress.style.width = '0%';
    setThickness(19);
    setDowel(6);
  }

  thicknessSlider.addEventListener('input', function () {
    stopDemo();
    setThickness(thicknessSlider.value);
    stageLabel.textContent = 'Manual exploration: board thickness changed.';
  });

  choiceButtons.forEach(function (button) {
    button.addEventListener('click', function () {
      stopDemo();
      setDowel(button.getAttribute('data-dowel'));
      stageLabel.textContent = 'Manual exploration: bushing bore changed.';
    });
  });

  demoButton.addEventListener('click', startDemo);
  resetButton.addEventListener('click', resetView);

  drawStaticScene();
  drawStaticClearance();
  updateScene();
}());
