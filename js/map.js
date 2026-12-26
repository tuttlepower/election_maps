(() => {
  'use strict';

  // year: [Democratic candidate, Republican candidate]
  const ELECTIONS = {
    2000: ['Gore', 'Bush'],
    2004: ['Kerry', 'Bush'],
    2008: ['Obama', 'McCain'],
    2012: ['Obama', 'Romney'],
    2016: ['Clinton', 'Trump'],
    2020: ['Biden', 'Trump'],
    2024: ['Harris', 'Trump'],
  };
  const YEARS = Object.keys(ELECTIONS).map(Number);
  const LATEST = YEARS[YEARS.length - 1];

  const ALASKA = '02000';
  const ALASKA_DISTRICTS = 40;
  const NOTES = {
    [ALASKA]: 'Alaska reports by State House district, not borough, so it is shown as one statewide result, shaded by average votes per district.',
    '08014': 'Broomfield County was created in 2001.',
  };

  const $ = (id) => document.getElementById(id);
  const num = (n) => n.toLocaleString('en-US');
  const pct = (n, total) => (100 * n / total).toFixed(1) + '%';

  /* ---------- data ---------- */

  const getJSON = (url) => fetch(url).then((r) => {
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    return r.json();
  });

  const cache = new Map();
  function loadYear(year) {
    if (!cache.has(year)) {
      const request = getJSON(`data/results/${year}.json`);
      request.catch(() => cache.delete(year)); // allow a retry
      cache.set(year, request);
    }
    return cache.get(year);
  }

  /* ---------- map ---------- */

  const map = L.map('map', { preferCanvas: true, center: [39.09, -95.71], zoom: innerWidth < 600 ? 3 : 5, minZoom: 3 });
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 16,
    attribution: 'Tiles &copy; Esri | Results: <a href="https://doi.org/10.7910/DVN/VOQCHQ">MIT Election Lab</a>, <a href="https://github.com/tonmcg/US_County_Level_Election_Results_08-24">T. McGovern</a>',
  }).addTo(map);

  let current; // { year, fence, national, counties }
  let hovered;

  // Hue is the winner, saturation the margin, opacity the number of votes.
  function style(feature) {
    const votes = current.counties[feature.id];
    if (!votes) return { stroke: true, weight: 0.3, color: '#999', opacity: 1, fillOpacity: 0 };
    const [dem, rep, total] = votes;
    const color = `hsl(${dem > rep ? 240 : 0},${100 * Math.abs(dem - rep) / total}%,50%)`;
    const size = feature.id === ALASKA ? total / ALASKA_DISTRICTS : total;
    return { color, fillColor: color, weight: 0.3, opacity: 1, fillOpacity: Math.min(1, size / current.fence) };
  }

  function popup({ feature }) {
    const votes = current.counties[feature.id];
    const note = NOTES[feature.id] ? `<p class="note">${NOTES[feature.id]}</p>` : '';
    const title = `<b>${feature.properties.name}</b> (${current.year})`;
    if (!votes) return `${title}<br>No results for this year.${note}`;
    const [dem, rep, total] = votes;
    const [demName, repName] = ELECTIONS[current.year];
    const row = (label, n) => `<tr><td>${label}</td><td>${num(n)}</td><td>${pct(n, total)}</td></tr>`;
    return `${title}<table>${row(`${demName} (D)`, dem)}${row(`${repName} (R)`, rep)}${row('Other', total - dem - rep)}` +
      `<tr><td>Total</td><td>${num(total)}</td><td></td></tr></table>${note}`;
  }

  function describe({ feature }) {
    const votes = current.counties[feature.id];
    if (!votes) return `${feature.properties.name}: no results`;
    const [dem, rep, total] = votes;
    const lead = dem === rep ? 'tied' : `${dem > rep ? 'D' : 'R'} +${(100 * Math.abs(dem - rep) / total).toFixed(1)}`;
    return `${feature.properties.name}: ${lead}, ${num(total)} votes`;
  }

  function clearHover() {
    if (hovered) hovered.setStyle(style(hovered.feature));
    hovered = null;
    $('info').textContent = matchMedia('(hover: none)').matches ? 'Tap a county for results' : 'Hover or click a county';
  }

  function makeLayer(geojson) {
    return L.geoJSON(geojson, { style, smoothFactor: 0.5 })
      .bindPopup(popup)
      .on('mouseover', ({ layer }) => {
        clearHover();
        hovered = layer;
        layer.setStyle({ fillColor: 'orange', fillOpacity: 1 });
        $('info').textContent = describe(layer);
      })
      .on('mouseout', clearHover);
  }

  let shapes;
  // Connecticut switched from counties to planning regions for 2024.
  const layerNames = (year) => ['base', year >= 2024 ? 'ctNew' : 'ctOld'];

  function buildShapes(topo) {
    const all = topojson.feature(topo, topo.objects.counties).features;
    const inCT = (f) => f.id.startsWith('09');
    const sources = {
      base: all.filter((f) => !inCT(f)),
      ctOld: all.filter(inCT),
      ctNew: topojson.feature(topo, topo.objects.ct2024).features,
    };
    const layers = {};
    const states = topojson.mesh(topo, topo.objects.counties, (a, b) => a.id.slice(0, 2) !== b.id.slice(0, 2));
    return {
      get: (name) => layers[name] || (layers[name] = makeLayer(sources[name])),
      layers,
      borders: L.geoJSON(states, { interactive: false, style: { color: '#555', weight: 0.7, opacity: 0.6 } }),
    };
  }

  function draw() {
    map.closePopup();
    clearHover();
    const wanted = layerNames(current.year);
    for (const [name, layer] of Object.entries(shapes.layers)) {
      if (!wanted.includes(name)) layer.remove();
    }
    for (const name of wanted) {
      const layer = shapes.get(name);
      layer.setStyle(style);
      layer.addTo(map);
    }
    shapes.borders.addTo(map).bringToFront();
  }

  /* ---------- controls ---------- */

  $('years').innerHTML = YEARS.map((y) => `<a href="#${y}">${y}</a>`).join('');

  function drawKey() {
    const ctx = $('key').getContext('2d');
    const { width, height } = ctx.canvas;
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, width, height);
    for (let x = 0; x < width; x++) {
      const margin = 2 * x / (width - 1) - 1;
      const hue = margin < 0 ? 240 : 0;
      const gradient = ctx.createLinearGradient(0, 0, 0, height);
      gradient.addColorStop(0, `hsla(${hue},${100 * Math.abs(margin)}%,50%,0)`);
      gradient.addColorStop(1, `hsla(${hue},${100 * Math.abs(margin)}%,50%,1)`);
      ctx.fillStyle = gradient;
      ctx.fillRect(x, 0, 1, height);
    }
  }

  function showSummary() {
    const [dem, rep, total] = current.national;
    const [demName, repName] = ELECTIONS[current.year];
    $('national').innerHTML = `<span class="dem">${demName} ${num(dem)} (${pct(dem, total)})</span> · ` +
      `<span class="rep">${repName} ${num(rep)} (${pct(rep, total)})</span>`;
    $('fence').textContent = `${num(Math.round(current.fence))}+`;
  }

  const requestedYear = () => {
    const year = Number(location.hash.slice(1));
    return YEARS.includes(year) ? year : LATEST;
  };

  const topology = getJSON('data/counties.json');

  async function show() {
    const year = requestedYear();
    for (const a of $('years').children) {
      if (a.hash === `#${year}`) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    }
    try {
      const [results, topo] = await Promise.all([loadYear(year), topology]);
      if (year !== requestedYear()) return; // a later click won
      current = { year, ...results };
      shapes = shapes || buildShapes(topo);
      draw();
      showSummary();
      document.title = `Muddy Maps: ${year} US presidential election by county`;
    } catch (error) {
      console.error(error);
      $('info').textContent = `Could not load the ${year} results. Reload to try again.`;
    }
  }

  drawKey();
  addEventListener('hashchange', show);
  show().then(() => {
    // Fetch the other years once the first map is up, so switching is instant.
    const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 500));
    idle(() => YEARS.forEach((year) => loadYear(year).catch(() => {})));
  });
})();
