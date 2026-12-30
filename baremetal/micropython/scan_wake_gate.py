# SPDX-License-Identifier: MIT
# Switch directly from a managed saver to the native scanner before the
# timer dispatch can run. Public synthetic NV12, no wallet data.
import ui, time, machine, gc

ui.init()
ui.overlays(2)
ui.overlays(5)
for iteration in range(4):
    ui.render(
        'main_menu_screen',
        '{"top_nav":{"title":"Home"},"button_list":["Scan","Seeds","Tools","Settings"]}',
    )
    ui.overlays(0, 120000)
    ui.overlays(1)
    assert ui.overlays(4)
    ui.tick()
    ui.overlays(0, 0)
    assert not ui.overlays(4)
    ui.scan_begin('Test')
    try:
        ui.scan_frame(bytes([128]) * 460800)
        time.sleep_ms(150)
        ui.tick()
        assert ui.scan_state()['active'] and not ui.overlays(4)
    finally:
        ui.scan_end()
    assert not any(ui.framebuffer())
    gc.collect()
    if iteration == 1:
        baseline = ui.status()['heap_bytes']
    if iteration > 1:
        assert ui.status()['heap_bytes'] == baseline
print('@@PASS scan-wake-and-teardown', machine.console_status())
