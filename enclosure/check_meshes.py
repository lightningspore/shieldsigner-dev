"""Check exported print orientations; this does not certify component fit.

mise exec uv -- uv run --with trimesh --with networkx enclosure/check_meshes.py
"""
import json
import trimesh
import numpy as np

from case_variant import self_tap, one_screw, out
results = {}
extras = ("lcd-post", "test-shim") if self_tap else ()
for name in ("base", "bezel", "button", "retainer-left", "retainer-right", "camera-tray", "camera-clamp", "service-cover", "button-fit-coupon") + extras:
    mesh = trimesh.load(out / f"{name}.stl", force="mesh")
    assert mesh.is_watertight, f"{name}: open mesh"
    assert mesh.is_winding_consistent, f"{name}: inconsistent winding"
    assert len(mesh.split()) == 1, f"{name}: disconnected solids"
    assert abs(mesh.bounds[0, 2]) < 0.001, f"{name}: bottom is not Z=0"
    assert all(mesh.extents[:2] < 248), f"{name}: exceeds 256 mm bed with margins"
    if name == "lcd-post":
        assert np.allclose(mesh.extents, [5,5,12])
        for z,diameter in [(0,2.95),(.4,2.15),(11.6,2.15),(12,2.95)]:
            ring = mesh.vertices[np.isclose(mesh.vertices[:,2],z),:2]
            assert np.isclose(2*np.linalg.norm(ring,axis=1).min(),diameter,atol=.001)
    if name == "base":
        assert np.allclose(mesh.extents, [176,82,47 if one_screw else 23.8]), "Unexpected base dimensions"
    assert mesh.volume > 0
    steep = (mesh.face_normals[:,2] < -np.sin(np.deg2rad(45.2))) & (mesh.triangles_center[:,2] > .21)
    unsupported_area = float(mesh.area_faces[steep].sum())
    if one_screw and name == "base":
        # Only the three stepped bridge roofs in the driver wells may be flat.
        centers = mesh.triangles_center[steep]
        assert np.allclose(mesh.face_normals[steep,2], -1)
        assert np.all(np.isclose(centers[:,2,None], [24.8,25,25.2],atol=.001).any(axis=1))
        mounts = np.array([[47.25,23.9],[-35.25,-23.9],[47.25,-23.9]])
        distances = np.linalg.norm(centers[:,None,:2] - mounts, axis=2)
        assert np.all(distances.min(axis=1) <= 3.001)
        assert abs(unsupported_area - 3*np.pi*(3**2-(1.2 if self_tap else 1.4)**2)) < .1
    else:
        assert unsupported_area < .01, f"{name}: downward faces steeper than 45 degrees above first layer"
    results[name] = {"bounds": mesh.bounds.tolist(), "volume_mm3": mesh.volume,
                     "watertight": True, "connected_bodies": 1,
                     "steep_downward_area_above_first_layer_mm2":unsupported_area}
target = out / "mesh-check.json"
target.write_text(json.dumps(results, indent=2) + "\n")
print(target.read_text())
