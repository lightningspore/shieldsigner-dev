# SPDX-License-Identifier: MIT
# Copyright (c) 2021 SeedSigner; MIT, see ../LICENSE.SeedSigner.
# Formatting adapted from kdmukAI-bot/seedsigner fd9ba8fc766f715668bc37fbb5485499def9e52f.
# Source-backed native contract; upstream source/notice pinned in provenance.
from seedsigner_port.decode_platform import dependency as _dependency, FeatureUnavailable

"""Descriptor presentation; parsing, policy and routing stay in original Views."""
NAMES = {'LoadMultisigWalletDescriptorScreen', 'MultisigWalletDescriptorScreen'}


def configure(name, a, cfg):
    cfg['is_bottom_list'] = True
    cfg.pop('initial_selected_index', None)
    cfg['read_first'] = True
    if name == 'LoadMultisigWalletDescriptorScreen':
        cfg['top_nav']['title'] = _dependency('gettext', 'gettext')('Multisig Verification')
        cfg['text'] = _dependency('gettext', 'gettext')(
            'Load your multisig wallet descriptor to verify your receive/self-transfer or change address.'
        )
        return ('button_list_screen', cfg)
    if name == 'MultisigWalletDescriptorScreen':
        policy = a['policy']
        fingerprints = a['fingerprints']
        if not isinstance(policy, str) or not policy or '\x00' in policy:
            raise ValueError('Missing descriptor policy')
        if not isinstance(fingerprints, (list, tuple)) or not fingerprints:
            raise ValueError('Missing signing keys')
        if any(
            (not isinstance(value, str) or not value or '\x00' in value for value in fingerprints)
        ):
            raise ValueError('Invalid signing key display')
        cfg['top_nav']['title'] = _dependency('gettext', 'gettext')('Descriptor Loaded')
        cfg.update(
            policy=policy,
            fingerprints=list(fingerprints),
            policy_label=_dependency('gettext', 'gettext')('Policy'),
            signing_keys_label=_dependency('gettext', 'gettext')('Signing Keys'),
        )
        return ('multisig_wallet_descriptor_screen', cfg)
    raise NotImplementedError(name)
