# SPDX-License-Identifier: MIT
include('$(PORT_DIR)/manifest.py')
freeze('$(PORT_DIR)/../simulator/web', ('browser_cards.py',))
