// +5 mm Mini case with M2.5 x 6 pan heads throughout. Use mise run
// enclosure:one-screw. Global -D overrides also apply inside case.scad.
use <case.scad>
$fn=96;
assert(floor_z==-28.4 && camera_front_z==-17.6 && camera_screw_pitch==31
       && closure_x==[-83.6,83.6], "Run mise run enclosure:one-screw");
mounts=[[47.25,23.9],[-35.25,-23.9],[47.25,-23.9]];
retainers=[[-67.2,7.7],[-67.2,-7.7],[-51.8,7.7],[66.5,7],[66.5,-7]];
self_tap=false;
// M2 pan-head fit from the printed pilot strip. Keep M2.5 independent.
m2_pilot=2.15;
pilot=self_tap?m2_pilot:2.1;
module lead(x,y,z,up=true) {
    if(self_tap) translate([x,y,z]) rotate([up?0:180,0,0])
        translate([0,0,-0.4]) cylinder(d1=pilot,d2=pilot+0.82,h=0.41);
}
clearance=self_tap?2.4:2.8;

// Two straight bridge layers over a 6 mm driver well, at 0.20 mm layers.
// The screw bears on the two flats. The round hole begins above the square.
module driver_well() {
    bore(0,0,-28.41,24.81,6);
    intersection() {
        bore(0,0,-3.61,0.21,6);
        translate([-3,-clearance/2,-3.61]) cube([6,clearance,0.21]);
    }
    translate([-clearance/2,-clearance/2,-3.41]) cube([clearance,clearance,0.21]);
    bore(0,0,-3.21,1.64,clearance);
}
module deep_base() {
    difference() {
        union() {
            base_assembled();
            for(p=mounts) translate([p[0],p[1],0]) {
                // Narrow to the original 5 mm PCB contact face.
                cylinder_start=-26.01;
                bore(0,0,cylinder_start,-3.59-cylinder_start,9.04);
                translate([0,0,-3.61]) cylinder(h=2.01,d1=9.02,d2=5);
            }
            // Closure posts meet the inside of the face, through bezel sockets.
            for(x=closure_x) bore(x,0,-12,30.6,5.6);
            // Register the tray on four pilots for more thread engagement.
            for(x=[-15.5,15.5],y=[-15.5,15.5])
                bore(7+x,17+y,-18.81,1.61,4);
        }
        translate([-43,16,-25]) cube([18,32,26]);
        // Flat on the H703 pillar leaves 0.68 mm to the carrier USB shell.
        translate([-41,-36,-7]) cube([12,8.35,6]);
        for(p=mounts) translate([p[0],p[1],0]) driver_well();
        for(x=closure_x) {
            bore(x,0,13.8,4.81,pilot);
            lead(x,0,18.6);
        }
        for(x=[-15.5,15.5],y=[-15.5,15.5]) {
            bore(7+x,17+y,-22,4.81,pilot);
            lead(7+x,17+y,-17.2);
        }
        for(x=[-14,14],y=[-14,14]) {
            bore(-34+x,22+y,-28.41,5.20,pilot);
            lead(-34+x,22+y,-28.4,false);
            translate([-34+x,22+y,-23.21]) cylinder(h=pilot/2+0.01,d1=pilot,d2=0);
        }
    }
}
module front() {
    difference() {
        union() {
            bezel_assembled();
            // Restore flat bearing faces in place of the old countersinks.
            for(x=closure_x) bore(x,0,18.6,2.4,5.6);
        }
        for(x=closure_x) {
            bore(x,0,-1.61,20.21,6.4);
            bore(x,0,18.59,2.42,clearance);
        }
        for(p=retainers) {
            bore(p[0],p[1],16.7,3.7,pilot);
            lead(p[0],p[1],16.8,false);
        }
    }
}
module camera(clamp) {
    difference() {
        translate([-18.5,-18.5,0]) cube([37,37,clamp?1.6:2.4]);
        translate([-11,-11,-0.01]) cube([22,22,3]);
        translate([-8,10,-0.01]) cube([16,10,3]);
        if(!clamp) translate([-13.3,-13.3,1.2]) cube([26.6,26.6,1.21]);
        for(x=[-15.5,15.5],y=[-15.5,15.5]) bore(x,y,-0.01,3,clamp?clearance:4.6);
    }
}
if(render_part=="base") translate([0,0,-floor_z]) deep_base();
else if(render_part=="bezel") translate([0,0,21]) rotate([180,0,0]) front();
else if(render_part=="camera-tray") camera(false);
else if(render_part=="camera-clamp") camera(true);
else if(render_part=="service-cover") difference() {
    translate([-17,-17,0]) cube([34,34,2]);
    for(x=[-14,14],y=[-14,14]) bore(x,y,-0.01,2.02,clearance);
}
else if(self_tap && render_part=="lcd-post") difference() {
    cylinder(d=5,h=12);
    bore(0,0,-0.1,12.2,pilot);
    lead(0,0,0,false);
    lead(0,0,12);
}
else if(self_tap && render_part=="test-shim") difference() {
    cylinder(d=10,h=1.6);
    bore(0,0,-0.1,1.8,2.8);
}
else assert(false,"Unknown one-screw part");
