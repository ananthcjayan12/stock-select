# True Vox-Style Redesign Implementation Plan

This plan details how to transform the video engine from a corporate full-bleed slide presentation into a **Vox/Johnny Harris-style editorial collage**. 

---

## The Vox Visual Style vs. Current Implementation

| Element | Current Corporate Style | True Vox / Johnny Harris Style |
| :--- | :--- | :--- |
| **Background (Canvas)** | Full-bleed photos (scrimmed/darkened) | Static grid patterns (`grid_bg.png`) or textured paper colors (slate, gold, off-white) |
| **Imagery** | Rectangular stock photos | **Isolated subject cutouts** (transparency PNGs) for objects/people, OR **framed/polaroid documents** (for full-screen factories, chips, maps) layered over the grid |
| **Composition** | Standard photo slide | **Collage layout** (e.g., subject on the right with a drop shadow, headline on the left) |
| **Motion** | Fades & simple pushes | Snappy "collage pop-ins", paper-wiggle, analog spring effects, and camera drift |

---

## The Solution for Full-Screen Images (Factories, Chip Schematics)

If we blindly run background removal (`rembg`) on a factory floor or a detailed microchip schematic, the AI will get confused and return a messy, half-transparent cutout. 

To solve this, we use a two-step classification process: **Intent Classification** (during query generation) + **Multimodal LLM Visual Classification** (during image downloading).

### 1. Intent Classification (Query Generation)
When Claude plans the scenes, it assigns each search query an expected type:
* `cutout`: Expected to be a single object, person, or logo (e.g., "Apple Logo").
* `texture`: Expected to be a full-frame environment or schematic (e.g., "TSMC factory cleanroom").

### 2. Multimodal LLM Visual Classification (The Vision Check)
Because search engines are unpredictable and might return a full-frame factory shot even when we ask for a "machine cutout", the engine inspects the actual image *after* downloading:

1. **Downscale and Encode**: The downloaded image is resized to `512x512` (to keep token usage minimal and fast) and converted to base64.
2. **Vision LLM Call**: We send the image to a cheap vision-capable model (like `claude-3-5-haiku` or `gpt-4o-mini`) with a simple classification prompt:
   > "Look at this image. Classify it as:
   > 1. 'cutout' if it features a clear foreground subject (a person, logo, specific tool) that can be cleanly isolated.
   > 2. 'texture' if it is a full-frame environment, scene, landscape, chart, or complex diagram where background removal would be destructive."
3. **Routing**:
   * If the LLM classifies it as `cutout`, we run `rembg` to remove the background and save the transparent `.png`.
   * If the LLM classifies it as `texture`, we bypass `rembg` entirely and keep the rectangular `.jpg`.

---

## How `texture` assets are styled
Instead of displaying full-screen or cutting them out, the engine renders them as **framed paper documents** or **polaroids** sitting on top of the grid canvas:
* They get a thin white paper border.
* They get a drop shadow.
* They are rotated slightly (e.g., `-2deg` or `3deg`) to look like a document physically placed on a workspace desk.

---

## Step-by-Step Implementation Plan

### Stage 1: Asset Pipeline Upgrades (`module_1_assets.py`)
To achieve the collage style, we need transparent cutouts instead of rectangular JPGs.

1. **Asset Classification Setup**:
   * Update the Claude search query generator tool schema to return objects containing both the query and a type:
     ```json
     { "query": "semiconductor factory floor", "type": "texture" },
     { "query": "ASML lithography machine", "type": "cutout" }
     ```
   * Update `AssetRecord` to store the asset `type`.
2. **Conditional Subject Isolation**:
   * If `type == "cutout"`, run `rembg` to remove the background and save as `.png`.
   * If `type == "texture"`, bypass `rembg` and keep the original rectangular `.jpg`.
3. **Download Fallback Assets**:
   * Automatically generate or fetch standard visual elements:
     * A clean dark grid background pattern (`assets/global/grid.svg` or CSS grid).
     * Muted solid-color paper textures.

