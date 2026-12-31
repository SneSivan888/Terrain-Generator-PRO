# Terrain Styles Generator Pro 2.33.9

Build procedural landscapes in Blender 5.3 with Geometry Nodes, layered materials, editable paths and scatter masks.

## Install and create a landscape

1. In Blender, open **Edit → Preferences → Add-ons**. Choose **Install from Disk** from the menu and select the extension ZIP. Enable Terrain Styles Generator Pro.
2. Place the 3D cursor where the terrain should appear. In the 3D Viewport press **N** and open **Terrain**. Click **Generate Terrain** or use **Add → Mesh → Terrain Styles**. New terrain starts with **Mountains** on a 40 × 40 m grid with 240 × 240 vertices. The starting values are **Height** 15.49, **Scale** 0.021 and **Island** 0.19.
3. Select the terrain and open **Styles & Presets**. Choose Mountains, Hills, Islands, Mesas, Alpine Scree, Ochre Badlands, Basalt Coast or Dune Field from the dropdown. The preset applies immediately to the selected terrain. To vary the result, adjust **Noise → Seed** or **Dune Field → Seed**.
4. Use **Material Preview** or **Rendered** shading to inspect the surface. Choose your working and final resolutions under **Performance**. Narrow riverbanks and beaches need enough vertices to capture their shape.

Save a copy before upgrading an older terrain. **Upgrade Terrain** rebuilds the node group and retains matching inputs. Changes to generation algorithms can change the shape.

## Styles & Presets

Choosing a terrain style resets **Shape**, **Noise** and **Adjustments** to its starting values. The seven styles below turn on **Extend Terrain** and **Keep Vertex Spacing**. If you have resized a landscape, choose the style first and resize it afterwards. **Dune Field** keeps the current grid.

| Style | Size (m) | Vertices | Height | Offset |
| --- | --- | --- | ---: | ---: |
| Mountains | 40 × 40 | 240 × 240 | 15.49 | 0 |
| Hills | 40 × 40 | 240 × 240 | 6.50 | 0 |
| Islands | 40 × 40 | 240 × 240 | 12.95 | 0 |
| Mesas | 40 × 40 | 240 × 240 | 7.31 | 0 |
| Alpine Scree | 90 × 90 | 540 × 540 | 37.22 | −7.19 |
| Ochre Badlands | 60 × 60 | 62 × 62 | 18.38 | 4.13 |
| Basalt Coast | 90 × 90 | 540 × 540 | 31.11 | 0 |

**Islands** starts with **Terrace Step** at zero. Increase both **Terrace Step** and **Terraces** to create ledges.

## Performance

**Generate Terrain** loads an independent Geometry Nodes group from the bundled template. It can rebuild the group from Python if the template is unavailable. For an existing 2.32.6 landscape, select **Terrain → Performance → Enable Performance Controls** once. Earlier generators may need **Upgrade Terrain** first.

**Shape → Vertices X/Y** sets the base grid. **Performance** controls the percentage of that count on each axis. Both sliders start at 100% and range from 10% to 200%, with a limit of 2,048 vertices per axis before adaptive refinement.

| Control | Example on a 240 × 240 grid |
| --- | --- |
| Viewport Resolution | 75% shows 180 × 180 vertices in the 3D Viewport. |
| Render Resolution | 150% gives 360 × 360 vertices for final renders, **Convert Terrain to Mesh** and **Export Final Terrain**. |
| Auto Preview | Enabled by default. Editing numeric terrain controls or layer settings temporarily reduces viewport density. |
| While Editing | At the default 50%, the 180 × 180 viewport grid becomes 90 × 90 during edits. |
| Restore Delay | The regular viewport grid returns after 0.5 seconds of inactivity by default. |

Lower resolutions can change the appearance of erosion, masks, scatter and narrow features. To inspect the final grid, match both resolutions and let the preview settle. Turn off **Auto Preview** to keep viewport density constant.

## Terrain Presets

1. Select the procedural landscape in Object Mode. End mask previews. Open **Terrain Presets** below **Generate Terrain**, click **Save as New**, enter a name and choose what to include.
2. Place the 3D cursor at the desired location. Select the saved terrain and choose **Create from Preset**. Blender creates a new editable collection. The original terrain stays in place, so move the cursor first to avoid overlap.
3. Edit the new landscape independently. **Overwrite** updates the selected preset after confirmation. The trash button moves it into the **Archive** subfolder. The folder button opens the library for backup. File changes are independent of Blender undo.

