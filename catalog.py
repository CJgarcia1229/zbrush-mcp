"""Allowed palette operations. Each group becomes a typed MCP tool."""

groups = {
    "subtool_action": (
        "Tool:SubTool",
        "Copy|Paste|Duplicate|Move Up|Move Down|MergeDown|Delete|Split Hidden|Groups Split",
    ),
    "mask": (
        "Tool:Masking",
        "Clear|Inverse|BlurMask|SharpenMask|GrowMask|ShrinkMask|Mask All|Mask By Cavity",
    ),
    "mesh_visibility": ("Tool:Visibility", "ShowPt|HidePt|Grow|Shrink"),
    "polygroups": ("Tool:Polygroups", "Auto Groups|Group Visible|Group Masked"),
    "geometry": (
        "Tool:Geometry",
        "Divide|Lower Res|Higher Res|Del Lower|Del Higher|Reconstruct Subdiv|ZRemesher",
    ),
    "uv_map": ("Tool:UV Map", "AUVTiles|GUVTiles|Unwrap|Uvp"),
    "texture_map": (
        "Tool:Texture Map",
        "New From Polypaint|Clone Txtr|New Texture|New From UV Map|New From Masking",
    ),
    "polypaint": ("Tool:Polypaint", "Polypaint From Texture|Polypaint From Polygroups"),
    "normal_map": ("Tool:Normal Map", "Create NormalMap|Clone NM"),
    "displacement_map": ("Tool:Displacement Map", "Create DispMap|Clone Disp"),
    "deform": ("Tool:Deformation", "Mirror|Unify"),
    "brush": ("Brush", "Standard|Move|Paint|DamStandard"),
    "stroke_type": ("Stroke", "FreeHand|Dots"),
    "history": ("Edit:Tool", "Undo|Redo"),
    "frame": ("Transform", "Fit"),
}
switches = [
    "Transform:Solo",
    "Transform:Draw Polyframe",
    "Transform:Activate Symmetry",
    "Tool:Masking:ViewMask",
    "Tool:Polypaint:Colorize",
    "Tool:Texture Map:Texture On",
    "Tool:Texture Map:Transparent",
    "Draw:Rgb",
    "Draw:Mrgb",
    "Draw:M",
    "Draw:Zadd",
    "Draw:Zsub",
]
sliders = [
    "Draw:Draw Size",
    "Draw:Rgb Intensity",
    "Draw:Z Intensity",
    "Draw:Focal Shift",
    "Tool:Geometry:SDiv",
    "Tool:UV Map:UV Map Size",
    "Tool:Deformation:Inflate",
    "Tool:Deformation:Polish",
] + ["Tool:Geometry:" + axis + " " + k for axis in "XYZ" for k in ("Position", "Size")]
danger = {
    "MergeDown",
    "Delete",
    "Groups Split",
    "Del Lower",
    "Del Higher",
    "ZRemesher",
    "AUVTiles",
    "GUVTiles",
    "Unwrap",
    "Uvp",
    "Polypaint From Texture",
    "Polypaint From Polygroups",
    "New From Polypaint",
    "New Texture",
    "New From UV Map",
    "New From Masking",
}
