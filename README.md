<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/terrain-generator-pro-dark.svg">
    <img src="images/terrain-generator-pro.svg" width="550" alt="Terrain Generator PRO">
  </picture>
</h1>

<p align="center"><strong>Procedural terrain generator for Blender 5.3</strong></p>

<p align="center">
  <a href="https://github.com/SneSivan888/Terrain-Generator-PRO/releases/latest"><strong>Download the latest release</strong></a>
  · <a href="#install-and-update-in-blender">Install &amp; update</a>
  · <a href="#quick-start">Quick start</a>
  · <a href="https://github.com/SneSivan888/Terrain-Generator-PRO/wiki">Wiki</a>
  · <a href="Terrain_Styles_Generator_Pro_2.31.3_Blender_5.3/README.md">User guide</a>
  · <a href="https://github.com/SneSivan888/Terrain-Generator-PRO/releases">Release notes</a>
</p>

<p align="center">
  <a href="https://github.com/SneSivan888/Terrain-Generator-PRO/releases"><img alt="Total release downloads" src="https://img.shields.io/github/downloads/SneSivan888/Terrain-Generator-PRO/total?style=flat-square&amp;label=Downloads"></a>
  <a href="https://github.com/SneSivan888/Terrain-Generator-PRO/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/SneSivan888/Terrain-Generator-PRO?style=flat-square&amp;label=Stars"></a>
</p>

![A turquoise river winds between rocky outcrops, sandy banks and patches of grass.](images/terrain3.png)

**Terrain Generator PRO** is a Blender add-on for creating editable 3D landscapes with Geometry Nodes. Start with one of eight terrain presets or import a heightmap. Shape mountain ranges with thermal erosion, sculpt sand dunes with wind controls, or raise the water level to turn peaks into islands.

Blend rock, soil and sand by height and slope. As you adjust the terrain, the wet shoreline follows the water level and the vegetation masks update for use with Geo-Scatter.

<!-- release-highlights:start -->
## What’s new in 2.33.9

