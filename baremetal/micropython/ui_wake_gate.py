# SPDX-License-Identifier: MIT
# Exercise both USB shutdown (blank) and a direct screen replacement.
import ui, gc

ui.init()
home = '{"top_nav":{"title":"Home"},"button_list":["Scan","Seeds","Tools","Settings"]}'
for i in range(8):
    ui.render('main_menu_screen', home)
    ui.overlays(0, 120000)
    ui.overlays(1)
    assert ui.overlays(4)
    if i % 2:
        ui.blank()
        assert not ui.overlays(4) and not any(ui.framebuffer())
    ui.render('main_menu_screen', home)
    assert not ui.overlays(4)
    for key in (19, 10):
        ui.key(key, True)
        ui.key(key, False)
    assert ui.event()[:2] == (1, 1)
    gc.collect()
    if i == 2:
        baseline = ui.status()['heap_bytes']
    if i > 2:
        assert ui.status()['heap_bytes'] == baseline
print('@@PASS ui-wake-home')
