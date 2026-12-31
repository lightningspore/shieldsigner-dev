"""Check nominal button motion with only the switch actuator contact exempted."""
from pathlib import Path
import json
import runpy
import numpy as np
import trimesh
from case_variant import out, guided

root=Path(__file__).resolve().parents[1]
c=runpy.run_path(str(root/'enclosure/check_hardware.py'))
parts=c['parts'];hardware=c['hardware'];findings=[]
for name,rest in parts.items():
    if not name.startswith('button'):continue
    x,y=rest.bounds.mean(axis=0)[:2]
    # Exempt only the moving 1.3 x 2.7 mm actuator at its actual rotation.
    moving=[m for m in hardware if np.linalg.norm(m.bounds.mean(0)[:2]-[x,y])<.01
            and np.allclose(m.bounds[:,2],[1.9,2.5],atol=.002) and np.isclose(m.volume,.6*1.3*2.7,atol=.002)]
    assert len(moving)==1, name
    actuator=moving[0].copy()
    actuator.apply_translation(-actuator.bounds.mean(axis=0))
    actuator.apply_scale([1.002,1.002,.252/.6])
    actuator.apply_translation([x,y,2.375])
    samples=[(0,0,stroke) for stroke in np.linspace(0,.40,9)]
    if guided:
        assert abs(rest.bounds[0,2]-2.65)<.001
        # At full press with a lateral shift, the tip must still cover the actuator.
        for dx,dy in ((.25,0),(-.25,0),(0,.25),(0,-.25)):
            assert np.max(np.linalg.norm(moving[0].vertices[:,:2]-[x+dx,y+dy],axis=1))<1.99
            samples.append((dx,dy,.40))
    for dx,dy,stroke in samples:
        button=rest.copy();button.apply_translation([dx,dy,-stroke])
        free=trimesh.boolean.difference([button,actuator],engine='manifold')
        for other,b in [*[(k,v) for k,v in parts.items() if k!=name],*[(f'hardware {i}',m) for i,m in enumerate(hardware)]]:
            if np.any(free.bounds[1]<=b.bounds[0]) or np.any(b.bounds[1]<=free.bounds[0]):continue
            common=trimesh.boolean.intersection([free,b],engine='manifold')
            volume=abs(common.volume) if len(common.faces) else 0
            if volume>.005:findings.append([name,float(stroke),other,volume])
# Calibration analysis is separate from nominal mesh collision checking.
calibration=[]
for height in [2.3,2.5,2.7]:
    gap=(height+.15)-height; available=.40-gap
    assert abs(gap-.15)<1e-9 and abs(available-.25)<1e-9
    calibration.append({'measured_height_mm':height,'tip_z_mm':height+.15,'nominal_actuation_mm':available})
report={'lateral_test_mm':.25 if guided else 0,'calibrated_tip_examples':calibration,'default_tip_z_mm':2.65 if guided else 2.85,'default_may_not_actuate_short_switches':True,'physical_travel_qualification':False,'buttons':8,'sampled_strokes_mm':np.linspace(0,.40,9).tolist(),
        'nominal_switch_travel_mm':.25,'actuator_contact_exception':'native actuator footprint, Z=2.249..2.501 mm only','findings':findings}
(out/'button-motion-check.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2));assert not findings
