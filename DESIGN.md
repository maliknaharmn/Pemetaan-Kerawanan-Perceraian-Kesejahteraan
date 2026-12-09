# Tipologi Kesejahteraan & Rasio Cerai Jawa Timur: Design System

## Atmosphere

A field report on warm paper: compact metadata, wide map, and open layouts that give the evidence room to breathe. The interface should read as a data science case study and published research companion, not a marketing landing page.

## Color

- Paper starts at Cream (#F7F3EA). The header control cycles through Stone (#C4BDAC), Rose (#EBCFC4), Sage (#E8E6D9), Fog (#D8D8D6), Shell (#F3ECE7), Pearl (#EFEEEE), Apricot (#E9CCB1), Taupe (#D3C4BE), and Sand (#E4DAC2), then returns to Cream.
- Charcoal (#201E1A) is the primary ink. Muted Ink (#46433E) is for captions. Brick (#742318) is the only interface accent; data colors belong to the map, charts, and their legends (Klaster A `#376EB5`, Klaster B `#CD7730`, plus diagonal hatching on Klaster A for the 3 cities without divorce records).
- Derive borders and panel fills from the selected paper tone. Do not change cluster colors when the paper changes.

## Typography and Layout

Use Instrument Sans for reading and Red Hat Mono for code, tags, and metadata. Start with the title and map; follow with expandable results (centroid table, ratio table, distribution & PCA charts, limitations), a 60:40 methods/requirements split, a Colab reproduction snippet, and the published paper citation/link section before the footer. The map is a real tool with a frame; other sections sit on the shared page grid. Stack columns on narrow screens and keep scrolling local to the code block or wide tables.

## Controls and Motion

Use square-edged, keyboard-focusable controls with a visible focus ring. The background button shows its current color. Read more / Read less expands or collapses the results with a short shadow transition (and automatically opens when navigating to `#hasil`). Code and citation blocks stay selectable even without clipboard access. Honor reduced motion; no continuous decorative animation.

## Avoid

No neon effects, floating feature cards, invented data, or ornamental imagery. Preserve space between controls and text, especially within the header, the map, the code panel, and the publication record panel.