**Generator Only** is selected in the new preset dialog. It saves the style, grid and spacing, noise, adjustments, terrain layers and procedural masks, water, performance and heightmap settings. Loading builds a fresh generator with the style’s default materials and recalculates built-in heightmaps from their settings. The file contains no images or materials. Reassign external heightmaps and image masks after loading. Terrain that depends on guide curves, paint or custom node edits can look different.

**Full Terrain** saves the editable object and its node tree, modifier stack, materials, packed images, guides, paint and native asset scatter children. Keep external textures and linked libraries available. Separate third-party scatter systems and scene lighting are outside the preset.

**Overwrite** starts with the saved preset’s mode. To make a smaller copy of an existing terrain, load it and use **Save as New → Generator Only** with a different name. The original file stays intact. To reuse just the surface, choose **Material Presets**.

## Extend a landscape

In **Terrain → Shape**, increase **Size X** or **Size Y** to reveal more of the same landscape on both sides of the center. For example, increasing Size X from 40 m to 60 m adds 10 m on each side. The water plane follows the new bounds.

- **Extend Terrain** keeps the original pattern scale. The first resize sets the reference dimensions for Dune Field, Warp Size and Auto Height. Turn it off to clear the reference and fit the pattern to the current dimensions.
- **Keep Vertex Spacing** adds or removes pairs of grid rows to preserve the sampling positions. Edit **Vertices X/Y** to set a new density. Turn this option off to keep the vertex count fixed while resizing.
- Both options start enabled. Doubling both dimensions roughly quadruples the grid size. At 2,048 vertices per axis, spacing increases to fit the requested area.

Use the **Shape** controls for automatic spacing. Smoothing, erosion and adaptive topology can change detail near the former edges as new neighbors appear. Image masks and heightmaps only contain the data in the source image.

## Terrain Layers

Select a generated terrain in Object Mode and open **N → Terrain → Terrain Layers**. Terrain from 2.31.8 works directly. Start with **Example • 3 Layers** on an empty stack to add ridges, rocky slopes and a plateau. The layers live on the selected object. Changing the base preset keeps the stack.

1. Select the plateau and click **Preview Mask**. In **Blending → Layer Masks → Radial mask**, move **Center X** and **Center Y** in terrain-local coordinates. Adjust **Radius** and soften the boundary with **Fade**. White shows full weight, gray partial weight and black zero. Click **End Mask Preview** to return to the surface material.
2. Use **Add Layer** to insert Warped Noise, Noise, Ridges, Dunes, Plateau, Heightmap, Magic, Voronoi or Wave after the selected row. The eye toggles a layer. **Solo** isolates it over the original terrain. Duplicate a layer to reuse its settings and masks.
3. Use the arrows to change the order. The stack runs from top to bottom after the base heightmap and before thermal erosion, water and shoreline shading. Move a plateau below the rocky detail to level the surface after adding rocks.

**Blending → Blend** determines how a layer changes the current elevation. **Add** and **Subtract** apply relative offsets. **Replace** sets a target elevation. **Maximum** only raises terrain and **Minimum** only lowers it. To carve a lake basin, add a **Plateau**, select **Minimum**, lower **Level** below the water level and adjust the radial mask. **Opacity** controls the strength of the change.

**Layer Masks** combines height and slope ranges, a radius, noise, an image and a **Paint channel** from **Paint & Scatter**. Height and slope use the terrain entering that layer. Enabled masks multiply together. **Invert mask** flips the combined weight before opacity is applied. For example, two half-strength masks give 25% weight at full opacity. A missing image or paint guide prevents the layer from changing the terrain.

For heightmaps and image masks, use **Non-Color** data. The layer reads the red channel. Changing color space affects every use of that image. To use the result in Geometry Nodes, look for a point attribute starting with `tsg_relief_` for each active layer.

### Warped Noise

Choose **Terrain Layers → Add Layer → Warped Noise**. The first layer starts with two 2D fBM textures that drive the X and Y coordinates of a third texture. **Layer → Source** sets the main texture. Each **SubNoise** panel has its own source, seed, detail and transform. Opening or closing a panel has no effect on the terrain.