---

### Stage 2: Render Layer Architecture (`module_2_render.py` & HTML Templates)
We must split the HTML structure into three clear layers: **Grid Base**, **Isolated Subjects**, and **Typography/Graphics**.

```mermaid
graph TD
    A[V1: Grid Background Canvas] --> B[V2: Isolated Subjects Layer]
    B --> C[V3: Headlines & Text Overlays]
    C --> D[V4: Captions / Annotations]
```

1. **V1: Grid & Texture Canvas (`background_layer.html`)**
   * Solid brand background (e.g., slate `#1a1a1a`, tan `#e3dac9`, or deep red).
   * Repeats a clean grid line texture overlay with `mix-blend-mode: overlay` and low opacity.
   * A subtle vignette to vignette the entire screen.

2. **V2: Isolated Subjects Layer (`subjects_layer.html` - new or modified)**
   * Renders the transparent subject PNGs.
   * CSS treatment for the "cutout" look:
     * Add a high-contrast black drop-shadow (`filter: drop-shadow(8px 12px 0px rgba(0,0,0,0.3))`) or a white sticker outline.
   * **Animations**:
     * Use GSAP to animate these cutouts. Instead of a simple fade, they should "pop" in with an elastic scale (`scale: 0.8 -> 1.05 -> 1.0`), slide up, or slightly tilt/rotate (analog paper feel).

3. **V3: Typography & Lines (`text_layer.html`)**
   * Keep the heavy bold Barlow Condensed headlines.
   * Add decorative editorial markers:
     * Accent lines or dotted connectors linking the headline to the floating subject.
     * Small source labels (e.g., "Source: Wikimedia" in 12px sans-serif rotated on the margin).

---

### Stage 3: Planning Brain Upgrade (Claude System Prompt)
Claude needs to plan *where* on the 1920x1080 canvas elements are positioned relative to each other so they do not overlap.

1. **Positioning Instructions**:
   * Instruct Claude to design compositions as a coordinates layout:
     * If text is at the left (`x: 100`, `max_width: 800`), place the main cutout on the right (`x: 1100`, `y: 200`, `width: 700`).
     * If there are two opposing viewpoints, place Cutout A at `x: 300` and Cutout B at `x: 1400`, with text in the middle.
2. **Animation Scheduling**:
   * Scene starts -> V1 Grid is visible -> 0.3s: Headline slides in -> 0.6s: Cutout image pops in with drop shadow -> 0.8s: Connective label line draws.

---

### Stage 4: Timeline Export Sync (`module_3_timeline.py`)
1. Update track stacking to reflect the new structure:
   * `V1_background` (Static Grid)
   * `V2_subjects` (Animated Cutouts/PNGs)
   * `V3_text` (Animated Headlines)
   * `V4_captions` (Subtitles/Labels)

---

## How this will look in HTML/CSS

Here is a CSS mock snippet of how the subject cutouts will be styled to pop:

```css
/* Cutout styling in template */
.subject-cutout {
  position: absolute;
  /* Gives it that paper-cutout shadow look */
  filter: drop-shadow(15px 15px 0px rgba(0,0,0,0.4));
  transform-origin: bottom center;
  will-change: transform, opacity;
}

/* Base grid style */
.vox-grid-canvas {
  position: absolute;
  inset: 0;
  background-color: #161616;
  background-image: 
    linear-gradient(rgba(255, 255, 255, 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.05) 1px, transparent 1px);
  background-size: 60px 60px;
}
```

And the GSAP animation script:
```javascript
// Pop-in with overshoot for the paper cutout
hfTimeline.fromTo(subject, 
  { scale: 0, rotation: -4, opacity: 0 }, 
  { scale: 1, rotation: 1, opacity: 1, duration: 0.5, ease: "back.out(1.7)" }, 
  startOffset
);
```
