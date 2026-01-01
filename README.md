# ZBrush MCP

Inspect and edit an open ZBrush sculpt from an MCP client. The server runs locally on **Windows** or **Linux with Wine**. A small Python bridge executes named commands on the ZBrush UI thread. You can keep using other apps while it works.

The bridge does not launch ZBrush, move the desktop pointer, send desktop keystrokes or require a copy of your project. ZBrush can still change its own selection, view, palettes and tool clipboard. Let one person or agent edit the sculpt at a time.

[Install](#install) · [Blender panel](#manual-transfer-and-zremesher) · [Windows vs. Linux](#windows-vs-linux-with-wine)

## MCP in action

> Paint the recessed details in gold on a teal duplicate. Turn the cavity mask into a PolyGroup, run ZRemesher and zoom in to check the edge flow. Try Inflate, then undo it.

![ZBrush canvas and MCP calls showing a two-color cavity mask workflow, PolyGroups, ZRemesher, PolyFrame, Inflate and Undo](docs/benchmarks/mcp-session.gif)

A Python MCP client drove ZBrush 2026.2 on Windows using the bundled DemoHead. The 39 frames are cropped from `viewport()` responses. The call summaries sit beside the canvas, and playback is paced for reading.

- **Paint** · `fill_polypaint` laid down teal. `mask` applied **Mask By Cavity** and **Inverse** so the second fill reached the grooves. Clearing the mask revealed the gold detail.
- **Topology** · The client rebuilt the cavity mask, grouped it and enabled **Draw Polyframe** through `set_switch`. On the duplicate, `geometry` removed lower subdivisions and ran ZRemesher. The mesh went from **56,952 to 10,926 faces**. The two-color paint belongs to the pre-remesh mesh.
- **Verification** · After `set_slider` applied Inflate at +6, `history` undid it. The canvas matched the pre-Inflate capture byte for byte. The client then reselected the original, reset the drawing color and reproduced its starting views at two angles.

## Blender integration

**Run ZRemesher from Blender.** Select a mesh, set a polygon target and click **ZRemesh**. The bridge sends the mesh to ZBrush and brings the result back into Blender, keeping the original available in the Outliner.

![DemoHead before and after ZRemesher, reduced from 56,952 faces to 1,085 with a median round trip of 9.91 seconds](docs/benchmarks/head.png)

## What you can do

| Task | Tools |
| --- | --- |
| Check the session and inspect a sculpt | `status`, `scene`, `inventory`, `mesh_info`, `inspect_controls`, `viewport` |
| Manage subtools and visibility | `scan_names`, `select_subtool`, `visibility`, `rename_root`, `subtool_action` |
| Send meshes to Blender and back | `blender_status`, `send_to_blender`, `pull_from_blender` |
| Exchange assets and save projects | `import_subtool`, `export_subtool`, `save_as` |
| Work with color, UVs and maps | `set_color`, `fill_polypaint`, `polypaint`, `uv_map`, `assign_texture`, `texture_map`, `export_texture`, `normal_map`, `displacement_map` |
| Sculpt and modify geometry | `brush`, `stroke_type`, `canvas_stroke`, `geometry`, `deform`, `mask`, `mesh_visibility`, `polygroups`, `history` |
| Adjust the view and controls | `frame`, `set_view`, `set_slider`, `set_switch` |

## Manual transfer and ZRemesher

After installing the bridge below, run `uv run --frozen python install_panel.py 5.3` for Blender 5.3. Substitute your major and minor version if needed. The command prints the startup file to remove to uninstall the panel. Open Blender and ZBrush with the bridge loaded. No agent or running MCP client is required. Use one Blender window per checkout.

In the **Blender 3D Viewport**, press **N → ZBrush** in Object Mode. In **ZBrush**, open **Zplugin → Blender Link**.

| Blender | ZBrush | Result |
| --- | --- | --- |
| Get from ZBrush | Send to Blender | Copy the current subdivision into a new linked collection. |
| Send Selected to ZBrush | Get Selected | Combine selected visible meshes into a new subtool and keep the source visible. |
| Return Linked Collection | Get from Blender | Return all visible meshes in the latest linked collection. Keep the original subtool selected at the sent subdivision. The bridge hides it after verification. |

For **ZRemesh**, select one active Blender mesh and set the target in thousands (1.2 means about 1,200 polygons), Adaptive Size, Adapt, Detect Edges and Freeze Border. Closed meshes have no open border to freeze. Click **ZRemesh** once. The bridge exports evaluated geometry, runs the actual ZBrush operation on a separate tool, restores the prior tool and imports a new Blender object. It hides the original in the current view layer. Unhide it in the Outliner to compare. A scratch tool may remain in the ZBrush tool picker. This workflow preserves placement but changes topology and can slightly change the surface. The target is approximate.

Watch the Blender panel for completion or errors. Keep both apps open, stay in Object Mode and leave the source selection, scene and tool alone during a transfer. Blender waits asynchronously while ZBrush processes the mesh. A heavy remesh can occupy ZBrush for some time. If the selection changes, check the exchange folder for the result before retrying.

## ZRemesher benchmarks

### Windows vs. Linux with Wine

Both machines ran Blender 5.3 and ZBrush 2026 with the same input meshes and a target of 1,200 faces. The remesh times include export from Blender, processing in ZBrush and reimport into Blender. Both apps were open before timing began.

| Operation | Native Windows | Linux with Wine |
| --- | ---: | ---: |
| Remesh ellipsoid · 5,120 triangles | 1.305 s | 2.5 s and 2.1 s |
| Remesh DemoHead · 56,952 faces | 9.907 s | 22.6 s |
| Fetch DemoHead from ZBrush | 1.010 s | 1.1 s |
| Return remeshed DemoHead to ZBrush | 2.230 s | 2.4 s |

Windows values are medians of three runs except for the single return. The Wine column shows every recorded run, rounded to tenths of a second. Both systems produced 1,090 quads on the ellipsoid. Wine returned 1,078 quads on DemoHead, within the Windows range of 1,060–1,085 faces.

**Different hardware limits the comparison.** Windows ran on a Core i9-12900KF and Linux on a Core i7-9700F with a custom Wine 11.20 build. The timings describe these two setups. They cannot isolate Wine overhead. Both used Adaptive Size 33, Adapt off and Detect Edges on. Wine requested Freeze Border, which ZBrush disables on closed meshes.

[Windows samples (CSV)](docs/benchmarks/timings.csv) · [Wine samples (CSV)](docs/benchmarks/wine-timings.csv)

### Windows topology results

| Trefoil · 88.5% fewer faces | Ellipsoid · 78.7% fewer faces |
| --- | --- |
| ![Trefoil knot before and after remeshing, from 19,200 faces to 2,212 quads](docs/benchmarks/knot.png) | ![Ellipsoid before and after remeshing, from 5,120 triangles to 1,090 quads](docs/benchmarks/sphere.png) |

All nine Windows remesh runs completed. Each comparison shows the third run from the same camera angle before and after remeshing. **Median and range** cover all three runs per mesh, from clicking ZRemesh through reimport in Blender. Both apps were already open.

| Mesh | Input faces | Target | Run 3 faces | Reduction | Median | Range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DemoHead | 56,952 | 1,200 | 1,085 | 98.1% | 9.907 s | 9.898–10.111 s |
| Trefoil | 19,200 | 2,400 | 2,212 | 88.5% | 1.401 s | 1.372–1.634 s |
| Ellipsoid | 5,120 | 1,200 | 1,090 | 78.7% | 1.305 s | 1.234–1.438 s |

DemoHead returned 1,079, 1,060 and 1,085 faces across the three runs. The third result contained 1,084 quads and one non-quad face. Fetching the original from ZBrush took an additional **1.01 s** (median of three). Returning the result as a new ZBrush subtool took **2.23 s** (one run).

**Test setup** — Native Windows, Intel Core i9-12900KF, Blender 5.3, ZBrush 2026 and bridge `5409c09`. Adaptive Size was 33, Detect Edges was on, and Adapt and Freeze Border were off. Timings include file transfers and processing, with completion checked every 25 ms.

## Blender round trip with an agent

1. Open the sculpt and select the subtool and subdivision you want. Ask the agent to send it to Blender. The agent reads `scene` and calls `send_to_blender(expected_id=…, launch=true)`. This can open a new Blender window and scene. The server checks `ZBMCP_BLENDER` first, then PATH. On Windows it also checks versioned Blender Foundation folders in Program Files and chooses the newest numbered version. On Linux it also checks `/usr/local/bin`, `/usr/bin` and `/snap/bin`. Set `ZBMCP_BLENDER` to an absolute executable path to choose a specific installation.
2. Work in the newly active **ZBrush** collection. Add meshes to it, move them, rotate them or use modifiers. Leave the imported mesh visible if you want to include it. Only visible meshes in that collection and its children come back. Switch to Object Mode before pulling.
3. Ask the agent to pull the edit back. Keep the original subtool selected at the same subdivision. With your approval, `pull_from_blender(expected_id=…, confirm=true)` creates a new subtool, checks the vertex and face counts, bounds and export settings, then hides the original. The returned mesh becomes active. Send it again for another round.

For **an existing Blender window**, open `blender_listener.py` from this checkout in Blender's Text Editor and run it once. Use `blender_status` to check the connection. Keep one listener per checkout. Resend after changing files or restarting Blender. Without the startup hook, run the script again after a restart. Only the latest send can be pulled. Sending again hides previous transfer collections from that session in the current view layer. The listener uses a local timer and files. It opens no network port.

The link uses OBJ with matching axes, world transforms, evaluated modifiers and no automatic fitting. Keep the numeric coordinates unchanged to preserve placement. Polygons with over four sides are triangulated on temporary Blender objects. All returned parts become **one mesh at one subdivision level**. Preserve the original for paint, layers, polygroups, materials, textures and subdivision history. OBJ may change UV seams, vertex order and precision. This is a geometry workflow. It does not synchronize shaders, lighting, animation or instances.

Keep the source unchanged between send and pull. The checks cannot detect every edit with the same bounds and vertex count. If an import fails, inspect both subtools before retrying. A partial duplicate can remain. Files including OBJ sidecars stay in `.local/exchange/blender` for inspection. Clear them only after the transfer ends and both programs stop using them. Treat the folder as private. Never commit it.

Verified with Blender 5.3 and ZBrush 2026 on native Windows and Linux with Wine. Two consecutive round trips on each platform covered a rotated, scaled mesh with a bevel modifier and a second addition with nine-sided caps.

## Compatibility

Use the Windows edition of ZBrush with Python scripting enabled, English palette names, Git and [uv](https://docs.astral.sh/uv/). Development targeted ZBrush 2026.2. The MCP server uses a separate Python environment. The plugin uses the interpreter built into ZBrush.

- **Linux with Wine** uses the default Wine mapping of the Linux filesystem root to the Z drive. Only the optional window source needs X11 or XWayland and a valid DISPLAY in the MCP client environment.
- **Native Windows** uses drive paths, Windows file locking and window capture by process ID. Native ZBrush 2026.2 was tested with the bundled DemoHead project for connection, inventory, mesh inspection, duplication, OBJ export and deletion. The [MCP showcase](#mcp-in-action) also exercised canvas capture, masking, painting, grouping, remeshing and undo on Windows.
- The original Wine integration exercised all 36 tools on a disposable sculpt. The portable server was also checked against a running Wine session for inspection and capture. Test your setup on a disposable sculpt before allowing edits.

## Install

Download the source ZIP from the Code menu or clone this repository. Open a terminal in the extracted repository under your home directory. Avoid network shares and cloud-synced directories. On Windows, use a normal PowerShell window as the same user who runs ZBrush. Elevated setup can leave the queue inaccessible. On Linux use a shell as your regular user.

```sh
uv sync --frozen --python 3.13
uv run --frozen python configure.py
```

1. If ZBrush is closed on Windows, run `uv run --frozen python launch_windows.py "C:\Program Files\Maxon ZBrush 2026\ZBrush.exe"` with your installed path. The launcher sets the plugin path for this process only. If ZBrush is already open or you use Wine, choose **ZScript → Python Scripting → Load** and open the printed path to `.local/plugin/bridge.py`. On Wine, paste the printed Windows path directly into the file dialog.
2. Open a test sculpt. Run `uv run --frozen python verify.py` from the checkout. It checks the active selection against the inventory without cycling through subtools.
3. Merge the generated entry from `.local/mcp.json` into your MCP client's server configuration. Keep any existing entries. For clients that use a different format, copy the generated command and arguments into their stdio settings. Reconnect the client and look for the **zbrush** tools.
4. Optionally set `ZBRUSH_PLUGIN_PATH` in the ZBrush launch environment to the printed plugin directory for future launches. Preserve any existing plugin paths. Keep one ZBrush instance per checkout.

Run configure again if you relocate the checkout or recreate its environment. Keep the repository in place while using the bridge.

## First requests

> Read the scene and inventory. Report the active subtool, subdivision level, folder visibility and Solo state. Leave the selection alone.

> Export the selected subtool as a new ZTL in the private exchange folder. Verify the output size and restore the original selection.

> Check whether the active mesh has UVs before baking its polypaint to a new PNG. Ask before changing existing UVs or maps.

The CLI uses the same tool definitions and validation as the server.

```sh
uv run --frozen python cli.py list
uv run --frozen python cli.py status
uv run --frozen python cli.py scene
uv run --frozen python cli.py schema import_subtool
```

## Editing safely

- Start with `scene` and `inventory`. Pass the current selection ID as `expected_id` for edits. Refresh it when selection changes. IDs cannot detect a geometry change on the same subtool. Review the target before using `confirm=true`.
- `inventory` leaves selection untouched. `scan_names` visits each subtool and restores the selection, which can expand folders. `rename_root` only supports index zero.
- Use absolute paths inside this checkout’s private `.local/exchange` directory. Put only trusted assets there. Output files must be new. Use an empty directory for OBJ sidecars. OBJ uses the current geometry. Single-subtool ZTL export uses a temporary tool and replaces the internal subtool clipboard. Import appends one OBJ or one indexed ZTL subtool and can leave a source tool in the palette. Save As changes the active save target.
- Texture assignment uses the native picker. Give new images a unique simple filename stem. Paint fills change RGB settings and turn off the palette texture. For smoothing use `canvas_stroke` with `smooth=true`. Points are canvas coordinates, which differ from screenshot pixels.
- Capture is off by default. Set `ZBMCP_ALLOW_VIEWPORT=1` in a trusted MCP server environment before startup. Both sources can expose private artwork. Leave capture disabled for private sessions.
- `viewport()` now returns the composited ZBrush document without palettes. Each call runs **Document → Export** on the UI thread, reads a temporary PSD under `.local/exchange` and removes it after decoding. This captures the whole document regardless of window zoom. A smaller requested JPEG width still requires a full document export.
- `viewport(source="window")` includes the UI. Use it only to inspect palettes. It can show a stale frame even after the sculpt changes. Keep one visible main window at least 960 × 600. A failed canvas export never falls back to window or desktop capture.

## Privacy and recovery

The control inspector accepts only known sculpting controls. The MCP can report tool names and paths for exchanged assets. An agent with independent shell, file or desktop access can operate outside these restrictions. Use a separate OS account with only the required assets for stronger isolation.

The stdio server uses a private file queue under `.local/queue` with no network listener. The MCP client and model you choose can receive project details, paths and screenshots. Only connect trusted clients. Use OS permissions to protect the checkout and queue. The plugin runs local Python code from the checkout on each request. Review changes before updating, close the app before replacing bridge code and never share generated files, queue contents or unredacted logs.

If a request times out, check the sculpt, `status`, any dialogs and `.local/queue/bridge.log` before retrying. A timed-out edit may already have happened. Never remove a pending job during a live session. After a crash, verify ZBrush is fully closed, move the old queue aside, then rerun configure and reload the bridge.

To uninstall, remove the client entry and any launch environment setting you added. Exit ZBrush before removing the checkout.

## Tests

Run `uv run --frozen python -m unittest -v`. The suite uses temporary folders to test file boundaries, concurrency, request delivery, MCP discovery and argument validation. On Windows it also exercises the generated loader and a real Win32 timer with a simulated command module. No ZBrush installation is needed for the unit tests.

This independent project does not include ZBrush, the Maxon SDK, sample models, personal agent skills or machine configuration.

## License

[MIT](LICENSE) covers this repository. ZBrush is distributed separately by Maxon.