- Start with **Blending → Blend → Replace** to isolate the new elevation from the base preset. Switch to **Add** to build on the incoming terrain.
- Try **SubNoise 2 • Y → Seed** at 1 instead of 0 to separate the two coordinate patterns. The height range can change substantially. Reduce **Height Multiplier** if the relief gets too strong.
- Increase **Warp Size** for broader forms. A value of 10 uses a domain ten times the shorter terrain side. **Main Scale** changes how densely the main texture samples the warped coordinates. **Transform** moves, rotates or stretches the whole pattern. The transforms inside each SubNoise panel affect just that axis.
- Toggle **Domain Warping** on any Noise, Magic, Voronoi or Wave layer. The layer masks stay in terrain space. Turning off warping returns to direct sampling and leaves the SubNoise settings in place.

**Height Mode** is independent of warping. In **Scaled**, the layer height is (texture value − 0.5) × Height Multiplier × Global Height + Midlevel. Midlevel is an offset in meters. **Auto Height** uses 20% of the shorter terrain side. Switch it off to enter **Global Height** manually. Both settings apply to all Scaled layers on this terrain. Existing scenes use **Classic** and keep their original height settings.

### Blending and modifiers

**Blending** includes Smooth Maximum and Smooth Minimum for rounding the join between two surfaces. **Multiply** uses the layer as a multiplier of incoming height and **Difference** takes the absolute difference. **Mix Factor** multiplies the mask and opacity, including for mask previews and Geo-Scatter.

The **Modifiers** tab processes the selected layer in this order.

1. **Remap Values** maps an input height interval to an output interval and clamps the ends.
2. **Curve** applies a signed power curve. Power 1 keeps the original height. Reference Height sets the magnitude that stays fixed.
3. **Terracing** rounds heights into steps. Softness controls the transition between steps.
4. **Blur** smooths the layer over neighboring grid vertices.
5. **Flatten Area** sets a target layer height inside a circle with a soft edge. Use Replace for a level surface or Add to flatten only the added detail.
6. **Inflate / Deflate** moves the blended surface along its normals using the same mask. Use small distances to avoid folds on steep slopes.

### Procedural textures

Choose a texture from **Add Layer** or change **Source** on a selected layer to keep its masks and blending settings.

| Source | Try it for | Controls |
| --- | --- | --- |
| Noise | Hills, ridges and eroded slopes | Start with **2D → fBM** and **Normalize** for rolling hills. Try **Ridged Multifractal** for sharper peaks. **Lacunarity** controls the frequency ratio between successive levels of detail. |
| Magic | Twisted rock patterns | Adjust **Depth** and **Distortion** to vary the folds. Start with low opacity. |
| Voronoi | Stone cells and cracks | Use **Distance to Edge** with a positive height to leave channels along the cell boundaries. Lower **Randomness** for more regular cells. |
| Wave | Ripples and concentric terraces | Choose **Bands** or **Rings** and a **Sine**, **Saw** or **Triangle** profile. Raise **Distortion** to reveal the detail controls. |

In **Classic** height mode, **Midlevel** is the texture value that gives zero displacement before **Bias**. With **Midlevel** at 0.5 and **Height Multiplier** at 2 m, values from 0 to 1 produce offsets from −2 m to +2 m. Some fractals can go outside this range. Increase **Scale** for finer patterns. Change **Seed** to vary the pattern and use **Transform** to move or rotate it.

With direct sampling in Noise and Voronoi, **1D** samples along the rotated X axis, **2D** samples the flat footprint and **3D** includes incoming terrain height. **4D** uses the seed as the W coordinate. Existing Noise layers retain their original 4D fBM settings.

### Use a terrain layer in Geo-Scatter

1. Select the layer and click **Create Geo-Scatter Mask** below **Preview Mask**, or click the vertex group icon on its row. Preview can stay on or off.
2. On the same terrain in Geo-Scatter, select the displayed name as a density mask. For example, **Plateau 3** creates `GeoScatter_Layer_Plateau_3`. White gives full density, gray reduces it and black excludes it.
3. Edit the layer's masks or **Opacity** to change the weights live. Hiding the layer or isolating another layer with **Solo** sets its weights to zero. A layer with no masks has uniform weight equal to Opacity × Mix Factor.

