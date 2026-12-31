# SPDX-License-Identifier: MIT
"""Reviewed development labels for application pins that retain an older release string."""


def app_version(lock):
    # Includes the SeedSigner 0.8.8 merge (#489). Upstream Controller.VERSION still says B13.
    if lock['commit'] == '3e87710066b7aa65ef4e46965605ede9e7202c00':
        return '0.8.8-dev'
    return 'dev'
