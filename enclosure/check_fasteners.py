"""Allow explicit threaded engagement volumes, then reject all other collisions."""
from pathlib import Path
import json
import runpy
import numpy as np
import trimesh
from case_variant import one_screw, out

root=Path(__file__).resolve().parents[1]
context=runpy.run_path(str(root/'enclosure/check_hardware.py'))
parts=context['parts'];hardware=context['hardware']
fasteners=runpy.run_path(str(root/'enclosure/fasteners.py'))
cylinder=fasteners['cylinder']
if one_screw:
    screws,zones=fasteners['common_screws']()
else:
    screws=fasteners['assembly']()
findings=[];engagements=[]
for name,screw in screws.items():
    x,y=screw.bounds.mean(axis=0)[:2]
    if one_screw:z0,z1,d=zones[name]
    elif name.startswith('Closure'):z0,z1,d=-9,.4,2.5
    elif name.startswith('Retainer'):z0,z1,d=16.80,20.15,2
    elif name.startswith('Camera'):z0,z1,d=-19.8,-13.8,2
    elif name.startswith('Service'):z0,z1,d=-23.4,-19.4,2
    elif name.startswith('LCD top'):z0,z1,d=9.6,12,2.5
    elif name.startswith('Carrier underside'):z0,z1,d=0,2.4,2.5
    elif name.startswith('Base'):z0,z1,d=0,6.6,2.5
    else:raise AssertionError(name)
    # Only the shaft's intentional thread engagement is exempted. Heads and
    # all geometry outside this small cylinder remain in the collision test.
    free=trimesh.boolean.difference([screw,cylinder(d+.002,z0-.001,z1+.001,x,y)],engine='manifold')
    engagements.append({'screw':name,'nominal_thread_zone_mm':[z0,z1]})
    for other,b in [*parts.items(),*[(f'hardware {i}',m) for i,m in enumerate(hardware)]]:
        if np.any(free.bounds[1]<=b.bounds[0]) or np.any(b.bounds[1]<=free.bounds[0]):continue
        common=trimesh.boolean.intersection([free,b],engine='manifold')
        volume=abs(common.volume) if len(common.faces) else 0
        if volume>.005:findings.append([name,other,volume])
if one_screw:
    # Reserve 5.5 mm across corners (4.7 mm across flats gives 5.43 mm).
    # Ignore only the four original 5 mm spacer envelopes being replaced.
    for x in (-35.25,47.25):
        for y in (-23.9,23.9):
            body=cylinder(5.5,0,12,x,y)
            old=[m for m in hardware if np.allclose(m.bounds,[[x-2.5,y-2.5,0],[x+2.5,y+2.5,12]],atol=.005)]
            assert len(old)==1, 'Expected one nominal spacer per LCD mount'
            for mesh in [*hardware,*parts.values()]:
                if mesh is old[0] or np.any(mesh.bounds[1]<=body.bounds[0]) or np.any(mesh.bounds[0]>=body.bounds[1]):
                    continue
                common=trimesh.boolean.intersection([mesh,body],engine='manifold')
                assert abs(common.volume)<.001, ('Hex spacer obstruction',x,y,mesh.bounds)
            if (x,y)!=(-35.25,23.9):
                driver=cylinder(5.8,-32,-3.61,x,y)
                for mesh in parts.values():
                    if np.any(mesh.bounds[1]<=driver.bounds[0]) or np.any(mesh.bounds[0]>=driver.bounds[1]):
                        continue
                    assert abs(trimesh.boolean.intersection([driver,mesh],engine='manifold').volume)<.001, 'Blocked screw well'
report={'screws':len(screws),'thread_engagements':engagements,'findings':findings}
if one_screw:
    report.update(spacer_envelope_diameter_mm=5.5,driver_wells_checked=3,driver_diameter_mm=5.8)
(out/'fastener-check.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2));assert not findings,'Fastener interference'
