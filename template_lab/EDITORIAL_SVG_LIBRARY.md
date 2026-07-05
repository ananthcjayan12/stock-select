# Editorial SVG Library

This library is the fixed-SVG visual vocabulary for MAV v2. The scene planner may select reviewed local assets by ID, but it may not invent semantic artwork at runtime.

## Why Runtime SVG Generation Is Prohibited

Semantic illustrations carry meaning. If a planner can provide raw SVG, path data, HTML, CSS, or JavaScript, it can create inconsistent artwork, invalid geometry, unreadable symbols, external references, or unsafe markup. MAV v2 only permits stable IDs from a reviewed local manifest.

Allowed planner shape:

```json
{
  "element_id": "technology.semiconductor_chip",
  "variant": "wide_memory",
  "palette": "ink_teal",
  "animation": "paper_drop"
}
```

Rejected keys include `svg`, `svg_markup`, `path`, `path_data`, `raw_html`, `raw_css`, and `javascript`.

## Stable IDs

The library contains exactly 40 semantic SVG elements:

`legal.gavel`, `legal.courthouse`, `legal.document`, `legal.evidence_folder`, `legal.magnifying_glass`, `news.newspaper`, `news.microphone`, `time.calendar`, `time.clock`, `alert.warning_triangle`, `finance.coin_stack`, `finance.banknote`, `finance.bank_building`, `finance.balance_scale`, `finance.bar_chart`, `finance.line_chart`, `finance.pie_chart`, `business.company_building`, `business.handshake`, `business.briefcase`, `industry.factory`, `industry.warehouse`, `logistics.cargo_ship`, `logistics.delivery_truck`, `logistics.freight_train`, `energy.oil_barrel`, `commodity.wheat_bundle`, `industry.mine`, `energy.power_plant`, `logistics.supply_chain`, `technology.semiconductor_chip`, `technology.silicon_wafer`, `technology.server_rack`, `technology.data_center`, `technology.circuit_board`, `technology.network_nodes`, `technology.ai_brain`, `people.person_bust`, `people.crowd`, `world.globe`.

## Manifest

The manifest lives at:

```text
project/assets/editorial_svg/manifest.json
```

Every entry declares the file, category, title, description, tags, viewBox, aspect, semantic parts, approved variants, approved palettes, approved animation presets, and default scale. Tests validate exactly 40 unique IDs, file existence, semantic part presence, approved values, and absence of raster/external references.

## Registry Usage

Use `renderEditorialSvg` or declarative placeholders:

```html
<div
  data-editorial-svg="technology.semiconductor_chip"
  data-variant="wide_memory"
  data-palette="ink_teal">
</div>
```

```js
await hydrateEditorialSvgs();
```

The renderer looks up the ID, validates variant and palette, loads only trusted local SVG files, preserves `data-part` markers, and rejects raw planner markup.

## Approved Variants

Approved variants are declared globally in the manifest. Most assets use `default`. A few assets expose controlled structural variants such as `wide_memory`, `stacked_hbm`, `tower`, `campus`, `industrial`, `semiconductor`, `linear`, `branching`, and `bottleneck`.

## Approved Palettes

Approved palettes are `ink`, `ink_teal`, `ink_yellow`, `ink_orange`, and `muted_teal`. SVG files use CSS classes and variables, not embedded production colors.

## Approved Animations

Approved presets are `paper_drop`, `slide_in_left`, `slide_in_right`, `stamp_hit`, `line_draw`, `mechanical_build`, `node_pulse`, `slow_drift`, `slow_float`, `travel_left_to_right`, `scale_reveal`, `highlight_reveal`, `collapse_to_node`, and `editorial_exit`.

## Adding a Future SVG

Adding a new semantic SVG is manual only:

1. Manual design
2. Style review
3. Stable ID
4. Semantic `data-part` markers
5. Manifest entry
6. Validation
7. Human approval

The planner must never add assets automatically.
