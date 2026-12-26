// Builds data/counties.json, the TopoJSON county outlines used by index.html.
// Only needed when boundaries change:  cd scripts && npm install && node build_geometry.js
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { feature, merge, quantize } from "topojson-client";
import { topology } from "topojson-server";

const require = createRequire(import.meta.url);
const load = (path) => JSON.parse(readFileSync(require.resolve(path), "utf8"));

const TERRITORIES = new Set(["60", "66", "69", "72", "78"]);
const state = (g) => g.id.slice(0, 2);

const old = load("us-atlas/counties-10m.json"); // 2017 boundaries
const geoms = old.objects.counties.geometries.filter((g) => !TERRITORIES.has(state(g)));

const states = new Map(old.objects.states.geometries.map((g) => [g.id, g.properties.name]));
const label = (g) => (state(g) === "11" ? g.properties.name : `${g.properties.name}, ${states.get(state(g))}`);
const single = (g) => ({ ...feature(old, g), id: g.id, properties: { name: label(g) } });
const merged = (id, name, parts) => ({
  type: "Feature", id, properties: { name }, geometry: merge(old, parts),
});

// Alaska reports by State House district, not borough, so it is one statewide shape.
// Kalawao County, HI has its votes counted with Maui.
const MAUI = new Set(["15009", "15005"]);
const counties = [
  ...geoms.filter((g) => state(g) !== "02" && !MAUI.has(g.id)).map(single),
  merged("02000", "Alaska (statewide)", geoms.filter((g) => state(g) === "02")),
  merged("15009", "Maui, Hawaii", geoms.filter((g) => MAUI.has(g.id))),
];

// Connecticut replaced its counties with planning regions; 2024 results use the latter.
const recent = load("@severo_bo/us-atlas-2023/counties-10m.json");
const ct2024 = recent.objects.counties.geometries
  .filter((g) => state(g) === "09")
  .map((g) => ({
    ...feature(recent, g), id: g.id, properties: { name: `${g.properties.name} Planning Region, Connecticut` },
  }));

const fc = (features) => ({ type: "FeatureCollection", features });
const topo = quantize(topology({ counties: fc(counties), ct2024: fc(ct2024) }), 1e5);

writeFileSync(new URL("../data/counties.json", import.meta.url), JSON.stringify(topo));
console.log(`${counties.length} counties, ${ct2024.length} CT planning regions`);