The name stays fixed when you reorder or rename a layer. Clicking the mask again selects the existing group. A duplicate layer can have its own mask. Click **X** next to the mask to remove the link, or remove the layer to remove its mask.

Like Grass and LowGround, the live generator exposes a vertex group name and a matching point attribute on the evaluated geometry. For tools that need stored vertex weights, **Convert Terrain to Mesh** transfers the weights to the mesh copy.

## Dune Field

In Object Mode, use **Add → Mesh → Dune Field** to create a sand landscape at the 3D cursor. It starts with the original Dune Field 1.0.0 settings of 200 × 200 m, 512 × 512 vertices and 10 m of height scale. Adaptive topology starts off to keep the grid regular.

For an existing generated landscape, choose **Terrain → Styles & Presets → Dune Field**. On older terrain, save a copy and click **Upgrade Terrain** first. The preset keeps both grid dimensions, the resolution and the adaptive topology setting. It sets the height scale to 5% of the shorter side. The standard **Generate Terrain** button still creates Mountains.

- **Shape** controls size, vertex count, height and offset. Set both axes to the same values for a square field.
- **Dune Field** replaces Noise while this preset is active. Adjust **Scale** for dune spacing, **Seed** for a new pattern and **Direction** for wind orientation. Use **Stretch** and **Bend** to shape the ridges, then refine **Crest Smoothness** and **Variation**.
- **Fine Geometry** changes the mesh itself. Increase **Ripples** and adjust **Ripple Scale** for wind marks. Raise **Surface Detail** to break up smooth patches. Start with a low vertex count when testing and increase it for the final shot. A 2048 × 2048 grid exceeds four million vertices before refinement.
- The integrated field supports terrain materials, water, masks, heightmap export and mesh conversion. Objects saved by the separate Dune Field 1.0.0 add-on still expose their original controls in the Terrain sidebar. They retain their original node graph.

## Shape and heightmaps

Adjust the terrain dimensions, noise frequency, detail and seed before adding small features. Use ridges, valleys, terraces and warp to break up regular shapes. Thermal erosion redistributes material on steep slopes. Increasing the number of steps adds computation time.

**Generate Heightmap** maps the elevation image and runoff across the full current **Size X** and **Size Y**, even with **Extend Terrain** on. The base image scales with the terrain. After resizing a river or ridge, regenerate the map to recalculate its guide and widths in meters. **Map size** controls pixel resolution.

For an older terrain with a flat border, use **Heightmap Generator → Fit Heightmap to Terrain** to correct the mapping while keeping the original image, seed and blend settings. The button appears only on affected graphs with an assigned heightmap. Generating or loading a heightmap also corrects the mapping.

Use **Generate Heightmap** to create a height image. Choose a non-color image for height data. Set the zero level and influence, then decide whether the map replaces the base elevation. **Export Heightmap PNG** exports the map. Use **Export Final Terrain** when you need the evaluated terrain instead.

For steep slopes, use the subdivision preview to inspect where extra geometry is needed. Blue indicates the original mesh, turquoise through yellow represent one to three passes, and red through purple represent four or five. A pass that exceeds the vertex budget is skipped. Smoothing changes the shape of the refined slopes. Smooth shading changes only the shading.

## Roads, outcrops and water

Draw a curve over the visible surface or select an existing Bézier, NURBS or Poly curve. Edit its control points to change the route. Adjust the road width, shoulders and falloff, then blend the two road materials. Set **Road Clearance** to keep scattered vegetation away from the surface.

Use a rock outcrop to add a formation to existing terrain. Adjust the wall, base and summit materials independently. For a ridge, draw a curve to guide its shape. Set the water level before tuning beach width, seabed depth and shoreline transitions. The water material and the terrain below it are separate.

### Beach transition

With **Show Water** enabled, open **Custom Material Beach → Coverage & Transitions**. **Width on land** and **Rise above water** set the outer limits of the beach. **Terrain Blend** controls the fraction of each limit that fades into the surrounding material. At 0 the edge is sharp. At 0.5 a 4 m beach starts blending after 2 m on level ground. At 1 the whole beach blends as in earlier versions. **Shallow depth** and the underwater bed remain independent.

### Wet Shoreline

Wet Shoreline works with every terrain preset, including landscapes shaped by a heightmap. Select your terrain, open **Water**, and turn on **Show Water**. Set **Water Level** so the surface intersects the terrain. Expand **Wet Shoreline**, turn on **Enable Wet Shoreline**, and switch to Material Preview or Rendered shading.

