// Four temporary HOTHMI height gauges, in mm. Pilot holes are unthreaded.
// Check height and fit only. Use threaded hardware for final assembly.
$fn = 96;
for (x = [-5,5], y = [-5,5])
    translate([x,y,0]) difference() {
        cylinder(d=5, h=12);
        translate([0,0,-0.1]) cylinder(d=2.1, h=12.2);
    }
