// From the pointed end: 1.7, 1.8, 1.9, 2.0, 2.1 mm pilot diameters.
// Same OD as the LCD post. The handle keeps fingertips clear of the driver.
$fn=96;
// Fine strip from the pointed end: 2.10, 2.15, 2.20 mm.
fine=false;
n=fine?1:2;
w=10*n;
difference() {
    union() {
        linear_extrude(1.6)
            polygon([[-w-10,0],[-w-4,-5],[w+5,-5],[w+5,5],[-w-4,5]]);
        for(i=[-n:n]) translate([10*i,0,0]) cylinder(d=5,h=10);
    }
    for(i=[-n:n]) translate([10*i,0,0]) {
        d=fine?2.15+i/20:1.9+i/10;
        translate([0,0,-0.1]) cylinder(d=d,h=10.2);
        translate([0,0,9.6]) cylinder(d1=d,d2=d+0.82,h=0.41);
    }
}