The damp band follows the waterline on land and in the shallows. It leaves beach coverage, scatter weights and terrain geometry unchanged. The effect starts off. For an older generator, click **Water → Upgrade Terrain for Wet Shoreline** first. Keep your current preset and water settings. If **Prepare Wet Material** appears, click it once to add the effect to a copy of the active material.

| Control | Effect |
| --- | --- |
| Wetness | Overall strength. Set to zero for a dry comparison. |
| Wet Width | Distance from the waterline in local terrain units before edge variation. |
| Softness | Fraction of the band that fades out. High values give a gradual transition. |
| Edge Variation | Breaks up the drying edge. Zero gives an even band. |
| Patch Size | Size of the irregular patches in local terrain units. |
| Darkening | Reduces the brightness of the existing surface color. |
| Sheen | Reduces roughness most strongly at the waterline. Use a Principled BSDF for reflections. |

For a sandy beach, start with **Wet Width** at 0.85 m and **Softness** at 0.92. Increase **Patch Size** for broader patches. If a narrow shoreline looks angular, increase **Vertices X/Y**. The waterline is sampled where mesh edges cross the water plane, before render-time displacement.

The effect adjusts Principled BSDF and Diffuse BSDF colors and roughness in generated materials and private layer copies. It preserves normal and displacement maps. Other shader types keep their original shading. After editing a source material, click **Apply Materials** to refresh its layers.

## Custom materials

Select a region, add a layer and choose a node material. Later layers cover earlier layers. Use **Solo** to inspect one material across the region, or **Mask Preview** to inspect its coverage. Exit preview and click **Apply Materials** after editing. Manual changes to generated shaders can be lost when layers are rebuilt.

- **Continuous Rock Base** uses the first enabled Rock material at full strength without its own mask. Later layers retain their masks. With a start angle of 30° and a 10° transition, dry slopes reach full rock coverage at 40°.
- **LowGround** controls valley floors. Use **Fit to Terrain**, then adjust **Full Coverage Up To**, **Uphill Fade** and the slope limit. Select **Entire Surface** for a continuous layer within a region.
- Choose height, slope, noise, an attribute or vertex group, distance from an object, or an image channel as the layer mask. Use **Intersect**, **Subtract** or **Union** to combine it with a terrain mask. Check **From**, **To** and **Invert Mask** if coverage looks reversed.
- For steep rock faces, try triplanar projection with tileable textures. Larger texture coordinate multipliers make patterns smaller. Keep original mapping for shaders that require specific UVs or attributes.

### Use a custom material mask in Geo-Scatter

1. Select a layer in **Rock**, **Beach**, **Lowlands**, **LowGround** or **Highlands** and assign a material. **Beach** appears when **Show Water** is on. Existing global layers also support masks.
2. Click **Create Geo-Scatter Mask** below **Preview Mask**, or click the vertex group icon on the layer row. In Geo-Scatter, use the displayed group name as the density mask on the same terrain. A Rock layer using a material called Granite creates `GeoScatter_Mat_Rock_Granite`.
3. Adjust the mask, **Mix Strength** or regional controls. The weights follow **Preview Mask** at the terrain vertices, including **Solo** and continuous bases. Later layers can cover a material without changing its own mask. The separate water plane always has zero weight. Increase grid density for finer transitions.

Click the group name to select it again. **X** removes the group and keeps the material. Copies start without a group. Deleting a layer or replacing its region with a material preset removes its linked masks. Saving a full **Terrain Preset** keeps the live groups. **Convert Terrain to Mesh** transfers the current weights to the mesh copy.

## Save and reuse material presets

1. Apply the materials, open **Material Presets** and choose **Save as New**. Enter a unique name of up to 70 characters without slashes.
2. Select another generated terrain. Choose **Select Set**, pick the saved name and choose **Entire Set** or one region. Disable **Include Region Boundaries** to retain the target height and slope thresholds.
3. Click **Apply Preset**. Use **Ctrl+Z** to undo scene changes. If a distance mask cannot find its center by object name, select the center again.

Saving and overwriting always store the whole set, including layer order, materials, masks and relief settings. Loading an entire set also replaces empty regions and shared mapping. Loading one region preserves the target’s shared mapping. Rock includes scree, Beach includes the seabed, Lowlands includes Ground and Runoff, and Road includes both surfaces and their blend.

