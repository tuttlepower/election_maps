(() => {
  'use strict';

  // year: [Democratic candidate, Republican candidate]
  const TICKETS = {
    1992: ['Clinton', 'Bush'],
    1996: ['Clinton', 'Dole'],
    2000: ['Gore', 'Bush'],
    2004: ['Kerry', 'Bush'],
    2008: ['Obama', 'McCain'],
    2012: ['Obama', 'Romney'],
    2016: ['Clinton', 'Trump'],
    2020: ['Biden', 'Trump'],
    2024: ['Harris', 'Trump'],
  };
  const everyTwoYears = (from, to) => Array.from({ length: (to - from) / 2 + 1 }, (_, i) => from + 2 * i);
  const OFFICES = {
    president: { label: 'President', years: Object.keys(TICKETS).map(Number) },
    senate: { label: 'Senate', years: everyTwoYears(1990, 2026) },
    house: { label: 'House', years: everyTwoYears(1990, 2026) },
  };
  const DEFAULT = { office: 'president', year: 2024 };

  // Shown under the totals, by office or by election.
  const CAVEATS = {
    senate: 'Regular elections only. Alaska and Hawaii are not in the source.',
    house: 'Some races had only one major party. Alaska and Hawaii are not in the source.',
    'president-1992': 'Alaska, Hawaii and DC are not in the source.',
    'president-1996': 'Alaska, Hawaii and DC are not in the source.',
    'senate-2026': 'Not final in every state. Includes the Florida and Ohio special elections.',
    'house-2026': 'Not final in every state. Some races had only one major party.',
  };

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
  function loadResults({ office, year }) {
    const key = `${office}-${year}`;
    if (!cache.has(key)) {
      const request = getJSON(`data/results/${key}.json`);
      request.catch(() => cache.delete(key)); // allow a retry
      cache.set(key, request);
    }
    return cache.get(key);
  }

  // Ranks the Democrat, the Republican and the strongest other candidate, whose
  // votes are only listed when they differ from the sum of all others in a way
  // that matters. The margin is the winner's lead over second place.
  function outcome([dem, rep, total, bestOther = total - dem - rep]) {
    const [first, second] = [
      { party: 'D', hue: 240, votes: dem },
      { party: 'R', hue: 0, votes: rep },
      { party: 'Other', hue: 130, votes: bestOther },
    ].sort((a, b) => b.votes - a.votes);
    return { ...first, margin: 100 * (first.votes - second.votes) / total };
  }

  /* ---------- map ---------- */

  const map = L.map('map', { preferCanvas: true, center: [39.09, -95.71], zoom: innerWidth < 600 ? 3 : 5, minZoom: 3 });
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 16,
    attribution: 'Tiles &copy; Esri | Results: <a href="https://doi.org/10.7910/DVN/VOQCHQ">MIT Election Lab</a>, <a href="https://doi.org/10.5281/zenodo.22976553">P. Heideman</a>, <a href="https://github.com/tonmcg/US_County_Level_Election_Results_08-24">T. McGovern</a>, <a href="https://www.callthemap.com/results">Call the Map</a>, <a href="https://civicapi.org">civicAPI</a>',
  }).addTo(map);

  let current; // { office, year, fence, national, counties, check }
  let hovered;

  // Hue is the winner, saturation the margin, opacity the number of votes.
  function style(feature) {
    const votes = current.counties[feature.id];
    if (!votes) return { stroke: true, weight: 0.3, color: '#999', opacity: 1, fillOpacity: 0 };
    const { hue, margin } = outcome(votes);
    const color = `hsl(${hue},${margin}%,50%)`;
    const total = votes[2];
    const size = feature.id === ALASKA ? total / ALASKA_DISTRICTS : total;
    return { color, fillColor: color, weight: 0.3, opacity: 1, fillOpacity: Math.min(1, size / current.fence) };
  }

  const noResults = () => (current.office === 'president'
    ? 'No results available.'
    : 'No race this year, or no county results available.');

  function partyLabels() {
    if (current.office !== 'president') return ['Democrat', 'Republican'];
    const [dem, rep] = TICKETS[current.year];
    return [`${dem} (D)`, `${rep} (R)`];
  }

  function notes(id) {
    const { office, year, check } = current;
    const found = [];
    if (NOTES[id]) found.push(NOTES[id]);
    if (office === 'senate' && year === 2026 && id.startsWith('30')) {
      found.push('Other includes the independent Seth Bodnar and the Democrat Alani Bankhead (12% statewide), who has no separate county figures here.');
    }
    if (id === '29095' && ((office === 'house' && year >= 2000 && year < 2026) || (office === 'senate' && year >= 2004 && year < 2024))) {
      found.push('Votes cast in Kansas City are missing from the source.');
    } else if (check.includes(id)) {
      found.push('This vote count is out of line with the county’s usual turnout. The race may have been uncontested, or the source may be wrong.');
    }
    return found;
  }

  function popup({ feature }) {
    const votes = current.counties[feature.id];
    const note = notes(feature.id).map((text) => `<p class="note">${text}</p>`).join('');
    const title = `<b>${feature.properties.name}</b><br>${OFFICES[current.office].label}, ${current.year}`;
    if (!votes) return `${title}<br>${noResults()}${note}`;
    const [dem, rep, total] = votes;
    const [demName, repName] = partyLabels();
    const row = (label, n) => `<tr><td>${label}</td><td>${num(n)}</td><td>${pct(n, total)}</td></tr>`;
    return `${title}<table>${row(demName, dem)}${row(repName, rep)}${row('Other', total - dem - rep)}` +
      `<tr><td>Total</td><td>${num(total)}</td><td></td></tr></table>${note}`;
  }

  function describe({ feature }) {
    const votes = current.counties[feature.id];
    if (!votes) return `${feature.properties.name}: no results`;
    const { party, margin } = outcome(votes);
    const lead = margin === 0 ? 'tied' : `${party} +${margin.toFixed(1)}`;
    return `${feature.properties.name}: ${lead}, ${num(votes[2])} votes`;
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
        // Outline only, so the county keeps its result color.
        layer.setStyle({ color: '#111', weight: 2.5 });
        layer.bringToFront();
        $('info').textContent = describe(layer);
      })
      .on('mouseout', clearHover);
  }

  let shapes;
  // Connecticut replaced its counties with planning regions, and some sources
  // report by those (FIPS 09110 to 09190).
  const layerNames = () => ['base', '09110' in current.counties ? 'ctNew' : 'ctOld'];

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
    const wanted = layerNames();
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

  const query = (office, year) => `?${office}=${year}`;
  const nearest = (years, year) => years.reduce((best, y) => (Math.abs(y - year) < Math.abs(best - year) ? y : best));

  function drawNav({ office, year }) {
    const link = (o, y, label, on) => `<a href="${query(o, y)}"${on ? ' aria-current="page"' : ''}>${label}</a>`;
    $('offices').innerHTML = Object.entries(OFFICES)
      .map(([o, { label, years }]) => link(o, nearest(years, year), label, o === office)).join('');
    const nav = $('years');
    nav.innerHTML = OFFICES[office].years.map((y) => link(office, y, y, y === year)).join('');
    const active = nav.querySelector('[aria-current]');
    nav.scrollLeft = active.offsetLeft - nav.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
  }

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
    const { office, year, national: [dem, rep, total], counties } = current;
    const [demName, repName] = partyLabels();
    $('national').innerHTML = `<span class="dem">${demName} ${num(dem)} (${pct(dem, total)})</span> · ` +
      `<span class="rep">${repName} ${num(rep)} (${pct(rep, total)})</span>`;
    $('caveat').textContent = CAVEATS[`${office}-${year}`] || CAVEATS[office] || '';
    $('fence').textContent = `${num(Math.round(current.fence))}+`;
    $('other').hidden = !Object.values(counties).some((votes) => outcome(votes).party === 'Other');
  }

  // "?senate=2026", or "?senate" for the latest one.
  function requested() {
    const params = new URLSearchParams(location.search);
    const office = Object.keys(OFFICES).find((o) => params.has(o));
    if (!office) return DEFAULT;
    const { years } = OFFICES[office];
    const year = Number(params.get(office));
    return { office, year: years.includes(year) ? year : years[years.length - 1] };
  }

  // Switch elections in place, but leave new-tab and similar clicks to the browser.
  function navigate(event) {
    const link = event.target.closest('a');
    if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (link.search !== location.search) history.pushState(null, '', link.href);
    show();
  }

  const topology = getJSON('data/counties.json');

  async function show() {
    const wanted = requested();
    const { office, year } = wanted;
    const name = `${year} ${OFFICES[office].label}`;
    drawNav(wanted);
    try {
      const [results, topo] = await Promise.all([loadResults(wanted), topology]);
      const latest = requested();
      if (office !== latest.office || year !== latest.year) return; // a later click won
      current = { ...wanted, ...results };
      shapes = shapes || buildShapes(topo);
      draw();
      showSummary();
      document.title = `${name} results by county | Muddy Maps`;
      prefetchNeighbours(wanted);
    } catch (error) {
      console.error(error);
      $('info').textContent = `Could not load the ${name} results. Reload to try again.`;
    }
  }

  // Load the years either side once the map is up, so stepping through is instant.
  function prefetchNeighbours({ office, year }) {
    const { years } = OFFICES[office];
    const i = years.indexOf(year);
    const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 500));
    idle(() => [years[i - 1], years[i + 1]].filter(Boolean)
      .forEach((y) => loadResults({ office, year: y }).catch(() => {})));
  }

  drawKey();
  for (const id of ['offices', 'years']) $(id).addEventListener('click', navigate);
  addEventListener('popstate', show);
  show();
})();
