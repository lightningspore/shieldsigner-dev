// Print with the flat bezel-facing side down and the guide tubes pointing up.
// The original plate uses M2 screws. The +5 mm plate uses M2.5 x 6 screws.
use <case.scad>
$fn=96;
render_part="retainer-right";
legacy=false;
self_tap=false;
button_switch_height=2.5;
assert(button_switch_height>=2.3 && button_switch_height<=2.7);
centers=[[-70.02,0],[-59.53,10.494],[-59.53,0],[-59.53,-10.426],
         [-49.08,0],[58.88,10.284],[58.88,0.014],[58.88,-10.316]];
mounts=[[-67.2,7.7],[-67.2,-7.7],[-51.8,7.7],[66.5,7],[66.5,-7]];
guide_end=5.2;
guide_id=4.6;
module guided_retainer(left) {
    indices=left?[0,1,2,3,4]:[5,6,7];
    floor=legacy?15.15:14;
    difference() {
        union() {
            retainer_assembled(left);
            if(!legacy) translate([0,0,-1.15]) retainer_assembled(left);
            for(i=indices) {
                p=centers[i];
                bore(p[0],p[1],guide_end,floor-guide_end+0.1,7.2);
            }
        }
        if(!legacy) for(p=mounts) bore(p[0],p[1],13.99,2.82,self_tap?2.4:2.8);
        for(i=indices) {
            p=centers[i];
            bore(p[0],p[1],guide_end-0.01,12,guide_id);
            // Relieve the bed-side edge against first-layer bulge.
            translate([p[0],p[1],16.5]) cylinder(h=0.31,d1=guide_id,d2=guide_id+0.62);
        }
    }
}
if(render_part=="button") {
    // Keep the stock cap and flange, replace the tiny tip with a flat shaft.
    tip=button_switch_height+0.15;
    translate([0,0,22]) rotate([180,0,0]) union() {
        bore(0,0,tip,17.21-tip,4);
        translate([0,0,17.2]) cylinder(h=1.2,d1=9,d2=6.8);
        bore(0,0,18.39,3.61,6.8);
    }
} else if(render_part=="retainer-left" || render_part=="retainer-right") {
    left=render_part=="retainer-left";
    translate([left?59.53:-62,0,16.8]) rotate([180,0,0]) guided_retainer(left);
} else assert(false,"Unknown button part");