- **Grass • All Dry Land** covers dry slopes and hills while keeping grass out of water and off roads. Find it under **Geo-Scatter Vertex Groups**. [See the shoreline examples](https://github.com/SneSivan888/Terrain-Generator-PRO#grass-along-the-shoreline)
- Adjust **Water Fade** and **Road Fade** independently to thin out grass along banks and road shoulders.
- In **Custom Material Beach → Coverage &amp; Transitions**, use **Terrain Blend** to soften the landward edge of the sand without changing the seabed.
- Enable **Exclude Beach** for bare sand. Add **Follow Terrain Blend** to let grass return gradually along the beach edge.
- On an existing landscape, click **Upgrade Terrain** to add the new controls. Both beach switches start off.

[Full release notes](https://github.com/SneSivan888/Terrain-Generator-PRO/releases/tag/v2.33.9)
<!-- release-highlights:end -->

## Install and update in Blender

Add this repository once to get new releases through Blender 5.3. If you installed the ZIP manually, disable that copy in **Preferences → Add-ons** before enabling the repository copy.

```text
https://github.com/SneSivan888/Terrain-Generator-PRO/releases/latest/download/index.json
```

1. Open **Edit → Preferences → Get Extensions** and allow online access.
2. Choose **Repositories → + → Add Remote Repository**. Paste the URL above and add the repository.
3. Select the repository and enable **Check for Updates on Startup**.
4. Search for **Terrain Styles Generator Pro** in **Get Extensions** and click **Install**.

When a release is available, click **Update** in **Get Extensions**. Use **Refresh Remote** to check immediately. [Installation and update guide](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Getting-Started#install-and-update-in-blender)

**Offline installation** · Download `Terrain_Styles_*_EN.zip` from the [latest release](https://github.com/SneSivan888/Terrain-Generator-PRO/releases/latest). In **Preferences → Add-ons**, choose **Install from Disk** and select the intact ZIP. This installation requires manual updates.

## Quick start

In the 3D Viewport, press **N** and open the **Terrain** tab. Click **Generate Terrain** to create a 40 × 40 m mountain landscape at the 3D cursor.

To widen the landscape, increase **Shape → Size X** from 40 to 60 m. With **Extend Terrain** and **Keep Vertex Spacing** enabled, the terrain gains 10 m on each side and the existing hills stay in place. [How terrain extension works](Terrain_Styles_Generator_Pro_2.31.3_Blender_5.3/README.md#extend-a-landscape)

<table>
  <tr>
    <td width="58%" valign="middle">
      <h3>Try a coastal scene</h3>
      <p>With the terrain selected, open <strong>Styles &amp; Presets</strong> and choose <strong>Basalt Coast</strong>. The preset sets a 90 × 90 m footprint with 540 × 540 vertices. Resize it after choosing the style.</p>
      <p>Change <strong>Noise → Seed</strong> to explore different coastlines. Adjust <strong>Water → Water Level</strong> to expose beaches or isolate rock formations.</p>
      <p>Switch to <strong>Material Preview</strong> to inspect the shoreline. Try <strong>Performance → Viewport Resolution</strong> at 50% to work with 270 × 270 base vertices. Leave <strong>Render Resolution</strong> at 100% for the full grid.</p>
    </td>
    <td width="42%" align="center">
      <img src="images/panel1.png" width="398" alt="The Terrain Styles sidebar in Blender, with Generate Terrain above the shape, material, water, road and scatter controls.">
    </td>
  </tr>
</table>

## Terrain presets and sand dunes

Choose **Mountains**, **Hills**, **Islands**, **Mesas**, **Alpine Scree**, **Ochre Badlands**, **Basalt Coast** or **Dune Field** under **Styles & Presets**.

The first seven styles reset the grid when selected. **Dune Field** keeps the current grid. [Compare the starting sizes and heights](Terrain_Styles_Generator_Pro_2.31.3_Blender_5.3/README.md#styles--presets)

To keep your own version, choose **Terrain Presets → Save as New**. Move the 3D cursor and click **Create from Preset** to try a different coastline on an independent copy. [Save and reuse a landscape](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Terrain-Presets#save-and-reuse-a-landscape)

For sand dunes, choose **Add → Mesh → Dune Field**. In the **Terrain** sidebar, turn the wind with **Direction**, soften the ridges with **Crest Smoothness** and add small ripples under **Fine Geometry**. [Dune Field guide](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Dune-Field)

![Sunlight reveals fine ripples along the rolling sand dunes generated with Dune Field.](images/dune-field-2.31.6.png)

## Terrain Layers

Select a generated landscape in Object Mode and choose **Terrain → Terrain Layers → Example • 3 Layers** on an empty stack. Select **03 • Plateau** and click **Preview Mask**. Move **Center X** under **Blending → Layer Masks → Radial mask** to position the plateau, then click **End Mask Preview** to see it on the terrain.

Try moving the plateau above the rock detail to give its flat top a rougher surface. The layers stay on the object when you change the base preset. [Terrain Layers guide](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Terrain-Layers)

For winding ridges, choose **Add Layer → Warped Noise**. Set **Blending → Blend** to **Replace** and try changing **SubNoise 2 • Y → Seed** from 0 to 1. Use **Modifiers → Terracing** to cut steps into the result. [Layer controls and examples](Terrain_Styles_Generator_Pro_2.31.3_Blender_5.3/README.md#terrain-layers)

## Procedural terrain materials

| Rock and scree | Water and shoreline |
| :--- | :--- |
| ![Warm light catches exposed rock ledges above loose gravel.](images/terrain.png) | ![Pale, weathered hills reflected in still water at the edge of a basin.](images/terrain1.png) |
| Use slope masks to expose rock on steep faces and blend loose scree into gentler slopes. Triplanar mapping helps prevent texture stretching on cliffs. | Set the water level, then adjust the width of the beach and the transition to the seabed. The water surface and the ground beneath it have separate materials. |

Combine height, slope, noise and painted masks to control where each material appears. Preview a mask in isolation, then save the layer stack as a **Material Preset** to reuse on another terrain or an existing mesh.

### Scatter on a material layer

To place pebbles on a strip of sand, select a **Beach** layer and click **Preview Mask**. Adjust the mask until it covers the strip, then click **Create Geo-Scatter Mask**. In Geo-Scatter, choose the vertex group shown on the button as the density mask. Changes to **Mix Strength** update the weights. [Material mask guide](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Materials-and-Presets#use-a-material-mask-in-geo-scatter)

### Grass along the shoreline

![A winding turquoise lake framed by grass-covered hills and a narrow strip of pale sand.](images/grass-all-dry-land.png)

*Grass covers the hills down to the sandy banks. The same density mask follows the shoreline as the water level changes.*

Open **Terrain → Geo-Scatter Vertex Groups → Grass • All Dry Land** and click **Preview Mask**. In Geo-Scatter, select `GeoScatter_Grass_All_Dry_Land` as the density mask. For an existing terrain, click **Upgrade Terrain** first.

| Open beach | Blended shoreline |
| :--- | :--- |
| ![A broad band of bare sand separates the grassy slopes from the water.](images/grass-open-beach.png) | ![Small tufts of grass break up the sandy edge and grow denser uphill.](images/grass-blended-shore.png) |
| Turn on **Exclude Beach** to keep the whole beach clear, including the edge where sand blends into the hillside. | Also enable **Follow Terrain Blend** to let grass return gradually as the sand gives way to soil. |

Set the beach width, rise and **Terrain Blend** under **Custom Material Beach → Coverage & Transitions**. In the grass panel, use **Water Fade** and **Road Fade** to adjust how far grass takes to reach full density along each edge. Try 2 m by the water and 0.8 m along roads.

### Wet Shoreline

Turn on **Show Water** and enable **Water → Wet Shoreline**. Adjust **Wet Width** and **Softness** to control how far the moisture spreads and how gradually it fades. Use **Edge Variation** and **Patch Size** to break up the edge. [Wet Shoreline guide](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Water-and-Wet-Shoreline)

**Wet Shoreline off**

![Pale sand meets turquoise water with Wet Shoreline disabled in Blender’s Water panel.](images/shoreline-dry.png)

**Wet Shoreline on**

![The same shoreline with a darker, uneven band of damp sand fading inland and the Wet Shoreline controls visible.](images/shoreline-wet.png)

## Adaptive topology for steep slopes

![A close view of a pale cliff face with rough stone, shadowed crevices and a darker band of sediment.](images/terrain2.png)

**Adaptive Terrain Topology** adds geometry to steep slopes while keeping flatter areas lighter. Use the subdivision preview to see where new vertices go and set a vertex budget for each pass. For close shots, use **Cycles displacement** to give the surface real depth.

## Roads, vegetation and heightmap export

- **Roads and ridges.** Draw a curve on the terrain, adjust its control points and tune the road shoulders or the profile of a rocky ridge.
- **Vegetation.** Paint placement masks, scatter your own models and control how close vegetation grows to roads, water and exposed rock. Use [Grass • All Dry Land](#grass-along-the-shoreline), Grass, LowGround or a live mask from a terrain or material layer in Geo-Scatter.
- **Heightmaps.** Generate a heightmap, shape the slopes with thermal erosion and export the final elevation map as a PNG up to 4096 × 4096 pixels. [Fit a heightmap to a resized terrain](https://github.com/SneSivan888/Terrain-Generator-PRO/wiki/Heightmaps-and-Erosion#fit-a-heightmap-to-a-resized-terrain)
- **Editable meshes.** Convert the terrain to a separate mesh, optionally bake displacement into its vertices and keep the original generator for revisions.

## Project

- Current version: 2.33.9
- Developed by **Ivan Sanek** for Blender 5.3 using Python and Geometry Nodes
- [GPL-3.0-or-later](Terrain_Styles_Generator_Pro_2.31.3_Blender_5.3/LICENSE.txt) · [Build and release guide](docs/RELEASING.md)