Presets leave the terrain shape, seed, resolution, curves, paint data, water level, independent scatter settings and subdivision modifier unchanged. Enable water and outcrops separately. Temporary previews and Solo are excluded.

**Open Folder** opens Blender’s user data directory under `datafiles/terrain_styles/material_presets`. Back up the `.tsg.blend` files there. Removing a set moves it to **Archive**. File operations cannot be undone with scene undo. Save edited images and pack textures before saving a portable set. External images must remain at their original absolute paths.

### Apply a preset to another mesh

Select a mesh in Object Mode and open **Terrain → Material Presets • Mesh**. Choose a set and click **Apply to Selected Mesh**. Repeat after changing parameters. The **TSG • Mesh Materials** modifier preserves the original slots. Each application builds a new copy. Edit its **Set Material** node if needed.

- **Auto Landscape** uses local Z and face slope. A dense mesh gives smoother boundaries. The virtual water level defines a beach band without creating water. Roads, painted areas, outcrops and runoff are excluded.
- **Single Region** applies the first active layer across the object and retains later masks. Legacy A/B pairs use a simplified blend.
- **Single Material** lets you select an individual source material without regional masks.

## Painted layers and vegetation

Use **Edit Painted Mask** to paint weights on the guide, then **Back to Terrain** to inspect the result. Use **Add Asset Scatter** and **Set Scatter Mask** to distribute models. In a custom Geometry Nodes setup, read a float mask with **Named Attribute**, multiply it by the density of **Distribute Points on Faces** and connect the points to **Instance on Points**.

For grass across the whole terrain, open **Geo-Scatter Vertex Groups → Grass • All Dry Land** and click **Preview Mask**. Select `GeoScatter_Grass_All_Dry_Land` in Geo-Scatter. On an older terrain, click **Upgrade Terrain** first.

The mask covers dry terrain at every elevation and slope, including rock. By default, the mask excludes water within the water plane and roads. Moving the road curve or changing the water level updates the mask. **Road Clearance** adds space beyond the road and its feathered edge. Vertices near crossing faces stay clear to prevent grass from spilling onto water or roads. Increase grid resolution for tighter edges. **Convert Terrain to Mesh** copies the current weights.

Use **Water Fade** and **Road Fade** in **Grass • All Dry Land** to increase grass density gradually over a horizontal distance in metres. Both default to 0 for a hard edge. Road Fade starts beyond the road, its feather and **Road Clearance**. Where the bands overlap, the lower density wins. For example, try 2 m at the shore and 0.8 m along roads.

Enable **Exclude Beach** to keep grass off the entire beach, including its blended edge. The boundary follows **Custom Material Beach → Coverage & Transitions**. For a softer edge, turn on **Follow Terrain Blend** as well. Full sand stays clear and grass gradually returns where the terrain shows through. With **Show Water** off, beach exclusion has no effect. Both switches start off.

The original Grass and LowGround masks have independent previews. **Copy from LowGround** copies the selected layer’s height, slope and noise settings once. Later vegetation changes are independent of texture masks. Positive **Rock Overlap** extends vegetation into rock. Negative values leave a gap. Adjust the fade width, noise and waterline clearance to soften edges. Check existing scatter assignments before removing old vertex groups.

## Surface detail and mesh conversion

Bump affects shading. For geometric relief, use Cycles and connect a displacement source. Choose the original shader, a height image or procedural noise. **Relief Limit (%)** uses the shorter tile dimension before the global multiplier. The default is 5%. Zero disables the limit.

Adaptive subdivision settings affect the whole Cycles scene. Try 2–4 px for detailed rocks. Values below 1 px can increase memory use sharply.

Exit mask preview and apply pending materials before using **Convert Terrain to Mesh**. Choose whether to keep relief in the material, bake displacement into vertices or retain adaptive subdivision. Each extra quad subdivision level quadruples the face count. Hide the original to avoid overlapping surfaces. **Back to Generator** hides the copy and restores the editable terrain.

## Source and license

See [Source Code](Source_Code.md) for the complete extension source and [LICENSE.txt](LICENSE.txt) for GPL-3.0-or-later. The terrain, erosion, water and wind effects are procedural approximations.
